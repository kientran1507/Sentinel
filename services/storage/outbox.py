"""Durable dispatch state with atomic claims and shared send-attempt history."""
import json
from dataclasses import replace
from datetime import datetime, timedelta
from uuid import uuid4

from services.alerting.delivery import DeliveryAttempt, alert_identity, attempt_identity, provider_name
from services.alerting.admission import ADMISSION_REASONS, AdmissionDecision, AdmissionPolicy, AdmissionResult, digest, fixed_window, group_key, presence_cooldown_applies
from services.alerting.outbox import DispatchCadence, NotificationSnapshot, OutboxCursor, OutboxJob, OutboxStatus, RetryPolicy, destination_label, job_identity
from services.detection.models import aware_utc, required_text
from services.alerting.transport import RemoteBinding, TransportFeedback
from .base import StorageError
from .deliveries import DeliveryRepository
from . import transport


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


def _read_limit(value):
    if type(value) is not int or not 1 <= value <= 100:
        raise ValueError("inspection limit must be 1 through 100")


def _page_clause(before, kind, column):
    if before is None:
        return "", []
    if not isinstance(before, OutboxCursor) or before.kind != kind:
        raise ValueError("incorrect outbox cursor kind")
    return f" AND ({column}<? OR ({column}=? AND job_id<?))", [_time(before.timestamp), _time(before.timestamp), before.job_id]


JOB_METADATA_COLUMNS = ("job_id, network_scope, destination, provider, alert_id, policy, created_at, updated_at, "
                        "status, attempt_count, next_attempt_at, active_attempt_id, lease_expires_at")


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
    def _retry_policy(payload):
        policy = json.loads(payload)
        if not isinstance(policy, dict) or set(policy) != {"max_attempts", "delays_seconds"}:
            raise ValueError("invalid stored retry policy")
        return RetryPolicy(**policy)

    @staticmethod
    def _from_row(row):
        times = {name: datetime.fromisoformat(row[name]) if row[name] else None
                 for name in ("created_at", "updated_at", "next_attempt_at", "lease_expires_at")}
        policy = OutboxRepository._retry_policy(row["policy"])
        value = OutboxJob(row["network_scope"], row["destination"], row["provider"],
                          NotificationSnapshot.from_dict(json.loads(row["snapshot"])), policy,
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

    def configure_admission(self, *, network_scope, destination, provider, now):
        required_text(network_scope, "network_scope")
        destination_label(destination)
        provider_name(provider)
        with self.storage.transaction() as connection:
            self._lock_admission_profile(connection, network_scope, destination, provider, aware_utc(now, "now"))

    def _lock_admission_profile(self, connection, network_scope, destination, provider, now):
        connection.execute("INSERT INTO notification_admission_policies "
            "(network_scope, destination, provider, policy, last_observed_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(network_scope, destination) DO NOTHING",
            (network_scope, destination, provider, json.dumps(self.admission_policy.to_dict(), sort_keys=True), _time(now)))
        connection.execute("UPDATE notification_admission_policies SET provider=provider WHERE network_scope=? AND destination=?",
                           (network_scope, destination))
        settings = connection.execute("SELECT * FROM notification_admission_policies WHERE network_scope=? AND destination=?",
                                      (network_scope, destination)).fetchone()
        if settings["provider"] != provider or AdmissionPolicy.from_dict(json.loads(settings["policy"])) != self.admission_policy:
            raise OutboxConflictError("destination already has a different provider or admission policy")
        return settings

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
            settings = self._lock_admission_profile(connection, network_scope, destination, provider, value.created_at)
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
        if admission.presence_cooldown_seconds and presence_cooldown_applies(value.snapshot):
            try:
                since = value.created_at - timedelta(seconds=admission.presence_cooldown_seconds)
            except OverflowError as exc:
                raise ValueError("device presence cooldown exceeds supported dates") from exc
            # Accepted admissions anchor the rolling interval; suppressed repeats never extend it.
            prior = connection.execute("SELECT job_id FROM notification_admissions "
                "WHERE network_scope=? AND destination=? AND group_key=? AND status='accepted' "
                "AND observed_at>? AND observed_at<=? ORDER BY observed_at DESC, job_id DESC LIMIT 1",
                (value.network_scope, value.destination, group, _time(since), _time(value.created_at))).fetchone()
            if prior is not None:
                return "group-rate"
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

    def admission_decisions(self, *, network_scope, destination=None, status=None, reason=None, before=None, limit=50):
        required_text(network_scope, "network_scope")
        _read_limit(limit)
        extra, parameters = "", [network_scope]
        if destination is not None:
            destination_label(destination)
            extra = " AND destination=?"
            parameters.append(destination)
        if status is not None:
            if status not in {"accepted", "rejected"}:
                raise ValueError("invalid admission status")
            extra += " AND status=?"
            parameters.append(status)
        if reason is not None:
            if reason not in ADMISSION_REASONS or status == "accepted":
                raise ValueError("invalid admission reason/status")
            extra += " AND reason=?"
            parameters.append(reason)
        page, page_parameters = _page_clause(before, "admissions", "observed_at")
        extra += page
        parameters.extend(page_parameters)
        with self.storage.transaction() as connection:
            rows = connection.execute("SELECT * FROM notification_admissions WHERE network_scope=?" + extra +
                                      " ORDER BY observed_at DESC, job_id DESC LIMIT ?", (*parameters, limit)).fetchall()
        return [self._decision(row) for row in rows]

    @staticmethod
    def _metadata(row):
        job_identity(row["job_id"])
        destination_label(row["destination"])
        provider_name(row["provider"])
        alert_identity(row["alert_id"])
        policy = OutboxRepository._retry_policy(row["policy"])
        if type(row["attempt_count"]) is not int or not 0 <= row["attempt_count"] <= policy.max_attempts:
            raise ValueError("invalid stored attempt count")
        times = {name: aware_utc(datetime.fromisoformat(row[name]), name).isoformat() if row[name] else None
                 for name in ("created_at", "updated_at", "next_attempt_at", "lease_expires_at")}
        if times["created_at"] is None or times["updated_at"] is None:
            raise ValueError("missing stored job time")
        if row["active_attempt_id"] is not None:
            attempt_identity(row["active_attempt_id"])
        return {**{name: row[name] for name in ("job_id", "destination", "provider", "alert_id", "attempt_count", "active_attempt_id")},
                "status": OutboxStatus(row["status"]).value, "max_attempts": policy.max_attempts,
                "retry_delays_seconds": list(policy.delays_seconds), **times}

    def inspect_job(self, job_id, *, network_scope):
        _scope(job_id, network_scope)
        with self.storage.transaction() as connection:
            row = connection.execute("SELECT " + JOB_METADATA_COLUMNS + " FROM notification_outbox WHERE job_id=? AND network_scope=?",
                                     (job_id, network_scope)).fetchone()
        return self._metadata(row) if row else None

    def query_metadata(self, *, network_scope, destination=None, status=None, before=None, limit=50):
        required_text(network_scope, "network_scope")
        _read_limit(limit)
        extra, parameters = "", [network_scope]
        if destination is not None:
            destination_label(destination)
            extra += " AND destination=?"
            parameters.append(destination)
        if status is not None:
            extra += " AND status=?"
            parameters.append(OutboxStatus(status).value)
        page, values = _page_clause(before, "jobs", "created_at")
        extra += page
        parameters.extend(values)
        with self.storage.transaction() as connection:
            rows = connection.execute("SELECT " + JOB_METADATA_COLUMNS + " FROM notification_outbox WHERE network_scope=?" + extra +
                                      " ORDER BY created_at DESC, job_id DESC LIMIT ?", (*parameters, limit)).fetchall()
        return [self._metadata(row) for row in rows]

    def inspect_attempts(self, job_id, *, network_scope):
        _scope(job_id, network_scope)
        with self.storage.transaction() as connection:
            rows = connection.execute("SELECT ledger.attempt_id, ledger.network_scope, ledger.alert_id, ledger.provider, "
                "ledger.started_at, ledger.status, ledger.finished_at, ledger.error_category, link.attempt_no, link.outcome "
                "FROM notification_outbox AS job "
                "JOIN notification_outbox_attempts AS link ON link.job_id=job.job_id "
                "JOIN notification_deliveries AS ledger ON ledger.attempt_id=link.attempt_id "
                "AND ledger.network_scope=job.network_scope AND ledger.alert_id=job.alert_id AND ledger.provider=job.provider "
                "WHERE job.job_id=? AND job.network_scope=? ORDER BY link.attempt_no DESC LIMIT 3",
                (job_id, network_scope)).fetchall()
        result = []
        for row in rows:
            if type(row["attempt_no"]) is not int or not 1 <= row["attempt_no"] <= 3 or row["outcome"] not in {None, "sent", "retry", "rejected", "uncertain"}:
                raise ValueError("invalid attempt metadata")
            record = DeliveryRepository._from_row(row).to_dict()
            result.append({**{name: record[name] for name in ("attempt_id", "status", "started_at", "finished_at", "error_category")},
                           "attempt_no": row["attempt_no"], "outcome": row["outcome"]})
        return result

    def due(self, *, network_scope, now, limit=5, destination=None):
        required_text(network_scope, "network_scope")
        now = aware_utc(now, "now")
        _limit(limit)
        where = "network_scope=? AND status IN ('queued', 'retry_wait') AND next_attempt_at<=?"
        parameters = [network_scope, _time(now)]
        if destination is not None:
            where += " AND destination=?"
            parameters.append(destination_label(destination))
        with self.storage.transaction() as connection:
            rows = connection.execute("SELECT * FROM notification_outbox WHERE " + where +
                " ORDER BY next_attempt_at, job_id LIMIT ?", (*parameters, limit)).fetchall()
        return [self._from_row(row) for row in rows]

    @staticmethod
    def _cadence_metadata(row):
        destination_label(row["destination"])
        provider_name(row["provider"])
        policy = DispatchCadence(row["minimum_interval_seconds"])
        times = {name: aware_utc(datetime.fromisoformat(row[name]), name) if row[name] else None
                 for name in ("configured_at", "last_started_at", "next_attempt_at")}
        if times["configured_at"] is None or times["next_attempt_at"] is None or times["next_attempt_at"] < times["configured_at"]:
            raise ValueError("invalid dispatch cadence times")
        if times["last_started_at"] is not None and times["next_attempt_at"] < times["last_started_at"] + timedelta(seconds=policy.minimum_interval_seconds):
            raise ValueError("invalid next dispatch slot")
        return {"destination": row["destination"], "provider": row["provider"],
                "minimum_interval_seconds": policy.minimum_interval_seconds,
                **{name: value.isoformat() if value else None for name, value in times.items()}}

    def get_cadence(self, *, network_scope, destination):
        required_text(network_scope, "network_scope")
        destination_label(destination)
        with self.storage.transaction() as connection:
            row = connection.execute("SELECT * FROM notification_dispatch_cadence WHERE network_scope=? AND destination=?",
                                     (network_scope, destination)).fetchone()
        return self._cadence_metadata(row) if row else None

    def configure_cadence(self, *, network_scope, destination, provider, policy, now):
        """Explicit development operation; no policy is configured on construction."""
        required_text(network_scope, "network_scope")
        destination_label(destination)
        provider_name(provider)
        if not isinstance(policy, DispatchCadence):
            raise ValueError("cadence requires a validated policy")
        now = aware_utc(now, "configuration time")
        with self.storage.transaction() as connection:
            return self._configure_cadence(connection, network_scope, destination, provider, policy, now)

    def _configure_cadence(self, connection, network_scope, destination, provider, policy, now):
        connection.execute("UPDATE notification_admission_policies SET provider=provider WHERE network_scope=? AND destination=?",
                           (network_scope, destination))
        admission = connection.execute("SELECT provider FROM notification_admission_policies WHERE network_scope=? AND destination=?",
                                       (network_scope, destination)).fetchone()
        if admission is None or admission["provider"] != provider:
            raise OutboxConflictError("cadence requires a matching admitted destination")
        row = connection.execute("SELECT * FROM notification_dispatch_cadence WHERE network_scope=? AND destination=?",
                                 (network_scope, destination)).fetchone()
        if row is not None:
            state = self._cadence_metadata(row)
            if state["provider"] != provider or state["minimum_interval_seconds"] != policy.minimum_interval_seconds:
                raise OutboxConflictError("destination cadence changed; use a new destination version")
            return state
        latest = connection.execute("SELECT MAX(ledger.started_at) AS latest FROM notification_outbox AS job "
            "JOIN notification_outbox_attempts AS link ON link.job_id=job.job_id "
            "JOIN notification_deliveries AS ledger ON ledger.attempt_id=link.attempt_id "
            "AND ledger.network_scope=job.network_scope AND ledger.alert_id=job.alert_id AND ledger.provider=job.provider "
            "WHERE job.network_scope=? AND job.destination=?", (network_scope, destination)).fetchone()["latest"]
        last = aware_utc(datetime.fromisoformat(latest), "previous dispatch") if latest else None
        if last is not None and now < last:
            raise ValueError("configuration predates previous dispatch")
        next_at = max(now, last + timedelta(seconds=policy.minimum_interval_seconds)) if last else now
        connection.execute("INSERT INTO notification_dispatch_cadence "
            "(network_scope, destination, provider, minimum_interval_seconds, configured_at, last_started_at, next_attempt_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (network_scope, destination, provider, policy.minimum_interval_seconds, _time(now), _time(last), _time(next_at)))
        row = connection.execute("SELECT * FROM notification_dispatch_cadence WHERE network_scope=? AND destination=?",
                                 (network_scope, destination)).fetchone()
        return self._cadence_metadata(row)

    def configure_pinned_destinations(self, *, network_scope, bindings, cadence, now):
        """Install the complete set of runtime destinations in one transaction."""
        required_text(network_scope, "network_scope")
        if not isinstance(cadence, DispatchCadence):
            raise ValueError("cadence requires a validated policy")
        now = aware_utc(now, "configuration time")
        with self.storage.transaction() as connection:
            for destination, binding in sorted(bindings.items()):
                destination_label(destination)
                if not isinstance(binding, RemoteBinding):
                    raise ValueError("invalid remote binding")
                self._lock_admission_profile(connection, network_scope, destination, binding.provider, now)
                self._configure_cadence(connection, network_scope, destination, binding.provider, cadence, now)
                transport.configure(connection, network_scope, destination, binding, now)

    def configure_remote_binding(self, *, network_scope, destination, binding, now):
        required_text(network_scope, 'network_scope')
        destination_label(destination)
        if not isinstance(binding, RemoteBinding):raise ValueError('invalid remote binding')
        now = aware_utc(now, 'binding time')
        with self.storage.transaction() as connection:
            connection.execute('UPDATE notification_admission_policies SET provider=provider WHERE network_scope=? AND destination=?', (network_scope, destination))
            return transport.configure(connection, network_scope, destination, binding, now)

    def get_remote_binding(self, *, network_scope, destination):
        required_text(network_scope, 'network_scope')
        destination_label(destination)
        with self.storage.transaction() as connection:
            return transport.get_binding(connection, network_scope, destination)

    def inspect_transport(self, *, network_scope, destination):
        required_text(network_scope, 'network_scope')
        destination_label(destination)
        with self.storage.transaction() as connection:
            return transport.inspect(connection, network_scope, destination)

    def claim(self, job_id, *, network_scope, now, lease_seconds=60, binding=None):
        _scope(job_id, network_scope)
        now = aware_utc(now, "now")
        if binding is not None and not isinstance(binding, RemoteBinding):raise ValueError('invalid remote binding')
        if type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
            raise ValueError("invalid dispatch lease")
        expires = now + timedelta(seconds=lease_seconds)
        with self.storage.transaction() as connection:
            header = connection.execute("SELECT destination FROM notification_outbox WHERE job_id=? AND network_scope=?",
                                        (job_id, network_scope)).fetchone()
            if header is None:
                return None
            # Configure/admit/claim all take this destination lock before any job lock.
            connection.execute("UPDATE notification_admission_policies SET provider=provider WHERE network_scope=? AND destination=?",
                               (network_scope, header["destination"]))
            cadence = connection.execute("SELECT * FROM notification_dispatch_cadence WHERE network_scope=? AND destination=?",
                                         (network_scope, header["destination"])).fetchone()
            pinned = transport.get_binding(connection, network_scope, header['destination'])
            if pinned != binding:
                raise transport.RemoteBindingConflict('remote binding is missing or differs from configured destination')
            if pinned is not None and cadence is None:
                raise transport.RemoteBindingConflict('bound destination requires dispatch pacing')
            guards = transport.lock_limits(connection, pinned) if pinned is not None else None
            saved = self._locked(connection, job_id, network_scope)
            if saved is None or saved.status not in {OutboxStatus.QUEUED, OutboxStatus.RETRY_WAIT} or saved.next_attempt_at > now:
                return None
            if cadence is not None:
                state = self._cadence_metadata(cadence)
                if state["provider"] != saved.provider:
                    raise OutboxConflictError("dispatch cadence provider mismatch")
                if now < datetime.fromisoformat(state["next_attempt_at"]):
                    return None
                active = connection.execute("SELECT job_id FROM notification_outbox WHERE network_scope=? AND destination=? "
                    "AND status='in_flight' LIMIT 1", (network_scope, saved.destination)).fetchone()
                if active is not None:
                    return None
                if pinned is not None and not transport.claim_ready(connection, pinned, guards, now):return None
                next_at = now + timedelta(seconds=state["minimum_interval_seconds"])
            value = replace(saved, status=OutboxStatus.IN_FLIGHT, updated_at=now, next_attempt_at=None,
                            active_attempt_id="delivery:v1:" + uuid4().hex, lease_expires_at=expires,
                            attempt_count=saved.attempt_count + 1)
            DeliveryRepository._start(connection, DeliveryAttempt(value.active_attempt_id, network_scope,
                                       value.snapshot.alert_id, value.provider, now))
            connection.execute("INSERT INTO notification_outbox_attempts (job_id, attempt_no, attempt_id) VALUES (?, ?, ?)",
                               (job_id, value.attempt_count, value.active_attempt_id))
            if cadence is not None:
                connection.execute("UPDATE notification_dispatch_cadence SET last_started_at=?, next_attempt_at=? "
                                   "WHERE network_scope=? AND destination=?", (_time(now), _time(next_at), network_scope, saved.destination))
                if pinned is not None:transport.reserve(connection, pinned, now, state['minimum_interval_seconds'])
            return self._write(connection, value)

    def complete(self, job_id, attempt_id, *, network_scope, outcome, now, feedback=None):
        _scope(job_id, network_scope)
        attempt_identity(attempt_id)
        now = aware_utc(now, "now")
        if feedback is not None and not isinstance(feedback, TransportFeedback):raise ValueError('invalid transport feedback')
        if outcome not in {"sent", "retry", "rejected", "uncertain"}:
            raise ValueError("invalid dispatch outcome")
        with self.storage.transaction() as connection:
            header = connection.execute('SELECT destination FROM notification_outbox WHERE job_id=? AND network_scope=?', (job_id, network_scope)).fetchone()
            if header is None:return None
            connection.execute('UPDATE notification_admission_policies SET provider=provider WHERE network_scope=? AND destination=?', (network_scope, header['destination']))
            pinned = transport.get_binding(connection, network_scope, header['destination'])
            if feedback is not None and pinned is None:raise ValueError('transport feedback requires a pinned destination')
            guards = transport.lock_limits(connection, pinned) if pinned is not None else None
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
                due = now + timedelta(seconds=max(saved.policy.delays_seconds[saved.attempt_count - 1], feedback.wait_seconds if feedback else 0))
            else:
                status = {"sent": OutboxStatus.SENT, "uncertain": OutboxStatus.UNCERTAIN}.get(outcome, OutboxStatus.FAILED)
            value = replace(saved, status=status, updated_at=now, next_attempt_at=due, lease_expires_at=None,
                            active_attempt_id=attempt_id if status == OutboxStatus.UNCERTAIN else None)
            if DeliveryRepository._finish(connection, attempt_id, network_scope, outcome == "sent", now) is None:
                raise StorageError("dispatch audit is unavailable")
            connection.execute("UPDATE notification_outbox_attempts SET outcome=? WHERE job_id=? AND attempt_id=?",
                               (outcome, job_id, attempt_id))
            if pinned is not None:transport.feedback(connection, pinned, guards, feedback, now)
            return self._write(connection, value)

    def expire_claims(self, *, network_scope, now, limit=5, destination=None):
        required_text(network_scope, "network_scope")
        now = aware_utc(now, "now")
        _limit(limit)
        expired = []
        where = "network_scope=? AND status='in_flight' AND lease_expires_at<=?"
        parameters = [network_scope, _time(now)]
        if destination is not None:
            where += " AND destination=?"
            parameters.append(destination_label(destination))
        with self.storage.transaction() as connection:
            rows = connection.execute("SELECT job_id FROM notification_outbox WHERE " + where +
                " ORDER BY lease_expires_at, job_id LIMIT ?", (*parameters, limit)).fetchall()
            for row in rows:
                saved = self._locked(connection, row["job_id"], network_scope)
                if saved is not None and saved.status == OutboxStatus.IN_FLIGHT and saved.lease_expires_at <= now:
                    expired.append(self._write(connection, replace(saved, status=OutboxStatus.UNCERTAIN,
                                                                    updated_at=now, lease_expires_at=None)))
        return expired
