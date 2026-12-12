"""Write throttle for repeated, unchanged router observations.

Every 30-second router poll reports every DHCP and mesh client again. Persisting
each one as a canonical security event stores roughly 144,000 near-identical
rows a day for a 25-client home network. ``RouterObservationThrottle`` keeps the
evidence that matters and skips the rest:

* the first sighting of each client (per source) after startup is persisted;
* any change to its identifying fields (IP, hostname, interface, connection
  type, parent node, node name) is persisted immediately;
* an unchanged client is persisted again once ``heartbeat_seconds`` have passed
  since its last persisted observation, so history still shows it was present.

Volatile readings (``rssi``, ``remaining_lease``) do not count as changes; the
heartbeat records their current value. ``heartbeat_seconds=0`` disables the
throttle and persists every observation, the previous behavior. State is in
memory, so a restart persists one fresh observation per client.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from typing import Optional

from services.discovery.models import ZTEObservation

DEFAULT_HEARTBEAT_SECONDS = 900
HEARTBEAT_ENV = "SENTINEL_ROUTER_OBSERVATION_HEARTBEAT_SECONDS"
VOLATILE_FIELDS = frozenset({"rssi", "remaining_lease"})


def heartbeat_from_environment(environ=None) -> int:
    env = os.environ if environ is None else environ
    raw = env.get(HEARTBEAT_ENV)
    if raw is None or not raw.strip():
        return DEFAULT_HEARTBEAT_SECONDS
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{HEARTBEAT_ENV} must be whole seconds") from exc
    if not 0 <= value <= 86400:
        raise ValueError(f"{HEARTBEAT_ENV} must be between 0 and 86400 seconds")
    return value


class RouterObservationThrottle:
    def __init__(self, heartbeat_seconds: int = DEFAULT_HEARTBEAT_SECONDS):
        if type(heartbeat_seconds) is not int or not 0 <= heartbeat_seconds <= 86400:
            raise ValueError("heartbeat_seconds must be an integer from 0 to 86400")
        self.heartbeat_seconds = heartbeat_seconds
        self._lock = threading.Lock()
        # (source, client key) -> (fingerprint, observed_at of the last persisted observation)
        self._last: dict[tuple[str, str], tuple[str, datetime]] = {}
        self.skipped = 0

    @staticmethod
    def _client_key(observation: ZTEObservation) -> Optional[str]:
        metadata = observation.metadata if isinstance(observation.metadata, dict) else {}
        mac = (metadata.get("mac_address") or "").strip().lower().replace("-", ":")
        if mac:
            return "mac:" + mac
        address = (metadata.get("ip_address") or "").strip()
        return "ip:" + address if address else None

    @staticmethod
    def _fingerprint(observation: ZTEObservation) -> str:
        metadata = {key: value for key, value in observation.metadata.items() if key not in VOLATILE_FIELDS}
        return json.dumps(metadata, sort_keys=True, default=str, separators=(",", ":"))

    def should_persist(self, observation: ZTEObservation) -> bool:
        """Return True when this observation should be stored, and remember it if so."""
        if self.heartbeat_seconds == 0 or not isinstance(observation, ZTEObservation):
            return True
        key = self._client_key(observation)
        if key is None or not isinstance(observation.observed_at, datetime):
            return True
        fingerprint = self._fingerprint(observation)
        with self._lock:
            previous = self._last.get((observation.source, key))
            if previous is not None:
                last_fingerprint, last_time = previous
                elapsed = (observation.observed_at - last_time).total_seconds()
                if last_fingerprint == fingerprint and 0 <= elapsed < self.heartbeat_seconds:
                    self.skipped += 1
                    return False
            self._last[(observation.source, key)] = (fingerprint, observation.observed_at)
            return True
