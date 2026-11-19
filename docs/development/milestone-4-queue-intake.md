# Milestone 4: exclusive queue-only notification intake

Development slice prepared on 2026-11-19. This connects alert generation to
[outbox admission](milestone-4-notification-policy.md) through an explicit intake
manager. It is the intake part of runtime integration, not activation of remote
delivery. The running deployment and normal CLI startup remain unchanged.

## One notification route

The programmatic `create_runtime()` factory accepts an optional validated
`queued_delivery` configuration. Without it, construction retains the existing
immediate `NotificationManager` and environment-based provider setup. With it,
construction creates only `QueuedNotificationManager`; it does not construct
immediate providers or read notification destinations from the environment.
An invalid configuration fails before storage is opened.

Both paths reuse the existing live alert history and durable alert persistence
wrapper. The factory chooses one manager at construction, not a per-alert fallback
chain. The queued path has no provider objects and never calls `send()`. A
suppressed alert, unavailable database, ambiguous commit acknowledgement or
invalid snapshot cannot fall back to immediate sending. That would bypass
suppression and risk duplicates.

No environment variable or CLI switch selects queue mode in this slice.
`run_runtime()` still constructs the default immediate route. No dispatcher,
monitor, bot, timer or service is started by construction or by these tests.
Production activation still requires a separately reviewed startup/worker plan.

## Explicit non-secret configuration

```python
QueueConfiguration(
    destinations=(
        QueueDestination("telegram-ops-v1", "telegram"),
        QueueDestination("discord-ops-v1", "discord"),
    ),
    admission_policy=AdmissionPolicy(presence_cooldown_seconds=600),
)
```

This creates a value object only. It contains no webhook URL, bot token, chat ID
or provider instance. Labels identify logical queue destinations; they do not
pin actual remote recipients. Remote binding identity and credential rotation
still need a separate contract before dispatch integration.

The immutable configuration requires one through ten distinct destination labels
and an explicit validated admission policy. Lists are copied to tuples. A
validated retry policy defaults to the existing maximum-three-attempt policy;
intake performs no retry or send. Its repository must use the same admission
policy as the configuration. Construction itself writes no policy or job.

Each alert is frozen once through the existing bounded snapshot allowlist. One
aware UTC observation time is used for all its destinations. The same immutable
snapshot and retry policy are admitted independently to each label in the
configured network scope. Existing destination profile/provider pinning and
request replay/conflict rules still apply. A failed destination does not prevent
the remaining configured destinations from being processed.

The owner-selected 600-second presence setting gives each MAC-identified device
independent ordinary offline/recovery limits for each destination. It does not
mute other devices, rewrite alerts or suppress critical/discovery alerts beyond
their existing admission budgets. Twenty synthetic alternating transitions must
retain all twenty original events and alerts while admitting four jobs: one
offline/recovery pair for Telegram and one for Discord.

## Receipts describe admission, not delivery

Queued intake returns a `QueueNotificationResult`, not the immediate manager's
provider-success booleans. Its metadata serialization explicitly says
`mode="queue-only"` and `provider_calls=0`. Each destination receipt has:

| Status | Meaning |
| --- | --- |
| `accepted` | A new or replayed accepted admission has a durable job |
| `existing` | An identical older job exists without an invented admission audit |
| `rejected` | Policy suppressed this request; the reason is recorded and there is no queued job |
| `unavailable` | Intake could not confirm an outcome; a job might already exist after a lost commit acknowledgement |

Accepted/existing receipts do not claim a provider call or human receipt. Rejected
receipts carry the logical admission/job identity even though no job was created;
inspect them with `/admissions`, not `/outbox-job`. Unavailable receipts omit a
job identity and use only `invalid-alert`, `clock-unavailable` or
`admission-unavailable`. Replies contain no bodies, device snapshots, credentials
or database/provider diagnostics. Logs include operation, validated logical label
where relevant and exception class, not exception text.

Replay after an uncertain commit must use the same alert identity and immutable
content. It reuses the original decision/job and cannot enqueue another copy at
that label. A changed request conflicts rather than silently replacing a queued
message. Generating a new alert identity is a new request and is not an
exactly-once recovery mechanism. Intake does not automatically resubmit anything.

Snapshot/clock failures report unavailable for all destinations before admission.
Other admission failures are isolated per destination. Fatal process interruption
still propagates; the manager does not swallow `KeyboardInterrupt`/`SystemExit`
or replay unfinished destinations automatically.

## Persistence and remaining integration

Alert persistence remains the existing independent best-effort operation before
notification intake. It is not one transaction with every destination admission.
An alert-history write can fail independently, and earlier destination admissions
can commit before a later one fails. No distributed transaction, durable source
reread or lossless recovery of alerts that never reached SQL is claimed.

There is no schema migration in this slice; development schemas remain PostgreSQL
13 / SQLite 17. Intake does not configure dispatch cadence. The separate explicit
dispatcher still requires caller-supplied provider bindings and has no scheduler.
An offline test dispatches queued jobs through fixture providers to verify that
intake did not already send them and replay does not send them a second time.

Before production use, finish remote recipient binding/versioning, conservative
Discord/Telegram error classification, shared-account rate-limit handling, the
worker lifecycle and reviewed cutover/rollback. Do not enable queue-only startup
without a reviewed dispatcher: notifications would remain queued. Merely storing
credentials or upgrading schemas does not complete this integration.

## Validation

Four pure configuration/receipt tests passed. Nine focused temporary SQLite tests
passed through real repositories with the optional package facade bypassed; that
smoke excludes full runtime construction and does not establish package-wide
integration. No dependencies were installed. Python 3.10 syntax, compilation,
Bash wrapper syntax and nine isolation/cleanup guard tests passed.

The owner-executed frozen accepted-image SQLite/PostgreSQL run passed **927
tests**: **315 PostgreSQL** and **612 other unit/SQLite cases**, with no skips,
errors or failures. Test client/container exits were 0 and guarded cleanup
succeeded. Images and reports were retained; production was untouched. The
unchanged network guard blocked Scapy's import-time AF_NETLINK bind before OS
execution; this does not validate live packet operations.

All 130 tested Python files match the working source. Report SHA-256:
`8e46182847e15ef345d22a2744bd7566ac77fd33f41e3157a77e91eea9a03ede`.
Frozen source, execution review and private results are retained in
`sentinel-acceptance/milestone-4-queue-intake-20261119.vrh7_hox`.
It includes the actual alert/event persistence pipeline, both startup branches,
immutable configuration, scoped replay/restart, simultaneous intake writers,
partial storage failure, lost commit acknowledgements, safe receipts and explicit
fixture-only dispatch. Fixture runtimes are constructed but never started.
Existing pinned images use network none, private Unix-socket PostgreSQL and
temporary SQLite, with a 640 MiB combined memory cap and guarded cleanup.
No production database, configuration, running service or real notification is
changed. Milestone 4 remains in progress.
