"""Immutable development admission policy and metadata-only queue decisions."""
import hashlib
import ipaddress
import json
import re
from dataclasses import dataclass, fields
from datetime import datetime, timedelta, timezone

from services.alerting.engine import Severity
from services.alerting.delivery import alert_identity
from services.alerting.outbox import NotificationSnapshot, OutboxJob, destination_label, job_identity
from services.detection.models import aware_utc, required_text


SEVERITY_RANK = {Severity.INFO: 0, Severity.WARNING: 1, Severity.CRITICAL: 2}
ADMISSION_REASONS = frozenset({"severity", "capacity", "destination-rate", "group-rate"})


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


@dataclass(frozen=True)
class AdmissionPolicy:
    minimum_severity: Severity = Severity.INFO
    max_pending: int = 100
    max_per_window: int = 100
    max_per_group: int = 10
    window_seconds: int = 60

    def __post_init__(self):
        object.__setattr__(self, "minimum_severity", Severity(self.minimum_severity))
        for name, maximum in (("max_pending", 10000), ("max_per_window", 1000), ("max_per_group", 1000),
                              ("window_seconds", 3600)):
            if type(getattr(self, name)) is not int or not 1 <= getattr(self, name) <= maximum:
                raise ValueError("invalid admission policy bound")
        if self.max_per_group > self.max_per_window:
            raise ValueError("group limit cannot exceed destination limit")

    def to_dict(self):
        return {**{field.name: getattr(self, field.name) for field in fields(self)},
                "minimum_severity": self.minimum_severity.value}

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict) or set(value) != {field.name for field in fields(cls)}:
            raise ValueError("invalid admission policy fields")
        return cls(**value)

    def allows(self, severity):
        return SEVERITY_RANK[Severity(severity)] >= SEVERITY_RANK[self.minimum_severity]


def fixed_window(timestamp, seconds):
    timestamp = aware_utc(timestamp, "admission time")
    if type(seconds) is not int or not 1 <= seconds <= 3600:
        raise ValueError("invalid admission window")
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    step = timedelta(seconds=seconds)
    try:
        start = epoch + ((timestamp - epoch) // step) * step
        return start, start + step
    except OverflowError as exc:
        raise ValueError("admission window exceeds supported dates") from exc


def group_key(network_scope, destination, snapshot):
    required_text(network_scope, "network_scope")
    destination_label(destination)
    if not isinstance(snapshot, NotificationSnapshot):
        raise ValueError("grouping requires a notification snapshot")
    mac = (snapshot.mac_address or "").lower().replace(":", "").replace("-", "")
    if re.fullmatch(r"[0-9a-f]{12}", mac):
        identity = "mac:" + mac
    else:
        try:
            address = ipaddress.ip_address(snapshot.ip_address)
            if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
                address = address.ipv4_mapped
            identity = "ip:" + str(address)
        except ValueError:
            identity = "unknown"
    return digest([network_scope, destination, snapshot.alert_type.value, snapshot.event_type.value,
                   snapshot.severity.value, identity])


@dataclass(frozen=True)
class AdmissionDecision:
    job_id: str
    network_scope: str
    destination: str
    alert_id: str
    request_digest: str
    group_key: str
    policy_digest: str
    status: str
    reason: str | None
    observed_at: datetime
    window_start: datetime
    window_end: datetime

    def __post_init__(self):
        job_identity(self.job_id)
        required_text(self.network_scope, "network_scope")
        destination_label(self.destination)
        alert_identity(self.alert_id)
        for name in ("request_digest", "group_key", "policy_digest"):
            if not isinstance(getattr(self, name), str) or re.fullmatch(r"[0-9a-f]{64}", getattr(self, name)) is None:
                raise ValueError("invalid admission digest")
        if self.status == "accepted":
            if self.reason is not None:
                raise ValueError("accepted admission cannot have a rejection reason")
        elif self.status != "rejected" or self.reason not in ADMISSION_REASONS:
            raise ValueError("invalid admission decision")
        for name in ("observed_at", "window_start", "window_end"):
            object.__setattr__(self, name, aware_utc(getattr(self, name), name))
        if not self.window_start <= self.observed_at < self.window_end:
            raise ValueError("admission time is outside its window")

    def to_dict(self):
        return {field.name: (getattr(self, field.name).isoformat() if isinstance(getattr(self, field.name), datetime)
                             else getattr(self, field.name)) for field in fields(self)}


@dataclass(frozen=True)
class AdmissionResult:
    status: str
    job: OutboxJob | None
    decision: AdmissionDecision | None
