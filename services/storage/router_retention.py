"""Opt-in scheduled cleanup of old router observations.

Router DHCP/mesh observations are the bulk of canonical history. When
``SENTINEL_ROUTER_OBSERVATION_RETENTION_DAYS`` is set, the runtime deletes
observations older than that many days in bounded batches, at most once per
``interval_seconds``. Rows that any detection finding cites as evidence are kept.
Other canonical history (device transitions, collector health, host telemetry,
imported activity) is never touched. The default, ``0``, disables deletion.
"""
from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Callable

from .event_retention import MAX_RETENTION_BATCH_SIZE, SecurityEventRetention

logger = logging.getLogger(__name__)

RETENTION_DAYS_ENV = "SENTINEL_ROUTER_OBSERVATION_RETENTION_DAYS"
ROUTER_SOURCES = ("zte_dhcp", "zte_mesh")


def retention_days_from_environment(environ=None) -> int:
    env = os.environ if environ is None else environ
    raw = env.get(RETENTION_DAYS_ENV)
    if raw is None or not raw.strip():
        return 0
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{RETENTION_DAYS_ENV} must be whole days") from exc
    if not 0 <= value <= 3650:
        raise ValueError(f"{RETENTION_DAYS_ENV} must be between 0 and 3650 days")
    return value


class RouterObservationRetention:
    def __init__(self, storage, *, network_scope: str, collector: str = "zte", days: int = 0,
                 interval_seconds: float = 3600.0, max_batches: int = 20,
                 clock: Callable[[], float] = time.monotonic,
                 now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        if type(days) is not int or not 0 <= days <= 3650:
            raise ValueError("retention days must be an integer from 0 to 3650")
        if type(max_batches) is not int or max_batches < 1:
            raise ValueError("max_batches must be a positive integer")
        self.retention = SecurityEventRetention(storage)
        self.network_scope = network_scope
        self.collector = collector
        self.days = days
        self.interval_seconds = interval_seconds
        self.max_batches = max_batches
        self._clock = clock
        self._now = now
        self._next_run: float | None = None
        self.deleted_total = 0

    @property
    def enabled(self) -> bool:
        return self.days > 0

    def run_if_due(self) -> int:
        """Delete one bounded round of expired observations when due. Returns rows deleted."""
        if not self.enabled:
            return 0
        current = self._clock()
        if self._next_run is not None and current < self._next_run:
            return 0
        self._next_run = current + self.interval_seconds
        cutoff = self._now() - timedelta(days=self.days)
        deleted = 0
        for source in ROUTER_SOURCES:
            for _ in range(self.max_batches):
                result = self.retention.prune_before(
                    cutoff, network_scope=self.network_scope, source=source, collector=self.collector,
                    limit=MAX_RETENTION_BATCH_SIZE, dry_run=False, preserve_evidence=True,
                )
                deleted += result.deleted_count
                if len(result.candidate_ids) < MAX_RETENTION_BATCH_SIZE:
                    break
        self.deleted_total += deleted
        if deleted:
            logger.info("Router observation retention removed %d rows older than %d days", deleted, self.days)
        return deleted
