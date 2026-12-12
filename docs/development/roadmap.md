# Roadmap

## Present Baseline

Implemented: ARP/ICMP discovery, opt-in hostname enrichment, ZTE monitoring and presence transitions, typed device events, alert rules, Discord/Telegram integrations, SQL inventory/history repositories, and historical commands.

See [project status](../PROJECT_STATUS.md) for current boundaries. These features do not establish production readiness.

## Milestone 1 Complete

The [acceptance matrix](milestone-1-acceptance.md) verifies inventory identity, separate assignment history, provenance, scoped replay suppression, stale-input handling, independent writers, migrations, commands after reopen/failure, and PostgreSQL disconnected-session recovery. The [identity contract](../architecture/asset-identity.md) records global MAC policy and ambiguity limits.

## Milestone 2 Complete

The [acceptance matrix](milestone-2-acceptance.md) records completed implementation acceptance on 2026-11-04: canonical events, source observations, ZTE health, scoped retention on both backends, and structured JSON logs/redaction. Existing presence and alert behavior is preserved. Retention defaults to dry run without a runtime schedule or implicit age. Health snapshots and lifecycle history are not a general metrics exporter.

## Milestone 3 Complete Within the Accepted Scope

The [detection engine](../architecture/detection-engine.md) provides all seven
planned rules, durable findings and evidence, thresholds and fixed windows,
deduplication and audited resolution. Authorized operators use `/findings`,
`/finding` and the resolution command. Existing device alerts remain separate.
The [rule catalog](../monitoring/detection-rules.md) defines the exact policies.

Bounded Pi acceptance completed on 2026-11-17: genuine disposable SSH outcomes,
local accepted TCP and owner-approved equivalent user-space gateway decisions,
labelled negative controls and full replay. Seven isolated operational cases and
a fixed 256-event workload also passed. The [acceptance matrix](milestone-3-acceptance.md)
and [Pi record](milestone-3-pi-acceptance-20261117.md) record the evidence and limits.
This does not certify kernel firewall decisions, broad LAN/IDS visibility,
sustained capacity, production outage recovery or automatic deployment.

Read-only SSH journald/host counters and explicit `host-watch` preview/apply are
implemented. Source/collector/scoped retention defaults to a 30-day preview.
Bounded retries report capacity loss; process exit loses pending in-memory data.
Production service configuration and retention scheduling stay owner-managed.
[Host telemetry](../monitoring/host-telemetry.md)

## Milestone 4 Development Acceptance Complete

The final Pi rehearsal and 1,012-case regression passed on 26 November 2026. Production activation is a separate decision. The following entries record the earlier checkpoints. [Final Pi acceptance](milestone-4-remote-delivery.md#final-pi-acceptance)

The [first acknowledgement slice](milestone-4-acknowledgement.md), started
2026-11-18, implements a scoped first-review audit, authorized commands and
additive development migrations. Existing finding evidence and resolution remain
intact. Owner accepted-image unit/SQLite regression passed (455 tests); new disposable
PostgreSQL acceptance was initially pending and is closed by the later cross-backend follow-up below. Nothing has been deployed to production.

The next slice adds [explicit investigation cases](milestone-4-incidents.md):
scoped identity, operator-selected finding links, notes, resolution and immutable
timelines. Owner unit/SQLite regression passed (482 tests); new PostgreSQL
integration remains pending. The [delivery-history slice](milestone-4-delivery-history.md)
records provider calls and unknown completion without starting retries. Owner
unit/SQLite regression passed (505 tests; 230 PostgreSQL skips). An
[explicit outbox](milestone-4-outbox.md) now provides durable claims and bounded
dispatch outside the runtime; owner unit/SQLite regression passed (530 tests;
250 PostgreSQL skips). Live destination bindings and retry classification,
automatic correlation policy and runtime integration remain subsequent work.
The [admission-control slice](milestone-4-notification-policy.md) adds immutable
severity/capacity profiles and fixed-window destination/group budgets. Owner
unit/SQLite regression passed (550 tests; 265 PostgreSQL skips). It does not
activate dispatch or certify provider throttling.

The [cross-backend follow-up](milestone-4-postgresql-validation.md) closes the
new PostgreSQL gate: all 819 tests passed, including 267 PostgreSQL cases, with
no skips. It found and fixed incident creation's concurrent secondary-key conflict;
the isolated fixture cleaned up successfully. The earlier skip counts above
remain historical per-slice results. No code has been deployed to production.

The [queue inspection slice](milestone-4-outbox-inspection.md) now adds scoped
metadata-only queue/job/admission commands with bounded filtered pagination.
Its cross-backend test passed all 847 cases, including 280 PostgreSQL cases,
with no skips and successful fixture cleanup. PostgreSQL 11 / SQLite 15 add
indexes only; production dispatch and migrations remain inactive.

The owner-selected [presence cooldown](milestone-4-presence-cooldown.md) adds an
opt-in rolling ten-minute per-device offline/recovery limit with preserved alert
history. Its isolated regression passed all 871 tests, including 291 PostgreSQL
cases, with no skips and successful cleanup. PostgreSQL 12 / SQLite 16 add one
lookup index; the running notification policy is unchanged.

The [dispatch pacing slice](milestone-4-dispatch-cadence.md) adds opt-in persistent
per-destination intervals and shared atomic claim slots. PostgreSQL 13 / SQLite 17
add an empty cadence table. Its isolated regression passed all 900 tests,
including 305 PostgreSQL cases, with no skips and successful cleanup. No sender
or scheduler is activated. Shared-account provider throttling is separate work.

The [queue-only intake slice](milestone-4-queue-intake.md) adds an explicit
programmatic factory option and typed admission receipts. It selects a single
notification route and never falls back to immediate sending after suppression
or storage errors. Its isolated regression passed all 927 tests, including 315
PostgreSQL cases, with no skips and successful cleanup. Normal CLI startup,
remote recipient binding and production dispatch activation remain unchanged
for that checkpoint.

The [remote delivery slice](milestone-4-remote-delivery.md) adds explicit immutable
recipient pins, verification-aware adapters and shared response-driven waits/blocks.
Its isolated regression passed all 973 tests, including 332 PostgreSQL cases,
with no skips and successful cleanup. PostgreSQL 14 / SQLite 18 add empty pin
and guard tables. All API replies are synthetic. Live binding acceptance, block
release, worker integration and production cutover remain separate work.

Before production reliance, separately validate backup/restore, upgrades with
stopped writers, platform delivery, real network-partition timeouts, retention
and deployment hardening. Activating durable retry dispatch and cross-backend
import requires explicit scope; neither is implicit fallback behavior.

## Later Capabilities

The [web dashboard plan](web-dashboard-plan.md) captures proposed pages, layout editing, health semantics, and acceptance checks. It remains Milestone 5 work after the alert/incident milestone; the plan does not reorder that sequence or approve web dependencies.

Docker image and Compose packaging now support the integrated runtime and a
separate SSH collector against existing PostgreSQL. Pi image execution, bounded
SSH collection, integrated-runtime startup, and graceful restart acceptance passed.
Sustained workload and remaining activity-source validation stay open. This packaging supports
Milestone 3's deployment validation while preserving the later incident and
website sequence. [Docker deployment](../deployment/docker.md)

Broader event-source ingestion/schema evolution, deterministic detection/correlation, REST API/dashboard, metrics export, additional collectors, and K3s deployment are future work.

Gateway routing, passive IDS telemetry, and any inline enforcement need their own design and validation. Logical collector/event/detection/API/notifier/web boundaries are possible future ownership boundaries, not currently deployed services. The broader project direction is in the [project plan](../../Sentinel_Project_Plan.md).
