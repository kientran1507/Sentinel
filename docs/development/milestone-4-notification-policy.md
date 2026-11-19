# Milestone 4: notification admission controls

Cross-backend follow-up (2026-11-18): the
[isolated SQLite/PostgreSQL run](milestone-4-postgresql-validation.md) passed all
819 cases, including 267 PostgreSQL cases, with no skips and successful cleanup.
This supersedes the initial PostgreSQL-pending notes retained in this slice's
historical validation below. A concurrent incident-creation defect found during
that follow-up was fixed without changing schema or the winning-audit contract.
Production remains unchanged.

Implemented and unit/SQLite validated on 2026-11-18, following the
[explicit outbox](milestone-4-outbox.md). New queue admissions have severity,
outstanding-capacity and fixed-window repeated-alert limits. Both public
`OutboxRepository.admit()` and the compatibility `enqueue()` method enforce the
same policy. The running deployment is unchanged; no automatic queue worker or
live destination binding is activated. Future checkpoints stay local unless
the owner requests a push.

## Development defaults

| Setting | Default | Accepted range |
| --- | --- | --- |
| Minimum severity | `INFO` | `INFO`, `WARNING`, `CRITICAL` |
| Outstanding jobs per scope/destination | 100 | 1–10,000 |
| New jobs per destination/window | 100 | 1–1,000 |
| New jobs per repeated-alert group/window | 10 | 1–destination limit |
| Fixed UTC window | 60 seconds | 1–3,600 seconds |

These are explicit development defaults, not a production policy selection or a
provider API rate-limit certification. `AdmissionPolicy` is immutable. The first
admission operation pins its complete profile and provider name to the exact
network scope and logical destination label. A different profile/provider for
that label conflicts instead of resetting counters. Use a separately reviewed
versioned label for policy/binding changes; no in-place policy-edit API is added.
Read/claim/completion operations do not require a matching admission collaborator.

## Decision order and queue capacity

New requests check these conditions in order:

1. Reject severity below the configured minimum, without changing original alerts.
2. Reject if outstanding capacity is full. `queued`, `in_flight`, `retry_wait` and
   `uncertain` all consume capacity; `sent` and `failed` release it.
3. Reject if the destination has reached its new-job budget in the current window.
4. Reject if the repeated-alert group has reached its budget in that window.
5. Insert the job and accepted decision atomically.

Critical alerts have their own repeated-alert group, so warning repetitions do
not consume the critical group's allowance. Critical severity does not bypass
overall capacity or destination budgets. Dispatch ordering remains due time then
job identity; no priority or reserved critical capacity is promised.

Windows use admission time, aligned to UTC and half-open: `[start, end)`. A request
exactly on the boundary belongs to the new window. These are fixed windows, not
sliding/token-bucket limits; bursts can occur across a boundary. New admissions
cannot backdate relative to the destination's latest unique admission observation.
Replayed decisions preserve their original observation and do not advance it.

Accepted jobs count toward window budgets even after being sent or failing.
Rejected decisions consume no queue slot or new-job allowance. Retries of an
already admitted job consume its separate attempt budget, not another admission.
Admission limits do not throttle provider HTTP attempts or backlog dispatch;
dispatch cadence and provider throttling still need integration policy.

## Repeated-alert identity

The hashed group key includes scope, destination, alert type, event type,
severity and device identity. A valid normalized MAC takes precedence, otherwise
a canonical IP is used; IPv4-mapped IPv6 addresses normalize to IPv4. Without a
usable MAC/IP, alerts share the explicit unknown-device group for that event
class/severity. Hostname, message text, title and alert ID do not change a group.
Unknown identities can therefore group unrelated devices; no hostname-based
identity or population false-positive guarantee is inferred.

New alert IDs can be suppressed as repeats for the same group. Different devices,
event classes and severities remain distinct within the destination-wide budget.
This suppresses queue admissions; it does not resolve findings, merge incident
cases, rewrite severity or remove the underlying device alert/event history.

## Durable decisions, replay and legacy jobs

`admit()` returns an `AdmissionResult`. Accepted results contain a job and an
immutable decision; rejected results contain the decision and no job. The reason
is one of `severity`, `capacity`, `destination-rate` or `group-rate`. `enqueue()`
returns accepted/existing jobs and raises `OutboxAdmissionError` after committing
the rejected decision. It cannot bypass the policy.

The decision identity is the existing scope/destination/alert-ID job identity.
Identical retries return the same decision, even after the window changes or
space becomes free. A changed immutable request conflicts. Accepted replay may
return the job's current lifecycle state while retaining the complete original
decision. If an accepted job is unavailable, replay fails rather than resurrecting
it. There is no automatic re-admission or redrive of rejected work.

Rejection records contain IDs, request/group/profile digests, reason and UTC
window/observation times. They contain no message body, arbitrary metadata or
transport configuration. The caller must retain the original alert separately
if its content is needed later; a rejected message snapshot is not stored by
admission. Existing queue snapshots still contain bounded message/device data.
Digests support identity/integrity and are not an anonymity guarantee.

Pre-policy jobs are preserved. An identical request for one returns `existing`,
the stored job and no invented decision. Such jobs still count toward capacity
and window/group budgets from their actual creation time and frozen snapshot.
They are not retrospectively cancelled by a newly selected severity minimum.
Before integration, review or drain any grandfathered work explicitly.

`get_admission()` and bounded `admission_decisions()` provide exact-scope SDK
reads; the latter permits 1–100 records with an optional destination filter.
No new bot/CLI inspection or mutation command was registered in this slice.
The subsequent [queue inspection slice](milestone-4-outbox-inspection.md) adds
read-only operator commands and paging/status/reason filters.

## Atomicity, storage and limits

A scope/destination policy row serializes competing admission writers. The same
transaction checks budgets, records the decision, advances the observation time
and inserts an accepted job. Independent writers cannot both consume the last
capacity/group allowance. Every public enqueue path takes this lock. Claims and
completions retain their existing job-level transactions and do not hold locks
across provider calls.

Window/group accounting reads actual queued history, including older jobs, rather
than maintaining resettable process-local counters. The destination count check
bounds a group scan to fewer than 1,000 snapshots. Outstanding counts include
uncertain work until a real recorded outcome releases it. Backward clock movement
stops new admissions rather than reopening an old budget window.

PostgreSQL migration **10** / SQLite schema **14** add
`notification_admission_policies`, `notification_admissions` and accounting/history
indexes. No old decision or policy is backfilled. Existing queue/history records
survive upgrades; failed migration rolls back. New initialization upgrades only
disposable test databases here. Production needs its own backup, stopped-writer
upgrade and compatibility review; older code rejects newer schemas.

The follow-up [presence cooldown](milestone-4-presence-cooldown.md) adds an
opt-in rolling per-device offline/recovery limit, disabled in default/legacy
profiles. It uses accepted admission metadata, preserves original alerts and
retains the existing fixed-window budgets.

Active queue capacity is not a disk/history limit. Distinct rejection records,
terminal jobs and delivery history can continue to grow. No deletion, pruning or
automatic retention is introduced. Retention must preserve replay decisions and
rate-accounting semantics before it is enabled.

## Validation

Five pure model tests and an actual-backend temporary SQLite smoke passed fixed
windows, grouping, severity bounds, sticky rejection replay, full decision
equality after reconnect and independent writers competing for the last slot.
The backend-only smoke bypasses the optional package facade and sends nothing.

Owner accepted-image regression passed **550 tests**, with **265 PostgreSQL skips**,
zero errors/failures (815 entries). It used network none, fixture senders,
credential-free source and temporary SQLite. The unchanged guard blocked Scapy's
import-time AF_NETLINK interface bind before OS execution; live packet operations
are outside this result. Shared contracts cover public-enqueue enforcement,
severity/capacity/rate/group boundaries, scope and destination isolation,
concurrent writers, rollback, full replay/restart equality, pre-policy jobs,
metadata-only rejections, and successful/failed upgrades. New PostgreSQL cases
remain pending on a dedicated disposable database.

Private source and results:
`sentinel-acceptance/milestone-4-notification-policy-20261118.4okldn_j`.
All 123 tested Python files match the working source; subsequent changes were
documentation-only. Report SHA-256:
`a9059d572b405ccc13317c613ff4eb3ca2e2d27958d130360d1655e017aa933d`.

The follow-up implements [safe operator inspection](milestone-4-outbox-inspection.md).
Remaining work includes live destination versioning and error classification,
dispatch cadence, and reviewed runtime
integration without duplicate immediate/outbox sends. Disposable PostgreSQL and
rollout/recovery checks remain required. Milestone 4 is still in progress.
