# Sentinel Project Plan

Sentinel's long-term goal is a self-hosted home-network security monitoring platform. The current application discovers devices, monitors ZTE client presence, stores inventory/history, and sends alerts. A full SIEM, API, dashboard, and security gateway remain future work.

Use [project status](docs/PROJECT_STATUS.md) for implementation evidence and [README](README.md) for setup. This plan defines goals; an unchecked task may already have partial implementation and must be verified against code and tests.

## Architecture Principles

- Keep the modular single-process application until persistence is reliable.
- Separate collection, storage, detection, notification, and presentation responsibilities.
- Use repositories and versioned migrations; preserve existing data during changes.
- Keep UTC timestamps, source metadata, stable identifiers, and explicit failure handling.
- Prefer deterministic rules and established networking/security tools.
- Extract a process only when ownership, contracts, failure behavior, and independent tests justify it.
- Avoid unrelated directory restructuring, excessive microservices, Kafka, and AI-based verdicts before the basic pipeline works.

## Milestone 0: Foundation and Architecture

Define service boundaries, domain models, configuration, schema/versioning conventions, logging, development standards, and deployment strategy. Keep architecture diagrams and setup instructions consistent with the code.

## Milestone 1: Asset Inventory and Device Database

Turn temporary observations into persistent inventory. The [identity contract](docs/architecture/asset-identity.md) and [storage ADR](docs/adr/0001-postgresql-primary-with-explicit-sqlite-development-backend.md) describe accepted direction and current limitations.

Status: implementation acceptance complete on 2026-10-19; see the [acceptance matrix](docs/development/milestone-1-acceptance.md). This is not production deployment, arbitrary network-partition, or backup/restore certification.

- [x] Verify PostgreSQL schema initialization, upgrades, rollback, and connection lifecycle, including recovery on a later operation after a disconnected session.
- [x] Run isolated PostgreSQL integration tests for initialization, upgrades, rollback, inventory, historical queries, and test-owned session loss.
- [x] Complete asset, address, and observation repository boundaries and atomic reconciliation.
- [x] Make each asset/address/observation write atomic; verify rollback and shared-storage replay with temporary SQLite tests and PostgreSQL integration tests.
- [x] Serialize PostgreSQL inventory reconciliation across independent connections; verify discovery, promotion, IP conflicts, metadata merging, rollback, and bounded lock-timeout recovery.
- [x] Preserve opaque IDs across IP changes and provisional promotion; reject invalid MACs. Retain global MAC identity with scoped IP/evidence; changed/randomized MACs remain distinct rather than guessed physical-device merges.
- [x] Keep IP reuse distinct from asset merging and preserve separate address-assignment intervals from upgrade onward; retain legacy summaries without inventing collapsed history.
- [x] Persist raw ARP/ICMP, enriched hostname/resolver, vendor, and ZTE evidence with source/time metadata and canonical scoped replay keys.
- [x] Track min/max first/last seen, protect current fields/assignments against stale evidence, and distinguish durable inventory from live presence.
- [x] Verify the shared bot `/devices` handler after storage reopen with a fresh registry, unknown live status, live MAC overlays, and inventory/address-query failures on SQLite and PostgreSQL. Live platform delivery remains deployment validation.
- [x] Test conflicts, duplicates, out-of-order input, independent concurrent writes, migration rollback, and reopen/query recovery on both backends, plus disconnected-session recovery on PostgreSQL.
- [x] Document identity/freshness/replay rules and discovery provenance/failure isolation for the v0.2 inventory scope. No package release or production rollout is implied.

Acceptance: inventory survives restart, sufficient identity evidence prevents duplicate assets, source history is retained, and PostgreSQL behavior is verified. Do not begin Milestone 2 until these persistence requirements are stable.

Accepted limits: global MAC correlation cannot distinguish spoofed/reused identities; MAC-less evidence cannot follow an IP change without more evidence; equal-time conflicts use serialized ingestion order. Late evidence is retained without retroactively reconstructing assignment periods. Retention, durable retry queues, backup/restore drills, and full deployment hardening remain operational/later-milestone work.

## Milestone 2: Monitoring and Event Pipeline

Convert observations and transitions into a persistent, normalized `SecurityEvent` contract.

Status: implementation acceptance complete on 2026-11-04; see the [acceptance matrix](docs/development/milestone-2-acceptance.md). The [event pipeline](docs/architecture/security-events.md), source observations, ZTE health, explicit retention, and [structured logs/redaction](docs/monitoring/logging.md) are implemented. Existing alerts, commands, and collection output are preserved. Retention is not scheduled and live health counters have no external exporter; deployment certification is separate.

- [x] Define and validate version-1 ID, UTC event time, type, severity, source/collector, optional asset association, subject/traffic endpoints, message, and JSON metadata.
- [x] Add immutable evidence, strict JSON round-tripping, and an explicit legacy presence/field-change adapter without changing `DeviceEvent`, the event bus, alerts, or existing history.
- [x] Normalize opt-in raw/merged discovery and actual hostname-resolution evidence, including unsuccessful attempts, with deterministic observation replay IDs and no extra alerts.
- [x] Normalize actual parsed DHCP/mesh observations independently of merged inventory, preserving reported lease/parent/signal fields without inventing lease events, parent assets, or alerts.
- [x] Add separately migrated canonical event persistence, bounded intersecting/cursor queries, exact replay suppression, and explicit duplicate-ID/content conflicts on both backends.
- [x] Connect best-effort ZTE transition ingestion with conservative asset association, independent failure boundaries, and stable replay links while preserving legacy history, alerts, and commands.
- [x] Add ZTE collector lifecycle/error/recovery history and immutable process-local health counters/timestamps/duration without changing device presence or alert routing.
- [x] Add explicit scoped canonical-history retention with dry-run defaults, bounded batches, and transaction rollback; leave deployment age/scheduling decisions explicit and preserve inventory/legacy history.
- [x] Add structured JSON logs/redaction with failure-isolation tests; defer additional collector health/export to its explicit deployment/API scope.
- [x] Keep ingestion in process; defer transport such as Redis until process separation is needed. No broker is required for this milestone.

Candidate types include `asset.discovered`, `asset.updated`, `asset.online`, `asset.offline`, `asset.recovered`, `network.dhcp_observation`, `network.hostname_observation`, `network.mesh_observation`, and collector lifecycle/error events.

Canonical ingestion and logs are best effort without durable replay queues. Health is process-local plus historical lifecycle reports. Retention requires explicit maintenance and deployment policy. Log rotation, external exporters, backup/restore, and live delivery drills remain operational/later-milestone work. Milestone 3's completed bounded detection scope is recorded below.

## Milestone 3: Detection Engine

Build rule interfaces, a registry, configurable thresholds/time windows, deduplication, and an alert lifecycle. Document each rule's required telemetry, logic, severity, false positives, response, test scenario, and limitations.

Status: completed on 2026-11-17 for the owner-approved bounded detection-engine scope. Genuine SSH and local TCP labs, equivalent user-space gateway policy attribution, negative controls, replay and isolated fault acceptance are recorded in the [Pi acceptance results](docs/development/milestone-3-pi-acceptance-20261117.md). This does not certify kernel firewall enforcement, LAN/IDS visibility, sustained capacity or production outage recovery. The [detection engine](docs/architecture/detection-engine.md) evaluates persisted canonical events and records durable findings. The [rule catalog](docs/monitoring/detection-rules.md) defines implemented coverage and future telemetry requirements.

- [x] Add versioned rule/finding contracts and a validated registry.
- [x] Add ASSET-001 v2 for associated discovery transitions and startup/ARP/ICMP/DHCP/mesh sightings with current inventory trust checks.
- [x] Add OPS-001 for repeated collector failures with configurable fixed UTC windows and bounded threshold queries.
- [x] Persist first-match findings, soft evidence links, scoped/policy deduplication, and explicit open-to-resolved state.
- [x] Isolate evaluation failures and verify existing event/alert behavior on SQLite and PostgreSQL.
- [x] Test migrations, rollback, concurrent writers/resolution, replay/restart, trust, and time boundaries.
- [x] Document logic, required evidence, false positives, response, and validation scenarios.
- [x] Expose scoped finding lists and detail inspection through existing allowlisted Discord/Telegram commands with bounded responses.
- [x] Expose bounded collector-failure threshold/window configuration through both startup commands.
- [x] Expose bounded per-rule activity thresholds and windows through startup, import, and host watching, preserving settings through retry and replay.
- [x] Include startup/standalone-discovery findings with versioned replay/deduplication and preserved prior finding history.
- [x] Use command-based finding review alongside existing notification delivery, and allow scoped resolution by existing allowlisted operators with a required reason and atomic audit.
- [x] Implement NET-001/002/003 and AUTH-001/002 against explicit canonical evidence, with scoped import and controlled synthetic tests on both backends.
- [x] Implement read-only SSH journald, interface statistics, and nftables/iptables counter adapters with unavailable/unconfigured reporting, protected export inputs, and scoped 30-day retention preview.
- [x] Add opt-in periodic host watching with bounded process-local retries, partial-write recovery, source isolation, and graceful shutdown.
- [x] Validate live telemetry adapters, owner-approved equivalent gateway policy attribution, labelled lab scenarios, and false-positive controls for activity rules. Reviewed thresholds passed the bounded positive/negative cases without tuning; a population false-positive rate is not established.

The [Milestone 3 acceptance matrix](docs/development/milestone-3-acceptance.md) separates implemented requirements from completion gates. Initialization also rejects newer unsupported database schemas before application schema changes.

| Rule | Purpose | Required evidence |
| --- | --- | --- |
| ASSET-001 | Observed untrusted device | Associated sighting/discovery evidence and current inventory trust |
| OPS-001 | Repeated collector failures | Canonical collector error history |
| NET-001 | Network scan | Connection or scan telemetry |
| NET-002 | Network sweep | Many destinations within a time window |
| AUTH-001 | Repeated authentication failures | Authentication logs from one source |
| AUTH-002 | Distributed authentication failures | Distinct sources for the same target, service, and account |
| NET-003 | Restricted network access | Gateway/firewall or equivalent traffic telemetry |

ARP/ICMP discovery alone cannot establish scan, authentication, or traffic-based detections. Preserve event links and asset associations in alerts.

## Milestone 4: Alerting and Incident Management

Add acknowledgement, resolution, related-alert correlation, incident timelines, and investigation context. Preserve underlying alerts and events. Add notification retries, delivery history, storm prevention, and severity policies. Extract the notifier only after its responsibilities and contract are clear.

Development and isolated Pi acceptance completed on 2026-11-26. The [acknowledgement slice](docs/development/milestone-4-acknowledgement.md) adds first-review audits; the [incident slice](docs/development/milestone-4-incidents.md) adds explicit scoped cases, finding links and investigation timelines. No production deployment or migration has run.

- [x] Define acknowledgement separately from resolution and immutable detection evidence.
- [x] Implement scoped first-review persistence, actor/reason/time validation, and additive development migrations.
- [x] Expose acknowledgement and bounded audit details through the existing authorized commands.
- [x] Pass dependency-complete unit/SQLite regression (455 passed; 189 PostgreSQL cases deliberately skipped).
- [x] Run the new shared contracts and migrations against isolated disposable PostgreSQL: [819 total tests passed, including 267 PostgreSQL cases; no skips](docs/development/milestone-4-postgresql-validation.md).
- [x] Define incident identity, explicit finding links and investigation timelines.
- [x] Add incident actions and audit history with scope and authorization checks; [482 unit/SQLite tests passed](docs/development/milestone-4-incidents.md).
- [x] Suggest related findings on inspection using shared event references within the same scope. Operators decide incident membership. [Correlation policy](docs/development/milestone-4-incidents.md#finding-correlation-during-review)
- [x] Implement scoped send-attempt history and read-only inspection; [505 unit/SQLite tests passed](docs/development/milestone-4-delivery-history.md).
- [x] Implement explicit durable dispatch and conservative uncertain-outcome handling with bounded attempts; [530 unit/SQLite tests passed](docs/development/milestone-4-outbox.md).
- [x] Implement explicit [queue-only intake](docs/development/milestone-4-queue-intake.md) with no immediate-send fallback; 927 tests passed, including 315 PostgreSQL cases, with no skips.
- [x] Implement explicit [remote identity pins and conservative provider outcomes](docs/development/milestone-4-remote-delivery.md); 973 tests passed, including 332 PostgreSQL cases, with no skips.
- [x] Verify the live Discord binding with one provider-confirmed test message observed in the intended channel.
- [x] Verify that a conflict in one notification destination rolls back the entire startup configuration and that correcting it allows a retry. The isolated Pi suite passed all 1,004 cases, including 338 PostgreSQL executions, at local implementation commit `6105f26`.
- [x] Verify the paired Pi startup settings, configuration loader, worker restart and clean stop using the packaged candidate and a disposable PostgreSQL restore. Verify the runtime and collector scopes independently in the rendered Compose configuration. Discord is the selected outbound provider. [Deployment rehearsal](docs/development/milestone-4-remote-delivery.md#deployment-baseline-check-on-26-november-2026)
- [x] Add admission capacity, cross-alert repeated-alert budgets and severity policies; [550 unit/SQLite tests passed](docs/development/milestone-4-notification-policy.md).
- [x] Implement safe operator queue inspection; [847 tests passed, including 280 PostgreSQL cases, with no skips](docs/development/milestone-4-outbox-inspection.md).
- [x] Implement the owner-selected per-device [offline/recovery cooldown](docs/development/milestone-4-presence-cooldown.md); 871 tests passed, including 291 PostgreSQL cases, with no skips.
- [x] Implement explicit durable [destination dispatch cadence](docs/development/milestone-4-dispatch-cadence.md); 900 tests passed, including 305 PostgreSQL cases, with no skips.
- [x] Implement controlled shared transport groups and response-driven cooldowns/blocks; 973-test cross-backend regression passed.
- [x] Exercise the runtime shutdown path during an active send and process loss before completion on disposable SQLite. Verify two backlogged aliases alternate across idle sweeps in a single dispatcher. [Worker behavior](docs/monitoring/alerts.md#device-reconnect-notifications)
- [x] Verify shared-limit scheduling against disposable PostgreSQL. All 998 cases passed, including 336 PostgreSQL executions.
- [x] Rehearse the configured stop grace period with a disposable worker, verify continued processing after lease expiry on PostgreSQL, and verify audited release of persistent shared blocks. [Pi acceptance](docs/development/milestone-4-remote-delivery.md#pi-acceptance-on-25-november-2026)
- [x] Rehearse the PostgreSQL 14-to-15 application schema upgrade from a restored backup with queued work, an uncertain send and a prior block.
- [x] Verify the final candidate rejects a missing Discord channel ID before migration, upgrades a restored schema-5 database, and allows rollback from backup. All 1,012 cases passed, including 338 PostgreSQL executions. [Final Pi acceptance](docs/development/milestone-4-remote-delivery.md#final-pi-acceptance)
- [x] Hold offline alerts briefly so short presence flaps send nothing, with a quiet-MAC list, in front of both immediate and queued delivery; [flap hold](docs/monitoring/presence-notifications.md). Local regression passed on 2026-12-12; awaiting owner review and a rollout decision.
- [x] Publish the Milestone 4 line to GitHub and reconcile `main` (PR #19: activity-rule overrides, strict offline detection, local PostgreSQL lab, load/crash checks); see [project status](docs/PROJECT_STATUS.md#reconciled-with-main-on-2026-12-12). Pi validation pending in the next maintenance window.
- [x] Write unchanged router observations once per heartbeat and keep immediate-mode alert handling in order; see the [2026-12-12 review](docs/development/review-20261212.md).
- [x] Add opt-in scheduled retention for router observations that keeps finding evidence; the owner chooses the period.

## Milestone 5: API and Dashboard

The [web dashboard implementation plan](docs/development/web-dashboard-plan.md) records the proposed editable dashboard and health views. Website work remains deferred after Milestone 2 acceptance: preserve the milestone sequence and reconfirm scope before implementation. No web framework or dependency has been selected.

Create authenticated, authorized APIs for assets, events, alerts, incidents, rules, collector health, and system status. Support bounded pagination and filtering. Build inventory/history, event search, alert lifecycle, incident timeline, and health views. Eventually make bot commands API clients.

## Milestone 6: Security Gateway

Use two Ethernet interfaces and a separate test subnet. Implement Linux routing, DHCP, DNS forwarding, NAT where required, nftables policies, firewall logging, and an emergency rollback procedure.

Initial policy: allow isolated-segment Internet access, restrict access to the home network/router, allow only required Sentinel services, and permit only established or explicitly required inbound traffic. Validate routing and isolation in a lab before using the machine inline.

## Milestone 7: Network Telemetry and IDS

Integrate Suricata EVE JSON alerts and flows; optionally evaluate Zeek later. Normalize records, map them to assets, preserve raw evidence, add detections and investigation views, and validate with controlled traffic. Visibility is limited to traffic traversing the monitored interface or supplied through a mirror/TAP.

## Milestone 8: Endpoint and Infrastructure Telemetry

Define ingestion interfaces for Linux journal/syslog and SSH logs, Windows events, Docker events/logs, firewall/router logs, and application telemetry. Normalize sources into security events, authenticate sources where appropriate, and expose source health.

## Milestone 9: Distributed Sensors

Define authenticated sensor identity, forwarding protocol, health, disconnection handling, and deployment. Raspberry Pi sensors should focus on collection and local health; the server owns storage, detection, correlation, APIs, dashboards, and incidents.

## Milestone 10: Investigation, Hardening, and v1.0

- Add searchable asset/event/incident timelines, investigation notes, relationships, and exports.
- Harden secrets, authorization, least-privilege containers, network boundaries, TLS, database access, auditing, and rate limits.
- Add dependency/image scanning, backups and restore tests, retention, log rotation, health checks, restart/recovery tests, retries, and replay where practical.
- Maintain architecture, topology, threat model, detection catalog, schemas, API/deployment guides, troubleshooting, limitations, and reproducible lab scenarios.

Acceptance: demonstrate telemetry -> collection -> normalization -> persistence -> detection -> alert -> correlation -> incident -> notification -> dashboard investigation, including at least one repeatable controlled scenario.

## Development Sequence

1. Maintain the completed Milestone 1 contract and its regression coverage.
2. Maintain the completed Milestone 2 event, health, retention, and logging contracts.
3. Improve detections, alert lifecycle, and incidents.
4. Add API/dashboard and extract processes only when justified.
5. Add gateway, IDS, endpoint sources, and distributed sensors incrementally.
6. Complete hardening, recovery, and investigation workflows.

Use small changes with focused tests. Never simultaneously replace database architecture, event schema, process boundaries, network topology, and frontend.

## Data and Test Standards

PostgreSQL is the intended primary backend. Initial inventory entities are assets, addresses, and observations; later milestones may add event sources, rules, alert-event links, incidents, notifications/deliveries, and sensors.

Preserve source evidence, use transactions for related writes, and add indexes for demonstrated queries. Do not import SQLite automatically or rely on manual production schema changes.

Test only systems owned by or authorized for the project. Candidate lab scenarios are unknown-device discovery, isolated network scanning, repeated SSH failures, and correlation of failures followed by a successful login and suspicious traffic. Each scenario must identify telemetry requirements, expected events, false positives, visibility limits, and rollback.
