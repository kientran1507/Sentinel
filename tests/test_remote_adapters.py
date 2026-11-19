"""HTTP contracts use only bounded synthetic replies and fixture credentials."""
import io
import json
import unittest
from dataclasses import FrozenInstanceError
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError

from services.alerting.remote import DiscordQueueSender, TelegramQueueSender, HTTPReply, HTTPSJSONTransport, MAX_RESPONSE_BYTES
from services.alerting.transport import RemoteBinding, TransportFeedback, RetryableSendError, RejectedSendError, UncertainSendError
from tests.test_outbox_models import snapshot

DISCORD_URL = 'https://discord.com/api/webhooks/123456/fixture_token_not_a_real_secret'
TELEGRAM_TOKEN = '765432:fixture_token_not_a_real_secret'


def reply(value, status=200, headers=None):
    return HTTPReply(status, headers or {}, json.dumps(value).encode())


def discord_verified():return reply(dict(id='123456', channel_id='987654', type=1))
def discord_sent(**changes):return reply(dict(id='111', channel_id='987654', webhook_id='123456') | changes)
def telegram_verified():return reply(dict(ok=True, result=dict(id=765432, is_bot=True)))
def telegram_sent(**changes):return reply(dict(ok=True, result=dict(message_id=1, chat=dict(id=-100123))) | changes)


class TestRemoteAdapters(unittest.TestCase):
    def sender(self, provider, responses):
        transport = Mock(); transport.request.side_effect = responses
        sender = DiscordQueueSender(DISCORD_URL, '987654', transport) if provider == 'discord' else TelegramQueueSender(TELEGRAM_TOKEN, '-100123', transport)
        return sender, transport

    def test_remote_configuration_is_immutable_secret_free_and_rotation_preserves_identity(self):
        discord, _ = self.sender('discord', []); telegram, _ = self.sender('telegram', [])
        self.assertEqual(discord.binding, RemoteBinding.discord(123456, 987654))
        self.assertEqual(telegram.binding, RemoteBinding.telegram(765432, -100123))
        self.assertEqual(discord.binding, DiscordQueueSender(DISCORD_URL.replace('fixture_token_not_a_real_secret', 'another_fixture_token_rotated'), '987654').binding)
        self.assertEqual(telegram.binding, TelegramQueueSender('765432:another_fixture_token_rotated', '-100123').binding)
        self.assertNotIn('fixture_token', repr(discord) + repr(telegram) + repr(HTTPReply(200, {}, b'fixture_token')))
        with self.assertRaises(FrozenInstanceError):telegram.chat_id = '-100999'
        for url in (DISCORD_URL.replace('https:', 'http:'), DISCORD_URL + '?thread_id=12', DISCORD_URL + '#fragment',
                    DISCORD_URL.replace('discord.com', 'discord.com.evil.invalid'), DISCORD_URL.replace('discord.com', 'user@discord.com'), DISCORD_URL.replace('discord.com', 'discord.com:443')):
            with self.subTest(url=url), self.assertRaises(ValueError):DiscordQueueSender(url, '987654')
        for chat in ('@mutable-name', '0', '-0', True, '01'):
            with self.assertRaises(ValueError):TelegramQueueSender(TELEGRAM_TOKEN, chat)
        for values in ((True, 1), ('01', '2'), ('1', '0')):
            with self.assertRaises(ValueError):RemoteBinding.discord(*values)
        for invalid in (True, -1, 86401, '10'):
            with self.assertRaises(ValueError):TransportFeedback(invalid)

    def test_discord_verifies_endpoint_then_posts_once_with_confirmation_and_mentions_disabled(self):
        sender, transport = self.sender('discord', [discord_verified(), discord_sent()])
        self.assertIsNone(sender.send(snapshot().to_alert()))
        calls = transport.request.call_args_list
        self.assertEqual([(call.args[0], call.args[1]) for call in calls], [('GET', DISCORD_URL), ('POST', DISCORD_URL + '?wait=true')])
        self.assertEqual(calls[1].args[2]['allowed_mentions'], {'parse': []})
        self.assertNotIn('omit-metadata', str(calls[1].args[2]))

    def test_discord_metadata_mismatch_and_authorization_failure_prevent_message_post(self):
        for response in (reply(dict(id='123456', channel_id='other', type=1)), reply(dict(id='other', channel_id='987654', type=1)),
                         reply(dict(id='123456', channel_id='987654', type=True)), reply({}, 404), reply({}, 401)):
            sender, transport = self.sender('discord', [response])
            with self.assertRaises(RejectedSendError) as caught:sender.send(snapshot().to_alert())
            self.assertTrue(caught.exception.feedback.blocked)
            self.assertEqual(transport.request.call_count, 1)

    def test_discord_unconfirmed_message_is_uncertain_and_wrong_destination_blocks_binding(self):
        for response in (discord_sent(channel_id='other'), discord_sent(webhook_id='other'), discord_sent(id=None), HTTPReply(204)):
            sender, transport = self.sender('discord', [discord_verified(), response])
            with self.assertRaises(UncertainSendError):sender.send(snapshot().to_alert())
            self.assertEqual(transport.request.call_count, 2)

    def test_telegram_verifies_bot_and_numeric_chat_without_silent_aliases_or_retargeting(self):
        sender, transport = self.sender('telegram', [telegram_verified(), telegram_sent()])
        self.assertIsNone(sender.send(snapshot().to_alert()))
        calls = transport.request.call_args_list
        self.assertEqual([call.args[0] for call in calls], ['GET', 'POST'])
        self.assertTrue(calls[0].args[1].endswith('/getMe')); self.assertTrue(calls[1].args[1].endswith('/sendMessage'))
        self.assertEqual(calls[1].args[2]['chat_id'], '-100123')
        self.assertNotIn('parse_mode', calls[1].args[2])

    def test_telegram_wrong_bot_or_migration_never_silently_switches_destination(self):
        sender, transport = self.sender('telegram', [reply(dict(ok=True, result=dict(id=999, is_bot=True)))])
        with self.assertRaises(RejectedSendError):sender.send(snapshot().to_alert())
        self.assertEqual(transport.request.call_count, 1)
        sender, transport = self.sender('telegram', [telegram_verified(), reply(dict(ok=False, error_code=400, parameters=dict(migrate_to_chat_id=-100999)), 400)])
        with self.assertRaises(RejectedSendError) as caught:sender.send(snapshot().to_alert())
        self.assertTrue(caught.exception.feedback.blocked)
        self.assertEqual(transport.request.call_count, 2)
        sender, _ = self.sender('telegram', [telegram_verified(), reply(dict(ok=True, result=dict(message_id=True, chat=dict(id=-100123))))])
        with self.assertRaises(UncertainSendError):sender.send(snapshot().to_alert())

    def test_documented_rate_rejection_waits_round_up_and_keep_scope(self):
        for provider, response, scope, seconds in (
            ('discord', reply(dict(retry_after=0.4, **{'global': False}), 429), 'resource', 1),
            ('discord', reply(dict(retry_after=2, **{'global': True}), 429, {'Retry-After': '3.2'}), 'provider', 4),
            ('discord', reply(dict(retry_after=2, **{'global': False}), 429, {'X-RateLimit-Global': 'true'}), 'provider', 2),
            ('telegram', reply(dict(ok=False, error_code=429, parameters=dict(retry_after=321)), 429), 'account', 321),
            ('telegram', reply(dict(ok=False, error_code=429, parameters=dict(retry_after=321))), 'account', 321)):
            sender, transport = self.sender(provider, [response])
            with self.assertRaises(RetryableSendError) as caught:sender.send(snapshot().to_alert())
            self.assertEqual(caught.exception.feedback, TransportFeedback(seconds, scope))
            self.assertEqual(transport.request.call_count, 1)

    def test_unusable_rate_limits_block_instead_of_clamping_and_resuming_early(self):
        for provider, response in (('discord', HTTPReply(429, {}, b'not-json')),
            ('discord', reply(dict(retry_after=86401, **{'global': False}), 429)),
            ('discord', reply(dict(retry_after=True, **{'global': False}), 429)),
            ('discord', HTTPReply(429, {}, b'{"retry_after":1,"retry_after":2,"global":false}')),
            ('telegram', reply(dict(ok=True), 429)),
            ('telegram', reply(dict(ok=False, error_code=429, parameters=dict(retry_after='10')), 429))):
            sender, transport = self.sender(provider, [response])
            with self.assertRaises(UncertainSendError) as caught:sender.send(snapshot().to_alert())
            self.assertTrue(caught.exception.feedback.blocked)
            self.assertEqual(transport.request.call_count, 1)

    def test_transport_get_failure_is_safe_to_retry_but_post_timeout_and_5xx_are_uncertain(self):
        for provider, metadata in (('discord', discord_verified()), ('telegram', telegram_verified())):
            sender, transport = self.sender(provider, [TimeoutError('private-token-url')])
            with self.assertRaises(RetryableSendError) as caught:sender.send(snapshot().to_alert())
            self.assertNotIn('private-token', str(caught.exception)); self.assertEqual(transport.request.call_count, 1)
            for failure in (TimeoutError('private-token-url'), reply({}, 503), HTTPReply(200, {}, b'not-json'), HTTPReply(302)):
                sender, transport = self.sender(provider, [metadata, failure])
                with self.assertRaises(UncertainSendError) as caught:sender.send(snapshot().to_alert())
                self.assertNotIn('private-token', str(caught.exception)); self.assertEqual(transport.request.call_count, 2)

    def test_discord_success_headers_pause_later_sends_and_verification_budget_stops_post(self):
        headers = {'X-RateLimit-Remaining': '0', 'X-RateLimit-Reset-After': '12.1'}
        sender, transport = self.sender('discord', [reply(dict(id='123456', channel_id='987654', type=1), headers=headers)])
        with self.assertRaises(RetryableSendError) as caught:sender.send(snapshot().to_alert())
        self.assertEqual(caught.exception.feedback.wait_seconds, 13); self.assertEqual(transport.request.call_count, 1)
        sender, _ = self.sender('discord', [discord_verified(), reply(dict(id='111', channel_id='987654', webhook_id='123456'), headers=headers)])
        self.assertEqual(sender.send(snapshot().to_alert()), TransportFeedback(13))

    def test_https_transport_refuses_redirect_proxy_environment_and_unbounded_replies(self):
        response = MagicMock(); response.__enter__.return_value = response; response.code = 200; response.headers = {}; response.read.return_value = b'{}'
        opener = Mock(); opener.open.return_value = response
        with patch('services.alerting.remote.build_opener', return_value=opener) as build:
            result = HTTPSJSONTransport().request('POST', 'https://example.invalid', {})
        self.assertEqual(result.status, 200); response.read.assert_called_once_with(MAX_RESPONSE_BYTES + 1)
        self.assertEqual(build.call_args.args[0].proxies, {})
        self.assertIsNone(build.call_args.args[1].redirect_request(None, None, 302, '', {}, 'https://other.invalid'))
        self.assertEqual(opener.open.call_count, 1)
        response.read.return_value = b'x' * (MAX_RESPONSE_BYTES + 1)
        with patch('services.alerting.remote.build_opener', return_value=opener), self.assertRaises(ValueError):
            HTTPSJSONTransport().request('GET', 'https://example.invalid')
        response.__exit__.assert_called()
        with patch('services.alerting.remote.build_opener') as build, self.assertRaises(ValueError):
            HTTPSJSONTransport().request('POST', 'http://example.invalid', {})
        build.assert_not_called()

    def test_https_http_error_is_returned_bounded_and_retry_policy_is_not_inside_transport(self):
        error = HTTPError('https://fixture.invalid/private-token', 429, 'private-description', {}, io.BytesIO(b'{}'))
        opener = Mock(); opener.open.side_effect = error
        with patch('services.alerting.remote.build_opener', return_value=opener):
            result = HTTPSJSONTransport().request('GET', 'https://fixture.invalid')
        self.assertEqual(result.status, 429); self.assertEqual(opener.open.call_count, 1)
        for invalid in (True, 0, 31, float('inf')):
            with self.assertRaises(ValueError):HTTPSJSONTransport(invalid)
