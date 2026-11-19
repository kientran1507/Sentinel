"""Secret-free remote identity and conservative transport outcome contracts."""
import hashlib
import json
import re
from dataclasses import dataclass


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


def remote_identifier(value, *, signed=False):
    if type(value) not in (str, int):raise ValueError('invalid remote identifier')
    value = str(value)
    if re.fullmatch(('-?' if signed else '') + '[1-9][0-9]{0,19}', value) is None:
        raise ValueError('invalid remote identifier')
    return value


@dataclass(frozen=True)
class RemoteBinding:
    provider: str
    identity_digest: str
    resource_group: str
    account_group: str
    provider_group: str

    def __post_init__(self):
        if self.provider not in {'discord', 'telegram'}:
            raise ValueError('unsupported remote provider')
        for value in (self.identity_digest, self.resource_group, self.account_group, self.provider_group):
            if not isinstance(value, str) or re.fullmatch('[0-9a-f]{64}', value) is None:
                raise ValueError('invalid remote identity digest')

    @classmethod
    def discord(cls, webhook_id, channel_id):
        webhook_id, channel_id = remote_identifier(webhook_id), remote_identifier(channel_id)
        resource = fingerprint(['discord-webhook', webhook_id])
        return cls('discord', fingerprint(['discord', webhook_id, channel_id]), resource, resource,
                   fingerprint(['discord-controlled-egress']))

    @classmethod
    def telegram(cls, bot_id, chat_id):
        bot_id, chat_id = remote_identifier(bot_id), remote_identifier(chat_id, signed=True)
        account = fingerprint(['telegram-bot', bot_id])
        return cls('telegram', fingerprint(['telegram', bot_id, chat_id]),
                   fingerprint(['telegram-chat', bot_id, chat_id]), account, account)

    @property
    def groups(self):
        return tuple(sorted({self.resource_group, self.account_group, self.provider_group}))


@dataclass(frozen=True)
class TransportFeedback:
    wait_seconds: int = 0
    limit_scope: str = 'resource'
    blocked: bool = False

    def __post_init__(self):
        if type(self.wait_seconds) is not int or not 0 <= self.wait_seconds <= 86400:
            raise ValueError('invalid provider wait')
        if self.limit_scope not in {'resource', 'account', 'provider'} or type(self.blocked) is not bool:
            raise ValueError('invalid transport feedback')


class _SendError(RuntimeError):
    def __init__(self, message='provider request failed', *, feedback=None):
        if feedback is not None and not isinstance(feedback, TransportFeedback):
            raise ValueError('invalid transport feedback')
        super().__init__(message)
        self.feedback = feedback


class RetryableSendError(_SendError):
    """No message was accepted; a bounded later attempt is safe."""


class RejectedSendError(_SendError):
    """Explicit rejection; do not retry this message."""


class UncertainSendError(_SendError):
    """Message acceptance is unknown; never automatically resend."""
