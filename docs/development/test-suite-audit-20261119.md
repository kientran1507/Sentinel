# Sentinel automated-test audit — 19 November 2026

Historical baseline: the counts and measurements below refer to the unchanged
973-case source. Later owner-validated additive tests, the separately approved
two-mutant comparison and unchanged-source reliability observations are recorded
in the [integration-quality follow-up](integration-quality-followup.md). They do
not retroactively change this baseline or its coverage percentage.

Audited source: `77c9f91f37a5a460d867970e668d99f0f61cecb5` on `codex/milestone-4-remote-delivery-20261119`. This is an audit of the current working source, not the older source baked into the accepted image. The accepted image supplied the Python interpreter and dependencies; the reviewed source copy was mounted read-only.

## Assessment

**Keep most of this suite.** Its strongest coverage is genuine database behavior: evidence identity, replay, scope isolation, transactional rollback, concurrent writers, audited finding/incident changes, and notification safety. The repeated SQLite/PostgreSQL contracts are useful portability checks, not 285 unnecessary copies.

The main opportunity is stronger assertions and a few consolidations, rather than deleting hundreds of tests. Important remaining risks are whole-process log loss/recovery, representative detection accuracy and false positives, bot/SDK lifecycle behavior, and operational capacity. High line coverage does not establish these properties.

No application code or tests were modified or deleted. No production configuration, credentials, running services or databases were used. Audit helpers and disposable fixtures are separate from the project.

## Scope and method

- Inventory all 56 `tests/test_*.py` files using Python AST; resolve inherited contract methods against the previously accepted runnable-test log. Every one of the 688 declared test methods maps to at least one of the 973 executed cases.
- Classify every execution by its defining component, test level and actual storage fixture. The CSV records its defining class/line, assertion forms and method-body patch calls. Manually review high-risk implementations, related tests, clone candidates, broad exceptions, and weak-assertion candidates. This is not formal proof of every assertion's effectiveness.
- Three full untraced runs measure method time including setup, teardown and cleanup. A fourth run traces application executable lines with Python's standard library, without installing anything. Newly created Python threads are traced; child-process source is not. No formal branch or mutation-coverage score was measured.
- Isolated ARM64 Pi fixture: existing pinned Sentinel and PostgreSQL images, network disabled, private Unix socket, at most two temporary containers using 640 MiB combined and 1 CPU combined. No real routers or Discord/Telegram connections. Fixture credentials and senders only.
- PostgreSQL uses temporary storage with `fsync=off` and `synchronous_commit=off`. Successful tests prove SQL/transaction behavior under this fixture; they do not certify power-loss durability.
- Risk tags are name-assisted, reviewed navigation aids. Unit/integration and component categories are mutually exclusive; security/reliability tags overlap. Counts are method executions, not individual `subTest` scenarios.

Pinned images:

```text
Sentinel:   sha256:0b84cc9f787891b18f6f7a4d00b9620975fad663c51ee0ac44ef1afcafa57010
PostgreSQL: sha256:d3e673e76d3f2cc80b80c2339e7325a5baccf26b0ddba6688e82e508e153ad6a
```

## Current distribution

| Primary component | Executions | Unit | Integration |
| --- | --- | --- | --- |
| Alerting pipeline/providers | 42 | 21 | 21 |
| Alerting: delivery/outbox/policy | 159 | 23 | 136 |
| Alerting: remote HTTP | 44 | 12 | 32 |
| Canonical event models | 14 | 14 | 0 |
| Collector reliability/host telemetry | 57 | 30 | 27 |
| Detection: activity/authentication/network | 31 | 3 | 28 |
| Detection: findings and rules | 103 | 11 | 92 |
| Discovery/presence | 52 | 52 | 0 |
| Incidents/acknowledgement | 57 | 9 | 48 |
| Ingestion/normalization | 65 | 15 | 50 |
| Inventory/asset identity | 48 | 5 | 43 |
| Logging/privacy | 16 | 16 | 0 |
| Operator commands/access/rendering | 123 | 21 | 102 |
| Packaging/compatibility | 6 | 4 | 2 |
| Router protocol/parsing | 20 | 20 | 0 |
| Runtime/CLI/persistence wiring | 15 | 9 | 6 |
| Storage: backend/configuration | 57 | 4 | 53 |
| Storage: canonical events/retention | 42 | 0 | 42 |
| Storage: legacy history | 22 | 0 | 22 |
| **Total** | 973 | 269 | 704 |

| Classification | Count | Meaning |
| --- | --- | --- |
| Unit | 269 | Isolated logic/boundary cases; may use local file fixtures and mocked external dependencies |
| Integration | 704 | 370 SQLite + 332 PostgreSQL + 1 real in-memory pipeline + 1 real subprocess bounds test |
| End-to-end | 0 | No full deployed-system/external-platform path in automatic discovery |
| Security (overlapping tag) | 236 | Authorization, isolation, input rejection, privacy and related name-assisted cases |
| Performance | 0 | No defined sustained throughput/latency/RSS benchmark |

Of the 973 executions, **688 are distinct method definitions** and **285 are additional inherited backend-contract executions**. PostgreSQL runs 332 cases: 285 inherited and 47 defined in its own test class. Backend-independent tests and SQLite-specific migration/setup checks explain why backend totals are not equal.

Security-related navigation tags identify 236 executions; reliability tags identify 261. Another 66 names concern bounded work, batches or limits; these are not sustained performance tests. Authentication behavior is covered within SSH parsing, authentication detection rules, router login, and remote-command authorization. There is no implemented Sentinel REST API or dashboard to classify: [API status](../api/endpoints.md) explicitly says neither an HTTP server nor an API authentication contract exists. Zero API/dashboard tests is consistent with current scope.

**End-to-end: zero full external-system tests in the discovered suite. Performance: zero sustained-load/benchmark tests.** The real in-memory presence→event bus→alert→recording-provider pipeline is integration coverage; so are real SQLite/PostgreSQL tests. Neither is live end-to-end coverage of router collection, deployed service, database, and external notification platform together.

Three `scripts/test_*.py` files are live diagnostic utilities outside this 973-case suite. They can perform DNS/router operations or run monitoring; they should remain excluded from unattended offline discovery. Separate Milestone 3 live SSH/TCP/gateway and bounded fault/load evidence exists in acceptance directories. It is valuable owner-executed evidence, but is not part of these automated tests, and does not establish whole-LAN, kernel-firewall or sustained-load coverage.

The [complete inventory](test-suite-audit-20261119/test-inventory.csv) assigns every case to a component and level. The appendix below shows all 56 defining files.

## Measured execution, repeatability and coverage

| Fresh fixture pass | Passed / run | Errors / failures / skips | Suite seconds | Child wall seconds |
| --- | --- | --- | --- | --- |
| baseline-1 | 973 / 973 | 0 / 0 / 0 | 75.791 | 76.905 |
| baseline-2 | 973 / 973 | 0 / 0 / 0 | 75.503 | 76.616 |
| baseline-3 | 973 / 973 | 0 / 0 / 0 | 76.002 | 77.158 |
| line-coverage | 973 / 973 | 0 / 0 / 0 | 83.723 | 85.760 |

All **3,892 corrected executions** passed with zero skips; all four guarded cleanups passed. The three normal suite runs span **75.50–76.00 seconds**, median **75.79 seconds**. Child wall times additionally include interpreter/outer measurement overhead; neither column includes Docker/database startup and cleanup. No case changed pass/fail outcome in these three fixed-order normal runs or in the trace run. This is observed repeatability, **not proof of no flakes**, no shuffled-order guarantee, and not a performance certification.

Summing per-method medians gives approximately **60.40s PostgreSQL (84.9% of that sum), 6.00s SQLite and 4.75s no-database cases**. These sums need not equal a full-run median. The two containers were limited to 0.5 CPU each.

### Measurement-fixture failure preserved

The original audit reused one 192 MiB PostgreSQL temporary filesystem across four Python processes. Its first pass passed all 973 tests; later passes had 88, 148 and 151 errors respectively. **Every error block contained `psycopg.errors.DiskFull: ... No space left on device` during fixture/storage initialization.** These are recorded fixture-capacity failures, not evidence that those hundreds of test cases are flaky. The exact catalog-growth mechanism was not separately profiled.

The corrected measurement creates and cleans up a fresh database fixture for each pass, with unchanged tests, images and resource limits. Original results remain intact. A CI harness must distinguish a failed fixture from application failures and avoid reusing an undersized cluster indefinitely. Neither this incidental disk-full event nor initialization errors constitute an application log-loss/recovery acceptance test.

| Slowest case (top eight) | Median s | Min–max s | Assessment |
| --- | --- | --- | --- |
| `test_logging_config.TestJSONLogFormatter.test_message_is_bounded_after_redaction_and_record_remains_unchanged` | 1.477 | 1.427–1.480 | Retain; long-input privacy check |
| `test_zte_h3601p_client.TestZTEH3601PClient.test_rsa_pkcs1v15_password_transformation` | 0.586 | 0.291–0.606 | Retain; crypto timing variable |
| `test_postgres_storage.TestPostgreSQLStorage.test_acknowledgement_and_resolution_are_independent_in_either_order` | 0.334 | 0.318–0.344 | Retain real database contract |
| `test_zte_h3601p_client.TestZTEH3601PClient.test_session_expired_response` | 0.306 | 0.304–0.318 | Retain; review fixture/request waits |
| `test_postgres_storage.TestPostgreSQLStorage.test_queue_pipeline_preserves_twenty_transitions_and_only_admits_first_pair_per_destination` | 0.303 | 0.299–0.325 | Retain real database contract |
| `test_postgres_storage.TestPostgreSQLStorage.test_finding_detail_rendering_bounds_long_metadata_and_evidence` | 0.292 | 0.264–0.312 | Retain real database contract |
| `test_postgres_storage.TestPostgreSQLStorage.test_inventory_failure_does_not_skip_router_history` | 0.269 | 0.140–0.292 | Retain real database contract |
| `test_postgres_storage.TestPostgreSQLStorage.test_raw_merged_and_resolver_history_preserve_discovery_output` | 0.265 | 0.259–0.304 | Retain real database contract |

No single case took more than 1.5 seconds in the three normal runs. The RSA transform varies approximately 0.29–0.61s. Several SQLite cases fluctuate by tens of milliseconds, consistent with resource scheduling noise but not separately diagnosed. None changed outcome. Unbounded thread joins and fixed concurrency wait budgets remain hang/flake risks despite passing here; prioritize deterministic synchronization and suite timeouts over labelling these tests flaky without evidence.

Method timings include per-test database schema creation/migration/removal. They therefore measure test cost, not production query latency. The full pass also includes imports/discovery and runner overhead. The long-message redaction test and cryptographic password-transform test are meaningful security checks despite being relatively slow; retain them. Investigate database fixture startup/migration cost before deleting backend coverage to save seconds. Do not replace real database transactions with mocks to improve a headline runtime.

| Measured source scope | Covered / executable lines | Line coverage |
| --- | --- | --- |
| all services/scripts | 8150 / 9665 | 84.32% |
| application excluding manual diagnostics | 8150 / 8994 | 90.62% |
| services only | 7744 / 8455 | 91.59% |

The raw denominator includes 671 executable lines in the three deliberately unexecuted live diagnostic scripts. Both raw and application-only percentages are shown to make that exclusion explicit. Coverage uses the stdlib executable-line denominator, excludes docstrings/optimized-out lines, and is not directly interchangeable with every coverage.py configuration. Abstract methods, optional dependency paths and `if __name__ == '__main__'` entry paths can appear as misses. All per-file missing line numbers are in [line-coverage.csv](test-suite-audit-20261119/line-coverage.csv).

### Critical uncovered paths to prioritize

| File | File line coverage | Selected missed lines | Behavior to verify |
| --- | --- | --- | --- |
| [services/alerting/remote.py](../../services/alerting/remote.py#L105) | 93.9% | 105, 123, 138, 139, 140, 141, 142, 143, 144, 145 | Malformed Discord exhausted-budget headers; invalid Telegram rejection bodies; HTTP-200 Telegram ok=false migration/rejection/unclassified responses. Assert conservative typed outcome, durable wait/block and no unintended resend. |
| [services/commands/telegram_bot.py](../../services/commands/telegram_bot.py#L35) | 75.0% | 35, 36, 38, 67, 68, 69, 70, 71, 74, 75, 76, 77, 78, 79, 84, 85, 86 | API/JSON error handling and actual start/poll/recover/stop timeout paths. Exercise with bounded fixture transport and controlled threads; no provider connections. |
| [services/commands/discord_bot.py](../../services/commands/discord_bot.py#L209) | 73.7% | 209, 210, 211, 212, 213, 215, 217, 218, 219, 220, 221, 224, 225, 226, 227, 228, 229, 230, 231, 232, 233 | Dependency-unavailable, SDK runtime failure and shutdown/timeout branches. Real SDK construction plus fake run/close operations can cover compatibility without login. |
| [services/discovery/zte_h3601p_client.py](../../services/discovery/zte_h3601p_client.py#L245) | 66.0% | 245, 246, 249, 250, 253, 255, 256, 258, 264, 265, 266, 267, 269, 270, 272, 645, 646, 647, 648, 649, 650, 651, 652, 653, 655, 656 | Retry/permanent HTTP failures and exhausted reauthentication. Assert bounded request count, safe diagnostics and honest collector failure rather than fabricated empty success. |
| [services/discovery/zte_h3601p_parser.py](../../services/discovery/zte_h3601p_parser.py#L78) | 80.7% | 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 222, 223, 224, 225, 226, 227, 230 | Alternate/flattened XML and topology JSON shape handling. Add representative malformed, empty and alternate firmware payloads with exact normalized records/rejection expectations. |
| [services/discovery/hostname_resolver.py](../../services/discovery/hostname_resolver.py#L170) | 77.5% | 170, 171, 172, 173, 174, 175, 176, 177, 180, 181, 182, 183 | Optional DNS/mDNS/fallback error paths remain incomplete. Verify no false asset identity, bounded timeout and cleanup with malformed/failed fixture replies. |
| [scripts/sentinel.py](../../scripts/sentinel.py#L67) | 86.8% | 67, 68, 74, 75, 78, 79, 406, 407, 408, 409, 410, 411, 412, 413, 414, 415, 416, 417, 418, 420, 421, 422, 423, 424, 426, 427 | Real runtime start/stop and refresh_registry path are mostly unexecuted. Compose fixture collectors, real temporary storage and fake bot transport; assert final state and errors through lifecycle. |

Examples of strong execution coverage: canonical-event storage 140/140 executable lines, detection engine 31/31, detection models 169/169, and activity rules 140/141. These are execution measurements, not proof of complete scenario coverage or detection accuracy.

These are source-reviewed paths with unexecuted lines, not measured branch coverage. A line can be covered while one boolean alternative is untested; multiple statements on a single line further weaken line-level precision. The high coverage of detection models/rules does **not** measure precision or recall on real logs.

## Test-quality findings and recommendations

Priorities: **P1** improves security/reliability confidence; **P2** improves diagnosis or maintainability. These are proposals only.

| Priority / action | Concrete evidence | Why and recommended change |
|---|---|---|
| P1 — rewrite | [ICMP concurrency test](../../tests/test_icmp_scanner.py#L54), `test_concurrent_scan_limits` | It configures concurrency 10 and sleeps in 50 fake pings, but only asserts that 50 devices were returned. Serial execution and excessive parallelism could both pass. Count simultaneous fake calls with a lock/barrier; assert peak ≤10 and actual overlap, bounded completion, and exception propagation. Avoid fragile wall-clock speed assertions. |
| P1 — strengthen | [Host subprocess bounds](../../tests/test_host_telemetry.py#L133) | `assertRaises(Exception)` can accept the wrong failure. Assert `SourceUnavailable` plus the safe reason for output/stderr/exit failures, and `concurrent.futures.TimeoutError` for the future timeout; verify the child is reaped. The later [follow-up](integration-quality-followup.md) validates this distinction. This already executes genuine local subprocesses, so retain it as integration coverage. |
| P1 — strengthen | [Router login](../../tests/test_zte_h3601p_client.py#L312) and [expired-session flow](../../tests/test_zte_h3601p_client.py#L434) | Login only asserts success/internal authenticated state; a long expired-session fixture only checks one returned client. Assert observable request method/order, bounded reauthentication attempts, rotated session/token usage and no credential diagnostics. Keep protocol fixtures; they isolate a necessary external boundary. |
| P1 — rewrite/split | [Discord registration](../../tests/test_commands.py#L59) | One 143-line method builds a fake SDK and patches seven objects/calls in its body. It checks useful intents, callbacks and quoting, but fake decorators/tree cannot establish actual SDK signature compatibility or lifecycle. Split registration, synchronization and forwarding scenarios; add offline real-SDK construction with no login/network. Keep authorization assertions. |
| P1 — strengthen | [Monitor thread persistence](../../tests/test_runtime_persistence.py#L130) | An unbounded `join()` can hang validation. A non-None row alone is weak. Bound the wait, fail if the thread lives, surface worker exceptions, compare the persisted record, and verify after reopening. |
| P1 — extend | [Command rate limit](../../tests/test_commands.py#L54) | Only true/false outcomes are checked. Add a fake monotonic clock for exact expiry and separate users/platforms; assert the denial reason and no protected operation on denial. Retain existing allowlist and scope tests. |
| P1 — extend | [Legacy Discord error-body tests](../../tests/test_event_pipeline.py#L153) | Existing checks keep webhook secrets out when secrets are in the URL, but the legacy provider deliberately includes a bounded response body. Add canary secrets inside arbitrary body text and verify returned exceptions/logs according to the intended policy. Existing tests do not establish that every provider body is safe. This is a test/privacy-contract gap, not a confirmed live credential disclosure. |
| P2 — consolidate + strengthen | [Discord transport wrappers](../../tests/test_event_pipeline.py#L183) | Connection-error and timeout methods have identical bodies but different fault decorators. Table-drive both inputs and assert `NotificationError`, preserving both scenarios. Do not delete one fault because the bodies match. |
| P2 — consolidate | [Telegram wrappers/matrix](../../tests/test_event_pipeline.py#L239) | The richer transport-error matrix already checks URL/secret redaction for `URLError`, `TimeoutError`, `OSError`, exact safe text and typed error. Fold the two narrow timeout/connection wrapper methods into that matrix. They are the clearest two removal candidates after input equivalence is checked. |
| P2 — strengthen | [Other broad exception checks](../../tests/test_event_pipeline.py#L205) | API rejection and missing provider configuration should require `NotificationError`; unrelated exceptions should fail the test. Eight broad assertions occur across seven methods in total, including the host-runner case above. |
| P2 — replace/remove candidate | [Storage abstraction](../../tests/test_storage.py#L172) | `test_application_can_depend_on_storage_abstraction` manipulates only its own `FakeStorage` and confirms flags/type annotation, rather than an application consuming the abstraction. Replace with a real consumer contract, or remove if existing real-backend/consumer tests cover that contract. Do not remove actual backend configuration tests. |
| P2 — strengthen | [Repeated initialize/close](../../tests/test_storage.py#L75) | A final initialized flag alone does not prove data/schema preservation. Seed data, initialize again, close/reopen, compare data and migration version. Existing richer migration tests remain valuable. |
| P2 — share source only | Four SQLite/PostgreSQL migration-body clone pairs in admission, dispatch cadence, presence cooldown and remote delivery | Extract common assertions into existing contract helpers if useful. Retain executions against both engines: locks, DDL rollback, uniqueness and connection semantics differ. |

AST screening found **no test method without a direct assertion** and no direct `assertEqual(x, x)`/`assertIs(x, x)` candidates. This does not prove meaningful assertions. There are 23 expanded cases (18 distinct methods) using only boolean/None/type checks. Most are valid negative contracts—for example, out-of-scope acknowledgement must look absent, or failed reverse DNS must return None. Retain those fail-closed checks; do not delete them based on assertion-count heuristics.

There are six exact method-body clone pairs: four cross-backend migration pairs and two transport-error pairs. Decorators are excluded from body comparison; the transport decorators deliberately inject different failures. Near-duplicate intent was reviewed around these candidates, not exhaustively proven through semantic equivalence. Of 688 methods, 204 contain at least one patch call in their body; decorator/helper patches are additional and are not counted by that metric. Mock count alone is not a quality score.

**Keep mocks at external boundaries:** router HTTP, DNS/ARP/ICMP, clocks, notification transports, and deliberately injected faults. Keep real repositories/transactions in integration tests. Mocking a sender prevents unwanted messages; mocking the entire SDK or storage engine cannot prove that SDK's behavior or database's concurrency guarantees.

## Critical coverage gaps and what already exists

| Area | Useful existing evidence to retain | Remaining test or acceptance requirement |
|---|---|---|
| Log loss / backpressure | Host monitor retries unaccepted pending events, partial batches, initialization recovery and explicit bounded-queue drop counts. Source failures do not stop healthy sources. | Kill the process while events are pending; reconcile produced/accepted/rejected/dropped/replayed totals after restart. `HostMonitor.pending` is process-local; event-bus executor submission is not a durable queue. Automatic lossless delivery across process death is not currently established. Specify the contract before promising it. |
| Collection gaps | Host adapters report partial data at caps, rejected/ignored counts, disabled sources and unavailable commands. | Disposable journal rotation/reboot, downtime beyond lookback, and burst volume beyond the cap need explicit coverage/accounting. Reaching the 500-record cap without matches does not prove firewall/authentication events absent. Counter snapshots do not become individual firewall decisions. |
| Save→detect failure | Canonical event persistence, per-rule failure isolation, evidence/finding transactions and explicit replay tests exist. | Kill between durable save and evaluation; prove an explicit replay/backfill identifies the missed finding exactly once. There is no certified durable automatic evaluation cursor. Canonical-event persistence and automatic eventual detection are different guarantees. |
| Malformed / hostile input | Schema/type validation, duplicate JSON keys, wrong scope, input byte/record caps, UTF-8 failure, invalid records not blocking later ones, identity conflicts and bounded command output. | Add deterministic property/fuzz corpora for deeply nested/oversized JSON/XML, unusual Unicode, numeric edge cases, log-format variants, evidence spoofing and truncation. Require no crash, bounded resources, honest rejected counts, no partial unauthorized writes and secret-safe errors. Existing malformed-input coverage is substantial, not absent. |
| Detection accuracy / false positives | All five activity-rule threshold/deduplication paths (usually with a lowered configured threshold, plus default-configuration checks); account/service/target/sensor isolation; repeated same-port controls; timestamp/window/restart and trusted/missing-asset policies. | A held-out labelled benign/attack corpus with expected findings, evidence and timing for every implemented rule. Include ordinary reconnects/admin errors, DHCP/IP churn, shared/NAT sources, IPv6, clock skew, low-and-slow traffic and threshold/window edges. Report false positives and false negatives with corpus denominators; unit coverage is not operational detection accuracy. |
| Unauthorized access | Remote-command allowlists, pre-read authorization/rate checks, scope isolation, indistinguishable missing/out-of-scope results, actor audit and immutable destinations are tested. | Real SDK message→authenticated identity→handler construction and malformed update failure/recovery are underrepresented. Add forged/missing actor/platform and malformed provider-update sequences with assertions that no protected repository operation occurs. Future API/dashboard authorization tests belong with those future implementations. |
| Database and component failure | Real SQLite/PostgreSQL concurrency and rollback, killed DB session recovery, retry/commit ambiguity, storage failure isolation, source failure, queue overflow and uncertain sends. | Add controlled process crash, read-only/ENOSPC/corruption scenarios, restore from backup and fsync-enabled PostgreSQL restart on disposable resources. Verify recovery totals/evidence and no duplicate notifications. Current tmpfs/fsync-disabled fixtures cannot certify disk/power-loss recovery. |
| Notification reliability | Retry budgets, overlapping workers/claims, uncertain POSTs not resent, rate-limit persistence, remote identity alias protection, queue-only routing, per-device first offline/recovery pair and 10-minute repeat limits. | Production-style worker lifecycle/recovery and actual provider permission/TLS/credential rotation acceptance remain separate gates. The current runtime does not start a finished automatic outbox dispatcher; test the implemented explicit dispatch functions now and add lifecycle tests when that integration exists. |
| Capacity / sustained performance | Bounded imports, queries, batches, output and a separate previously recorded 256-event fixture. | No sustained ingest-rate target, p95 ingest-to-finding latency, RSS plateau, slow-consumer backpressure, long soak or durable recovery under load in this suite. Define Pi resource/latency/loss budgets; use disposable fixture collectors and paced loads. Timing 973 tests is not a SIEM throughput benchmark. |

Sources for these limits include [HostMonitor](../../services/telemetry/monitor.py), [EventBus](../../services/discovery/event_bus.py), [runtime persistence](../../services/storage/runtime.py), [host collection](../../services/telemetry/host.py), [import bounds](../../services/events/importing.py), [activity contracts](../../tests/test_activity_detection.py), [detection contracts](../../tests/test_detection.py), [monitor contracts](../../tests/test_host_monitor.py), and [remote/outbox contracts](../../tests/test_remote_delivery.py).

## Proposed validation tiers

**Fast proposal: 349 cases — 269 unit and 80 integration.** The exact IDs are in [fast-suite.txt](test-suite-audit-20261119/fast-suite.txt). It retains all classified unit cases, the real in-memory/subprocess contracts, and selected real SQLite ingestion, canonical-event retention/replay, all activity rules, host recovery, runtime wiring, incident isolation/concurrency, outbox ambiguous-commit handling, remote identity/rate safety, and reconnect cooldown cases.

The selected methods total about **6.25 seconds** when summing their medians from the full suite. This fast selection has **not been run separately**; startup/discovery and changed fixture interactions are extra. A **10–15 second provisional budget** is reasonable to validate, not a measured guarantee. Add focused changed-component tests automatically/manually; an unchanging small list must not become an excuse to skip a new feature's regressions. The full suite already takes only about 76 seconds under these CPU limits, so running all of it for every change is also practical if that latency is acceptable.

| When | Suite | Purpose / limits |
|---|---|---|
| Every local code change | Proposed fast list plus focused tests for the files/behavior changed | Catch input/model/privacy/auth checks and a representative real SQLite security/recovery path quickly. The selection is a proposal; no test markers or CI behavior were changed. |
| Every merge/release candidate, and nightly | All 973 cases, both real backends, no unexpected skips | Preserve backend parity and every schema upgrade/rollback, concurrency, scope, evidence and notification safety contract. A change to SQL/schema/locking must run affected PostgreSQL tests before merge, even if its fast SQLite subset passes. |
| Nightly, proposed additions | Randomized order and repeated concurrency/clock-sensitive cases; bounded parser property corpora; compare line/branch reports once instrumentation is adopted | Find order dependence, hangs, input classes and condition alternatives. Three fixed-order passes are a small sample; do not advertise a flake-free suite. Keep a bounded timeout and record random seeds. |
| Scheduled weekly/release, proposed additions | Disposable fsync-enabled DB backup/restore/crash/disk-fault validation and defined sustained-load/soak targets | Address operational guarantees missing from ordinary unit/integration tests. Needs separate resource review and explicit limits; this audit did not run it. |
| Explicit owner-approved acceptance | Isolated platform/SDK and live source/provider checks | Actual identity, permissions, service lifecycle and message receipt. Retain real evidence without making unattended tests depend on production or real notifications. |

There is currently only `.github/workflows/.gitkeep`; no automated CI/scheduled workflow enforces these tiers. Add a workflow only after defining disposable database setup, test timeout, no-production safeguards, expected skips, artifact retention and a repeatable dependency environment. Start with measured per-module coverage and critical-path branch improvements, rather than a blanket 100% threshold.

Recommended order of work:

1. Correct misleading concurrency assertions and broad exceptions; bound thread waits. Preserve all negative/scope/replay contracts.
2. Fill the concrete uncovered remote-response, command lifecycle and router retry paths below; add offline actual-SDK construction.
3. Establish labelled detection/false-positive fixtures and explicit process-crash/loss accounting. Add backup/restore and durable recovery acceptance under reviewed limits.
4. Introduce the two validation tiers and evidence artifacts in CI. Consolidate the small duplicate wrappers/helpers afterward; do not trade reliability coverage for a smaller count.

## Appendix: all defining test files

Counts below attribute inherited executions to the file that defines their method, not the file importing the contract. Consequently `test_postgres_storage.py` shows 47 definitions/own executions here although its runnable class executes 332 cases in total. Every runnable case's actual class is preserved in the inventory CSV.

| Defining file | Distinct methods | Executions attributed here | Unit | Integration |
| --- | --- | --- | --- | --- |
| [test_activity_detection.py](../../tests/test_activity_detection.py) | 17 | 31 | 3 | 28 |
| [test_admission.py](../../tests/test_admission.py) | 15 | 28 | 0 | 28 |
| [test_admission_models.py](../../tests/test_admission_models.py) | 7 | 7 | 7 | 0 |
| [test_alert_repository.py](../../tests/test_alert_repository.py) | 6 | 6 | 0 | 6 |
| [test_arp_scanner.py](../../tests/test_arp_scanner.py) | 7 | 7 | 7 | 0 |
| [test_asset_identity_contract.py](../../tests/test_asset_identity_contract.py) | 4 | 4 | 0 | 4 |
| [test_asset_repository.py](../../tests/test_asset_repository.py) | 3 | 3 | 0 | 3 |
| [test_asset_transactions.py](../../tests/test_asset_transactions.py) | 10 | 10 | 1 | 9 |
| [test_collector_health.py](../../tests/test_collector_health.py) | 14 | 18 | 10 | 8 |
| [test_command_renderers.py](../../tests/test_command_renderers.py) | 6 | 6 | 6 | 0 |
| [test_commands.py](../../tests/test_commands.py) | 10 | 10 | 10 | 0 |
| [test_deliveries.py](../../tests/test_deliveries.py) | 13 | 24 | 0 | 24 |
| [test_delivery_commands.py](../../tests/test_delivery_commands.py) | 6 | 12 | 0 | 12 |
| [test_delivery_models.py](../../tests/test_delivery_models.py) | 4 | 4 | 4 | 0 |
| [test_detection.py](../../tests/test_detection.py) | 59 | 103 | 11 | 92 |
| [test_device_event_repository.py](../../tests/test_device_event_repository.py) | 6 | 6 | 0 | 6 |
| [test_device_repository.py](../../tests/test_device_repository.py) | 5 | 5 | 0 | 5 |
| [test_discovery_events.py](../../tests/test_discovery_events.py) | 11 | 17 | 5 | 12 |
| [test_dispatch_cadence.py](../../tests/test_dispatch_cadence.py) | 14 | 26 | 0 | 26 |
| [test_event_pipeline.py](../../tests/test_event_pipeline.py) | 22 | 22 | 21 | 1 |
| [test_finding_acknowledgement_model.py](../../tests/test_finding_acknowledgement_model.py) | 4 | 4 | 4 | 0 |
| [test_finding_acknowledgements.py](../../tests/test_finding_acknowledgements.py) | 10 | 18 | 0 | 18 |
| [test_findings_commands.py](../../tests/test_findings_commands.py) | 25 | 50 | 0 | 50 |
| [test_historical_commands.py](../../tests/test_historical_commands.py) | 5 | 5 | 5 | 0 |
| [test_history.py](../../tests/test_history.py) | 5 | 5 | 0 | 5 |
| [test_host_monitor.py](../../tests/test_host_monitor.py) | 14 | 18 | 9 | 9 |
| [test_host_telemetry.py](../../tests/test_host_telemetry.py) | 17 | 21 | 11 | 10 |
| [test_hostname_resolver.py](../../tests/test_hostname_resolver.py) | 20 | 20 | 20 | 0 |
| [test_icmp_scanner.py](../../tests/test_icmp_scanner.py) | 5 | 5 | 5 | 0 |
| [test_incident_commands.py](../../tests/test_incident_commands.py) | 8 | 16 | 0 | 16 |
| [test_incident_models.py](../../tests/test_incident_models.py) | 5 | 5 | 5 | 0 |
| [test_incidents.py](../../tests/test_incidents.py) | 16 | 30 | 0 | 30 |
| [test_inventory_acceptance.py](../../tests/test_inventory_acceptance.py) | 14 | 25 | 0 | 25 |
| [test_logging_config.py](../../tests/test_logging_config.py) | 16 | 16 | 16 | 0 |
| [test_orchestrator.py](../../tests/test_orchestrator.py) | 10 | 10 | 10 | 0 |
| [test_outbox.py](../../tests/test_outbox.py) | 20 | 38 | 0 | 38 |
| [test_outbox_inspection.py](../../tests/test_outbox_inspection.py) | 13 | 24 | 0 | 24 |
| [test_outbox_models.py](../../tests/test_outbox_models.py) | 8 | 8 | 8 | 0 |
| [test_postgres_storage.py](../../tests/test_postgres_storage.py) | 47 | 47 | 0 | 47 |
| [test_presence_cooldown.py](../../tests/test_presence_cooldown.py) | 11 | 20 | 0 | 20 |
| [test_queue_intake.py](../../tests/test_queue_intake.py) | 10 | 20 | 0 | 20 |
| [test_queued_models.py](../../tests/test_queued_models.py) | 4 | 4 | 4 | 0 |
| [test_refactor_regressions.py](../../tests/test_refactor_regressions.py) | 6 | 6 | 4 | 2 |
| [test_remote_adapters.py](../../tests/test_remote_adapters.py) | 12 | 12 | 12 | 0 |
| [test_remote_delivery.py](../../tests/test_remote_delivery.py) | 17 | 32 | 0 | 32 |
| [test_router_events.py](../../tests/test_router_events.py) | 12 | 20 | 4 | 16 |
| [test_runtime_persistence.py](../../tests/test_runtime_persistence.py) | 7 | 7 | 1 | 6 |
| [test_security_event_ingestion.py](../../tests/test_security_event_ingestion.py) | 10 | 20 | 0 | 20 |
| [test_security_event_repository.py](../../tests/test_security_event_repository.py) | 22 | 42 | 0 | 42 |
| [test_security_events.py](../../tests/test_security_events.py) | 14 | 14 | 14 | 0 |
| [test_sentinel_cli.py](../../tests/test_sentinel_cli.py) | 8 | 8 | 8 | 0 |
| [test_storage.py](../../tests/test_storage.py) | 10 | 10 | 4 | 6 |
| [test_telemetry_import.py](../../tests/test_telemetry_import.py) | 8 | 8 | 6 | 2 |
| [test_vendor_lookup.py](../../tests/test_vendor_lookup.py) | 6 | 6 | 4 | 2 |
| [test_zte_h3601p_client.py](../../tests/test_zte_h3601p_client.py) | 20 | 20 | 20 | 0 |
| [test_zte_monitor.py](../../tests/test_zte_monitor.py) | 10 | 10 | 10 | 0 |
| **Total** | 688 | 973 | 269 | 704 |

## Artifacts and preservation

Portable sanitized tables alongside this report:

- [Every runnable case and its classification](test-suite-audit-20261119/test-inventory.csv)
- [Per-case timing samples summarized](test-suite-audit-20261119/test-timings.csv)
- [Every application file's executable/missing lines](test-suite-audit-20261119/line-coverage.csv)
- [Proposed fast-suite IDs](test-suite-audit-20261119/fast-suite.txt)
- [Machine-readable audit metrics](test-suite-audit-20261119/audit-metrics.json)

Private full original/corrected measurement reports, logs, frozen source, manifests and instrumentation self-check remain under `/home/melikecatto/sentinel-acceptance/test-suite-audit-20261119.mnd6azab`. The original exhausted-fixture reports are retained. No private raw logs or credentials are copied into this report's companion tables.

Preservation verification: all **56 test files** match both their pre-audit SHA-256 values and Git commit `77c9f91`; all four frozen source copies also match that commit. All corrected reports have zero errors/failures/skips and successful guarded cleanup. Only this report and its sanitized companion tables are added to the repository. No test/source modifications, deletion, deployment or Git push were performed.
