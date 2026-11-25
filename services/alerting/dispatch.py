"""Bounded notification dispatch for explicit calls and runtime polling."""
import logging
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from types import MappingProxyType

from services.alerting.outbox import OutboxJob, destination_label
from services.detection.models import required_text
from .transport import RemoteBinding, TransportFeedback, RetryableSendError, RejectedSendError, UncertainSendError


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DispatchResult:
    job: OutboxJob | None
    attempted: bool
    reason: str | None = None


class OutboxDispatcher:
    def __init__(self, repository, *, network_scope, destinations, clock=None, lease_seconds=60):
        required_text(network_scope, "network_scope")
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
            raise ValueError("invalid dispatch lease")
        self.repository = repository
        self.scope = network_scope
        bindings = dict(destinations)
        for label, provider in bindings.items():
            destination_label(label)
            if not callable(getattr(provider, "send", None)):
                raise ValueError("destination requires a provider")
        self.destinations = MappingProxyType(bindings)
        self._poll_order = deque(bindings)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.lease_seconds = lease_seconds

    def dispatch_one(self, job_id):
        job = self.repository.get(job_id, network_scope=self.scope)
        if job is None:
            return DispatchResult(None, False, "not-found")
        provider = self.destinations.get(job.destination)
        if provider is None or getattr(provider, "name", None) != job.provider:
            return DispatchResult(job, False, "unconfigured-destination")
        binding = getattr(provider, 'binding', None)
        if not isinstance(binding, RemoteBinding):binding = None
        if self.repository.get_remote_binding(network_scope=self.scope, destination=job.destination) != binding:
            return DispatchResult(job, False, 'unverified-destination')
        claimed = self.repository.claim(job_id, network_scope=self.scope, now=self.clock(), lease_seconds=self.lease_seconds, binding=binding)
        if claimed is None:
            return DispatchResult(self.repository.get(job_id, network_scope=self.scope), False, "not-claimable")
        # No database transaction is held during this single provider invocation.
        feedback = None
        try:
            result = provider.send(claimed.snapshot.to_alert())
            if isinstance(result, TransportFeedback):feedback = result
            outcome = "sent"
        except RetryableSendError as exc:
            feedback = exc.feedback
            outcome = "retry"
        except RejectedSendError as exc:
            feedback = exc.feedback
            outcome = "rejected"
        except UncertainSendError as exc:
            feedback = exc.feedback
            outcome = 'uncertain'
        except Exception:
            # Generic transport errors do not establish remote non-acceptance.
            outcome = "uncertain"
        saved = self.repository.complete(job_id, claimed.active_attempt_id, network_scope=self.scope,
                                         outcome=outcome, now=self.clock(), feedback=feedback)
        if saved is None:
            raise RuntimeError("dispatch completion is unavailable")
        return DispatchResult(saved, True)

    def poll_configured_destinations(self, *, should_stop=None):
        """Give each configured destination one turn, independently of other queues."""
        # Keep the next turn through idle sweeps while a shared provider limit is active.
        advanced = False
        for index, label in enumerate(tuple(self._poll_order)):
            if should_stop is not None and should_stop():
                return
            try:
                now = self.clock()
                self.repository.expire_claims(network_scope=self.scope, destination=label, now=now)
                for job in self.repository.due(network_scope=self.scope, destination=label, now=now, limit=1):
                    if should_stop is not None and should_stop():
                        return
                    result = self.dispatch_one(job.job_id)
                    if result.attempted and not advanced:
                        self._poll_order.rotate(-(index + 1))
                        advanced = True
            except Exception as exc:
                logger.error("Dispatch poll failed: destination=%s error=%s", label, type(exc).__name__)

    def dispatch_due(self, *, limit=5):
        candidates = self.repository.due(network_scope=self.scope, now=self.clock(), limit=limit)
        return [self.dispatch_one(job.job_id) for job in candidates]
