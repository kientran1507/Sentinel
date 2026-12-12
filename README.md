# Sentinel

Sentinel discovers LAN devices, monitors ZTE H3601P client presence, records inventory and history, and sends alerts through Discord and Telegram. It runs as one Python process with modular discovery, storage, alerting, and command services.

Milestones 1 and 2 have completed implementation acceptance: durable inventory and address history, canonical source/transition events, ZTE collector health, explicit retention, and structured JSON logs/redaction. See the [inventory acceptance](docs/development/milestone-1-acceptance.md), [event-pipeline acceptance](docs/development/milestone-2-acceptance.md), and [deployment limits](docs/PROJECT_STATUS.md). No automatic cleanup is enabled; website work remains deferred.

Milestone 3 completed bounded detection-engine acceptance on 2026-11-17. It adds seven detection rules, durable findings with evidence, configurable thresholds, scoped canonical JSONL import, and audited finding resolution. Genuine SSH and local TCP labs and an owner-approved equivalent user-space gateway policy passed. This does not establish general LAN/IDS visibility or kernel firewall enforcement. [Acceptance results](docs/development/milestone-3-pi-acceptance-20261117.md), [detection engine](docs/architecture/detection-engine.md)

Security findings are currently reviewed through commands. Automatic Discord and
Telegram alerts still originate from device presence events; a saved detection
finding does not automatically create a notification.

For the accepted version, operator decisions and next rollout steps, see the [maintainer handoff](docs/HANDOFF.md).

## Setup

Milestone 4 development adds audited finding acknowledgement and explicit
investigation cases with finding links, notes and timelines. It also adds scoped
notification send-attempt history with read-only inspection. These commands and
additive schema changes are not deployed to the accepted running image.
[Acknowledgement](docs/development/milestone-4-acknowledgement.md),
[incident workflow](docs/development/milestone-4-incidents.md),
[notification history and validation](docs/development/milestone-4-delivery-history.md)

An [explicit durable outbox](docs/development/milestone-4-outbox.md) now supports
offline-tested controlled dispatch. The development runtime can now send admitted presence alerts when the owner explicitly selects the cooldown mode described below.
Its [admission controls](docs/development/milestone-4-notification-policy.md) now
enforce severity, queue capacity and repeated-alert budgets with durable decisions.
[Queue inspection](docs/development/milestone-4-outbox-inspection.md) adds scoped
read-only queue, job and suppression-decision commands. Its isolated regression
passed all 847 tests, including 280 PostgreSQL cases, with no skips.
An opt-in [device reconnect cooldown](docs/development/milestone-4-presence-cooldown.md)
now limits repeated offline/recovery admissions per device for ten minutes.
Its isolated regression passed all 871 tests, including 291 PostgreSQL cases,
with no skips. It is not active in the running sender.
[Destination dispatch pacing](docs/development/milestone-4-dispatch-cadence.md)
adds explicit durable send intervals and one in-flight claim per configured
destination. Its isolated regression passed all 900 tests, including 305
PostgreSQL cases, with no skips. No worker is activated.
[Queue-only intake](docs/development/milestone-4-queue-intake.md) adds an explicit
programmatic startup route that admits alerts without immediate-send fallback.
Its isolated regression passed all 927 tests, including 315 PostgreSQL cases,
with no skips. Normal CLI startup remains immediate.
[Pinned remote adapters](docs/development/milestone-4-remote-delivery.md) now add
explicit recipient checks, shared cooldowns and conservative provider outcomes.
Their isolated regression passed all 973 tests, including 332 PostgreSQL cases,
with no skips. The optional cooldown mode uses these adapters.

Use Python 3.10 or later, as required by the package metadata. Pi acceptance used Python 3.11; full runtime validation on Python 3.10 and other interpreter/dependency combinations remains separate.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

On Linux, activate with `source .venv/bin/activate`. Create a local `.env` from `.env.example` only if it does not already exist. Configure the router and desired notification providers, then run:

```powershell
python -m scripts.sentinel start
```

The installed `sentinel start` command is equivalent. The runtime loads the repository-root `.env` without overriding variables already in the process environment. Keep local configuration and inventory databases out of Git.

## Configuration

Linux Docker packaging provides one integrated runtime and an independent SSH
collector, using an existing PostgreSQL deployment. See the
[Docker deployment guide](docs/deployment/docker.md) for builds, mounted
configuration, journal access, acceptance, and rollback. Runtime image build,
bounded SSH collection, integrated runtime operation, and controlled restart
acceptance passed on the Pi. Sustained workload and live activity-source checks
remain open.

| Variable | Use |
| --- | --- |
| `ZTE_ROUTER_URL` | Router base URL |
| `ZTE_VERIFY_TLS`, `ZTE_CA_FILE` | HTTPS verifies the router certificate by default. Supply a trusted PEM CA file for a private certificate authority. |
| `SENTINEL_NOTIFICATION_MODE` | Defaults to `immediate`. Select `presence-cooldown` to dispatch admitted alerts with persistent ten-minute repeat limits. |
| `DISCORD_EXPECTED_CHANNEL_ID` | Numeric channel ID required for Discord in cooldown mode. |
| `ZTE_USERNAME`, `ZTE_PASSWORD` | Required router credentials |
| `ZTE_RSA_PUBLIC_KEY` | Optional RSA public key; literal newline escapes are supported by the runtime loader |
| `SENTINEL_STORAGE_BACKEND` | `sqlite` or `postgresql`; defaults to `sqlite` |
| `SENTINEL_DATABASE_PATH` | SQLite path; defaults to `data/sentinel.db` relative to the working directory |
| `SENTINEL_DATABASE_URL` | Required PostgreSQL connection string when that backend is selected |
| `SENTINEL_NETWORK_SCOPE` | Logical network boundary; defaults to `default` |
| `DISCORD_WEBHOOK_URL` | Outbound Discord alerts |
| `DISCORD_BOT_TOKEN` | Inbound Discord slash commands |
| `DISCORD_ALLOWED_USER_IDS` | Comma-separated numeric command-user IDs |
| `DISCORD_GUILD_ID` | Optional guild for faster command synchronization |
| `TELEGRAM_BOT_TOKEN` | Telegram commands and notifications |
| `TELEGRAM_CHAT_ID` | Outbound notification destination |
| `TELEGRAM_ALLOWED_USER_IDS` | Comma-separated numeric command-user IDs |
| `SENTINEL_TEST_DATABASE_URL` | Dedicated PostgreSQL integration-test database |

PostgreSQL is the intended production backend; SQLite supports local development. Backend failures never trigger an automatic switch or inventory import. Disposable PostgreSQL integration coverage and remaining operational limits are recorded in [project status](docs/PROJECT_STATUS.md). See [storage](docs/architecture/persistent-storage.md).

## Usage

- Use `/devices`, `/status`, `/alerts`, `/events`, `/alert-history`, `/findings`, `/finding`, `/resolve-finding`, and `/help` from an authorized account. Discord uses native underscore names where documented, such as `/resolve_finding`.
- `/devices` uses persistent assets when available and overlays current registry status. It never starts a scan.
- `python -m scripts.sentinel devices --refresh --json` polls the router once. The standalone CLI device command uses its own registry, not the persistent-inventory command handler.
- Run an explicit discovery scan with `python scripts/discover.py <CIDR> --method both --orchestrator`.
- Add `--resolve-hostnames` for enrichment and `--persist` for storage. These options apply to the orchestrator path. Unlike the integrated runtime, the discovery helper does not load `.env`; it uses process environment configuration.

See [commands](docs/commands.md) and [discovery](docs/monitoring/device-discovery.md) for options and limits.

## Development

Run `python -m scripts.local_lab --full-suite` for an isolated native PostgreSQL
lab using the existing local binaries. It runs detection/recovery, a capped batch
and replay, and all tests, then verifies cleanup of its temporary cluster.
[Local lab setup and reports](docs/development/local-lab.md)

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

Tests use mocks and temporary SQLite databases. PostgreSQL integration cases require a dedicated disposable test DSN and are skipped when it is absent. Read [contributing](CONTRIBUTING.md) before changing behavior.

The [integration-quality audit](docs/development/integration-test-quality-audit.md)
separates real component/database coverage from fixture and end-to-end limits.
The [follow-up](docs/development/integration-quality-followup.md) records the
981-case accepted parser checkpoint and bounded assertion checks.
[Validation profiles](docs/development/test-validation-profiles.md) propose
smaller feedback selections without deleting tests or changing CI.

## Documentation

- [Architecture](docs/architecture/overview.md), [components](docs/architecture/components.md), and [asset identity](docs/architecture/asset-identity.md)
- [Monitoring](docs/monitoring/monitoring.md), [alerts](docs/monitoring/alerts.md), and [troubleshooting](docs/troubleshooting/common-issues.md)
- [Project status](docs/PROJECT_STATUS.md) and [long-term plan](Sentinel_Project_Plan.md)
- [Deployment](docs/deployment/docker.md) and [release history](CHANGELOG.md)

REST API, dashboards, metrics export, and production container manifests remain planned work. License: [MIT](LICENSE).

For a plain-language comparison of Milestones 2 and 3 and the next development
step, see the [final review](docs/development/milestone-3-final-review-20261118.md).
