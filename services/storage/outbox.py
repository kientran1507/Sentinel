"""Durable dispatch state with atomic claims and shared send-attempt history."""
import json
from dataclasses import replace
from datetime import datetime, timedelta
from uuid import uuid4

from services.alerting.delivery import DeliveryAttempt, attempt_identity
from services.alerting.admission import AdmissionDecision, AdmissionPolicy, AdmissionResult, digest, fixed_window, group_key
from services.alerting.outbox import NotificationSnapshot, OutboxJob, OutboxStatus, RetryPolicy, destination_label, job_identity
from services.detection.models import aware_utc, required_text
from .base import StorageError
from .deliveries import DeliveryRepository


class OutboxConflictError(StorageError):
    """An immutable dispatch identity or attempt outcome was reused inconsistently."""


def _time(value):
    return value.isoformat(timespec="microseconds") if value is not None else None


def _scope(job_id, network_scope):
    job_identity(job_id)
    required_text(network_scope, "network_scope")


def _limit(value):
    if type(value) is not int or not 1 <= value <= 10:
        raise ValueError("dispatch batch limit must be 1 through 10")


class OutboxAdmissionError(StorageError):
    """A new dispatch was rejected with a durable, non-secret policy reason."""

    def __init__(self, decision):
        self.decision = decision
        super().__init__("dispatch rejected by admission policy: " + decision.reason)


class OutboxRepository:
    def __init__(self, storage, *, admission_policy=None):
        if admission_policy is not None and not isinstance(admission_policy, AdmissionPolicy):
            raise ValueError("admission_policy must be an AdmissionPolicy")
        self.storage = storage
        self.admission_policy = admission_policy or AdmissionPolicy()

    @staticmethod
    def _from_row(row):
        times = {name: datetime.fromisoformat(row[name]) if row[name] else None
                 for name in ("created_at", "updated_at", "next_attempt_at", "lease_expires_at")}
        policy = json.loads(row["policy"])
        if not isinstance(policy, dict) or set(policy) != {"max_attempts", "delays_seconds"}:
            raise ValueError("invalid stored retry policy")
        value = OutboxJob(row["network_scope"], row["destination"], row["provider"],
                          NotificationSnapshot.from_dict(json.loads(row["snapshot"])), RetryPolicy(**policy),
                          status=row["status"], attempt_count=row["attempt_count"],
                          active_attempt_id=row["active_attempt_id"], **times)
        if value.job_id != row["job_id"] or value.snapshot.alert_id != row["alert_id"]:
            raise ValueError("stored outbox identity mismatch")
        return value

    @staticmethod
    def _locked(connection, job_id, network_scope):
        connection.execute("UPDATE notification_outbox SET status=status WHERE job_id=? AND network_scope=?",
                           (job_id, network_scope))
        row = connection.execute("SELECT * FROM notification_outbox WHERE job_id=? AND network_scope=?",
                                 (job_id, network_scope)).fetchone()
        return OutboxRepository._from_row(row) if row else None

    @staticmethod
    def _write(connection, value):
        connection.execute("UPDATE notification_outbox SET status=?, attempt_count=?, updated_at=?, next_attempt_at=?, "
                           "active_attempt_id=?, lease_expires_at=? WHERE job_id=?",
                           (value.status.value, value.attempt_count, _time(value.updated_at), _time(value.next_attempt_at),
                            value.active_attempt_id, _time(value.lease_expires_at), value.job_id))
        return value

    def enqueue(self, *, network_scope, destination, provider, snapshot, created_at, policy=None):
        result = self.admit(network_scope=network_scope, destination=destination, provider=provider,
                            snapshot=snapshot, created_at=created_at, policy=policy)
        if result.job is None:
            raise OutboxAdmissionError(result.decision)
        return result.job

    @staticmethod
    def _enqueue(connection, value):
        """Insert only after the caller owns the scoped admission policy lock."""
        connection.execute("INSERT INTO notification_outbox "
            "(job_id, network_scope, destination, provider, alert_id, snapshot, policy, created_at, updated_at, "
            "status, attempt_count, next_attempt_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', 0, ?) "
            "ON CONFLICT(job_id) DO NOTHING",
            (value.job_id, value.network_scope, value.destination, value.provider, value.snapshot.alert_id,
             json.dumps(value.snapshot.to_dict(), sort_keys=True),
             json.dumps(dict(max_attempts=value.policy.max_attempts, delays_seconds=value.policy.delays_seconds), sort_keys=True),
             _time(value.created_at), _time(value.updated_at), _time(value.next_attempt_at)))
        row = connection.execute("SELECT * FROM notification_outbox WHERE job_id=?", (value.job_id,)).fetchone()
        if row is None:
            raise StorageError("saved dispatch is unavailable")
        saved = OutboxRepository._from_row(row)
        if (saved.snapshot, saved.policy, saved.provider) != (value.snapshot, value.policy, value.provider):
            raise OutboxConflictError("dispatch identity already has different immutable content")
        return saved

    def get(self, job_id, *, network_scope):
        _scope(job_id, network_scope)
        with self.storage.transaction() as connection:
            row = connection.execute("SELECT * FROM notification_outbox WHERE job_id=? AND network_scope=?",
                                     (job_id, network_scope)).fetchone()
        return self._from_row(row) if row else None

    @staticmethod
    def _request_digest(value):
        return digest(dict(snapshot=value.snapshot.to_dict(), provider=value.provider,
                           retry=dict(max_attempts=value.policy.max_attempts, delays_seconds=value.policy.delays_seconds)))

    @staticmethod
    def _decision(row):
        times = {name: datetime.fromisoformat(row[name]) for name in ("observed_at", "window_start", "window_end")}
        return AdmissionDecision(**({name: row[name] for name in (
            "job_id", "network_scope", "destination", "alert_id", "request_digest", "group_key", "policy_digest", "status", "reason")} | times))

    def admit(self, *, network_scope, destination, provider, snapshot, created_at, policy=None):
        policy = RetryPolicy() if policy is None else policy
        value = OutboxJob(network_scope, destination, provider, snapshot, policy, created_at, created_at,
                          next_attempt_at=created_at)
        admission = self.admission_policy
        start, end = fixed_window(value.created_at, admission.window_seconds)
        fingerprint = self._request_digest(value)
        group = group_key(network_scope, destination, snapshot)
        profile = admission.to_dict()
        with self.storage.transaction() as connection:
            connection.execute("INSERT INTO notification_admission_policies "
                "(network_scope, destination, provider, policy, last_observed_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(network_scope, destination) DO NOTHING",
                (network_scope, destination, provider, json.dumps(profile, sort_keys=True), _time(value.created_at)))
            connection.execute("UPDATE notification_admission_policies SET provider=provider WHERE network_scope=? AND destination=?",
                               (network_scope, destination))
            settings = connection.execute("SELECT * FROM notification_admission_policies WHERE network_scope=? AND destination=?",
                                          (network_scope, destination)).fetchone()
            if settings["provider"] != provider or AdmissionPolicy.from_dict(json.loads(settings["policy"])) != admission:
                raise OutboxConflictError("destination already has a different provider or admission policy")
            if settings["provider"] != provider or AdmissionPolicy.from_dict(json.loads(settings["policy"])) != self.admission_policy:
                raise OutboxConflictError("destination admission policy or provider changed; use a new destination version")
            prior = connection.execute("SELECT * FROM notification_admissions WHERE job_id=? AND network_scope=?",
                                       (value.job_id, network_scope)).fetchone()
            existing = connection.execute("SELECT * FROM notification_outbox WHERE job_id=? AND network_scope=?",
                                          (value.job_id, network_scope)).fetchone()
            if prior is not None:
                decision = self._decision(prior)
                if decision.request_digest != fingerprint:
                    raise OutboxConflictError("dispatch identity already has a different admission request")
                job = self._from_row(existing) if existing else None
                if decision.status == "accepted" and job is None:
                    raise StorageError("accepted dispatch is unavailable")
                return AdmissionResult(decision.status, job, decision)
            if existing is not None:
                job = self._from_row(existing)
                if self._request_digest(job) != fingerprint:
                    raise OutboxConflictError("pre-policy dispatch has different immutable content")
                return AdmissionResult("existing", job, None)
            if value.created_at < datetime.fromisoformat(settings["last_observed_at"]):
                raise ValueError("new admission time cannot precede the destination's last observation")
            reason = self._rejection_reason(connection, value, start, end, group, admission)
            decision = AdmissionDecision(value.job_id, network_scope, destination, snapshot.alert_id, fingerprint,
                                         group, digest(profile), "rejected" if reason else "accepted", reason,
                                         value.created_at, start, end)
            job = None if reason else self._enqueue(connection, value)
            connection.execute("INSERT INTO notification_admissions "
                "(job_id, network_scope, destination, alert_id, request_digest, group_key, policy_digest, status, reason, "
                "observed_at, window_start, window_end) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (decision.job_id, network_scope, destination, decision.alert_id, fingerprint, group, decision.policy_digest,
                 decision.status, reason, _time(decision.observed_at), _time(start), _time(end)))
            connection.execute("UPDATE notification_admission_policies SET last_observed_at=? WHERE network_scope=? AND destination=?",
                               (_time(value.created_at), network_scope, destination))
            return AdmissionResult(decision.status, job, decision)

    @staticmethod
    def _rejection_reason(connection, value, start, end, group, admission):
        if not admission.allows(value.snapshot.severity):
            return "severity"
        pending = connection.execute("SELECT COUNT(*) AS total FROM notification_outbox WHERE network_scope=? AND destination=? "
            "AND status IN ('queued', 'in_flight', 'retry_wait', 'uncertain')",
            (value.network_scope, value.destination)).fetchone()["total"]
        if pending >= admission.max_pending:
            return "capacity"
        parameters = (value.network_scope, value.destination, _time(start), _time(end))
        window_query = " FROM notification_outbox WHERE network_scope=? AND destination=? AND created_at>=? AND created_at<?"
        count = connection.execute("SELECT COUNT(*) AS total" + window_query, parameters).fetchone()["total"]
        if count >= admission.max_per_window:
            return "destination-rate"
        # Count all actual jobs, including pre-policy jobs; the destination check bounds this read to <1,000 rows.
        rows = connection.execute("SELECT snapshot" + window_query, parameters).fetchall()
        repeated = sum(group_key(value.network_scope, value.destination, NotificationSnapshot.from_dict(json.loads(row["snapshot"]))) == group
                       for row in rows)
        return "group-rate" if repeated >= admission.max_per_group else None

    def get_admission(self, job_id, *, network_scope):
        _scope(job_id, network_scope)
        with self.storage.transaction() as connection:
            row = connection.execute("SELECT * FROM notification_admissions WHERE job_id=? AND network_scope=?",
                                     (job_id, network_scope)).fetchone()
        return self._decision(row) if row else None

    def admission_decisions(self, *, network_scope, destination=None, limit=50):
        required_text(network_scope, "network_scope")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("admission history limit must be 1 through 100")
        extra, parameters = "", [network_scope]
        if destination is not None:
            destination_label(destination)
            extra = " AND destination=?"
            parameters.append(destination)
        with self.storage.transaction() as connection:
            rows = connection.execute("SELECT * FROM notification_admissions WHERE network_scope=?" + extra +
                                      " ORDER BY observed_at DESC, job_id DESC LIMIT ?", (*parameters, limit)).fetchall()
        return [self._decision(row) for row in rows]

    def due(self, *, network_scope, now, limit=5):
        required_text(network_scope, "network_scope")
        now = aware_utc(now, "now")
        _limit(limit)
        with self.storage.transaction() as connection:
            rows = connection.execute("SELECT * FROM notification_outbox WHERE network_scope=? "
                "AND status IN ('queued', 'retry_wait') AND next_attempt_at<=? "
                "ORDER BY next_attempt_at, job_id LIMIT ?", (network_scope, _time(now), limit)).fetchall()
        return [self._from_row(row) for row in rows]

    def claim(self, job_id, *, network_scope, now, lease_seconds=60):
        _scope(job_id, network_scope)
        now = aware_utc(now, "now")
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
            raise ValueError("invalid dispatch lease")
        expires = now + timedelta(seconds=lease_seconds)
        with self.storage.transaction() as connection:
            saved = self._locked(connection, job_id, network_scope)
            if saved is None or saved.status not in {OutboxStatus.QUEUED, OutboxStatus.RETRY_WAIT} or saved.next_attempt_at > now:
                return None
            value = replace(saved, status=OutboxStatus.IN_FLIGHT, updated_at=now, next_attempt_at=None,
                            active_attempt_id="delivery:v1:" + uuid4().hex, lease_expires_at=expires,
                            attempt_count=saved.attempt_count + 1)
            DeliveryRepository._start(connection, DeliveryAttempt(value.active_attempt_id, network_scope,
                                       value.snapshot.alert_id, value.provider, now))
            connection.execute("INSERT INTO notification_outbox_attempts (job_id, attempt_no, attempt_id) VALUES (?, ?, ?)",
                               (job_id, value.attempt_count, value.active_attempt_id))
            return self._write(connection, value)

    def complete(self, job_id, attempt_id, *, network_scope, outcome, now):
        _scope(job_id, network_scope)
        attempt_identity(attempt_id)
        now = aware_utc(now, "now")
        if outcome not in {"sent", "retry", "rejected", "uncertain"}:
            raise ValueError("invalid dispatch outcome")
        with self.storage.transaction() as connection:
            saved = self._locked(connection, job_id, network_scope)
            if saved is None:
                return None
            row = connection.execute("SELECT outcome FROM notification_outbox_attempts WHERE job_id=? AND attempt_id=?",
                                     (job_id, attempt_id)).fetchone()
            if row is None:
                return None
            if row["outcome"] is not None:
                if row["outcome"] != outcome:
                    raise OutboxConflictError("dispatch outcome already recorded")
                return saved
            if saved.active_attempt_id != attempt_id or saved.status not in {OutboxStatus.IN_FLIGHT, OutboxStatus.UNCERTAIN}:
                raise OutboxConflictError("attempt does not own this dispatch")
            if now < saved.updated_at:
                raise ValueError("dispatch outcome predates recorded state")
            due = None
            if outcome == "retry" and saved.attempt_count < saved.policy.max_attempts:
                status = OutboxStatus.RETRY_WAIT
                due = now + timedelta(seconds=saved.policy.delays_seconds[saved.attempt_count - 1])
            else:
                status = {"sent": OutboxStatus.SENT, "uncertain": OutboxStatus.UNCERTAIN}.get(outcome, OutboxStatus.FAILED)
            value = replace(saved, status=status, updated_at=now, next_attempt_at=due, lease_expires_at=None,
                            active_attempt_id=attempt_id if status == OutboxStatus.UNCERTAIN else None)
            if DeliveryRepository._finish(connection, attempt_id, network_scope, outcome == "sent", now) is None:
                raise StorageError("dispatch audit is unavailable")
            connection.execute("UPDATE notification_outbox_attempts SET outcome=? WHERE job_id=? AND attempt_id=?",
                               (outcome, job_id, attempt_id))
            return self._write(connection, value)

    def expire_claims(self, *, network_scope, now, limit=5):
        required_text(network_scope, "network_scope")
        now = aware_utc(now, "now")
        _limit(limit)
        expired = []
        with self.storage.transaction() as connection:
            rows = connection.execute("SELECT job_id FROM notification_outbox WHERE network_scope=? "
                "AND status='in_flight' AND lease_expires_at<=? ORDER BY lease_expires_at, job_id LIMIT ?",
                (network_scope, _time(now), limit)).fetchall()
            for row in rows:
                saved = self._locked(connection, row["job_id"], network_scope)
                if saved is not None and saved.status == OutboxStatus.IN_FLIGHT and saved.lease_expires_at <= now:
                    expired.append(self._write(connection, replace(saved, status=OutboxStatus.UNCERTAIN,
                                                                    updated_at=now, lease_expires_at=None)))
        return expired
