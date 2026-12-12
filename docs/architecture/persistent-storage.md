# Persistent Storage

## Configuration

| Variable | Behavior |
| --- | --- |
| `SENTINEL_STORAGE_BACKEND` | `sqlite` when unset; accepts `sqlite` or `postgresql`. Invalid/empty values are rejected. |
| `SENTINEL_DATABASE_PATH` | SQLite file path; defaults to `data/sentinel.db` relative to the working directory. `:memory:` is useful for tests. |
| `SENTINEL_DATABASE_URL` | Required DSN when PostgreSQL is selected. |
| `SENTINEL_NETWORK_SCOPE` | Observation/address scope; defaults to `default`, including blank values. |
| `SENTINEL_TEST_DATABASE_URL` | Separate disposable PostgreSQL database for the opt-in integration test. |

PostgreSQL is the intended production backend under [ADR 0001](../adr/0001-postgresql-primary-with-explicit-sqlite-development-backend.md). The implementation still defaults to SQLite when the backend variable is absent. There is no automatic backend fallback or SQLite-to-PostgreSQL import.

`sentinel start` loads repository-root `.env` without replacing existing process variables. The discovery helper does not load that file; supply its settings through the process environment. See [setup](../development/contributing.md).

## Lifecycle and Schema

Each storage instance owns one connection and a lock that serializes transaction contexts across threads. Call `initialize()`, use repositories, then `close()`. Contexts commit on normal exit and attempt rollback on statement or commit exceptions; there is no pool. If PostgreSQL rollback fails, the connection is discarded and the original operation error is preserved. A later operation attempts initialization/reconnection once; failure propagates to the best-effort runtime handler. Explicit `close()` disables automatic reconnection until `initialize()` is called. Interrupted writes are not automatically retried, including ambiguous commit outcomes.

PostgreSQL inventory transactions additionally lock the asset and address tables before identity lookup to serialize independent writers. Ordinary reads remain available. An existing nonzero lock timeout is honored; otherwise a transaction-local five-second timeout bounds contention waits. A timeout rolls back the operation without automatic retry. This favors correctness over write throughput for the current low-volume monitor; see [concurrency details](asset-identity.md#concurrent-postgresql-writers).

SQLite development code initializes tables and additive column checks in a transaction and records schema version 18. Inventory writes use `BEGIN IMMEDIATE` to lock before identity lookup across connections. PostgreSQL development code applies migration 14 through the existing versioned migration path. These Milestone 4 changes have not been applied to production; backend version numbers track separate histories. [Migrations](../../services/storage/migrations.py)

The interval upgrade seeds one assignment row from each existing address summary without changing asset IDs or deleting evidence. Initialization applies upgrades atomically; failures preserve the previous schema/version. Take a verified backup before deployment and stop old writers while upgrading; mixed-version writers are not supported. This development task validated upgrades only in disposable databases and did not migrate local/runtime data. Historical intervals already collapsed by older code cannot be reconstructed. Legacy replay keys remain stored; the first version-2 replay may add one evidence row.

PostgreSQL migration 3 / SQLite schema 7 adds a separate `security_events` table and query indexes. It does not backfill legacy history or change inventory IDs. Its append-only [repository contract](security-events.md#canonical-repository) defines strict ID conflicts and bounded cursor queries. Asset associations are preserved soft references so deleting inventory does not rewrite canonical evidence. The existing ZTE monitor callback now saves canonical transitions independently of legacy history; existing commands still use legacy device/event/alert repositories.

| Table | Purpose |
| --- | --- |
| `devices` | Legacy latest device record keyed by MAC/IP identity |
| `assets` | Opaque ID, MAC, hostname, vendor, trust/type/status, timestamps, scope, provisional flag |
| `asset_addresses` | Per-asset/scope/IP summary with assignment markers |
| `asset_address_assignments` | Separate retained assignment intervals; at most one open interval per scope/IP |
| `asset_observations` | Source evidence with derived-key duplicate suppression |
| `device_events` | Device transitions and snapshots keyed by event ID |
| `security_events` | Canonical versioned payload plus query columns; unique event IDs and strict replay/conflict handling |
| `alerts` | Rule-generated alerts and originating event snapshots keyed by alert ID |
| `detection_findings` | Immutable first-match payload, indexed rule/scope/asset/time, and separate open/resolved state |
| `detection_evidence` | Atomic finding/event links with a finding foreign key and soft canonical event IDs |

Timestamps are serialized as UTC ISO text. Metadata and snapshots are JSON text. Event and alert identities remain legacy MAC/IP keys.

Legacy events and alerts share the device snapshot encoder and decoder in [device_snapshots.py](../../services/storage/device_snapshots.py). The snapshot fields and JSON representation are preserved. Shared [timestamp helpers](../../services/storage/timestamps.py) normalize timezone offsets and interpret legacy naive timestamps as UTC. Required device timestamps retain their missing-value failure. Canonical event validation keeps its stricter timestamp contract.

## Runtime Integration

`create_runtime()` initializes the selected backend before services start. Initialization failure prevents startup. `PersistingCollector` records ZTE snapshots before presence processing; event callbacks persist transitions; `PersistingNotificationManager` records generated alerts before outbound delivery.

When a collector publishes a fresh `last_observations` tuple after a successful poll, `PersistingCollector` additionally writes parsed DHCP/mesh evidence after the inventory attempt. Source records are separate from the merged snapshot; no observations are inferred from merged parent/interface attributes. Write failures do not discard the snapshot or block later source records. See [router evidence](security-events.md#router-evidence).

The ZTE monitor separately emits canonical lifecycle/error/recovery reports with a snapshot of process-local health metrics. Reports have no asset link, are not device alerts, and omit raw exception text. Their persistence is best effort; neither report history nor a successful poll certifies notification delivery or replaces a metrics exporter. See [collector health](security-events.md#collector-health).

The event callback attempts both legacy and canonical history writes, then the monitor publishes the original event to its existing alert bus. It never publishes a second canonical event. Canonical association uses a known MAC or a scoped event-time address assignment and never creates inventory. Lookup failures may leave an event unassociated; canonical failures do not block legacy writes or alerts. The writes are independent, not atomic together. See [runtime ingestion](security-events.md#runtime-ingestion) for replay and delivery limits.

After a successful canonical save, detection evaluates the stored event and independently attempts transactional finding/evidence persistence. First-match identity coalesces concurrent writers and replays. Explicit resolution updates lifecycle columns while retaining the original payload. Canonical retention and inventory deletion preserve finding evidence IDs as soft links. PostgreSQL migration 4 / SQLite schema 8 create the finding tables and indexes. [Detection persistence](detection-engine.md#persistence-and-queries)

PostgreSQL migration 5 / SQLite schema 9 add operator resolution audits. Scoped resolution writes lifecycle state and the authenticated actor, reason, and timestamp in one transaction. Concurrent requests retain the first committed audit. Existing internal resolutions retain their historical attribution limits. Audits remain linked to their finding independently of canonical evidence retention.

Milestone 4 PostgreSQL migration 6 / SQLite schema 10 add independent first-review
acknowledgements. A scoped insertion preserves the first complete actor/reason/time
record without modifying finding payload, evidence or resolution. Existing rows
receive no invented review history. Only disposable development databases are
used for validation. [Acknowledgement and rollout](../development/milestone-4-acknowledgement.md)

PostgreSQL migration 7 / SQLite schema 11 add scoped investigation cases, immutable
operator timelines and soft finding references. Each action commits with its audit;
closing a case preserves the original findings and their separate lifecycle.
Exact scope checks cover both case and linked finding reads.
[Incident contract and validation](../development/milestone-4-incidents.md)

PostgreSQL migration 8 / SQLite schema 12 add scoped notification send-attempt
history. Start and outcome commit separately around each provider invocation.
An unfinished start has unknown completion and is not an implicit retry request.
No transport secrets, payload bodies or provider diagnostics are stored in this
ledger. [Delivery history](../development/milestone-4-delivery-history.md)

PostgreSQL migration 9 / SQLite schema 13 add an explicit durable outbox with
frozen provider-facing messages, logical destination labels and bounded policy.
Claims and outcomes share transactions with their send-attempt history; expired
claims stop as uncertain without automatic reclaim. No runtime scheduler or
automatic admission is connected. Queue snapshots contain message/device data
and need coordinated access/retention policy.
[Outbox contract](../development/milestone-4-outbox.md)

PostgreSQL migration 10 / SQLite schema 14 add immutable scoped admission
profiles and durable accepted/rejected decisions. All public enqueue paths check
severity, outstanding capacity and destination/group budgets under one profile
row lock. Existing jobs are preserved and counted without fabricated decisions.
These are admission limits, not a provider HTTP throttler or a disk-retention
policy. [Admission contract](../development/milestone-4-notification-policy.md)

PostgreSQL migration 11 / SQLite schema 15 add scoped pagination indexes for
metadata-only queue and admission inspection. No rows or policies are rewritten;
read-only commands do not change job state or select stored message snapshots.
[Inspection contract](../development/milestone-4-outbox-inspection.md)

PostgreSQL migration 12 / SQLite schema 16 add an accepted-group time index for
[per-device presence cooldowns](../development/milestone-4-presence-cooldown.md).
The optional rolling limit reads committed admission metadata; no timer table or
backfill is needed. Existing profiles decode the absent setting as disabled.

PostgreSQL migration 13 / SQLite schema 17 add a durable dispatch-cadence table,
initially empty. Explicit configuration and public claims serialize on the
admission profile before the job; claim, attempt history and next slot commit
together. No SQL transaction spans the provider call. No destination is paced
automatically. [Pacing contract](../development/milestone-4-dispatch-cadence.md)

The [queue-only intake adapter](../development/milestone-4-queue-intake.md) uses
existing admission/job tables and adds no migration. Original alert persistence
still precedes notification intake as an independent best-effort operation.
Destination admissions commit separately; typed receipts distinguish suppression
from unavailable/possibly committed outcomes. No immediate-send fallback occurs.

PostgreSQL migration 14 / SQLite schema 18 add immutable remote binding pins
and shared transport-limit groups. Pins reference existing admission profiles;
shared groups span controlled labels/scopes in the same database. Binding
configuration, claims and completion feedback use consistent lock order;
attempt/outcome/audit and cooldown updates commit atomically. Tables start empty.
No credentials, raw provider IDs or URLs are stored.
[Remote delivery contract](../development/milestone-4-remote-delivery.md)

The opt-in discovery sink additionally writes canonical sightings and actual hostname-resolution evidence after attempting inventory persistence. It uses deterministic observation IDs, not a new-asset classification, and never invokes the alert bus. Source batches and each resulting canonical record have independent best-effort writes. See [discovery evidence](security-events.md#discovery-evidence).

Write failures after startup are logged and isolated from monitoring and notifications. Writes are synchronous and may delay a poll. The development send-attempt ledger records provider-call outcomes independently; the separate explicit outbox provides durable dispatch state but is not connected to runtime sending. No automatic runtime retry or human delivery receipt is enabled.

Each `AssetRepository.record_observation()` call uses one transaction for reconciliation, asset fields, address summaries/intervals, and source evidence. Internal repository helpers reuse that connection. Any write failure rolls back that operation. Legacy device persistence remains a separate preceding transaction, so it can succeed even when the asset operation fails. Event and alert writes are independent as well.

Remote `/devices` uses durable assets when nonempty, with a live MAC overlay. A failed inventory list or address read discards the partial inventory response and falls back to the registry; empty inventory does the same. Failed vendor enrichment does not block the live response. Live-only devices are not unioned into a nonempty persisted list. `/status` and `/alerts` read live state; historical commands use `HistoryService`. Startup does not hydrate the registry, presence counters, or live alert buffer.

## Limits and Operations

Initialization rejects a stored schema version newer than the code's supported version. Current development targets PostgreSQL schema 14 and SQLite schema 18; the accepted running image is unchanged. The check releases the attempted connection and preserves the database version and contents. Deploy matching or newer Sentinel code before reconnecting to an upgraded database. Repeated initialization attempts continue to fail until the versions are compatible.

See [identity and observations](asset-identity.md) for global MAC policy, preserved intervals, freshness, and replay rules. Shared acceptance tests run against SQLite and PostgreSQL; PostgreSQL has forced independent-writer overlap coverage and SQLite has independent-connection replay coverage.

The completed [Milestone 4 cross-backend run](../development/milestone-4-postgresql-validation.md)
passed 819 cases, including 267 PostgreSQL cases, in a separate network-none
container fixture. It fixed concurrent incident insertion across both unique
keys and completed guarded cleanup without connecting to production.
The subsequent [inspection run](../development/milestone-4-outbox-inspection.md)
passed 847 cases, including 280 PostgreSQL cases, with no skips and successful
fixture cleanup. This includes the index-only PostgreSQL 11 / SQLite 15 upgrades
and rollback without changing existing jobs or decisions.
The subsequent [presence cooldown run](../development/milestone-4-presence-cooldown.md)
passed all 871 cases, including 291 PostgreSQL cases, with no skips and successful
cleanup. It covers the index-only PostgreSQL 12 / SQLite 16 upgrade and rollback.
The subsequent [dispatch cadence run](../development/milestone-4-dispatch-cadence.md)
passed all 900 tests, including 305 PostgreSQL cases, with no skips and successful
cleanup. It covers PostgreSQL 13 / SQLite 17 upgrades and failed-upgrade rollback
without enabling pacing for existing destinations.
The subsequent [queue-intake run](../development/milestone-4-queue-intake.md)
passed all 927 tests, including 315 PostgreSQL cases, with no skips and successful
cleanup. It covers exclusive queue/default runtime construction, original
event/alert history, partial admissions and unknown commit outcomes. No new
schema migration or production activation is included.
The subsequent [remote delivery run](../development/milestone-4-remote-delivery.md)
passed all 973 tests, including 332 PostgreSQL cases, with no skips and successful
cleanup. It covers PostgreSQL 14 / SQLite 18 upgrades/rollback, shared group
concurrency, immutable pins, response-driven waits and unknown outcomes using
synthetic HTTP transports only.

The [acceptance matrix](../development/milestone-1-acceptance.md) records test coverage and results. PostgreSQL tests verify migration/rollback, reconciliation, history, command fallback, and recovery after terminating only test-owned sessions. PostgreSQL extracts alert snapshot IPs with a JSONB expression; SQLite uses `json_extract`.

Session termination exercises disconnected-connection handling, not arbitrary network partitions, blackholed connections, DNS failures, or database-server failover. Writes remain synchronous: configured driver/network timeouts can delay monitoring. Backup/restore and production outage drills still need deployment-specific validation. See [test setup](../development/contributing.md).

Canonical history has an [explicit scoped retention interface](security-events.md#explicit-retention) with dry-run defaults and bounded transactions. It has no runtime schedule or implicit retention age and does not delete inventory, address history, inventory observations, legacy events, or alerts. The disposable SQLite restore rehearsal uses the online backup API and verifies inventory, a finding with its evidence, the linked incident timeline and an unsent job. Keep dispatch disabled during a restore drill. Production backup scheduling and a maintenance CLI remain separate operational work. Preserve local database files. For a simple SQLite file backup, stop Sentinel cleanly before copying the file; validate any restore separately. PostgreSQL needs independently tested backup/restore procedures before production reliance.
