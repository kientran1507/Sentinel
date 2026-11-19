# Milestone 4: notification queue inspection

Development slice prepared on 2026-11-19, following
[admission controls](milestone-4-notification-policy.md). Operators can inspect
queue state and suppression decisions through the existing authorized command
path. Production still runs its accepted image; this code has not been deployed.

## Operator commands

```text
/outbox [--limit 1-3] [--status queued|in_flight|retry_wait|sent|failed|uncertain|all] [--destination label] [--before cursor]
/outbox-job <job-id>
/admissions [--limit 1-3] [--status accepted|rejected|all] [--reason severity|capacity|destination-rate|group-rate] [--destination label] [--before cursor]
```

Telegram uses these spellings. Discord uses `/outbox`, `/outbox_job` and
`/admissions`, with separate optional fields. Both use the existing user
allowlist, command rate limit and runtime network scope. The caller cannot choose
another scope. Missing and out-of-scope job IDs return the same response.

Lists default to three records of any status. Jobs order by creation time and
job ID, newest first; decisions order by observation time and job ID. Timestamp
ties page without skipping records. Use the returned next-page command to retain
destination, status, reason and page-size filters. Cursors are bounded,
versioned and typed: job-list cursors cannot be used for admission history.
Cursors are positions, not credentials or a frozen database snapshot. Changing
filters starts a different view; concurrent writes or state transitions can
change later pages.

Examples:

```text
/outbox --status uncertain
/outbox --destination telegram-ops-v1 --limit 2
/admissions --status rejected --reason group-rate
```

Copy an actual returned job ID into `/outbox-job`. A rejected admission has no
queued job, so inspect its decision through `/admissions` instead. Invalid,
repeated or unknown flags and malformed cursors fail before database queries.

## What the view means

Queue metadata includes logical destination, provider, alert ID, state, attempt
count/budget, creation/update/due times and claim expiry. Details add the original
admission decision and at most three linked provider attempts, newest first.
Admission reasons distinguish severity, outstanding capacity, destination-window
budget and repeated-alert-group budget.

`sent` means the provider call completed, not that a person read the message.
`uncertain` means external acceptance is unknown. An expired in-flight claim can
still display as in flight: inspection does not expire claims or change state.
Missing attempt rows are labelled unavailable. Missing admission history is
also labelled unavailable; older jobs may predate the policy. No audit history
is invented to fill gaps.

The SQL job projection excludes the stored message snapshot entirely. Returned
command data and rendered text omit message bodies, titles, device details,
transport configuration and admission request/group/profile hashes. Attempt
joins require the job's exact scope, alert ID and provider. These are bounded
metadata views, not an anonymity guarantee: alert IDs and destination labels
still identify records and operators must retain their access controls.

Each repository read has its own transaction. A detail response combines several
reads and is not a single consistent snapshot during concurrent dispatch. If a
read fails, the command discards partial data and returns a generic error. Logs
contain operation and exception class, not driver diagnostics or payloads.

The follow-up [dispatch cadence slice](milestone-4-dispatch-cadence.md) adds
interval and next-eligible destination slot metadata to job detail, or explicitly
labels pacing unconfigured. The earliest slot is not a delivery promise and
in-flight work can still block it. Reads do not configure or consume a slot.

No inspection command admits, claims, expires, retries, cancels, completes or
sends a job. Constructing the runtime outbox repository has no database write or
worker side effect. The existing immediate notification path remains separate;
no automatic admission, dispatcher or scheduler is activated. A redundant second
admission-profile check was removed; the original captured-profile/provider
comparison still enforces destination immutability.

## Schema and rollout

PostgreSQL migration **11** / SQLite schema **15** add only two pagination
indexes: scoped job creation order and destination-filtered admission time order.
Existing rows, payloads, policies and audit histories are preserved. Failed
initialization rolls back the upgrade. Inspection does not initialize storage
or migrate it on command execution.

Only disposable fixtures are upgraded in development. Production still requires
a reviewed backup, stopped-writer migration and compatible code rollout. Older
code rejects newer schemas; no mixed-version writer compatibility is promised.

## Validation

The frozen accepted-image suite passed against SQLite and disposable PostgreSQL.
It checks metadata reads even with an unreadable stored message, exact scope and
authorization, rate limits, filtering and tied-time paging, typed malformed
cursors, missing/foreign audit rows, fail-closed responses, bounded platform
rendering, and successful/failed index upgrades. Full table snapshots before and
after inspection must remain equal, and command queries must be SELECT-only
without selecting the message snapshot.

The local wrapper checks passed four Unix-socket guard tests, five guarded
cleanup tests and Bash syntax. Dependency-free cursor tests and a temporary
backend-only SQLite smoke passed; that smoke bypasses the optional package
facade and is not full application integration evidence.

Owner execution passed **847 tests**: **280 PostgreSQL** and **567 other
unit/SQLite cases**, with zero skips, failures or errors. Test client/container
exits were both 0. Guarded cleanup passed, images were retained and production
was untouched. The guard blocked Scapy's import-time AF_NETLINK bind before OS
execution; live packet operations remain outside this result.

All 125 frozen Python files match the working source. Report SHA-256:
`355b3c5361e7287cd52720b5708b5107ecc3dc0f7393adba10c43a58aab2ee48`.
Frozen source, execution review and private results:
`sentinel-acceptance/milestone-4-outbox-inspection-20261119.c0x4jgd7`.
The fixture uses the existing pinned images, network none, a private Unix socket,
fresh PostgreSQL, temporary SQLite and at most 640 MiB combined container memory.
It sends no notifications and accesses no production resources.

Milestone 4 remains in progress. Next work is reviewed destination binding,
conservative provider error classification, dispatch cadence/provider throttling,
and runtime integration that prevents duplicate immediate/outbox sends. Automatic
incident correlation and rollout/recovery acceptance also remain separate work.
