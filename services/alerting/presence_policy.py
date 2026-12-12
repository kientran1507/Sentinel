"""Delivery policy that keeps short presence flaps out of notifications.

Phones and other power-saving Wi-Fi clients routinely drop off the router's
client list for a minute or two (sleep, mesh roaming) and then come back. The
presence tracker correctly records those transitions, but delivering every
``DEVICE_OFFLINE``/``DEVICE_RECOVERED`` pair to Discord/Telegram is noise.

``PresenceNotificationPolicy`` wraps a notification manager and only gates
*delivery*. Alerts are still created, recorded in alert history and persisted
by the outer ``PersistingNotificationManager``; only the provider sends change:

* Offline alerts are held for ``offline_delay`` seconds. A recovery for the
  same device inside that window cancels both, so a brief flap sends nothing.
* A recovery is delivered only when its offline alert was delivered, so the
  user never receives an unexplained "recovered" message. A recovery with no
  known offline alert (for example after a restart) is delivered as before.
* After an offline alert is delivered for a device, further offline alerts for
  that device are suppressed for ``repeat_cooldown`` seconds (with their
  recoveries), which bounds repeated longer outages from one unstable device.
* Devices listed in ``quiet_macs`` never produce presence notifications.

Every other alert type, including unknown-device alerts, passes straight
through. Held alerts live in memory only: a restart drops them, which matches
the in-memory presence registry that would also start from a new baseline.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, Optional

from .engine import Alert, AlertType

logger = logging.getLogger(__name__)

DEFAULT_OFFLINE_DELAY_SECONDS = 300.0
DEFAULT_REPEAT_COOLDOWN_SECONDS = 600.0

OFFLINE_DELAY_ENV = "SENTINEL_OFFLINE_NOTIFY_DELAY_SECONDS"
REPEAT_COOLDOWN_ENV = "SENTINEL_OFFLINE_REPEAT_COOLDOWN_SECONDS"
QUIET_MACS_ENV = "SENTINEL_QUIET_PRESENCE_MACS"


def normalize_mac(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    cleaned = value.strip().lower().replace("-", ":")
    if len(cleaned) == 12 and ":" not in cleaned:
        cleaned = ":".join(cleaned[i:i + 2] for i in range(0, 12, 2))
    parts = cleaned.split(":")
    if len(parts) != 6 or not all(len(p) == 2 and all(c in "0123456789abcdef" for c in p) for p in parts):
        raise ValueError(f"invalid MAC address: {value!r}")
    return cleaned


def parse_quiet_macs(raw: Optional[str]) -> frozenset[str]:
    if not raw:
        return frozenset()
    return frozenset(normalize_mac(item) for item in raw.replace(";", ",").split(",") if item.strip())


def _seconds(raw: Optional[str], default: float, name: str) -> float:
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number of seconds") from exc
    if value < 0 or value > 86400:
        raise ValueError(f"{name} must be between 0 and 86400 seconds")
    return value


@dataclass
class _Held:
    alert: Alert
    due: float


class PresenceNotificationPolicy:
    """Notification-manager wrapper that suppresses presence flaps."""

    def __init__(
        self,
        notifications,
        *,
        offline_delay: float = DEFAULT_OFFLINE_DELAY_SECONDS,
        repeat_cooldown: float = DEFAULT_REPEAT_COOLDOWN_SECONDS,
        quiet_macs: Iterable[str] = (),
        clock: Callable[[], float] = time.monotonic,
    ):
        if offline_delay < 0 or repeat_cooldown < 0:
            raise ValueError("presence notification delays must not be negative")
        self.notifications = notifications
        self.offline_delay = float(offline_delay)
        self.repeat_cooldown = float(repeat_cooldown)
        self.quiet_macs = frozenset(normalize_mac(mac) for mac in quiet_macs)
        self._clock = clock
        self._lock = threading.RLock()
        self._held: Dict[str, _Held] = {}
        # MAC -> clock time of the last delivered offline alert whose recovery is still owed.
        self._delivered_offline: Dict[str, float] = {}
        # MAC -> clock time of the last delivered offline alert (for the repeat cooldown).
        self._last_offline_sent: Dict[str, float] = {}
        self.suppressed = 0

    @staticmethod
    def settings_from_environment(*, environ=None, repeat_cooldown: Optional[float] = None) -> dict:
        """Read and validate settings without constructing the wrapper; raises ValueError.

        Pass ``repeat_cooldown`` to override the environment, for example ``0`` when
        durable admission already enforces the per-device cooldown.
        """
        env = os.environ if environ is None else environ
        if repeat_cooldown is None:
            repeat_cooldown = _seconds(env.get(REPEAT_COOLDOWN_ENV), DEFAULT_REPEAT_COOLDOWN_SECONDS, REPEAT_COOLDOWN_ENV)
        return {
            "offline_delay": _seconds(env.get(OFFLINE_DELAY_ENV), DEFAULT_OFFLINE_DELAY_SECONDS, OFFLINE_DELAY_ENV),
            "repeat_cooldown": repeat_cooldown,
            "quiet_macs": parse_quiet_macs(env.get(QUIET_MACS_ENV)),
        }

    @classmethod
    def from_environment(cls, notifications, *, environ=None, **kwargs) -> "PresenceNotificationPolicy":
        return cls(notifications, **cls.settings_from_environment(environ=environ), **kwargs)

    # Pass-through for callers that expect a NotificationManager (tests, CLI helpers).
    def __getattr__(self, name):
        return getattr(self.notifications, name)

    @staticmethod
    def _mac(alert: Alert) -> Optional[str]:
        try:
            return normalize_mac(alert.originating_event.mac_address)
        except ValueError:
            return None

    def notify(self, alert: Alert) -> dict[str, bool]:
        """Deliver, hold or suppress one alert. Returns provider results when sent now."""
        if alert.alert_type not in (AlertType.DEVICE_OFFLINE, AlertType.DEVICE_RECOVERED):
            return self.notifications.notify(alert)
        mac = self._mac(alert)
        if mac is None:
            return self.notifications.notify(alert)

        deliver: Optional[Alert] = None
        with self._lock:
            now = self._clock()
            if mac in self.quiet_macs:
                self._suppress(alert, "device is in the quiet presence list")
            elif alert.alert_type == AlertType.DEVICE_OFFLINE:
                last = self._last_offline_sent.get(mac)
                if last is not None and now - last < self.repeat_cooldown:
                    self._suppress(alert, "repeat offline within cooldown")
                elif self.offline_delay <= 0:
                    deliver = alert
                    self._record_offline_sent(mac, now)
                else:
                    self._held[mac] = _Held(alert, now + self.offline_delay)
                    logger.info("Offline notification held: device=%s delay=%.0fs", mac, self.offline_delay)
            else:  # DEVICE_RECOVERED
                if self._held.pop(mac, None) is not None:
                    self._suppress(alert, "device recovered before the offline notification was due")
                elif self._delivered_offline.pop(mac, None) is not None:
                    deliver = alert
                elif mac in self._last_offline_sent:
                    self._suppress(alert, "matching offline notification was suppressed")
                else:
                    deliver = alert
        return self.notifications.notify(deliver) if deliver is not None else {}

    def flush_due(self) -> int:
        """Deliver held offline alerts whose delay has passed. Returns the number sent."""
        due = []
        with self._lock:
            now = self._clock()
            for mac, held in list(self._held.items()):
                if held.due <= now:
                    del self._held[mac]
                    self._record_offline_sent(mac, now)
                    due.append(held.alert)
        for alert in due:
            try:
                self.notifications.notify(alert)
            except Exception as exc:
                logger.error("Held offline notification failed: error=%s", type(exc).__name__)
        return len(due)

    def pending(self) -> int:
        with self._lock:
            return len(self._held)

    def _record_offline_sent(self, mac: str, now: float) -> None:
        self._delivered_offline[mac] = now
        self._last_offline_sent[mac] = now

    def _suppress(self, alert: Alert, reason: str) -> None:
        self.suppressed += 1
        logger.info(
            "Presence notification suppressed: type=%s device=%s reason=%s",
            alert.alert_type.value, alert.originating_event.mac_address, reason,
        )
