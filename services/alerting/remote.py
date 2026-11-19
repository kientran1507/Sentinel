"""Explicit pinned HTTPS adapters. Construction never reads environment or probes APIs."""
import json
import math
import re
from dataclasses import dataclass, field
from types import MappingProxyType
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .notifications import discord_payload, telegram_text
from .transport import RemoteBinding, TransportFeedback, RetryableSendError, RejectedSendError, UncertainSendError, remote_identifier

MAX_RESPONSE_BYTES = 65536


@dataclass(frozen=True)
class HTTPReply:
    status: int
    headers: object = field(default_factory=dict, repr=False)
    body: bytes = field(default=b'', repr=False)

    def __post_init__(self):
        if type(self.status) is not int or not 100 <= self.status <= 599 or not isinstance(self.body, bytes) or len(self.body) > MAX_RESPONSE_BYTES:
            raise ValueError('invalid bounded HTTP reply')
        object.__setattr__(self, 'headers', MappingProxyType({str(key).lower(): str(value) for key, value in self.headers.items()}))


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class HTTPSJSONTransport:
    timeout: float = 10.0

    def __post_init__(self):
        if type(self.timeout) not in (int, float) or not math.isfinite(self.timeout) or not 0 < self.timeout <= 30:
            raise ValueError('invalid HTTPS timeout')

    def request(self, method, url, payload=None):
        if method not in {'GET', 'POST'} or urlsplit(url).scheme != 'https':raise ValueError('invalid HTTPS request')
        data = json.dumps(payload, separators=(',', ':'), allow_nan=False).encode() if payload is not None else None
        request = Request(url, data=data, headers={'Content-Type': 'application/json', 'User-Agent': 'Sentinel/1.0'}, method=method)
        # No proxy environment lookup, redirects, implicit retries or TLS downgrade.
        opener = build_opener(ProxyHandler({}), _NoRedirect())
        try:
            response = opener.open(request, timeout=self.timeout)
        except HTTPError as exc:
            response = exc
        with response:
            return HTTPReply(response.code, response.headers or {}, response.read(MAX_RESPONSE_BYTES + 1))


def _object(reply):
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:raise ValueError('duplicate provider response key')
            value[key] = item
        return value
    def invalid(_):raise ValueError('invalid provider response number')
    value = json.loads(reply.body.decode('utf-8'), object_pairs_hook=unique, parse_constant=invalid)
    if not isinstance(value, dict):raise ValueError('invalid provider response object')
    return value


def _seconds(value):
    if type(value) not in (int, float, str) or isinstance(value, str) and (len(value) > 32 or not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', value)):
        raise ValueError('invalid provider wait')
    number = float(value)
    if not math.isfinite(number) or not 0 < number <= 86400:raise ValueError('unsupported provider wait')
    return math.ceil(number)


def _block(scope='resource'):
    return TransportFeedback(blocked=True, limit_scope=scope)


def _rate(reply, provider):
    scope = 'provider' if provider == 'discord' else 'account'
    try:
        value = _object(reply)
        if provider == 'discord':
            if type(value.get('global')) is not bool:raise ValueError('unknown rate limit scope')
            scope = 'provider' if value['global'] or reply.headers.get('x-ratelimit-global') == 'true' or reply.headers.get('x-ratelimit-scope') == 'global' else 'resource'
            seconds = _seconds(value.get('retry_after'))
            if 'retry-after' in reply.headers:seconds = max(seconds, _seconds(reply.headers['retry-after']))
        else:
            if value.get('ok') is not False or type(value.get('error_code')) is not int or value['error_code'] != 429:
                raise ValueError('unconfirmed rate rejection')
            delay = value['parameters']['retry_after']
            if type(delay) is not int:raise ValueError('invalid Telegram wait')
            seconds = _seconds(delay)
        return TransportFeedback(seconds, scope)
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        # Do not clamp an unknown/too-long wait and resume early.
        raise UncertainSendError('unusable provider rate limit', feedback=_block('provider' if provider == 'discord' else 'account')) from None


def _discord_budget(reply):
    if reply.headers.get('x-ratelimit-remaining') == '0':
        try:return TransportFeedback(_seconds(reply.headers.get('x-ratelimit-reset-after')))
        except (ValueError, TypeError, OverflowError):return _block()
    return None


def _request(transport, provider, method, url, payload=None):
    try:
        reply = transport.request(method, url, payload)
        if not isinstance(reply, HTTPReply):raise ValueError('invalid transport result')
    except Exception:
        error = RetryableSendError if method == 'GET' else UncertainSendError
        raise error('provider transport unavailable') from None
    if reply.status == 429:raise RetryableSendError('provider rate limit', feedback=_rate(reply, provider))
    if reply.status in {400, 401, 403, 404}:
        feedback = _block('account' if provider == 'telegram' else 'resource') if reply.status in {401, 403, 404} else None
        if provider == 'telegram':
            try:
                parameters = _object(reply).get('parameters', {})
                if isinstance(parameters, dict) and 'migrate_to_chat_id' in parameters:feedback = _block()
            except (ValueError, TypeError, UnicodeError, RecursionError):pass
        raise RejectedSendError('provider rejected request', feedback=feedback)
    if not 200 <= reply.status < 300:
        if 300 <= reply.status < 400:
            error = RejectedSendError if method == 'GET' else UncertainSendError
            raise error('provider redirect refused', feedback=_block())
        error = RetryableSendError if method == 'GET' else UncertainSendError
        raise error('provider response unavailable')
    try:value = _object(reply)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        error = RetryableSendError if method == 'GET' else UncertainSendError
        raise error('provider response invalid') from None
    if provider == 'telegram' and value.get('ok') is False:
        if type(value.get('error_code')) is int and value['error_code'] == 429:
            raise RetryableSendError('provider rate limit', feedback=_rate(reply, provider))
        parameters = value.get('parameters', {})
        if isinstance(parameters, dict) and 'migrate_to_chat_id' in parameters:
            raise RejectedSendError('chat migration requires review', feedback=_block())
        code = value.get('error_code')
        if type(code) is int and code in {400, 401, 403, 404}:
            raise RejectedSendError('provider rejected request', feedback=_block('account') if code in {401, 403, 404} else None)
        error = RetryableSendError if method == 'GET' else UncertainSendError
        raise error('unclassified provider response')
    return reply, value


@dataclass(frozen=True)
class DiscordQueueSender:
    webhook_url: str = field(repr=False)
    expected_channel_id: str
    transport: object = field(default_factory=HTTPSJSONTransport, repr=False, compare=False)
    name = 'discord'

    def __post_init__(self):
        if not isinstance(self.webhook_url, str):raise ValueError('invalid Discord endpoint')
        parts = urlsplit(self.webhook_url)
        match = re.fullmatch(r'/api(?:/v10)?/webhooks/([1-9][0-9]{0,19})/([A-Za-z0-9_-]{16,256})', parts.path)
        if parts.scheme != 'https' or parts.netloc != 'discord.com' or parts.query or parts.fragment or match is None:
            raise ValueError('unsupported Discord endpoint')
        object.__setattr__(self, 'expected_channel_id', remote_identifier(self.expected_channel_id))
        if not callable(getattr(self.transport, 'request', None)):raise ValueError('invalid HTTPS transport')

    @property
    def binding(self):
        return RemoteBinding.discord(urlsplit(self.webhook_url).path.split('/')[-2], self.expected_channel_id)

    def send(self, alert):
        webhook_id = urlsplit(self.webhook_url).path.split('/')[-2]
        metadata_reply, metadata = _request(self.transport, self.name, 'GET', self.webhook_url)
        if metadata.get('id') != webhook_id or metadata.get('channel_id') != self.expected_channel_id or type(metadata.get('type')) is not int or metadata['type'] != 1:
            raise RejectedSendError('webhook destination mismatch', feedback=_block())
        # Verification GETs also consume provider quotas; do not POST an exhausted route.
        budget = _discord_budget(metadata_reply)
        if budget is not None:raise RetryableSendError('verification route exhausted', feedback=budget)
        payload = discord_payload(alert); payload['allowed_mentions'] = {'parse': []}
        reply, message = _request(self.transport, self.name, 'POST', self.webhook_url + '?wait=true', payload)
        try:
            remote_identifier(message.get('id'))
            if message.get('channel_id') != self.expected_channel_id or message.get('webhook_id') != webhook_id:
                raise ValueError('message destination differs')
        except ValueError:
            raise UncertainSendError('message confirmation mismatch', feedback=_block()) from None
        return _discord_budget(reply)


@dataclass(frozen=True)
class TelegramQueueSender:
    bot_token: str = field(repr=False)
    chat_id: str = field(repr=False)
    transport: object = field(default_factory=HTTPSJSONTransport, repr=False, compare=False)
    name = 'telegram'

    def __post_init__(self):
        if not isinstance(self.bot_token, str) or re.fullmatch(r'[1-9][0-9]{0,19}:[A-Za-z0-9_-]{16,256}', self.bot_token) is None:
            raise ValueError('invalid Telegram token configuration')
        object.__setattr__(self, 'chat_id', remote_identifier(self.chat_id, signed=True))
        if not callable(getattr(self.transport, 'request', None)):raise ValueError('invalid HTTPS transport')

    @property
    def binding(self):
        return RemoteBinding.telegram(self.bot_token.split(':')[0], self.chat_id)

    def send(self, alert):
        root = 'https://api.telegram.org/bot' + self.bot_token
        _, value = _request(self.transport, self.name, 'GET', root + '/getMe')
        result = value.get('result')
        if value.get('ok') is not True or not isinstance(result, dict) or type(result.get('id')) is not int or str(result['id']) != self.bot_token.split(':')[0] or result.get('is_bot') is not True:
            raise RejectedSendError('bot destination mismatch', feedback=_block('account'))
        _, value = _request(self.transport, self.name, 'POST', root + '/sendMessage', {'chat_id': self.chat_id, 'text': telegram_text(alert)})
        try:
            result = value['result']
            if value.get('ok') is not True or type(result['message_id']) is not int or result['message_id'] <= 0 or type(result['chat']['id']) is not int or str(result['chat']['id']) != self.chat_id:
                raise ValueError('message confirmation differs')
        except (ValueError, TypeError, KeyError):
            raise UncertainSendError('message confirmation mismatch', feedback=_block()) from None
