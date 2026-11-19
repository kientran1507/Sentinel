# Bounded reliability observations after the integration audit

Date: 19 November 2026. The original observations used audited
`77c9f91` application source with additive tests and documents. The owner later
approved the one-line host JSON correction below; it is now applied locally with
one passing new regression. Other production modules remain unchanged.
These are small, controlled observations, **not extra passed suite cases,
production incidents, load tests or an additional mutation campaign**.

The [integration audit](integration-test-quality-audit.md) remains a historical
973-case assessment. The [follow-up](integration-quality-followup.md) records
980 accepted cases and the two separately approved copied-source mutations.
These observations expose limits that a high line-coverage percentage cannot
exclude.

## Evidence at a glance

| Observation | Evidence level | Interpretation / current state |
|---|---|---|
| Deep JSON line discards valid host records | Actual parser reproduction with fixture input | Confirmed isolation defect; approved narrow fix passed its local test and full 981-case regression. No remote trigger or permanent loss proved. |
| Control-flow interruption leaks into a later commit | Actual SQLite and PostgreSQL adapters, independent connections | Confirmed for connection reuse on both backends; correction needs separate approval. Current shutdown closes its storage. |
| Descendant pipes delay a command timeout | Actual finite Python subprocess family | Deadline/cleanup limit reproduced; behavior of real collection tools not tested. |
| Rebuilding an alert changes the outbox identity | Actual alert/snapshot/job models | Replay assumption exposed; no duplicate durable job or delivered message demonstrated. |
| Command actor versus response audience | Source and existing assertion review | Context/privacy policy is not certified; no authorization bypass attempted or proved. |
| PostgreSQL migration prefixes preserved | Restricted AST comparison of 14 Git checkpoints | Positive historical SQL evidence; no new PostgreSQL migration execution in this observation. |
| Three old SQLite initializers upgrade to current | Actual old/current adapters and temporary files | Positive sampled upgrade/preservation evidence, with package-loader and durability limits stated. |
| Best-effort callbacks versus automatic catch-up | Source plus existing passing failure/replay cases | Acceptance counters and isolation do not establish complete automatic retry or detection success. |
| Distinct alert calls arrive out of time order | Actual overlapping SQLite admission and explicit retry | First request can return unavailable; cross-backend execution and admission/retry policy remain unresolved. |
| Accepted NUL in service metadata | Real validator, SQLite SQL and default rules | Observed false AUTH-001 grouping on SQLite 3.40.1; PostgreSQL JSONB compatibility/execution remains a separate gate. |

## 1. One deeply invalid JSON record discards a host collection batch

**Verified on the actual unchanged parser with a fixture command runner.**
Five valid synthetic journal records produce five events. Prefixing one JSON
array nested 1,100 levels deep changes the result to `unavailable`,
`reason=RecursionError`, zero events and zero rejected records. The entire input
is only 3,481 bytes; this was a single bounded input check, not a throughput or
memory-exhaustion experiment.

At [collect_host](../../services/telemetry/host.py#L199), each line is parsed
inside a per-record exception handler. Its tuple at line 206 excludes
`RecursionError`. That error reaches the outer handler at line 222, which
returns a new empty `HostCollection`. Consequently the source reports an error,
but its promised per-record isolation does not retain the otherwise valid batch.

Observed control and result, input sizes and hashes:
[host-recursion-observation.json](integration-reliability-observations/host-recursion-observation.json).
No real source command, journal read, login or database operation occurred.

**Scope and risk:** this is a parser/export-input isolation defect. It has not
been shown that a remote SSH client can cause journalctl's JSON serialization
to contain an arbitrarily nested array. A later overlapping poll may reread
valid records; permanent loss is not established. If malformed input recurs or
the records leave the lookback window, detection can miss available evidence.
That latter operational consequence is an inference, not an executed incident.

**Owner-approved local correction applied:** the exact reviewed patch adds
`RecursionError` to that one per-record tuple and adds
[TestHostJSONIsolation.test_deep_invalid_record_is_rejected_without_discarding_valid_batch](../../tests/test_host_json_isolation.py#L11).
The method passed locally (exit 0), checking bad-line positions before, between
and after five valid records, one rejection and exact canonical payload equality.
[Approval/application result](integration-reliability-observations/approved-parser-local-result.json)
records original/new source hashes and the test hash. No existing test was edited.
The [981-case full regression](integration-reliability-observations/approved-parser-full-regression-result.json)
now passed, including 332 PostgreSQL cases, with zero errors/failures/skips and
successful cleanup. No deployment/configuration/schema change, service restart,
live source read or notification was performed.

## 2. Control-flow interruption leaves SQLite and PostgreSQL transactions open

**Initial host reproduction: SQLite, with the actual unchanged adapter and sqlite3.**
A unique temporary database was initialized through `SQLiteStorage`. A dedicated
probe table was committed before each case. A write then raised one controlled
exception inside `storage.transaction()`. The caller caught it and reused the
same storage instance for a read. An independent connection checked visibility.

| Exception raised inside the write | Transaction remains open | Independent rows before the next operation | Rows committed by the following read context |
|---|---|---|---|
| `RuntimeError` control | No | 0 | 0 |
| `KeyboardInterrupt` | Yes | 0 | 1 |
| `SystemExit` | Yes | 0 | 1 |

The [SQLite transaction context](../../services/storage/sqlite.py#L270) catches
`Exception`, so the last two `BaseException` subclasses bypass rollback.
A later successful context on the same connection commits the pending write.
The [abstract storage contract](../../services/storage/base.py#L36) promises a
transaction that commits or rolls back as needed; the existing
[TestSQLiteStorage.test_transaction_rolls_back_on_error](../../tests/test_storage.py#L109)
checks only a `ValueError` and therefore does not cover this path.

The actual adapter, base, configuration and migration modules were loaded
unchanged. The host lacks an optional vendor-lookup dependency in the storage
package's aggregate re-export initializer, so this probe bypassed **only that
initializer** using package search paths. It did not replace the adapter,
SQLite driver, migration statements or transaction methods. It is a direct
adapter observation, not a complete application import acceptance result.

[sqlite-control-flow-observation.json](integration-reliability-observations/sqlite-control-flow-observation.json)
records the module path/hash, independent-connection results and loader limit.
All probe databases were private and temporary. No operating-system signal,
process kill, production connection or application edit was used.

**Scope and risk:** the reproduction requires the caller to catch the
control-flow exception and reuse the connection. The current
[host_watch shutdown](../../scripts/sentinel.py#L297) closes its monitor/storage
in `finally`; this probe does not establish that this CLI commits an interrupted
write. Actual process death, SQLite crash durability and provider interruption
are different scenarios. The risk is an aborted transaction leaking into a later
successful operation when the public storage instance is reused.

**PostgreSQL now independently verified:** the owner executed the sealed
six-case observer using actual SQLite and PostgreSQL adapters with normal
application imports inside the accepted image. Both backends behaved identically
for the tested cases: `RuntimeError` rolled back and left IDLE state;
`KeyboardInterrupt` and `SystemExit` left INTRANS state and their interrupted
write was committed by a later read context. Independent connections saw zero
rows before reuse, one after that commit and two after a later legitimate write.
This is actual database execution, not inference from the shared Python pattern.

[Cross-backend observation](integration-reliability-observations/transaction-interruption-cross-backend-observation.json),
SHA-256 `fef9eb5188b0349dcf60e5c9108f3d1e24dab087dc2359bb2cf2e7669371b844`.
Observation/client/container exits were zero and guarded cleanup passed. Zero
means the observation completed, not that the rollback contract passed. No OS
signal, process crash or production database was involved. The original
SQLite-only artifact remains retained as historical evidence.

**Recommended next correction, not applied:** ensure rollback and re-raising
also occur for control-flow exceptions. Preserve PostgreSQL's original-error
and reconnect rules. A small backend contract should cover an ordinary error,
`KeyboardInterrupt` and `SystemExit`, assert independent visibility and clean
reuse, and prove later legitimate writes can commit. Do not swallow termination
or claim an actual process-crash test. A separate owner decision is required
before any production-module change; approval of the parser fix would not
cover this transaction change.

## 3. Command timeout does not bound inherited-pipe cleanup

**Verified with two finite Python fixture programs and unchanged
[read_command](../../services/telemetry/commands.py#L14).** With a configured
50 ms timeout, a single sleeping child returned `TimeoutError` in about 51 ms.
When that child first spawned a finite 600 ms descendant inheriting stdout and
stderr, the same call returned `TimeoutError` after about 643 ms. These timings
are observations of this bounded check, not a performance benchmark or a flaky
millisecond-level test requirement.

The function kills/reaps its direct `Popen` child on timeout. Its reader futures
are inside a `ThreadPoolExecutor` context, whose exit waits for those reads.
A descendant retaining the pipes prevents EOF until it closes them. The new
[subprocess contract regression](../../tests/test_command_runner_contract.py#L12)
asserts direct-child cleanup and exception types; it does not observe descendant
pipes. A passing direct-child test therefore cannot certify the full timeout
contract for process families.

[command-descendant-observation.json](integration-reliability-observations/command-descendant-observation.json)
records configured/observed times and source hash. The fixture descendant exited
itself after 600 ms. No real collection command, network call, production process,
process group or application source was touched. This is not evidence that the
current journalctl/ip/nft executables normally spawn such a descendant. A
long-lived inherited-pipe descendant could delay source collection and shutdown;
that extension follows from the waiting logic and was not exercised indefinitely.

**Recommended contract:** define whether the advertised deadline covers child
process trees and cleanup. If required, design platform-specific owned-process
isolation and bounded reads/reaping, with a finite inherited-pipe regression.
Never signal an arbitrary or shared process group. No process-management change
or additional mutation is approved or applied here.

## 4. Replay deduplication assumes a preserved alert identity

**Verified at the real alert and outbox-model boundary; database/provider
effects were not exercised.** Passing the identical `DeviceEvent` object twice
to [AlertEngine.handle_event](../../services/alerting/engine.py#L114) produces
two alerts with different UUIDs and creation timestamps. Constructing actual
`NotificationSnapshot` and `OutboxJob` values from them produces different job
IDs for the same scope and destination. The source event payload and ID remain
identical. No sender or persistence wrapper was configured.

The [job identity](../../services/alerting/outbox.py#L215) uses scope, logical
destination and **alert ID**, rather than source event ID. In contrast,
[QueueIntakeContract.test_queue_intake_replay_and_restart_keep_full_rows_and_original_snapshot](../../tests/test_queue_intake.py#L73)
replays the original alert object; it does not re-run the alert engine on the
source event. That is a valid and useful outbox identity contract, but a narrower
claim than complete source-event-to-message deduplication.

[alert-outbox-identity-observation.json](integration-reliability-observations/alert-outbox-identity-observation.json)
records real model composition and source hashes. A configured cooldown/rate
policy may suppress a second job. No duplicate durable job, API call or delivered
message was demonstrated here. Current source producers also need not redeliver
that identical event through the alert engine in normal operation.

**Recommended policy/test:** decide whether a replayed source event should
re-materialize the same logical alert or intentionally create another reviewable
alert. For an at-least-once producer, add one focused parser/event → real alert
engine → admission/outbox composition check with the same source event replayed
both within and after the cooldown. Assert immutable history and the explicitly
chosen durable job count. Do not silently change alert UUID semantics during
this audit. Suppression for ten minutes and semantic replay idempotence are
different guarantees.

## 5. Command actor authorization is not response-audience authorization

**Verified source boundaries and assertion gap; no platform/privacy attack was
attempted.** [CommandHandler.handle](../../services/commands/handler.py#L107)
checks the numeric actor allowlist before dispatch. That is meaningful access
control. Its interface receives platform/user ID, but no chat, channel or guild
context. Thus handler authorization alone does not establish a restricted
audience for the response.

- [TelegramCommandBot.poll_once](../../services/commands/telegram_bot.py#L41)
  passes the incoming sender ID to the handler and replies to the incoming
  message's `chat.id`. It does not enforce a private-chat or allowed-chat policy.
- [Discord respond](../../services/commands/discord_bot.py#L42) passes the actor
  ID and sends the resulting response without explicitly requesting an
  ephemeral/private response. `DISCORD_GUILD_ID` in
  [_guild_id/setup_hook](../../services/commands/discord_bot.py#L27) selects
  command synchronization; it is not a handler audience check.
- [TestCommands.test_telegram_adapter_routes_updates_and_responses](../../tests/test_commands.py#L221)
  supplies one allowed actor and asserts two mocked HTTP calls and help text.
  It does not assert the outgoing `chat_id`, distinguish group/private chat, or
  exercise a denied/missing actor through this actual adapter path. A correct
  call count/text alone does not prove correct reply routing.
- The [Discord registration test](../../tests/test_commands.py#L59) exercises
  actual generated callbacks with a fake SDK/client/interaction. It checks
  registration, argument forwarding and rendering for an allowed user, not
  the real platform's authentication or response audience.

These are not findings that an unauthorized actor bypassed the handler. An
owner may intentionally permit an allowed operator to request a shared-channel
reply. No private response policy is stated or silently imposed here. However,
if inventory/finding details must remain restricted to operators, actor IDs
alone cannot certify that property. The pinned destinations used for proactive
queued notifications are a different path from these command replies.

**Proposed focused coverage:** one small table-driven adapter → real handler →
rendered response test should check allowed, denied and missing actors, assert
the exact reply destination, and prove the data repository is untouched for
denied actors. After the owner chooses the audience policy, assert either
private/allowlisted context behavior or explicitly intended shared responses.
Retain the existing registration and handler guard tests; fixture transport/SDK
replies still do not prove live platform identity or delivery. No production
policy, bot, credential or platform setting was changed for this review.

## 6. Positive evidence: PostgreSQL migration history remains append-only

**Verified by bounded AST/text comparison of local Git objects, without running
application modules or SQL.** All 14 commits that changed
[services/storage/migrations.py](../../services/storage/migrations.py) on the
current branch ancestry were inspected. For each historical migration list,
every already-existing version's number, name and ordered SQL statements are
identical to the corresponding current version. Later commits append versions;
none of these 14 historical prefixes was silently rewritten.

[migration-history-observation.json](integration-reliability-observations/migration-history-observation.json)
records the exact commits, version counts and source hashes. The comparison uses
a restricted AST evaluator for literals, tuple concatenation, constant references
and `Migration(...)` data constructors; it does not import historic application
code or execute migrations against any database.

This strengthens confidence in PostgreSQL tests that reconstruct old versions
using `MIGRATIONS[:n]`: the selected versioned SQL has not drifted from those Git
checkpoints. It is a credit to the existing migration tests, not a reason to
remove them. It still does not certify historical database dumps/data distributions,
production drift, recovery from an interrupted on-disk upgrade, fsync durability
or historic SQLite initializer behavior. PostgreSQL's append-only migration
history must not be used as proof that the separate SQLite initializer has the
same history or operational guarantees.

## 7. Positive evidence: actual historical SQLite initializers upgrade safely in three samples

**Verified with real historical adapters and unique disposable SQLite files,
not by changing the current schema version to imitate the past.** Unchanged
`sqlite.py`, `base.py`, `config.py` and `migrations.py` files were read from three
Git checkpoints and loaded under isolated package names. Their actual initializers
created the old schemas. Each file received one synthetic device, asset, scoped
address and an assignment where that historical version already supported it.
The actual unchanged current adapter then upgraded each file.

| Historical source | Created SQLite schema | Current schema | Observed result |
|---|---:|---:|---|
| `6d479134f8474b47451fc7361f750d2c21a407ec` | 5 | 18 | Complete legacy rows preserved; one address assignment after backfill; clean integrity/foreign-key checks; full-table reopen equality. |
| `43a658e2f535d05e7cf2ce5babe3a506516100da` | 8 | 18 | Complete legacy rows preserved; assignment unchanged; clean integrity/foreign-key checks; full-table reopen equality. |
| `f4c9bd65972c986c2674a8f3acc41d47db97f024` | 10 | 18 | Complete legacy rows preserved; assignment unchanged; clean integrity/foreign-key checks; full-table reopen equality. |

[historical-sqlite-upgrade-observation.json](integration-reliability-observations/historical-sqlite-upgrade-observation.json)
records historical/current module hashes and complete fixture snapshot digests.
The host's missing optional package re-export dependency was bypassed using
private package namespaces, as in the direct-adapter observation above. Adapter,
configuration, migration and sqlite3 behavior were not stubbed or modified.
Explicit temporary paths avoided default/environment database selection. All
connections and temporary files were closed/removed afterward.

This is stronger evidence for those three historical DDL/data shapes than merely
asserting that initialization returns successfully. It is not full historical
application acceptance, a production dump comparison, a corrupt-file repair test,
an on-disk interrupted upgrade or power-loss validation. It does not substitute
for PostgreSQL upgrade execution. These are three bounded observations, **not
three newly added test-suite cases**; the accepted suite remains 980.

The exact commands for the six executable/static observation artifacts in this
report are retained privately with timestamps and SHA-256 digests under
`/home/melikecatto/sentinel-acceptance/integration-quality-audit-20261119.8ryedjoq/executed-observation-commands`.
They were archived for review without re-executing them. No conversation text,
credentials or unrelated session content was exported.

## 8. Failure isolation and acceptance counters do not establish automatic catch-up

**Verified source/test semantics, not a new outage injection.** The existing
tests intentionally preserve useful work when part of the pipeline fails.
Their recovery proof varies by path:

| Path | Existing behavior and evidence | Guarantee that remains absent |
|---|---|---|
| Host watch → canonical storage | [HostMonitor.poll_once](../../services/telemetry/monitor.py) retains unaccepted canonical records in its bounded process-local `pending` dictionary and retries using a fresh storage instance after an error. Existing watch tests check partial retry and explicit overflow counts. | Pending state does not survive process death. `accepted_count` means canonical ingestion returned, not that every rule/finding completed. |
| Router observation → canonical storage | [RuntimePersistence.persist_router_observations/_save_security_event](../../services/storage/runtime.py) logs a failed save and continues with other observations. [RouterEventIngestionContract.test_one_router_write_failure_does_not_abort_snapshot_or_other_source](../../tests/test_router_events.py#L145) proves one other source persists; recovery then explicitly calls `persist_router_observations(collector.last_observations)`. | The test performs the replay itself. This is not an automatic durable backlog/catch-up mechanism. Later polls have distinct observation times/IDs and do not reconstruct the original failed observation merely by reporting a current snapshot. |
| Device transition → history/notifications | [RuntimePersistence.persist_event](../../services/storage/runtime.py#L74) catches failed legacy/canonical saves. [TestRuntimePersistence.test_persistence_failure_does_not_block_pipeline](../../tests/test_runtime_persistence.py#L141) closes storage and proves a recording provider can still receive the alert. [ZTEMonitor.poll_once](../../services/discovery/zte_monitor.py#L52) updates presence and continues to publication/collector success. | The transition is not kept in a durable retry queue by these callbacks. Source polling success and continued notifications do not prove that event/alert history was saved or later repaired. |
| Canonical storage → detection | [RuntimePersistence._detect](../../services/storage/runtime.py#L123) and [DetectionEngine.process](../../services/detection/engine.py#L16) isolate rule/finding errors. [ActivityDetectionContract.test_activity_ingestion_scope_conflict_and_detection_failure_boundaries](../../tests/test_activity_detection.py#L230) proves the canonical event survives a failed finding save, then explicitly re-ingests it to produce the finding. | A successful canonical return/CLI exit does not certify all rule evaluation/finding persistence. No durable evaluation cursor automatically retries every failed rule. |

These are meaningful isolation and explicit-replay tests, not bogus integrations.
Their weakness would be interpreting them as proof of lossless automatic
recovery. In particular, the canonical import CLI prints “Accepted and evaluated”
[after ingest_security_event returns](../../scripts/sentinel.py#L400), while
detection errors can be logged and isolated within that call. The statement
describes an attempted evaluation path, not a checked finding-success receipt.
A zero exit is therefore insufficient as a security-detection oracle; the new
corpus/recovery tests also assert persisted findings, evidence and full snapshots.

**Proposed reliability contract:** account separately for collected, rejected,
canonical-committed, detection-attempted, detection-failed, finding-committed,
notification-admitted and intentionally dropped work. Define which stages are
best effort and which require a durable checkpoint/backlog. Then test a small
number of representative failure/restart points with independent persisted-state
checks and explicit reconciliation. Do not silently turn the collector's health
status into a whole-SIEM health claim or freeze missing retry behavior as a
new desirable invariant. No failure was injected into a production component,
and no callback, message, counter or retry policy was changed by this review.

## 9. Overlapping admission calls can reject an otherwise eligible alert

**Verified on actual SQLite/manager/repository code with one finite, explicitly
synchronized schedule.** Two distinct device alerts target the same logical
destination under the default admission policy. One caller samples time T, then
is paused by the fixture clock. The overlapping second caller samples T+1s and
commits first. Releasing the earlier caller produces `admission-unavailable`
with no job ID. An independent SQLite connection sees only the second job.
Explicitly retrying the first alert at T+2s succeeds, and an independent
connection then sees both jobs. No clock sample moved backward; the stored
request times reached the transaction in a different order.

[concurrent-admission-observation.json](integration-reliability-observations/concurrent-admission-observation.json)
records receipts, actual component hashes, overlap and independent visibility.
The exact executable probe is retained at
`/home/melikecatto/sentinel-acceptance/integration-quality-audit-20261119.8ryedjoq/probe_concurrent_admission.py`.
It used one small temporary SQLite file, a main-thread caller plus one worker,
finite event waits and the unchanged real adapter/repository/manager. Only the
optional aggregate storage re-export initializer was bypassed. No sender,
network call, arbitrary OS process, load or application-code mutation was used.

The [manager](../../services/alerting/queued.py#L105) reads its clock before
entering repository admission. The [repository](../../services/storage/outbox.py#L184)
rejects a new admission whose time precedes the destination's
`last_observed_at`. This is a conservative backdating guard, not a duplicate
send or an authorization bypass. An OS scheduling pause after a time sample
can produce the illustrated order even when wall-clock time only advances.
The opt-in runtime uses an asynchronous EventBus; the source-level route can
have overlapping calls. This observation does not establish how often that
interleaving occurs in a deployed system.

The existing
[QueueIntakeContract.test_queue_parallel_duplicate_intake_coalesces_jobs_across_independent_connections](../../tests/test_queue_intake.py)
checks a different and valuable invariant: both callers submit the same alert
and the helper supplies the same fixed NOW. It cannot reveal stale captured
times on distinct alerts. Passing concurrency tests with identical timestamps
is not coverage of all scheduling/liveness conditions.

**Scope:** SQLite execution is confirmed. The monotonic-time guard is shared
repository source, but PostgreSQL execution of this schedule remains unverified.
The queue-only route is opt-in development code, not activated in the accepted
running sender. A caller that retains the original alert and explicitly retries
can recover, as the probe shows. Automatic catch-up is not supplied by this
result, and the current AlertEngine ignores the intake return value. No
production notification loss was observed.

**Recommended policy/test:** add one focused distinct-alert/out-of-order-arrival
contract on each real backend after deciding the admission linearization and
retry contract. Preserve immutable alert/job identities and backdating defenses.
Options include sampling effective admission time after acquiring the durable
destination boundary, or a typed bounded retry that retains the original alert.
A process-local lock alone does not prove safety across independent managers.
Do not remove the clock guard or introduce immediate-send fallback just to make
the new scenario pass. No production fix or additional mutation campaign is
authorized or applied by this observation.

## 10. Accepted NUL characters break SQLite service isolation

**Verified through real canonical JSONL validation, actual SQLite queries and
all default detection rules on host SQLite 3.40.1.** Two tiny five-event fixtures
have the same account, source, collector, target and UTC window. Each has five
semantically distinct service strings, only one exactly `ssh`. The control uses
ordinary suffix separators. The second replaces four separators with embedded
NUL characters, serialized as `\u0000` in JSON. Both pass the unchanged canonical
validator, and storage/get readback preserves each original service exactly.

| Fixture | Distinct canonical service values | Actual plain `ssh` events | SQL `service='ssh'` matches | Default findings |
|---|---:|---:|---:|---|
| Clean distinct services | 5 | 1 | 1 | None, as expected |
| Four NUL-suffixed variants plus `ssh` | 5 | 1 | 5 | One AUTH-001 with all five events as evidence |

The [canonical model](../../services/events/models.py#L45) permits these finite
JSON strings. The [repository filter](../../services/storage/security_events.py)
uses the adapter's [json_extract expression](../../services/storage/sqlite.py#L28).
In the observed SQLite version, extracting these values truncates at the NUL
character. The real rule consequently combines events that should be separated
by its exact service grouping. No rule threshold was lowered: the default
AUTH-001 threshold remains five. This is an observed false grouping/finding
under the application's documented rule contract, not an estimated population
false-positive rate.

[json-service-isolation-observation.json](integration-reliability-observations/json-service-isolation-observation.json)
records sizes, input hashes, model readback, SQL match counts, finding/evidence
counts, SQLite version and unchanged component hashes. Each input is under
3 KiB. The exact private script is
`/home/melikecatto/sentinel-acceptance/integration-quality-audit-20261119.8ryedjoq/probe_json_service_isolation.py`.
The inventory dependency is explicitly `None`: authentication rules never access
it, and the actual default rules/engine/repositories/driver run. Only aggregate
optional storage re-exports were bypassed. No runner replies, SQL rows, rules or
findings were mocked; no socket, source command, login, provider, application edit,
mutation or load test was involved.

**PostgreSQL must be treated differently.** Its adapter filters by casting the
whole payload to JSONB. PostgreSQL documents that JSONB rejects escaped NUL and
invalid Unicode surrogate pairs. [PostgreSQL JSON types](https://www.postgresql.org/docs/current/datatype-json.html)
The unchanged Python model/JSONL validator accepting a value does not establish
JSONB compatibility. From that documented restriction and the source cast, an
activity query on an accepted NUL-containing payload is expected to raise instead
of truncating it. **That application/database execution has not been performed
here**; query scope, recovery and effects on later valid records need an actual
owned PostgreSQL fixture. No SQLite result is presented as PostgreSQL proof.

A sealed six-case observer is prepared, but not executed, at
`/home/melikecatto/sentinel-acceptance/json-scalar-compatibility-review-20261119.hvg4aay3`.
It compares clean services, NUL services and an unrelated NUL-containing message
on both actual backends. Its Python/Bash syntax and nine offline socket/cleanup
guards passed. It uses the same accepted images, network-none/private-socket
fixture, 640 MiB combined cap and guarded cleanup. Its review distinguishes
observation completion from detection correctness. This preparation is not a
PostgreSQL result or permission to modify/quarantine production records.

**Scope:** the demonstrated entry point is explicit canonical JSONL import.
The current SSH parser supplies a fixed `service='ssh'` and hashes account text;
this check does not show a remote SSH client can inject these service values
through that parser. It does show the accepted canonical input contract and
actual SQL grouping disagree. Unpaired surrogates, NUL in unrelated message/raw
metadata fields and backend-specific numeric ranges are additional unexecuted
input classes, not claimed reproductions.

**Prioritized improvement:** define a backend-compatible Unicode/scalar contract
at canonical validation, or a query/projection design that can preserve arbitrary
raw log text without unsafe whole-document JSONB casts or truncated grouping.
Unsupported values need an explicit rejected/quarantined accounting policy;
silently replacing characters can change evidence and identity. Add one focused
malformed-plus-valid isolation contract on each actual backend, checking exact
query membership, no false finding, unaffected subsequent valid records, reopen
and replay. Retain the existing clean account/service isolation tests. No model,
repository, schema, rule or production-data correction has been applied.

## Priorities and acceptance limits

1. Close canonical Unicode/JSON-filter compatibility gaps before treating accepted
   arbitrary input as safe for detection on either backend.
2. Retain the accepted parser regression and valid-record payload oracle; its
   981-case cross-backend gate is complete.
3. Review the separate transaction cleanup fix and bounded regression now that
   interruption behavior is reproduced on both actual backends.
4. Define the command deadline/owned-descendant cleanup contract and verify it
   with a finite fixture before claiming strict timeout isolation.
5. Define preserved source-event/alert identity across replay before relying on
   cooldown as a duplicate-delivery guarantee.
6. Resolve the distinct-alert stale-time admission contract with a bounded
   cross-backend test; preserve conservative clock and send protections.
7. Define stage acceptance and automatic retry/catch-up responsibilities; source
   success and canonical acceptance do not prove successful detection/history.
8. Address the larger architectural finding-to-alert boundary before promising
   automatic security notifications. A saved finding is not a delivered alert.
9. Decide the command-response audience policy and cover actual adapter routing
   before describing actor allowlists as complete platform access acceptance.
10. Plan separately approved process-death and sustained-ingestion acceptance.
   These observations do not certify crash recovery, throughput, latency or
   representative detection precision/recall.

The observations changed no existing test, production module, CI setting,
service, credential, database configuration or deployment. The later separately
approved parser correction changes one local source line and adds one test;
no other production-code fix has been applied. No live
messages were sent. The sanitized JSON evidence has a local SHA-256 manifest.
