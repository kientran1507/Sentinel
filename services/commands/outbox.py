"""Read-only queue/admission commands; sending and state mutation are excluded."""
import logging
from datetime import datetime
from shlex import quote

from services.alerting.admission import ADMISSION_REASONS
from services.alerting.outbox import OutboxCursor, OutboxStatus, destination_label, job_identity
from .models import CommandResponse

logger = logging.getLogger(__name__)
OUTBOX_COMMANDS = frozenset({"outbox", "outbox-job", "admissions"})
USAGE = {
    "outbox": "Use /outbox [--limit 1-3] [--status queued|in_flight|retry_wait|sent|failed|uncertain|all] [--destination label] [--before cursor].",
    "outbox-job": "Use /outbox-job <job-id>.",
    "admissions": "Use /admissions [--limit 1-3] [--status accepted|rejected|all] [--reason severity|capacity|destination-rate|group-rate] [--destination label] [--before cursor].",
}
REASONS = {"severity": "Below the configured severity minimum", "capacity": "Outstanding queue capacity reached",
           "destination-rate": "Destination admission budget reached", "group-rate": "Repeated-alert budget or device reconnect cooldown reached"}


def _admission(value):
    if value is None:
        return None
    payload = value.to_dict()
    return {key: payload[key] for key in ("job_id", "destination", "alert_id", "status", "reason", "observed_at", "window_start", "window_end")}


class OutboxCommands:
    def __init__(self, repository, network_scope):
        self.repository = repository
        self.scope = network_scope

    @staticmethod
    def _options(name, args):
        options = {"--limit": "3", "--status": "all", "--destination": None, "--before": None}
        if name == "admissions":
            options["--reason"] = None
        seen = set()
        if len(args) % 2:
            raise ValueError("missing option value")
        for index in range(0, len(args), 2):
            key = args[index]
            if key not in options or key in seen:
                raise ValueError("invalid/repeated option")
            options[key] = args[index + 1]
            seen.add(key)
        limit = int(options["--limit"])
        if not 1 <= limit <= 3:
            raise ValueError("invalid limit")
        status = options["--status"]
        statuses = {value.value for value in OutboxStatus} if name == "outbox" else {"accepted", "rejected"}
        if status != "all" and status not in statuses:
            raise ValueError("invalid status")
        if options["--destination"] is not None:
            destination_label(options["--destination"])
        if name == "admissions" and options["--reason"] is not None:
            if options["--reason"] not in ADMISSION_REASONS or status == "accepted":
                raise ValueError("invalid reason/status")
        before = OutboxCursor.from_token(options["--before"]) if options["--before"] is not None else None
        if before is not None and before.kind != ("jobs" if name == "outbox" else "admissions"):
            raise ValueError("incorrect page kind")
        return options, limit, before

    def handle(self, name, args):
        if name not in OUTBOX_COMMANDS:
            return CommandResponse("Unknown queue command.", ok=False)
        if self.repository is None or not isinstance(self.scope, str) or not self.scope.strip():
            return CommandResponse("Notification queue inspection is unavailable.", ok=False, command=name)
        try:
            if name == "outbox-job":
                if len(args) != 1:
                    raise ValueError("missing job identity")
                job_identity(args[0])
                parsed = None
            else:
                parsed = self._options(name, args)
        except ValueError:
            return CommandResponse(USAGE[name], ok=False, command=name)
        try:
            return self._detail(args[0]) if name == "outbox-job" else self._list(name, *parsed)
        except Exception as exc:
            logger.error("Outbox inspection failed: operation=%s error=%s", name, type(exc).__name__)
            return CommandResponse("Sentinel could not read notification queue history.", ok=False, command=name)

    def _list(self, name, options, limit, before):
        filters = dict(network_scope=self.scope, destination=options["--destination"],
                       status=None if options["--status"] == "all" else options["--status"], before=before, limit=limit + 1)
        if name == "outbox":
            values = self.repository.query_metadata(**filters)
            rows, stamp, kind = values[:limit], "created_at", "jobs"
        else:
            values = self.repository.admission_decisions(reason=options["--reason"], **filters)
            rows, stamp, kind = [_admission(value) for value in values[:limit]], "observed_at", "admissions"
        cursor = (OutboxCursor(kind, datetime.fromisoformat(rows[-1][stamp]), rows[-1]["job_id"]).to_token()
                  if len(values) > limit else None)
        lines = ["Sentinel Notification Queue" if name == "outbox" else "Sentinel Admission Decisions", ""]
        for row in rows:
            lines.extend(self._job_lines(row) if name == "outbox" else self._decision_lines(row))
            lines.append("")
        if not rows:
            lines.append("No matching records.")
        if cursor:
            flags = ["--limit", str(limit), "--status", options["--status"]]
            for flag in ("--destination", "--reason"):
                if options.get(flag) is not None:
                    flags.extend([flag, options[flag]])
            flags.extend(["--before", cursor])
            lines.append("Next: /" + name + " " + " ".join(quote(value) for value in flags))
        return CommandResponse("\n".join(lines).rstrip(), command=name, data={"records": rows, "next_cursor": cursor})

    @staticmethod
    def _job_lines(row):
        return [row["job_id"], f"{row['destination']} ({row['provider']}) [{row['status']}]", f"Alert {row['alert_id']}",
                f"Attempts {row['attempt_count']}/{row['max_attempts']}; created {row['created_at']}",
                f"Next eligible {row['next_attempt_at'] or 'none'}"]

    @staticmethod
    def _decision_lines(row):
        return [row["job_id"], f"{row['destination']} [{row['status']}]", f"Alert {row['alert_id']}",
                REASONS[row["reason"]] if row["reason"] else "Accepted for queueing", f"Observed {row['observed_at']}",
                f"Window {row['window_start']} to {row['window_end']}"]

    def _detail(self, job_id):
        job = self.repository.inspect_job(job_id, network_scope=self.scope)
        if job is None:
            return CommandResponse("Outbox job was not found.", ok=False, command="outbox-job")
        decision = _admission(self.repository.get_admission(job_id, network_scope=self.scope))
        attempts = self.repository.inspect_attempts(job_id, network_scope=self.scope)
        cadence = self.repository.get_cadence(network_scope=self.scope, destination=job["destination"])
        transport = self.repository.inspect_transport(network_scope=self.scope, destination=job['destination'])
        lines = ["Sentinel Outbox Job", "", *self._job_lines(job), f"Updated {job['updated_at']}",
                 f"Claim expiry {job['lease_expires_at'] or 'none'}"]
        if cadence:
            lines.extend([f"Dispatch interval {cadence['minimum_interval_seconds']} seconds",
                          f"Destination next eligible {cadence['next_attempt_at']}"])
        else:
            lines.append("Dispatch pacing is not configured.")
        if transport:
            if transport["blocked"]:
                lines.append("Remote binding pinned. Shared sending is blocked until operator review.")
            else:
                lines.extend(["Remote binding pinned.", "Shared provider next eligible " + transport["next_allowed_at"]])
        else:
            lines.append('Remote binding is not configured.')
        if job["status"] == "uncertain":
            lines.append("External acceptance is unknown; this view does not retry the message.")
        elif job["status"] == "sent":
            lines.append("Provider call completed; a human receipt is not established.")
        lines.extend(["", "Admission"])
        if decision:
            lines.extend(self._decision_lines(decision)[1:])
        else:
            lines.append("Record unavailable; older jobs may predate admission policy.")
        lines.extend(["", "Attempt history (newest first)"])
        for attempt in attempts:
            lines.extend([f"{attempt['attempt_no']}: {attempt['status']} / {attempt['outcome'] or 'outcome unknown'}",
                          attempt["attempt_id"], f"{attempt['started_at']} to {attempt['finished_at'] or 'unknown'}"])
        if len(attempts) < job["attempt_count"]:
            lines.append("Some attempt metadata is unavailable.")
        if not attempts and not job["attempt_count"]:
            lines.append("No provider attempt recorded.")
        return CommandResponse("\n".join(lines), command="outbox-job", data={"job": job, "admission": decision, "attempts": attempts, "cadence": cadence, "transport": transport})
