"""Explicit queue-only alert intake, with no provider calls or sending fallback."""
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from services.alerting.admission import ADMISSION_REASONS, AdmissionPolicy
from services.alerting.delivery import provider_name
from services.alerting.engine import Alert
from services.alerting.outbox import NotificationSnapshot, RetryPolicy, destination_label, job_identity
from services.detection.models import aware_utc, required_text

logger = logging.getLogger(__name__)
UNAVAILABLE_REASONS = frozenset({'invalid-alert', 'clock-unavailable', 'admission-unavailable'})


@dataclass(frozen=True)
class QueueDestination:
    label: str
    provider: str

    def __post_init__(self):
        destination_label(self.label)
        provider_name(self.provider)


@dataclass(frozen=True)
class QueueConfiguration:
    destinations: tuple[QueueDestination, ...]
    admission_policy: AdmissionPolicy
    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)

    def __post_init__(self):
        if not isinstance(self.destinations, (tuple, list)) or not 1 <= len(self.destinations) <= 10:
            raise ValueError('queue configuration requires one through ten destinations')
        values = tuple(self.destinations)
        if any(not isinstance(value, QueueDestination) for value in values) or len({value.label for value in values}) != len(values):
            raise ValueError('invalid or repeated queue destination')
        if not isinstance(self.admission_policy, AdmissionPolicy) or not isinstance(self.retry_policy, RetryPolicy):
            raise ValueError('queue configuration requires explicit validated policies')
        object.__setattr__(self, 'destinations', values)


@dataclass(frozen=True)
class QueueReceipt:
    destination: str
    provider: str
    status: str
    job_id: str | None
    reason: str | None = None

    def __post_init__(self):
        destination_label(self.destination)
        provider_name(self.provider)
        if self.status == 'unavailable':
            if self.job_id is not None or self.reason not in UNAVAILABLE_REASONS:
                raise ValueError('invalid unavailable queue receipt')
        else:
            job_identity(self.job_id)
            if self.status == 'rejected':
                if self.reason not in ADMISSION_REASONS:
                    raise ValueError('invalid rejected queue receipt')
            elif self.status not in {'accepted', 'existing'} or self.reason is not None:
                raise ValueError('invalid queue receipt')

    def to_dict(self):
        return dict(destination=self.destination, provider=self.provider, status=self.status, job_id=self.job_id, reason=self.reason)


@dataclass(frozen=True)
class QueueNotificationResult:
    receipts: tuple[QueueReceipt, ...]

    def __post_init__(self):
        if not isinstance(self.receipts, (tuple, list)) or not 1 <= len(self.receipts) <= 10:
            raise ValueError('invalid queue receipt batch')
        values = tuple(self.receipts)
        if any(not isinstance(value, QueueReceipt) for value in values) or len({value.destination for value in values}) != len(values):
            raise ValueError('invalid or repeated queue receipt')
        object.__setattr__(self, 'receipts', values)

    def to_dict(self):
        return dict(mode='queue-only', provider_calls=0, receipts=[value.to_dict() for value in self.receipts])


class QueuedNotificationManager:
    """Admit a frozen alert to logical destinations; sending belongs to dispatch."""

    def __init__(self, repository, *, network_scope, configuration, clock=None):
        required_text(network_scope, 'network_scope')
        if not isinstance(configuration, QueueConfiguration) or not callable(getattr(repository, 'admit', None)):
            raise ValueError('queue intake requires a repository and validated configuration')
        if clock is not None and not callable(clock):
            raise ValueError('queue clock must be callable')
        if getattr(repository, 'admission_policy', None) != configuration.admission_policy:
            raise ValueError('queue repository admission policy differs from configuration')
        self.repository = repository
        self.scope = network_scope
        self.configuration = configuration
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def _unavailable(self, reason):
        return QueueNotificationResult(tuple(QueueReceipt(value.label, value.provider, 'unavailable', None, reason)
                                             for value in self.configuration.destinations))

    def notify(self, alert):
        if not isinstance(alert, Alert):
            raise ValueError('queue intake requires an Alert')
        try:
            frozen = NotificationSnapshot.from_alert(alert)
        except Exception as exc:
            logger.error('Queue intake failed: operation=snapshot error=%s', type(exc).__name__)
            return self._unavailable('invalid-alert')
        try:
            now = aware_utc(self.clock(), 'queue admission time')
        except Exception as exc:
            logger.error('Queue intake failed: operation=clock error=%s', type(exc).__name__)
            return self._unavailable('clock-unavailable')
        receipts = []
        for destination in self.configuration.destinations:
            try:
                result = self.repository.admit(network_scope=self.scope, destination=destination.label,
                    provider=destination.provider, snapshot=frozen, created_at=now, policy=self.configuration.retry_policy)
                identity = result.job.job_id if result.job is not None else result.decision.job_id
                reason = result.decision.reason if result.decision is not None else None
                receipts.append(QueueReceipt(destination.label, destination.provider, result.status, identity, reason))
            except Exception as exc:
                logger.error('Queue intake failed: operation=admit destination=%s error=%s', destination.label, type(exc).__name__)
                receipts.append(QueueReceipt(destination.label, destination.provider, 'unavailable', None, 'admission-unavailable'))
        return QueueNotificationResult(tuple(receipts))
