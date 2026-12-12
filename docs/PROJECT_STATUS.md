# Project Status

Implementation review snapshot: 2026-11-10; bounded Pi acceptance closeout: 2026-11-17. This page records implementation and acceptance boundaries, not deployment certification or a fixed test count.

## Reconciled with main on 2026-12-12

The Milestone 4 line now includes `main` (PR #19), which had diverged from it at
`d2c3fe9`. That brings in `--activity-rule RULE=COUNT/SECONDS` overrides for
startup, import and host watching; `DetectionEngine.process(strict=True)` for
offline validation; the [local PostgreSQL lab](development/local-lab.md) with
outage, crash and offered-rate checks; and the
[labelled activity evaluator](development/labelled-activity-evaluation.md) and
[pilot preparation](development/activity-pilot-preparation.md). Where both lines
changed the same behavior, the Milestone 4 line wins: router TLS verification,
flag-based SIGTERM/SIGINT shutdown, the collector-only Compose scope and its
acceptance records. Main's two signal-handling tests were adapted to that
shutdown design. Milestone 4 acceptance numbers above predate this merge; the
merged tree needs its own Pi regression before rollout.

## Current development branch

The router reliability changes keep positive sightings during partial LAN/WLAN polls, report missing visibility
and suspend offline counting until a complete snapshot arrives. For HTTPS routers, startup and manual refresh now
verify the certificate by default. The optional `presence-cooldown` runtime mode limits repeated device messages
and preserves their history across restart. Security findings remain in the operator inbox.
The 990-case disposable regression passed with 333 PostgreSQL executions and zero skips. The notification scenario
recorded all twenty offline/recovery transitions and sent two fixture messages to each destination across a runtime
restart. SQLite backup and PostgreSQL dump/restore rehearsals recovered the synthetic inventory, finding, evidence,
incident timeline and pending job. The SQLite embedded-NUL grouping regression is backend-specific.
See [router trust](architecture/networking.md) and [notification configuration](monitoring/alerts.md#device-reconnect-notifications).

The deployment branch includes the Pi container entry point and mounted journal CLI
option used by the saved Compose file. The latest local package check started
`sentinel start` with a fixture configuration, verified a Discord-only destination
on restored SQLite and exited cleanly on SIGTERM. A missing Discord recipient pin
was rejected before any schema change. The final Pi rehearsal and all 1,012 regression cases passed, including 338 PostgreSQL executions. Milestone 4 development acceptance is complete. [Deployment baseline and intended settings](development/milestone-4-remote-delivery.md#deployment-baseline-check-on-26-november-2026)

## Milestone Position

Milestones 1 and 2 have completed implementation acceptance. Milestone 3 completed bounded detection-engine acceptance on 2026-11-17: all seven planned rule IDs, a registry, durable findings/evidence, configurable fixed windows, deduplication, and audited operator resolution. Genuine SSH and local TCP labs and the owner-approved equivalent user-space gateway policy passed, alongside isolated operational faults and replay. Current inputs include startup/discovery sightings, collector failures, and explicit canonical activity imports. Kernel firewall, LAN/IDS, sustained capacity and production outage certification remain outside this acceptance. [Pi results](development/milestone-3-pi-acceptance-20261117.md), [detection architecture](architecture/detection-engine.md)

The Milestone 1 checkpoint closed inventory/history gaps with PostgreSQL migration 2 and SQLite schema 6. Milestone 2 adds PostgreSQL migration 3 / SQLite schema 7 for an empty canonical table and indexes, without backfilling legacy history. Only disposable databases were upgraded; runtime/local data and environment configuration were not modified.

Milestone 3's foundation adds PostgreSQL migration 4 / SQLite schema 8 for finding evidence and lifecycle state. Further development adds PostgreSQL migration 5 / SQLite schema 9 for operator resolution audits. Development validation applies these upgrades to disposable databases. The rule catalog records implemented coverage and telemetry dependencies. [Rule catalog](monitoring/detection-rules.md)

## Implemented

Milestone 4 started on 2026-11-18 with [finding acknowledgement](development/milestone-4-acknowledgement.md): independent first-review audits, scoped authorized commands and additive PostgreSQL 6 / SQLite 10 development schemas. Four model tests, nine backend-focused SQLite checks and the owner accepted-image regression pass (455 passed, 189 PostgreSQL skips, zero errors/failures). PostgreSQL was initially skipped in the first-slice record; the cross-backend follow-up below closes that gate. This was the initial checkpoint. The final Pi acceptance is recorded above.

The [incident slice](development/milestone-4-incidents.md) adds operator-created
cases, finding links, notes, immutable audit timelines and scoped resolution.
Owner accepted-image unit/SQLite regression passed: 482 passed, 211 PostgreSQL
skips, zero errors/failures. PostgreSQL migration 7 / SQLite schema 11 remain
development-only. Durable notification dispatch/retries and automatic correlation policy
are still pending.

The [notification-history slice](development/milestone-4-delivery-history.md)
adds scoped per-provider send-attempt records and read-only paginated commands.
Unknown completion is distinct from provider success/failure; audit errors preserve
existing sending behavior. PostgreSQL 8 / SQLite 12 are development-only. Owner
accepted-image regression passed: 505 passed, 230 PostgreSQL skips, zero errors/
failures. Automatic runtime retries remain disabled; the follow-up below validates the new PostgreSQL contracts.

The [explicit outbox slice](development/milestone-4-outbox.md) adds frozen
message snapshots, scoped logical destinations, atomic claims/shared history
and at most three dispatch attempts. Generic transport errors and expired claims
stop as uncertain; no runtime worker, scheduler or live binding is activated.
Owner regression passed: 530 passed, 250 PostgreSQL skips, zero errors/failures.
PostgreSQL 9 / SQLite 13 remain development-only; production is unchanged.

The [notification admission slice](development/milestone-4-notification-policy.md)
adds pinned severity/capacity profiles and fixed-window destination/repeated-alert
budgets, serialized across independent writers. Accepted/rejected decisions survive
replay and restart; all public enqueue paths enforce them. Owner regression passed:
550 passed, 265 PostgreSQL skips, zero errors/failures. PostgreSQL 10 / SQLite 14
remain development-only. No runtime dispatch or provider throttling is activated.

The earlier [cross-backend acceptance](development/milestone-4-postgresql-validation.md)
passed all **819 tests**, including **267 PostgreSQL cases**, with no skips, errors
or failures. It found and fixed concurrent incident creation on the secondary
scoped case-key constraint. The separate Unix-socket PostgreSQL fixture cleaned
up successfully. Earlier per-slice skip counts are historical; runtime integration
and Milestone 4 rollout remain unfinished. Checkpoints are local-only by owner
request, and no production change was made.

The [queue inspection slice](development/milestone-4-outbox-inspection.md) adds
scoped read-only `/outbox`, `/outbox-job` and `/admissions` commands with bounded
metadata views and filtering. PostgreSQL 11 / SQLite 15 add pagination indexes
only. Its isolated cross-backend regression passed all **847 tests**,
including **280 PostgreSQL cases**, with no skips, errors or failures. Guarded
fixture cleanup passed. No dispatcher or production upgrade is activated.

The owner-selected [device reconnect cooldown](development/milestone-4-presence-cooldown.md)
adds an opt-in ten-minute rolling limit per device and offline/recovery transition,
with durable suppression decisions and preserved alert history. Other devices and
non-connection alerts keep their existing admission behavior. PostgreSQL 12 /
SQLite 16 add one lookup index. Its isolated regression passed all
**871 tests**, including **291 PostgreSQL cases**, with no skips, errors or
failures and successful cleanup. The running sender and production configuration
remain unchanged.

The [dispatch pacing slice](development/milestone-4-dispatch-cadence.md) adds
explicit persistent destination send intervals, atomic claim reservations and
one in-flight job per configured destination. PostgreSQL 13 / SQLite 17 add an
initially empty cadence table; no policy is enabled automatically. Its
isolated regression passed all **900 tests**, including **305 PostgreSQL cases**,
with no skips, errors or failures and successful cleanup. Shared-account provider
throttling, real binding/error classification and runtime activation remain
unfinished.

The [queue-only intake slice](development/milestone-4-queue-intake.md) adds
explicit programmatic runtime construction that admits alerts to logical
destinations without constructing immediate senders or falling back on failure.
Receipts describe admission rather than delivery. Its isolated
regression passed all **927 tests**, including **315 PostgreSQL cases**, with no
skips, errors or failures and successful cleanup. The full pipeline preserved
twenty events/alerts while admitting four jobs across two platform labels.
No schema migration, CLI activation or dispatch worker is added; production
remains unchanged.

The [remote delivery slice](development/milestone-4-remote-delivery.md) adds
explicit Discord/Telegram queue adapters with immutable recipient pins, metadata
verification, bounded HTTPS and durable shared cooldown/block groups. Provider
responses are simulated only. That slice's isolated regression passed all **973
tests**, including **332 PostgreSQL cases**, with no skips, errors or failures
and successful cleanup.
PostgreSQL 14 / SQLite 18 add empty tables without pinning old work. No live
credential lookup, provider probe, real message or production activation occurs.

The [integration-quality follow-up](development/integration-quality-followup.md)
adds six regressions without rewriting existing tests or production modules.
Its isolated accepted-image run passed **979 tests**, including the same
**332 PostgreSQL cases**, with zero skips/errors/failures and successful cleanup.
It strengthens durable shutdown/replay, real provider-adapter/transport/dispatcher
composition and subprocess cleanup. The [suite audit](development/test-suite-audit-20261119.md)
and [integration audit](development/integration-test-quality-audit.md) retain the
973-case baseline and its measured limits. Finding-to-notification forwarding,
an automatic dispatch worker and production activation remain unimplemented.

A nine-scenario [labelled SSH corpus](development/integration-quality-followup.md)
now checks raw-record parser-to-finding composition, malformed input, source/account
isolation, IPv6 normalization, default thresholds and full replay. Its isolated
regression passed **980 tests**, including **332 PostgreSQL cases**, with no
errors/failures/skips and successful cleanup. It explicitly records the fixed-window
boundary limitation and supplies no population accuracy or live-service guarantee.

The continuing [reliability review](development/integration-reliability-observations.md)
records malformed-input, transaction and admission limits plus positive historical
migration evidence. Owner execution confirmed the interruption gap on both actual
SQLite and PostgreSQL; that fix remains unapproved. The
[measured profiles](development/test-validation-profiles.md) passed 356 cases in
10.38 seconds and 648 in 16.57 seconds, with zero errors/failures/skips and
successful cleanup. These are single-run import-inclusive timings.

The owner-approved one-line per-record RecursionError parser fix and one new
regression passed locally and in the full **981-case** isolated run, including
**332 PostgreSQL cases**, with zero errors/failures/skips and successful cleanup. No original test, other production module,
CI or deployed runtime was changed. No source correction for the remaining
transaction, Unicode/grouping or admission-clock gaps is implied.

- Single Python runtime: ZTE H3601P collection, presence tracking, typed device events, alert rules, and Discord/Telegram notifications and commands.
- Separate ARP/ICMP discovery helper with optional hostname enrichment and persistence.
- SQL repositories for legacy device records, assets, address summaries, separate assignment intervals, observations, device events, and alerts.
- Remote `/devices` reads durable assets when available and overlays live state by MAC. Assets without a live match display `UNKNOWN`; startup does not restore presence counters.
- Historical `/events` and `/alert-history` queries. Live `/alerts` and `/status` remain process-local.
- Canonical discovery/hostname/DHCP/mesh evidence and transition history with strict replay/conflict and bounded filtering/cursors.
- ZTE lifecycle/error/recovery history and immutable local health snapshots; explicit scoped canonical-history maintenance defaults to dry run.
- Structured CLI JSON logs with bounded allowlisted context, credential redaction, omitted exception payloads, and safe log-sink failure handling. See [logging](monitoring/logging.md) for host integration and privacy limits.
- ASSET-001 v2 findings for associated startup DHCP/mesh, ARP/ICMP sightings, and presence discoveries whose current inventory identity is untrusted, and OPS-001 findings for repeated collector errors.
- NET-001/002 distinct-port/address detection, AUTH-001/002 per-account/service failure and distinct-source correlation, and NET-003 policy-labelled denial review. Explicit scoped JSONL import defaults to preflight preview and requires `--apply` for persistence. [Activity evidence](architecture/activity-evidence.md)
- Read-only one-shot SSH journald outcomes, interface statistics, and nftables/IPv4/IPv6 iptables counters. Missing/disabled sources report availability, protected export inputs support least-privilege deployment, and selected host history has a configurable 30-day preview/apply retention workflow. [Host telemetry](monitoring/host-telemetry.md)
- Explicit periodic `host-watch` preview/apply collection with per-source status, bounded process-local buffering, database recovery, partial-write retry, and graceful Ctrl+C/SIGTERM shutdown. Buffer drops and unsaved shutdown counts are reported. [Watch lifecycle](monitoring/host-telemetry.md#periodic-watching)
- Transactional finding/evidence writes, durable first-match deduplication, bounded queries, and an explicit open-to-resolved lifecycle with concurrent retry safety and scoped operator/reason audits.
- Bounded activity threshold/window overrides through startup, import, and host watching, including duplicate-policy rejection and policy preservation across database recovery.
- Preview-first controlled activity acceptance through `python -m scripts.validate_detection`, covering all five default activity policies, negative controls, evidence, and connection-restart replay. Explicit apply retains 57 synthetic records and five findings under a unique collector label.
- Scoped `/findings` and `/finding` through existing Discord/Telegram authorization and rate limits, with cursor paging, bounded current-event summaries, and retained/unavailable evidence references.

## Verification Boundaries

The configured runtime uses PostgreSQL. Historical inventory acceptance used a separate disposable database on that server. The latest Milestone 4 run instead used a fresh isolated PostgreSQL container with a private Unix socket, an isolated schema per test and guarded resource cleanup; it did not connect to production. Coverage includes initialization/upgrade rollback, atomic reconciliation, promotion, historical queries, independent connections, scoped replay, stale evidence, source provenance, command restart/failure behavior, and recovery after terminating only owned test sessions.

Normal PostgreSQL test discovery requires `SENTINEL_TEST_DATABASE_URL`; missing configuration skips those tests without falling back to runtime data. The checkpoint validation supplies a disposable database connection directly to the test module without changing environment values.

Full-suite validation on 2026-10-19 passed all 224 tests, including 33 PostgreSQL integration tests, with no skips. Source compilation and `git diff --check` passed. Disposable databases were removed afterward. Controlled session loss is not arbitrary network-partition or production restore certification.

Milestone 2 final acceptance on 2026-11-04 passed all 373 tests, including 83 PostgreSQL integration tests, with no skips. Coverage includes source provenance, replay/conflicts, health/lifecycle failures, unchanged presence/alerts, scoped retention and rollback, JSON/redaction, host-owned logging, and failed log sinks. Compilation, documentation links, and whitespace checks passed. The disposable PostgreSQL database was removed; protected configuration/local data were unchanged. External services were mocked; no live monitoring, runtime cleanup, migration of runtime data, or deployment was performed.

Milestone 3 continued validation on 2026-11-10 passed all 600 tests, including 172 PostgreSQL cases, with no skips. Coverage includes rule/finding validation, current trust, scope/source isolation, fixed-window counting, late evidence, timestamp bounds, independent finding writers, lifecycle races, replay/restart, rollback, backend upgrades, independent monitor-to-finding and existing presence-alert behavior, and authorized/scoped finding lists/details with bounded platform rendering. Latest watch cases cover periodic preview/apply, bounded buffering, partial writes, connection recovery, duplicate replay, owned-storage cleanup, and restored SIGTERM handlers. Host cases cover SSH accepted/failed/PAM parsing, hashed identifiers, read-only command bounds, unavailable sources, counter validation, protected exports, scoped retention, and host CLI-to-finding flow on both backends. Other cases cover all five activity rules, distinct-value SQL on both backends, account/service/policy separation, concurrent ingestion, datetime limits, scoped import preflight, bounded input, conflicts, partial failures, and CLI-to-finding flow. Existing cases cover startup/discovery findings, version-1 history preservation, MAC-less promotion, audit migration/rollback, concurrent operator resolution, authenticated attribution, required/bounded reasons, platform rendering, unsupported schema rejection, paging, retention, and scope-safe evidence inspection. The frozen foundation and command snapshots were independently validated from frozen Git source archives with 441/113 and 451/118 total/PostgreSQL test counts respectively. Disposable PostgreSQL and temporary SQLite data provided the validation boundary. Source compilation, documentation links, whitespace, and protected-file checks passed.


Source/package review on 2026-11-18 fixed service-package discovery, aligned the
Python minimum to 3.10, removed dead state/imports/ARP fallback code, and added
mocked Telegram error and ARP batching regressions. Offline wheel construction,
core imports outside the checkout, syntax/compilation, local documentation links
and retained acceptance manifests passed. Host discovery passed 108 tests with
29 dependency-related import errors and no assertion failures. Owner accepted-image
execution initially had one wrapper-induced default-path assertion failure, retained
as history. The revised run passed all 436 non-PostgreSQL tests: 610 entries,
174 PostgreSQL skips, zero failures/errors. Its single blocked bind is traced to
Scapy's import-time AF_NETLINK interface enumeration; the guard denied it before
OS execution. Unit/SQLite cleanup verification is closed. Live Scapy packet
operations and a fresh PostgreSQL integration pass are outside this result. The [final review](development/milestone-3-final-review-20261118.md)
records validation status and explains Milestone 2 versus Milestone 3. No source
changes were deployed to the running accepted image.

The 2026-11-10 behavior-preserving refactor consolidates device snapshot serialization, timestamp conversion, CLI construction, and scanner target expansion. It removes unused hostname wrappers and command shutdown state, simplifies registry updates and ZTE parsing, and reuses notification delivery code. Relative to the frozen telemetry snapshot, 18 production files contain 15 fewer function definitions and 129 fewer lines. Regression coverage includes legacy timestamps, Unicode snapshots, sparse registry updates, and scanner target handling. All 608 tests passed, including 174 PostgreSQL cases, with no skips. An additional 18-case comparison produced identical stored event and alert rows before and after the refactor. These changes remain outside the frozen November 11 and 12 commit batches.

Milestone 3 policy configuration validation on 2026-11-12 passed all 617 tests, including 177 PostgreSQL cases, with no skips. Coverage adds all five activity overrides through real CLI imports on both backends, default-policy preservation, invalid/duplicate argument rejection, startup wiring, and host policy retention across connection failure, replay, and restart. Temporary SQLite storage and a new disposable PostgreSQL database provided the validation boundary. The disposable database was removed afterward. Compilation, documentation links, and Git whitespace checks passed. This work remains beyond the separately frozen November 13 refactor batch. Live Pi gates remain open under the [acceptance procedure](development/milestone-3-acceptance.md#live-acceptance-procedure).

Controlled activity acceptance validation on 2026-11-12 passed all 627 tests, including 180 PostgreSQL cases, with no skips. The new shared contract checks all five default activity policies, negative controls, retained evidence, connection restart/replay, silent detection failure, CLI ownership cleanup, and unrelated-record preservation. Preview tests verify no configuration loading or storage creation. Temporary SQLite files and a new disposable PostgreSQL database provided the test boundary, and the database was removed afterward. Compilation and Git whitespace checks passed. The acceptance command and latest policy configuration remain local development beyond the frozen November 13 refactor snapshot and require publication before use on the Pi.

Docker packaging validation on 2026-11-12 passed all 643 tests, including 182 PostgreSQL cases, with no skips. Docker's standalone Compose CLI validated both profiles and their scope, secret references, read-only mounts/filesystems, dropped capabilities, and single replicas. All 24 hash-locked dependency wheels downloaded successfully for CPython 3.11 Linux ARM64 and AMD64. An isolated build using the pinned build tools verified the regular wheel and installed CLI outside the checkout. Package discovery now includes the existing services namespace, which editable installs had masked. The regular wheel excludes tests and protected files. Regression coverage preserves the existing injected-collector keyword contract when no journal directory is selected.

Docker Engine is unavailable in this Windows environment. Direct installed module/console smoke checks passed, while a Windows process-replacement experiment exited with access violation `0xC0000005`. Subsequent owner-run Linux validation passed the runtime image build, installed CLI, `pip check`, mounted-journal preview, and three healthy SSH apply polls. PostgreSQL retained 10 unique events across 30 accepted observations, preserving the previous three SSH events. Shutdown was clean and left no acceptance collector container. The test image completed 643 discovered tests with 182 PostgreSQL skips, equivalent to 461 executed tests. Its image ID is `sha256:0b84cc9f787891b18f6f7a4d00b9620975fad663c51ee0ac44ef1afcafa57010`. The [Docker guide](deployment/docker.md) records the checkpoint. Integrated-runtime startup and graceful stop/restart subsequently passed on November 13, including all eight post-restart bot checks. Sustained workload review remains pending. The existing PostgreSQL deployment and frozen November 13 Git snapshot were preserved. Container work remains uncommitted.

Known storage limits:

- Asset MAC uniqueness and MAC lookup are global, including locally administered MACs.
- Existing address summaries cannot reconstruct already collapsed periods; separate intervals preserve accepted assignments from upgrade onward.
- Inventory writes are atomic and independently serialized. Legacy device/event/alert writes remain separate. A disconnected PostgreSQL operation fails without replay; a later operation attempts reconnection. No durable queue or exactly-once delivery is promised.
- Newer evidence wins projected fields and current address ownership; equal-time conflicts use ingestion order. Stale evidence is retained without rebuilding past intervals. There is no per-field/source trust ranking.
- Canonical replay keys include scope and poll times. Legacy keys remain preserved; a first version-2 replay can add one row. Explicit retention deletes canonical rows without tombstones, so deleted events can be replayed. No automatic cleanup is enabled.

See [asset identity](architecture/asset-identity.md) and [storage](architecture/persistent-storage.md) for exact behavior.

## Remaining Work

The [Milestone 3 acceptance matrix](development/milestone-3-acceptance.md) maps implemented requirements to regression coverage and completed bounded gates. Collector-failure thresholds and windows are configurable through both startup commands. Storage initialization reports newer unsupported schemas and releases the attempted connection while preserving stored data.

All seven planned rule IDs have implementation and controlled acceptance. Confirmed SSH journald and cumulative host-counter sources have read-only one-shot adapters and protected-file import paths. Bounded Pi acceptance used genuine disposable authentication, local accepted TCP and explicit equivalent gateway decisions; negative controls passed without threshold changes. No population false-positive rate or sustained throughput is established. Individual kernel firewall logging, capture and conntrack remain unconfigured for acceptance. Explicit canonical imports provide a supported evidence entry point while deployment and broader gateway/collector work follow their roadmap scope. First-review acknowledgement is now Milestone 4 development; explicit investigation cases now have audited commands; reopening and automatic closure remain future lifecycle work.

Periodic source collection now has an explicit preview/apply command. Dedicated-account production deployment remains owner-managed; bounded Pi labs did not replace or deploy the running runtime. The in-memory retry buffer is bounded, reports overflow, and loses pending contents at process exit. Long collection gaps or saturated journal tails still need deployment-specific coverage validation.

Owner-authorized Pi validation on 2026-11-12 confirmed PostgreSQL backend selection and schema version 5, real SSH parsing, 23 interface observations, three healthy apply polls, canonical deduplication, and clean shutdown. Five labelled synthetic AUTH-001 failures produced one durable finding. Fresh-process replay preserved its payload and evidence. Discord review and audited resolution passed, followed by another fresh-process replay preserving resolved state and the identical operator audit. These checks ran under the interactive account against the owner-approved configured database in scope `lab`.

Firewall inspection failed with confirmed permission denial. Dedicated-account operation, distributed-authentication lab outcomes, approved traffic/individual firewall sources, policy attribution, and false-positive/throughput checks remain open. Optional capture, firewall events, and conntrack remain unconfigured. The [live acceptance checkpoint](development/milestone-3-acceptance.md#pi-acceptance-checkpoint) records completed checks and the remaining procedure.

The Pi agent subsequently reported successful controlled AUTH-002 PostgreSQL acceptance using 17 synthetic failures, distinct-source negative controls, and reconnect replay. Its 17 activity tests passed. After fixing Discord error-body handling across Python 3.11.2 text streams and Python 3.12.5 byte streams, its reported event-pipeline suite passed 19 tests and full suite passed 432 tests with 174 PostgreSQL skips and no failures. The owner supplied the three-file code/test patch and deployment proposal. The patch applied cleanly over the Windows changes, and combined validation passed all 633 tests, including 182 PostgreSQL cases, with no skips. The disposable database was removed afterward. The reviewed [Pi deployment proposal](development/milestone-3-pi-deployment.md) clarifies installation paths, bounded service validation, credential handling, and owner-controlled provisioning. Code and documentation remain uncommitted beyond the frozen November 13 snapshot. Live multi-source authentication, dedicated-account operation, traffic/firewall sources, and workload review remain open.

Deployment work includes retention age/scheduling/audit decisions, coordinated finding/evidence retention, backup/restore, real network-partition timing, upgrades with stopped writers, live notification delivery, log collection/rotation, and deployment hardening. Additional collector health and external metrics/API access follow their roadmap scope.

The owner reports the dedicated `sentinel` account, root-controlled `/opt/sentinel` code copy, protected PostgreSQL configuration, and journal access are now provisioned. Account membership is limited to `sentinel` and `systemd-journal`. The Pi's 19 event-pipeline tests pass. A separate deployment virtual environment awaits review and approval of the exact dependency pins. Bounded collection, apply/replay, shutdown, and service activation under the dedicated account remain pending.

Review of the supplied 23-pin runtime proposal confirmed matching source/copy hashes, Python 3.11.2 dependency compatibility, and Linux ARM64 wheels. PyPI advisory metadata flags the proposed setuptools and wheel versions. A 24-pin candidate updates those tools and adds wheel's packaging dependency. It passes the same metadata checks with no reported PyPI advisories and awaits owner approval, a revised manifest hash, and deployment-environment validation. [Dependency review](development/milestone-3-pi-deployment.md#dependency-manifest-review)

Broader event-source ingestion, correlation, REST API/dashboard, metrics export, IDS/gateway behavior, and K3s deployment remain future work. Docker packaging has passed bounded Pi SSH acceptance. See the [roadmap](development/roadmap.md).

## Navigation

- [Architecture](architecture/overview.md)
- [Development setup](development/contributing.md)
- [Commands](commands.md)
- [Discovery](monitoring/device-discovery.md)
- [Monitoring](monitoring/monitoring.md)
- [Troubleshooting](troubleshooting/common-issues.md)

Do not record credentials, database contents, or deployment-specific connection strings in status reports.
