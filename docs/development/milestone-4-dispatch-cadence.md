# Milestone 4: durable destination dispatch pacing

Development slice prepared on 2026-11-19. The
[device presence cooldown](milestone-4-presence-cooldown.md) limits which repeated
alerts enter the outbox. This separate control spaces attempts to send admitted
messages, including a backlog after an outage. Production sending is unchanged.

## Explicit development policy

`DispatchCadence(minimum_interval_seconds=10)` is an immutable development
default, with integer bounds of 1–3,600 seconds. Constructing a repository or
dispatcher does not configure it. An integration must explicitly call
`OutboxRepository.configure_cadence()` with an exact network scope, logical
destination, matching provider, policy and aware UTC configuration time.

The destination must already have an admission profile for that provider. This
avoids inventing an admission policy while configuring sending. The first call
pins the interval and provider. An identical call returns the existing state,
even after restart; it does not reset the next slot. A changed interval/provider
conflicts and requires a separately reviewed destination version. No remote
configuration or mutation command is introduced.

The first slot is immediately eligible when no earlier attempt exists. If this
destination already has retained linked send attempts, configuration anchors the
slot to the latest recorded start and permits no earlier start than that time
plus the interval. Configuration before that prior start is rejected. No prior
admission, job, attempt or provider outcome is rewritten.

Unconfigured destinations retain the existing explicit unpaced behavior. No
default row, automatic worker or runtime policy is activated by schema upgrade.

## Claim and send behavior

For configured destinations, every public `claim()` call checks the same durable
slot, including callers outside `OutboxDispatcher`. In one transaction it:

1. Locks the destination's admission profile before locking the job.
2. Requires a due queued/retry-wait job, a matching provider and an elapsed slot.
3. Refuses a new claim while another job at that destination is in flight.
4. Records one attempt and its shared delivery-history row.
5. Advances the next slot to this claim's time plus the interval.

Admission, cadence configuration and claims use the same destination lock order.
Independent workers cannot reserve two jobs in the same slot. Different scopes
and logical destinations have independent slots. Idle time accumulates no tokens:
one later claim sets the next slot from its actual reservation time rather than
releasing a catch-up batch.

The claim transaction commits before the single provider call. No SQL lock is
held across sending. A denied claim consumes neither an attempt nor another slot.
Successful, rejected, retryable and uncertain outcomes retain the consumed slot.
A retry must satisfy both its original job delay and the destination interval;
the later condition governs. Admission suppression and the per-job three-attempt
budget remain unchanged.

An expired in-flight job blocks other claims until an explicit existing
`expire_claims()` operation marks it uncertain. Dispatch does not expire it
automatically. Uncertain jobs are not resent or reclaimed. A real late outcome
may still complete the original retained claim. The next eligible time is an
earliest reservation time, not a promise of delivery at that time.

`dispatch_due()` remains one bounded candidate pass, default five and maximum
ten. It has no sleep loop, background timer or recursive retry. Candidates can
include paced or busy destinations; those candidates consume no send attempt.
The result reason for any failed claim is `not-claimable`, covering due time,
terminal/busy state and pacing. No candidate-fairness or priority guarantee is
added; a busy destination can occupy a bounded page before another destination.

## Failures and honest limits

Claim rollback restores both attempt history and the slot. If a claim commits
but its acknowledgement is lost, dispatch stops before sending; its retained
claim/slot is not automatically reused. If completion storage fails after a
provider call, the in-flight claim continues to block that destination until
reviewed recovery. Corrupt metadata fails closed. Backward clock movement does
not reopen a future slot. Reads and identical configuration replay cannot reset
it. No raw provider or database exception body is stored in this policy.

This bounds committed claim reservations per logical destination. It is not a
provider-account-wide HTTP quota: multiple labels may share an external account
or chat, and multiple scopes have independent limits. A stalled sender that
resumes after explicit claim expiry can overlap a later physical request; wall
clock jumps and external actors also remain outside a strict wire-rate promise.
Exactly-once external delivery is not established. Ten seconds is a development
choice, not certification against Discord/Telegram API limits.

Shared-account aggregation, provider rate-limit responses, real adapter retry
classification, remote binding versioning and production policy selection still
need integration design. The same gap applies to all severities; there is no
reserved critical capacity or priority bypass. No provider credentials, remote
endpoints, send payloads or responses are stored in the cadence row.

## Inspection, schema and rollout

`/outbox-job` (Discord `/outbox_job`) now shows the configured interval and the
destination's next eligible reservation time, or explicitly says pacing is not
configured. Its structured data contains the bounded metadata projection and
remains scope-controlled and read-only. Failure discards partial response data.
Inspection does not claim jobs or configure pacing.

PostgreSQL migration **13** / SQLite schema **17** add one initially empty
`notification_dispatch_cadence` table, keyed by scope/destination and linked to
the admission profile. Configuration/start/next-slot timestamps survive restart.
No policy or history is backfilled. Failed upgrades roll back without changing
old jobs. Tests that reconstruct a pre-admission schema remove the newer
dependent cadence table before its parent, preserving valid historical fixtures.

Only disposable databases are upgraded here. Production activation requires
reviewed destination bindings, backup, stopped-writer upgrade and compatible
code. A database upgrade alone does not switch the immediate sender to an outbox
path. No mixed-version writers, production migration, real notifications or
automatic deployment are authorized by these tests.

## Validation

Fifteen pure model tests, fourteen new real temporary SQLite backend checks and
59 related backend regression checks passed locally. Backend-only checks bypass
the optional inventory/vendor package facade and do not establish full package
integration. No dependency was installed. Python 3.10 syntax and source
compilation passed. The wrapper's nine isolation/cleanup tests and Bash syntax
also passed.

The owner-executed frozen SQLite/PostgreSQL run passed **900 tests**: **305
PostgreSQL** and **595 other unit/SQLite cases**, with no skips, errors or
failures. Test client and container exits were 0. Guarded cleanup succeeded,
images and reports were retained, and production was untouched. The unchanged
network guard blocked Scapy's import-time AF_NETLINK bind before OS execution;
this does not validate live packet operations.

All 127 tested Python files match the working source. Report SHA-256:
`bd01c7dfcf50cab62c854d20556f8126e1460282f9a52a61aa2e16265a851de7`.
Frozen source, execution review and private results are retained in
`sentinel-acceptance/milestone-4-dispatch-cadence-20261119.gtd8stqg`.
It uses existing pinned images, network none, a private Unix socket, temporary
databases and at most 640 MiB combined container memory. Every send uses an
in-memory fixture. It covers backlog spacing, exact boundaries, in-flight
blocking, retry delays, independent writers, restart, immutable configuration,
prior-history anchoring, failed commits and metadata, inspection and upgrade
rollback. No running sender or production resource is changed.
