# SIEM integration-test quality audit

Historical baseline: the counts and measurements below refer to the unchanged
973-case source. Later owner-validated additive tests, the separately approved
two-mutant comparison and unchanged-source reliability observations are recorded
in the [integration-quality follow-up](integration-quality-followup.md). They do
not retroactively change this baseline or its coverage percentage.

Date: **19 November 2026**. Source: **`77c9f91f37a5a460d867970e668d99f0f61cecb5`**, `codex/milestone-4-remote-delivery-20261119`.

This deepens the [existing suite audit](test-suite-audit-20261119.md). It audits the **704 executions previously labelled integration**, including all **419 distinct defining methods**, rather than accepting that label merely because a test class initializes a database. The 269 previously labelled unit cases are outside the per-case reclassification; selected adjacent unit tests are discussed where they explain pipeline boundaries.

## 1. Executive summary

**The suite provides meaningful confidence in in-process application logic and real database contracts. It does not establish a reliable, complete, running SIEM pipeline from an actual log source to a delivered detection alert.**

- **498 executions are real integration** for their stated subsystem. **188 are partial integration**, preserving real application/SQL interactions while replacing important sources/providers or injecting failures. Partial integration is often the right way to test a failure safely; this label is not a low-quality verdict.
- **14 are unit-focused/misclassified**, and **four are mock-heavy error-mapping cases**. Keep their useful checks, but do not count database setup as proof that their tested path performs database integration.
- PostgreSQL is real: the accepted runs connect through psycopg to an isolated PostgreSQL server, execute migrations and queries, inspect real lock contention, and terminate an owned database session in selected tests. They are not SQLite tests presented as PostgreSQL tests.
- The principal architectural boundary is **finding → alert**. `DetectionEngine` writes findings; `AlertEngine` separately turns device presence events into alerts. A test producing both a finding and an alert does not prove that the finding caused the alert. Authentication/network findings reaching storage is demonstrated; automatic notification of those findings is not.
- The roughly **76-second** runtime is credible for small, local, CPU-capped fixtures with no real source polling, provider network waits or durable-disk flushes. Speed alone is not a quality defect.
- Strongest evidence: scoped persistence, normalization/replay identity, transaction rollback, independently connected concurrent writers, audited operator actions, bounded retry/uncertain-send behavior and device reconnect suppression. Largest remaining risks: process-death loss/recovery, sustained overload, representative detection errors, real platform lifecycle/identity and complete detection-to-notification behavior.

**No production code, original tests or CI configuration was changed.** The
frozen classification/source pass reused the earlier measurements and started
no additional database/container, live collector, notification, load or mutation
experiment. Later isolated additions and the two separately approved copied-source
mutations are explicitly recorded in the follow-up, outside that baseline.

Later bounded checks on the unchanged source found additional concrete limits:
malformed JSON can discard an otherwise valid host batch; SQLite control-flow
interruption can leave a reusable transaction open; overlapping queue admission
can return unavailable; and accepted NUL service values produced an incorrect
AUTH-001 grouping on SQLite 3.40.1. The
[reliability observations](integration-reliability-observations.md) separate
actual reproductions from PostgreSQL hypotheses, operational scope and pending
owner decisions. These findings are not claims that a remote client exploited
the running system, and they do not change the baseline classification counts.

Owner follow-up now confirms the interruption issue on both actual backends
and measures the 356/648 profiles at 10.38/16.57 seconds. The explicitly approved
one-line host parser correction passes its new local test and the full
981-case regression, including 332 PostgreSQL cases and successful cleanup. These later results/authorization are recorded in the
[follow-up](integration-quality-followup.md), not folded into the frozen
973-case classification or coverage percentage. Other source fixes remain
outside the approved change.

### Evidence and limitations

Verified: AST/source inspection of all 419 definitions, recursively resolved test helpers/properties and backend-specific fixtures; review of the affected application implementations; comparison with the existing unchanged source and previously completed timing/coverage artifacts. The earlier measurement recorded three complete normal runs plus one line-traced run, each **973 passed, zero skipped**, and successful guarded cleanup. These are reused measurements, not a claim that this audit reran the suite. The existing **90.62% application executable-line coverage** remains evidence for this unchanged commit, not an end-to-end success rate; an absent feature such as finding-to-alert forwarding has no implementation lines for that metric to uncover.

Classifications are **source-based judgments under the explicit rubric below**, corroborated by the prior passing executions. There is no new per-test SQL statement trace, runtime component trace or empirical mutation-survival measurement. The inventory distinguishes setup SQL from the operation actually under test. Static symbol/helper lists can include unused alternatives inside a helper; the reviewed component-path and dependency notes identify such limits. Dynamic factory/attribute patch targets remain labelled dynamic instead of pretending their exact runtime value was traced.

The reported 90.62% is **8,150 of 8,994 application executable lines**. Including
671 deliberately unexecuted manual-diagnostic lines gives **84.32%** across the
79 reported source files. These definitions are in the original coverage CSV,
not an improved percentage invented for the added tests. No new full-suite line
or formal branch measurement was taken after the additions.

The later NUL/service and admission-order reproductions also exercise Python
lines that were already present in the baseline covered set:
[_freeze_json's primitive acceptance](../../services/events/models.py#L52),
[SQLite JSON extraction](../../services/storage/sqlite.py#L29),
[query expression construction](../../services/storage/security_events.py#L125)
and the [admission time guard](../../services/storage/outbox.py#L184). Native
SQL value behavior and relevant scheduling contexts still escaped the previous
assertions. More line coverage alone would not fix those omissions. Real-component
classification, assertion strength, representative data and operational acceptance
are separate axes; neither the fraction labelled real integration nor a line
coverage percentage is a percentage of security reliability.

The complete per-case evidence is [integration-inventory.csv](integration-test-quality-audit/integration-inventory.csv): **704 rows**, with runnable ID, defining path/class/line, classification/reason, backend, setup SQL versus tested-path database activity, real component path, mocked/stubbed dependencies, raw call evidence and helper/fixture source references. It makes the classification inspectable rather than offering only aggregate counts.

## 2. Test classification and counts

### Rubric

| Class | Meaning in this report |
|---|---|
| Real integration | Real application components interact with a real application component, database, filesystem or subprocess boundary for the claimed subsystem. Repository + storage adapter + actual SQL qualifies; a full SIEM deployment is not required. Synthetic input values, deterministic clocks and peripheral disabled vendor lookups do not automatically invalidate that integration. |
| Partial integration | Useful real state/data flow remains, but an important source/provider/component is replaced, or a component/transaction failure is deliberately injected. Actual SQL may still execute and roll back. The missing/replaced boundary is stated explicitly. |
| Mock-heavy | The target repository outcomes are entirely simulated for the behavior asserted. A real command parser/handler maps those failures to safe output, but incidental database initialization does not validate a database outage. |
| Misclassified | A single-component normalization, input/type or uninitialized-state guard is essentially a unit contract. Actual command parser/handler/service composition remains real in-process integration even when authorization or validation correctly forbids SQL. Setup or ID seeding may use a real database; the tested operation stops before repository I/O, or is a pure helper. This is about scope, not whether the assertion is worth keeping. |

A SQL-forwarding wrapper is not automatically a mock database. A `patch` selecting an existing real test connection is not canned SQL. A forbidden-call spy that remains unused does not replace a valid database read in another phase of that test. Conversely, a genuinely initialized fixture does not make every assertion in that class integration coverage.

| Reviewed class | Executions | Distinct definitions | Share of 704 |
| --- | --- | --- | --- |
| Real integration | 498 | 309 | 70.7% |
| Partial integration | 188 | 100 | 26.7% |
| Mock-heavy | 4 | 2 | 0.6% |
| Misclassified | 14 | 8 | 2.0% |
| **Total** | 704 | 419 | 100% |

The 704 executions comprise 419 methods plus **285 inherited backend-contract executions**. Thus the refined classification does not discover 704 independent scenarios. It also does not justify deleting 285 cross-backend executions.

The 14 misclassified executions represent eight methods: six repeat across both backends, while pure MAC normalization and the uninitialized-storage guard each run once. The four mock-heavy executions represent two methods repeated across backends. Separately, **20 executions from ten command-guard methods remain real in-process integration** because the actual parser/handler/command-service chain is exercised, even though the guarded operation deliberately performs no SQL. Their database fixtures are incidental; their component composition is real. Keeping these distinctions avoids falsely dismissing authorization integration just because it correctly refuses a database operation. Moving incidental setup out of these narrow paths could avoid **18 redundant second-backend executions** across the 20 definitions, while retaining every scenario and the real command composition. This is a modest maintenance improvement, not the main security priority.

### Backend breakdown

| Configured fixture | Real integration | Partial integration | Mock-heavy | Misclassified | Total |
| --- | --- | --- | --- | --- | --- |
| sqlite | 263 | 97 | 2 | 8 | 370 |
| postgresql | 234 | 90 | 2 | 6 | 332 |
| none/fixture | 1 | 1 | 0 | 0 | 2 |
| **Total** | 498 | 188 | 4 | 14 | 704 |

The old backend label describes the configured fixture, not necessarily SQL in the assertion's target path. For example:

- [TestAssetIdentityContract.test_invalid_and_locally_administered_macs](../../tests/test_asset_identity_contract.py#L21) only calls `normalize_mac`; its `setUp` initializes SQLite unnecessarily for that method.
- [OutboxContract.test_outbox_invalid_limits_and_clock_values_fail_before_sql](../../tests/test_outbox.py#L290) deliberately replaces `storage.transaction` and verifies it was never called. Running it in a PostgreSQL class does not turn that guard into a PostgreSQL query test.
- [TestSQLiteStorage.test_operations_before_initialize_fail_clearly](../../tests/test_storage.py#L135) never opens SQLite. The unusable-path test in the same file exercises a genuine filesystem error before opening a database; it is filesystem/adapter integration, not SQL coverage.

The complete list of narrow guard/mocked-path cases, including the real command compositions, is in the appendix; these classifications **do not remove them from the existing suite**.

## 3. Real versus mocked component coverage

### Representative verified flows

| Exact test | Real components/data flow | Doubles or limits | Assessment |
|---|---|---|---|
| [SecurityEventRepositoryContract.test_canonical_event_round_trip_and_reopen](../../tests/test_security_event_repository.py#L58) | Canonical event validation/serialization → repository → storage adapter/driver → persisted read after close/reopen | Constructed event; no log source | Real integration on each actual backend. |
| [ActivityDetectionContract.test_activity_independent_ingestion_writers_coalesce_one_finding](../../tests/test_activity_detection.py#L247) | Two real persistence/repository instances and connections → canonical saves → real NET-001 rule → one finding containing all three event IDs | Constructed events; two Python worker threads | Real concurrency integration; not a distributed load or alert-delivery test. |
| [TestPostgreSQLStorage.test_independent_connections_reconcile_duplicate_discovery](../../tests/test_postgres_storage.py#L132), using [overlapping_observations](../../tests/test_postgres_storage.py#L89) | Two real PostgreSQL sessions; wrapper pauses a real upsert; `pg_blocking_pids` observes contention; one asset/observation state | Scheduling wrapper delegates to actual repository SQL | Real integration. A patch is present, but does not replace the storage engine or result rows. |
| [TestPostgreSQLStorage.test_disconnected_transaction_rolls_back_and_next_operation_reconnects](../../tests/test_postgres_storage.py#L417) | Real UPDATE, `pg_terminate_backend` on the fixture's owned connection, rollback/reconnect and original hostname readback | Server stays running; one session is killed | Strong real session-loss recovery; not a whole-server, network or power-loss outage. Reused evidence only; not rerun here. |
| [DeliveryRepositoryContract.test_delivery_start_commits_before_provider_call_and_finish_is_separate](../../tests/test_deliveries.py#L154) | NotificationManager/audit → real delivery repository → separate DB connection sees committed `started` record during send → final persisted success | `provider.send` is a fixture callback | Partial integration with a strong actual commit-visibility assertion; does not prove remote message receipt. |
| [OutboxInspectionCommandsContract.test_outbox_commands_inspect_uncertain_job_and_three_attempts_without_writes](../../tests/test_outbox_inspection.py#L108) | Real handler/parser, job/attempt state, SELECTs against the real database and unchanged full row snapshots | Transaction wrapper forwards SQL while rejecting writes/payload reads | Real integration, despite instrumentation. This is more meaningful than canned response assertions. |
| [HostTelemetryContract.test_host_ssh_events_drive_auth_rules_and_replay_after_restart](../../tests/test_host_telemetry.py#L213) | `collect_host` → real SSH parser → canonical records → database → real AUTH-001/AUTH-002 findings → reopen/replay equality | Command runner returns synthetic journal-shaped JSON | Partial source-to-finding integration. No journal reader, sshd, log-origin authenticity or AlertEngine path. |
| [RemoteDeliveryContract.test_remote_get_timeout_retries_but_post_timeout_stops_without_duplicate_send](../../tests/test_remote_delivery.py#L203) | Real OutboxDispatcher + **real TelegramQueueSender** → typed retry/uncertain feedback → real durable job state | HTTP transport returns fixture replies/timeouts; clock is explicit | Partial integration of the actual sender and dispatcher, not merely a fake sender. It proves the GET/POST ambiguity policy under supplied replies, not HTTPS/provider operation. |
| [QueueIntakeContract.test_queue_pipeline_preserves_twenty_transitions_and_only_admits_first_pair_per_destination](../../tests/test_queue_intake.py#L37) | Real EventBus/AlertEngine, event/alert repositories, queue/admission policy and DB state: 20 alerts retained, four queued jobs, 36 rejected repeat admissions | Constructed device events; synchronous bus; immediate-send transports are forbidden-call guards | Real in-process queue-policy integration. No source polling, automatic dispatcher or real provider. |

### What “real” does and does not include

The suite often uses real repositories and real SQL even when the error is injected in Python. In transaction wrappers that raise **inside** a real transaction, the engine actually rolls back. In lost-acknowledgement wrappers that raise **after** the underlying transaction exits, the write actually commits before the caller sees an error. These are valuable, distinct failure tests; neither is evidence that an operating-system crash or remote network partition happened.

Schema-upgrade tests change schema versions/drop selected objects or provide an intentionally invalid migration statement. The backend executes real DDL and rollback, but the “old database” is constructed by the test. Compatibility with actual historic database dumps, all old indexes/constraints, backups and production-sized upgrades is not thereby established.

External replacements are intentional and widespread: router clients return DHCP/mesh models; ARP/ICMP scanners and resolver methods return fixture data; host runners return journal/counter text; providers append to lists or use `Mock.send`; explicit clocks replace elapsed waits. Most of those boundaries should stay isolated in ordinary tests. The important improvement is to add a small number of composition/acceptance checks at missing boundaries, not to send live traffic in every test.

## 4. Database backend coverage and execution time

### PostgreSQL authenticity

[TestPostgreSQLStorage.setUp](../../tests/test_postgres_storage.py#L48) calls `psycopg.connect`, creates a unique schema and initializes `PostgreSQLStorage` with a schema-specific `search_path`. [independent_storage](../../tests/test_postgres_storage.py#L80) opens another actual connection, with bounded lock and statement timeouts. No patch replaces psycopg with SQLite.

The [PostgreSQL storage implementation](../../services/storage/postgres.py) translates parameter placeholders and JSON access expressions, uses a real psycopg connection and transactions, and handles reconnect state. Actual lock waits, SQL errors, unique constraints, failed commits and terminated backend sessions are therefore meaningful backend-specific checks.

The accepted measurement used a separate PostgreSQL container with network disabled, Unix-socket transport and a disposable database. All **332 PostgreSQL-labelled cases ran without skips** in each complete pass. Even unit-focused cases in that class still connected during setup; their limitation is that the *tested operation* did not use that connection. The Python audit hook's `allowed_unix_calls=0` is not evidence of a fake database: psycopg's C implementation can bypass Python socket audit events. The fixture configuration and actual SQL/session behavior supply the evidence.

### A previously caught backend-specific defect

This project already has direct evidence that the second backend adds value.
The earlier Milestone 4 SQLite-only checkpoint passed, but the first disposable
PostgreSQL run reported one error in
[TestPostgreSQLStorage.test_incident_parallel_creators_and_duplicate_links_keep_one_complete_audit](../../tests/test_incidents.py#L159).
PostgreSQL raised a duplicate on `(network_scope, case_key)` while the insert
handled only `incident_id` conflicts. Commit `8f5eaf2` corrected the actual
[incident insert](../../services/storage/incidents.py#L42) without removing
either uniqueness constraint. The revised isolated run passed 819/819.

The [cross-backend validation record](milestone-4-postgresql-validation.md)
documents the fault and correction. Read-only verification of the preserved
reports confirms 814/815 with exactly that PostgreSQL error before the fix,
819/819 with zero skips/errors/failures afterward, and successful cleanup of
both fixtures. Successful report SHA-256:
`7368ff707742ffef5203988106041e363511e3e5d7f1e1e34fff78c27540e524`.
This is reused historical evidence, not a new fault injection or current failure.
It supports retaining real cross-backend race contracts rather than deleting
them because their Python method bodies are inherited. It does not imply
that every possible interleaving or future backend defect is covered.

### SQLite is not a PostgreSQL substitute

| Boundary | SQLite | PostgreSQL | Consequence |
|---|---|---|---|
| Storage | Temporary local SQLite files and SQLite driver | Actual server, psycopg, Unix socket, separate schemas | Both need execution; equal Python assertions do not imply equivalent backend behavior. |
| Serialization/queries | SQLite placeholders/JSON expressions and local type handling | Translated placeholders/JSON access and server-side type behavior | Shared contracts catch translation, JSON and timestamp differences. |
| Concurrency | Instance RLock and SQLite write serialization; some tests use independent connections | Independent sessions, explicit table locks, lock timeouts, constraints and real blocked-session checks | Shared-instance thread success is weaker than independent-connection contention. The suite contains both. |
| Recovery | Close/reopen, real constraints/triggers and controlled failures | Rollback/reconnect, session termination and migration failures | These do not certify whole-process crash durability. |
| Operational environment | Disposable file location; suite runs in temporary storage | Database/WAL in bounded tmpfs, `fsync=off`, `synchronous_commit=off`; local trust authentication | Neither fixture validates production disk durability, TLS/network outages or a least-privilege database role/authentication matrix. |

No other database backend is used by this integration subset. The non-database cases are the in-memory event pipeline and actual subprocess/pipes/timeouts test.

### Why 704 integration executions are fast

The prior normal runs were **75.791, 75.503 and 76.002 seconds**; the line-traced run was **83.723 seconds**. There were no outcome changes, but three fixed-order passes are not proof of flake freedom. Per-method medians sum to about **60.40s PostgreSQL, 6.00s SQLite and 4.75s no-database cases across all 973 tests**. Those sums differ from a full-run median because they exclude discovery/import overhead and combine different runs.

Reasons for speed are verified in source/fixtures:

1. SQL is local and generally operates on a handful of rows; no production-scale event stream is replayed. PostgreSQL is started once per complete pass, with a new schema per test rather than a new server per method.
2. PostgreSQL uses tmpfs and disables durable flushes. It is testing logical state/transaction behavior, not storage-device latency or power failure.
3. Most rules receive model events directly. Host collection uses a mock runner; router collection usually receives already-parsed client models. Physical collection waits, SSH authentication, router HTTP retry delays, polling schedules and external notification delivery are absent from these integration flows.
4. Time-sensitive policy tests advance explicit timestamps/fixture clocks. Testing a 10-minute cooldown does not require waiting 10 minutes; this is appropriate for exact boundary semantics.
5. Dispatcher tests call explicit functions. They do not start long-running SIEM/bot/worker services or wait for eventual delivery.
6. The 285 inherited cases reuse compact contracts and setup helpers. **They are executed**, not skipped; the saving comes from lightweight local fixtures, not from suppressing PostgreSQL coverage.

Examples of volume: repository limit tests seed 51 rows; presence/queue tests simulate 20 transitions; the largest literal `range` found in the integration methods constructs **500 evidence-ID strings for one finding's rendering**, rather than ingesting 500 raw log records. This static observation is not an exact SQL-operation/event count for every loop. A few binary/output-size boundaries elsewhere in the suite use larger fixtures; none supplies a sustained throughput or latency benchmark.

The previous multi-pass audit initially exhausted its **192 MiB disposable PostgreSQL filesystem** when reusing one cluster. Later passes failed with DiskFull; those results remain preserved. Fresh clusters per pass resolved the measurement failure. That is a harness-capacity finding, not hundreds of demonstrated application flakes, and not a successful end-to-end disk-failure/recovery test.

## 5. End-to-end pipeline coverage

### The actual implemented graph

```text
Fixture journal text -- mock command runner --> collect_host + SSH parser
     --> canonical event storage --> DetectionEngine --> finding storage
                                                        [no alert handoff]

Fixture device/client models --> collector/monitor + PresenceTracker --> DeviceEvent
     |--> normalization + canonical storage --> DetectionEngine --> finding storage
     `--> synchronous test EventBus --> AlertEngine --> alert history
                                   --> recording/mock provider OR real queue/admission DB
                                                              --> explicit dispatcher
                                                                  --> fixture transport
```

[DetectionEngine.process](../../services/detection/engine.py#L17) evaluates real rules and saves findings, then returns created findings. [RuntimePersistence._detect](../../services/storage/runtime.py#L123) invokes it but does not forward the results to `AlertEngine`, notification intake or a durable notification job. [AlertEngine.attach/handle_event](../../services/alerting/engine.py#L110) subscribes to three **DeviceEvent** presence transitions, not detection findings.

This is a **verified current architectural limitation**, not merely a missing assertion and not a recommendation to silently add notification behavior during an audit. The intended finding-notification contract must be decided before that pipeline can be accepted.

[DetectionIngestionContract.test_detection_monitor_records_finding_and_sends_one_existing_alert](../../tests/test_detection.py#L693) genuinely verifies persisted findings and an existing presence alert with a fake collector/notifier. It even expects a baseline DHCP-derived finding **with no notification**. Later, a device event produces both a finding and a legacy alert. That is parallel behavior, not evidence of `finding → alert` causality.

### Boundaries exercised together

| Input / starting point | Boundaries exercised together | Missing boundary / implication |
|---|---|---|
| Synthetic OpenSSH journal JSON | Host collection adapter + real raw-record parser + canonical DB + real authentication rules + persisted findings, including replay | Genuine journal read, origin integrity, source process and detection-derived notification are absent. Records are realistic in shape, but hand-constructed with fixed identities/timestamps, not a representative source corpus. |
| Serialized canonical JSONL | CLI + actual file parsing/validation + persistence + all five default activity policies in [test_activity_cli_import_reaches_all_five_default_policies](../../tests/test_activity_detection.py#L275) | These are already-normalized event records, not original network/authentication logs. No source service or alert dispatch. |
| Router client models | Real ZTECollector merge/evidence handling + persistence + normalization/repositories | HTTP/authentication/firmware XML/JSON parser boundary is bypassed by mocked client methods. Separate client/parser tests do not compose that path with storage/detection. |
| Constructed presence events | Real event bus + alert engine + durable history/queue admission + recording/mock providers | No actual source/parser, and the bus is normally configured synchronously in these tests. Production asynchronous queueing/shutdown is not demonstrated by this path. |
| Existing queued job | Real dispatcher + real SQL claims/audit + mostly fake senders; selected tests compose real TelegramQueueSender with fake HTTP transport | No provider receipt or actual HTTPS exchange. The unpinned-sender test intentionally never calls the sender. The original subset lacked DiscordQueueSender-to-outbox composition; the later [additions](integration-quality-followup.md) close that fixture-composition gap for both senders. |
| PostgreSQL session | Real database service and server-side session/locking behavior | A running database alone does not make the whole SIEM test end-to-end. No deployed Sentinel process, actual source and actual notification endpoint are exercised together. |

The [OutboxDispatcher module](../../services/alerting/dispatch.py#L1) explicitly describes bounded dispatch **not registered as a runtime/background worker**. A persisted queue and passing `dispatch_one` tests do not prove automatic drain, startup recovery or shutdown flush in the deployed application.

The later seven additions strengthen raw parser → finding state, interrupted
watch persistence and actual sender/transport/dispatcher composition. Their
remaining outer source/HTTP replacements are explicit in the
[seven-case assessment](integration-reliability-observations/additive-test-assessment.csv).
They add no actual-service whole-SIEM end-to-end case.

**Complete actual-service end-to-end tests in the discovered 973-case suite: zero.** Separate owner-executed Milestone 3 lab evidence is useful, but is not an automated whole-pipeline service test, throughput certification or external-provider acceptance.

## 6. Assertion quality findings

### Strong assertions to retain

- Full immutable event/job/audit snapshots before and after replay, not only row counts: canonical replay, queue intake replay and admission/outbox snapshots.
- Atomic finding/evidence rollback and preservation of the first actor/reason under concurrent review.
- An independent database connection reading committed delivery-start state *during* a fake send.
- One winning claim/finding and exact evidence/actor consistency across concurrent independent connections.
- Unavailable versus hidden/missing scoped data, explicit drop counts, forbidden immediate-send fallback, and no secret diagnostics.

### Concrete weaknesses

| Finding | Source evidence and scope | Recommended improvement |
|---|---|---|
| “After flush” is not verified from durable state | [TestHostMonitor.test_cli_apply_interrupt_closes_real_owned_storage_after_flush](../../tests/test_host_monitor.py#L84) asserts CLI exit 0, storage closed and reported pending_count=0. Collection and KeyboardInterrupt are simulated; it never reopens the DB or compares the five events/findings. | Reopen the disposable DB; compare expected event IDs/payloads and finding evidence, then verify replay. The current assertions cannot distinguish a real flush from a hypothetical no-op ingestion call that lets the monitor clear pending. This is a source-derived counterexample, **not an executed mutation result**. |
| Idempotent initialization checks only final state | [TestSQLiteStorage.test_initialization_is_idempotent_and_close_is_safe](../../tests/test_storage.py#L75) ends with `is_initialized == False`; no seeded data/schema comparison across the second initialize. | Seed a record, compare schema/data after repeated initialize and reopen. Other migration tests supply stronger coverage, so this is an individual oracle weakness, not proof the entire suite misses migrations. |
| Unbounded worker wait / small oracle | [TestRuntimePersistence.test_shared_storage_supports_monitor_thread_writes](../../tests/test_runtime_persistence.py#L130) starts one thread, calls unbounded `join()`, then checks a non-None row. | Bounded wait, explicit worker-exception propagation, full payload/readback after reopen. It tests thread compatibility, not competing concurrent writers; its name does not claim the latter. |
| Broad exception assertion | [TestHostAdapters.test_command_runner_bounds_time_output_and_discards_diagnostics](../../tests/test_host_telemetry.py#L133) accepts `Exception` for four subprocess failures. | Require `SourceUnavailable` and its safe reason for output/diagnostic/exit failures, and `concurrent.futures.TimeoutError` for the future timeout; verify child cleanup. See the [accepted correction](integration-quality-followup.md). A wrong failure type can satisfy the present oracle. It is still a genuine subprocess integration test. |
| Entire target operation mocked | [DeliveryCommandsContract.test_delivery_commands_do_not_expose_driver_diagnostics_or_partial_rows](../../tests/test_delivery_commands.py#L91), [FindingsCommandContract.test_resolution_command_storage_failure_is_safe](../../tests/test_findings_commands.py#L154) | Retain safe-response checks as unit-level fault mapping. Pair with a small real repository error/recovery composition rather than running the same mock outcome under two initialized backends. |
| Finding plus alert interpreted as causal pipeline | [test_detection_monitor_records_finding_and_sends_one_existing_alert](../../tests/test_detection.py#L693) checks both but has no finding-to-notification handoff. | Describe its actual parallel paths; add an explicitly approved causal correlation test only when that feature exists. Current passing results coexist with the missing architectural handoff. |
| Misleading concurrency-limit oracle, adjacent unit test | [TestICMPScanner.test_concurrent_scan_limits](../../tests/test_icmp_scanner.py#L54) sleeps in fake pings but checks only 50 returned devices. **Not one of the 704 integration executions.** | Count in-flight calls with a lock/barrier and assert peak ≤10 plus actual overlap. Serial and excessive-parallel implementations are both compatible with its current count assertion. No mutation was executed to claim a measured survival result. |

All **419 integration method definitions contain a direct assertion or assertion-helper call** in AST screening; none was found to rely solely on successful return/no exception. That does not make every assertion sufficient. One broad `Exception` assertion site appears in this subset; the earlier whole-suite audit identified other broad sites in unit-classified provider tests.

**No integration test was identified as pretending to race while merely running two writes sequentially.** The reviewed races use thread pools/barriers or an explicit main-thread lock plus a worker connection. PostgreSQL overlap helpers observe blocked sessions. A barrier starts contenders; it does not guarantee every possible interleaving, and same-instance RLock tests do not prove independent-session database isolation. Keep the stronger independent-connection tests rather than replacing them with mock-call assertions.

No mutation testing was run. Empirical claims that a named mutant survives would require the owner's approval, an isolated source copy and a reviewed bounded run. The counterexamples above establish what the existing assertions do not observe, not mutation-score measurements.

## 7. Missing security and reliability scenarios

| Area | Existing coverage | Missing scenario / associated risk | Confidence limit |
|---|---|---|---|
| Process crash during ingestion | In-process exceptions, KeyboardInterrupt simulation, closed/reopened adapters, pending queue retries | Kill an owned ingestion process with unread/uncommitted/committed-but-not-evaluated evidence; reconcile accepted/rejected/dropped/durable records after restart. `HostMonitor.pending` is a Python dictionary, not a durable queue. | **Not established.** Tests do not prove no loss across process death. |
| Database outage/recovery | Real PostgreSQL session termination and reconnect; real constraint/DDL failures; transaction rollback; injected save/commit ambiguity | Whole disposable server unavailable/restarted, repeated connect failures, recovery catch-up and no duplicate notifications. Network partition/TLS/auth failures also absent from Unix-socket fixtures. | **Strong session/transaction evidence; limited operational-outage evidence.** |
| Event loss, duplication, ordering | Replay coalescing/conflicts, full payload/evidence preservation, late timestamps, scopes and stable pagination | Source checkpoint/cursor recovery, journal rotation/reboot, downtime longer than lookback, bursts beyond cap, and save→evaluate crash gap. Produced versus durable versus knowingly lost totals need reconciliation. | **Strong DB replay; no complete source-to-sink loss guarantee.** |
| Queue overflow/backpressure | Host pending-limit test accepts two of five, reports three drops; outbox admission capacity and bounded dispatch/query sizes | Slow downstream and sustained producer pressure through the asynchronous EventBus. Its ThreadPoolExecutor submission queue is not bounded by `max_workers`. Bound memory/shutdown/loss policy before promising backpressure. | **Bounded local pending/admission behavior tested; system-wide backpressure unproven.** |
| Detection false positives/negatives | Real rules at/below threshold; source/account/service/target isolation; duplicate traffic, late evidence and trusted/missing assets | Labelled benign/attack corpus with expected findings and false positives/negatives: routine admin failures, reconnect storms, DHCP/IP churn, NAT/IPv6, clock skew and window-edge/low-rate attacks. Fixed-window cross-boundary behavior needs an explicit expected policy. | **Rule mechanics tested; operational precision/recall not measured.** |
| Concurrent ingestion/races | Barriers, independent connections, one winner, real PostgreSQL blocked-session/timeout tests | More interleavings, process-level contenders and burst recovery after failure. Fixed-order repeats do not explore the schedule space. | **Meaningful bounded race coverage; not multi-process scale certification.** |
| Unauthorized access/privilege escalation | Allowlisted IDs, scope/actor binding, forbidden SQL before authorization, safe missing/out-of-scope output, immutable destinations | Real platform update/interaction identity → actual handler → database boundary; malformed/missing actor, spoofed platform fields and error recovery. No least-privilege DB role/authentication acceptance. There is no implemented REST API/dashboard to assess. | **Strong handler/repository policy checks; platform identity and infrastructure authorization not certified.** |
| Malformed/malicious logs | Canonical schema/JSON bounds, duplicate keys, invalid UTF-8, typed endpoint/metadata checks, invalid record isolation, secret-safe output | Raw source-format diversity, adversarial nested XML/JSON/Unicode/truncation, source-origin assumptions and parser failure→collector status→storage behavior together. | **Useful curated negatives; no systematic parser property/fuzz campaign.** |
| Sustained throughput | Small batches, caps and bounded queries; separate earlier 256-record acceptance fixture | A defined events/s/loss/RSS budget, slow consumer, long backlog and soak under reviewed Pi limits. | **Not measured.** Audit test runtime is not ingestion throughput. |
| End-to-end latency | Timestamp windows and exact synthetic retry/cooldown boundaries | Wall-clock source observation→durable finding→approved alert→delivered receipt, including queue residence and restart. | **Not measured.** Virtual clocks and direct calls cannot supply p95 service latency. |
| Durable recovery/forensic evidence | Immutable first evidence, transaction state/audits and reopen tests | Fsync-enabled DB crash/restore, read-only/ENOSPC/corruption/backup recovery on disposable resources; accepted loss budget and evidence completeness after recovery. | **Logical integrity demonstrated under fixture assumptions; power-loss/backup guarantees absent.** |

Source anchors: [HostMonitor](../../services/telemetry/monitor.py), [EventBus](../../services/discovery/event_bus.py), [host collection limits/lookback](../../services/telemetry/host.py#L165), [RuntimePersistence](../../services/storage/runtime.py), [PostgreSQL transactions](../../services/storage/postgres.py), [outbox dispatch](../../services/alerting/dispatch.py).

A capped export with no matching records is incomplete evidence, not proof that firewall/authentication events are absent. Counter snapshots do not become individual connection or firewall-decision events. The suite correctly tests that counter events do not produce flow/denial findings; preserve that negative test.

## 8. Prioritized improvement recommendations

1. **P1 — define and expose the actual SIEM notification boundary.** Document findings versus presence alerts and explicit dispatch versus automatic worker operation. Do not declare detection-to-alert acceptance while the handoff is absent. Agree on scope before adding behavior.
2. **P1 — strengthen the existing shutdown/flush oracle and bound thread waits.** Check reopened durable evidence and propagate worker exceptions. These changes buy more confidence than adding another count-only test.
3. **P1 — add small composition tests at missing boundaries.** Real raw parser→repositories→rule evidence, real sender/dispatcher wiring and actual SDK identity/handler construction, with only the outer service boundary replaced.
4. **P1 — establish crash/loss and labelled-detection acceptance contracts.** Decide loss accounting, replay/backfill and fixed-window semantics; define expected outcomes for benign as well as attack records.
5. **P2 — keep both database backends and the real contention/rollback tests.** SQLite cannot replace PostgreSQL lock, DDL, translation and reconnect coverage. Retain deterministic failure injection alongside a few real-service failure tests.
6. **P2 — reclassify the eight unit-focused and two mocked-error methods; detach incidental DB setup from ten real command-guard compositions.** Retain every security scenario and actual parser/service interaction. Keep a real backend composition check where setup or readback contributes to the invariant. Do not mechanically delete tests labelled partial.
7. **P2 — use separate, explicitly bounded operational validation.** Fsync-enabled restart/backup/restore, process failures and latency/load require a separate resource review. No CI change is made by this report.

The 34 narrow guard executions (14 unit-focused and 20 real command compositions) plus four mock-heavy cases account for only about **3.07 seconds of summed per-method medians**, much of it fixture work. Removing duplicates there is not a route to dramatically faster tests. Correctness and diagnosability are the priority.

## 9. Proposed additional tests with justification

These are **design proposals, not implemented tests or execution authorization**. Prefer about ten focused scenarios/table-driven tests, not hundreds of separately counted cases. Reuse existing helpers and make backend-specific assertions where the backend matters.

| Priority | Proposed scenario | Exact invariant / justification | Execution boundary |
|---|---|---|---|
| P1 | One mixed raw-journal golden path | Representative accepted/failed/invalid records → real host parser/normalizer → real repository → real AUTH rule; assert exact durable payloads, ignored/rejected counts, finding/evidence and replay. Extend existing host integration rather than duplicating its threshold cases. | Immutable sanitized fixture; real disposable DB; no live journal/SSH attempts. |
| P1 | Durable flush on interrupted host-watch | Extend the existing interrupt case: reopen, compare all expected event IDs/payloads and finding evidence; replay must not add rows. | Existing safe in-process fixture; no process kill needed for this first improvement. |
| P1 | Save→evaluate interruption | Seed/commit canonical evidence, interrupt before evaluation, restart the test-owned process and exercise the explicitly supported replay/backfill path; assert one eventual finding with unchanged original evidence. | Disposable process/database. Do not claim automatic recovery until it exists. |
| P1 | Owned-process crash and pending-loss accounting | Small deterministic batch; stop an owned child at a handshake point before/after commit; reconcile produced, persisted, rejected, acknowledged lost and pending/replayed events. | Separate reviewed subprocess fixture; never kill Sentinel or its production database. |
| P1 | Whole disposable PostgreSQL outage/recovery | Stop/restart only a labelled temporary DB while fixture ingestion runs; verify availability status, retained/backfilled evidence and no duplicate actions. This extends real session-kill tests, not replaces them. | Requires a reviewed disposable-service run; no execution performed here. |
| P1 | Real provider-adapter/dispatcher composition matrix | Use actual Telegram and Discord senders, actual response parsing/typed feedback and real outbox repositories; feed allowed success, malformed rejection, destination mismatch and ambiguous POST at the outer HTTP boundary. Assert complete job/attempt/rate state and no extra send. | Mock only outer transport/opener; no provider credentials/messages. Genuine TLS/server acceptance remains separate. |
| P1 | Labelled benign/attack corpus | One parameterized corpus runner per implemented rule family, checking expected positives **and** negatives, exact groups/evidence and justified time windows. Report corpus size/labels, not an unsupported real-world accuracy percentage. | Small immutable fixture corpus; no network generation. |
| P1 | Finding→notification causal contract | After the owner selects/implements the policy, one positive finding must cause exactly one correlated queued/sent alert; replay and a below-threshold control must cause none. | **Blocked on product/implementation contract**, not just missing test code. Do not implement it implicitly in an audit. |
| P2 | Real SDK/update identity composition | Construct real Discord SDK callbacks offline and feed representative Telegram updates into actual authorization/command/repository code; forbidden/malformed actors must not touch protected rows. | SDK construction/fixture requests only; no login/bot startup. |
| P2 | Bounded async overload plus latency/recovery budget | Slow test sink + paced producer, explicit queue/loss limit and elapsed source-to-finding timings; separately prove restart accounting. First define limits for the currently unbounded event-bus submission path. | **Load testing requires owner approval** and resource/time caps before execution. |
| P2 | Fsync-enabled DB restore/disk-fault scenario | Restore a disposable backup or restart after a controlled failure; compare acknowledged canonical evidence, findings and audits without inventing a remote-send outcome. | Separate storage/durability review and owner-approved resources; never shared/production DBs. |

Optional mutation review, **not run**: two or three isolated source-copy mutants could omit flush writes, omit a transaction/state update, or remove a grouping predicate and demonstrate which targeted tests catch them. Obtain approval before starting; preserve original source/tests and report actual outcomes rather than asserting survival from names alone.

## Appendix A — narrow guard and mock-heavy definitions

Each shared method below has both a SQLite and PostgreSQL runnable ID in the CSV unless it is one of the two single SQLite cases. Real command parser/handler/service compositions are labelled Real integration even when SQL is forbidden. Pure model/repository guards are labelled Misclassified. This appendix lists both so backend-setup redundancy is visible without calling all authorization checks unit tests. A mixed test with meaningful valid SQL reads/state comparisons remains real or partial integration outside this list.

| Class | Defining source | Exact method | Executions | Recommendation |
| --- | --- | --- | --- | --- |
| Misclassified | [tests/test_asset_identity_contract.py:21](../../tests/test_asset_identity_contract.py#L21) | `test_invalid_and_locally_administered_macs` | 1 | Guard/pure helper; retain as unit contract |
| Real integration | [tests/test_delivery_commands.py:43](../../tests/test_delivery_commands.py#L43) | `test_delivery_commands_authorization_scope_and_rate_precede_reads` | 2 | Real command composition; remove only incidental DB setup/duplication |
| Real integration | [tests/test_delivery_commands.py:56](../../tests/test_delivery_commands.py#L56) | `test_delivery_commands_reject_invalid_filters_and_cursors_before_sql` | 2 | Real command composition; remove only incidental DB setup/duplication |
| Mock-heavy | [tests/test_delivery_commands.py:91](../../tests/test_delivery_commands.py#L91) | `test_delivery_commands_do_not_expose_driver_diagnostics_or_partial_rows` | 2 | Mocked repository error mapping; retain, pair with actual adapter error/recovery |
| Mock-heavy | [tests/test_findings_commands.py:154](../../tests/test_findings_commands.py#L154) | `test_resolution_command_storage_failure_is_safe` | 2 | Mocked repository error mapping; retain, pair with actual adapter error/recovery |
| Real integration | [tests/test_findings_commands.py:164](../../tests/test_findings_commands.py#L164) | `test_resolution_command_requires_scope_and_obeys_rate_limit` | 2 | Real command composition; remove only incidental DB setup/duplication |
| Real integration | [tests/test_findings_commands.py:221](../../tests/test_findings_commands.py#L221) | `test_findings_command_authorization_and_invalid_options_precede_queries` | 2 | Real command composition; remove only incidental DB setup/duplication |
| Real integration | [tests/test_findings_commands.py:297](../../tests/test_findings_commands.py#L297) | `test_finding_detail_validates_ids_and_authorization_before_query` | 2 | Real command composition; remove only incidental DB setup/duplication |
| Real integration | [tests/test_findings_commands.py:391](../../tests/test_findings_commands.py#L391) | `test_findings_command_rejects_malformed_page_tokens_before_query` | 2 | Real command composition; remove only incidental DB setup/duplication |
| Real integration | [tests/test_incident_commands.py:62](../../tests/test_incident_commands.py#L62) | `test_incident_commands_authorization_scope_and_rate_limit_precede_storage` | 2 | Real command composition; remove only incidental DB setup/duplication |
| Real integration | [tests/test_incident_commands.py:76](../../tests/test_incident_commands.py#L76) | `test_incident_commands_invalid_input_precedes_database_queries` | 2 | Real command composition; remove only incidental DB setup/duplication |
| Misclassified | [tests/test_incidents.py:285](../../tests/test_incidents.py#L285) | `test_incident_invalid_limits_cursors_and_actors_fail_before_sql` | 2 | Guard/pure helper; retain as unit contract |
| Misclassified | [tests/test_outbox.py:290](../../tests/test_outbox.py#L290) | `test_outbox_invalid_limits_and_clock_values_fail_before_sql` | 2 | Guard/pure helper; retain as unit contract |
| Misclassified | [tests/test_outbox_inspection.py:72](../../tests/test_outbox_inspection.py#L72) | `test_outbox_inspection_rejects_wrong_cursor_domains_and_limits_before_sql` | 2 | Guard/pure helper; retain as unit contract |
| Real integration | [tests/test_outbox_inspection.py:140](../../tests/test_outbox_inspection.py#L140) | `test_outbox_commands_authorization_scope_and_rate_limit_precede_reads` | 2 | Real command composition; remove only incidental DB setup/duplication |
| Real integration | [tests/test_outbox_inspection.py:152](../../tests/test_outbox_inspection.py#L152) | `test_outbox_commands_invalid_options_and_swapped_cursors_precede_reads` | 2 | Real command composition; remove only incidental DB setup/duplication |
| Misclassified | [tests/test_queue_intake.py:147](../../tests/test_queue_intake.py#L147) | `test_queue_invalid_snapshot_or_clock_returns_safe_failure_without_database_access` | 2 | Guard/pure helper; retain as unit contract |
| Misclassified | [tests/test_security_event_repository.py:173](../../tests/test_security_event_repository.py#L173) | `test_invalid_query_input_is_rejected` | 2 | Guard/pure helper; retain as unit contract |
| Misclassified | [tests/test_security_event_repository.py:253](../../tests/test_security_event_repository.py#L253) | `test_retention_rejects_unsafe_inputs_before_opening_transaction` | 2 | Guard/pure helper; retain as unit contract |
| Misclassified | [tests/test_storage.py:135](../../tests/test_storage.py#L135) | `test_operations_before_initialize_fail_clearly` | 1 | Guard/pure helper; retain as unit contract |

## Appendix B — integration distribution by defining file

Inherited executions are attributed to their method's defining file. `tests/test_postgres_storage.py` therefore shows 47 own definitions/executions here, although its runnable class executes 332 cases. The CSV preserves the concrete runnable class and backend for every inherited execution.

| Defining source | Methods | Real | Partial | Mock-heavy | Misclassified | Executions |
| --- | --- | --- | --- | --- | --- | --- |
| [tests/test_activity_detection.py](../../tests/test_activity_detection.py) | 14 | 26 | 2 | 0 | 0 | 28 |
| [tests/test_admission.py](../../tests/test_admission.py) | 15 | 26 | 2 | 0 | 0 | 28 |
| [tests/test_alert_repository.py](../../tests/test_alert_repository.py) | 6 | 6 | 0 | 0 | 0 | 6 |
| [tests/test_asset_identity_contract.py](../../tests/test_asset_identity_contract.py) | 4 | 3 | 0 | 0 | 1 | 4 |
| [tests/test_asset_repository.py](../../tests/test_asset_repository.py) | 3 | 3 | 0 | 0 | 0 | 3 |
| [tests/test_asset_transactions.py](../../tests/test_asset_transactions.py) | 9 | 8 | 1 | 0 | 0 | 9 |
| [tests/test_collector_health.py](../../tests/test_collector_health.py) | 4 | 4 | 4 | 0 | 0 | 8 |
| [tests/test_deliveries.py](../../tests/test_deliveries.py) | 13 | 14 | 10 | 0 | 0 | 24 |
| [tests/test_delivery_commands.py](../../tests/test_delivery_commands.py) | 6 | 8 | 2 | 2 | 0 | 12 |
| [tests/test_detection.py](../../tests/test_detection.py) | 48 | 72 | 20 | 0 | 0 | 92 |
| [tests/test_device_event_repository.py](../../tests/test_device_event_repository.py) | 6 | 6 | 0 | 0 | 0 | 6 |
| [tests/test_device_repository.py](../../tests/test_device_repository.py) | 5 | 5 | 0 | 0 | 0 | 5 |
| [tests/test_discovery_events.py](../../tests/test_discovery_events.py) | 6 | 6 | 6 | 0 | 0 | 12 |
| [tests/test_dispatch_cadence.py](../../tests/test_dispatch_cadence.py) | 14 | 16 | 10 | 0 | 0 | 26 |
| [tests/test_event_pipeline.py](../../tests/test_event_pipeline.py) | 1 | 0 | 1 | 0 | 0 | 1 |
| [tests/test_finding_acknowledgements.py](../../tests/test_finding_acknowledgements.py) | 10 | 16 | 2 | 0 | 0 | 18 |
| [tests/test_findings_commands.py](../../tests/test_findings_commands.py) | 25 | 34 | 14 | 2 | 0 | 50 |
| [tests/test_history.py](../../tests/test_history.py) | 5 | 5 | 0 | 0 | 0 | 5 |
| [tests/test_host_monitor.py](../../tests/test_host_monitor.py) | 5 | 0 | 9 | 0 | 0 | 9 |
| [tests/test_host_telemetry.py](../../tests/test_host_telemetry.py) | 6 | 4 | 6 | 0 | 0 | 10 |
| [tests/test_incident_commands.py](../../tests/test_incident_commands.py) | 8 | 12 | 4 | 0 | 0 | 16 |
| [tests/test_incidents.py](../../tests/test_incidents.py) | 16 | 26 | 2 | 0 | 2 | 30 |
| [tests/test_inventory_acceptance.py](../../tests/test_inventory_acceptance.py) | 14 | 21 | 4 | 0 | 0 | 25 |
| [tests/test_outbox.py](../../tests/test_outbox.py) | 20 | 18 | 18 | 0 | 2 | 38 |
| [tests/test_outbox_inspection.py](../../tests/test_outbox_inspection.py) | 13 | 18 | 4 | 0 | 2 | 24 |
| [tests/test_postgres_storage.py](../../tests/test_postgres_storage.py) | 47 | 45 | 2 | 0 | 0 | 47 |
| [tests/test_presence_cooldown.py](../../tests/test_presence_cooldown.py) | 11 | 18 | 2 | 0 | 0 | 20 |
| [tests/test_queue_intake.py](../../tests/test_queue_intake.py) | 10 | 10 | 8 | 0 | 2 | 20 |
| [tests/test_refactor_regressions.py](../../tests/test_refactor_regressions.py) | 2 | 1 | 1 | 0 | 0 | 2 |
| [tests/test_remote_delivery.py](../../tests/test_remote_delivery.py) | 17 | 12 | 20 | 0 | 0 | 32 |
| [tests/test_router_events.py](../../tests/test_router_events.py) | 8 | 2 | 14 | 0 | 0 | 16 |
| [tests/test_runtime_persistence.py](../../tests/test_runtime_persistence.py) | 6 | 2 | 4 | 0 | 0 | 6 |
| [tests/test_security_event_ingestion.py](../../tests/test_security_event_ingestion.py) | 10 | 10 | 10 | 0 | 0 | 20 |
| [tests/test_security_event_repository.py](../../tests/test_security_event_repository.py) | 22 | 34 | 4 | 0 | 4 | 42 |
| [tests/test_storage.py](../../tests/test_storage.py) | 6 | 5 | 0 | 0 | 1 | 6 |
| [tests/test_telemetry_import.py](../../tests/test_telemetry_import.py) | 2 | 2 | 0 | 0 | 0 | 2 |
| [tests/test_vendor_lookup.py](../../tests/test_vendor_lookup.py) | 2 | 0 | 2 | 0 | 0 | 2 |
| **Total** | 419 | 498 | 188 | 4 | 14 | 704 |

## Audit artifacts and preservation

- [704-case component/dependency/database inventory](integration-test-quality-audit/integration-inventory.csv)
- [Classification counts and backend breakdown](integration-test-quality-audit/classification-summary.json)
- [Assertion screening and scope limitations](integration-test-quality-audit/assertion-screening.json)
- [Artifact interpretation](integration-test-quality-audit/README.md)
- [Checksums](integration-test-quality-audit/SHA256SUMS)

Private static-analysis evidence/helpers remain in `/home/melikecatto/sentinel-acceptance/integration-quality-audit-20261119.8ryedjoq`. Prior run evidence remains in `/home/melikecatto/sentinel-acceptance/test-suite-audit-20261119.mnd6azab/execution-review-r2`. Neither private source logs nor credentials are copied into the portable inventory.

The audit verified test hashes against the earlier audit and checked the prior four complete results/cleanups. Production/test code and CI remain unchanged; this report and its companion audit data are the only additions for this request. Existing earlier audit artifacts are preserved. No deployment, Git push, destructive test, mutation or load execution occurred.
