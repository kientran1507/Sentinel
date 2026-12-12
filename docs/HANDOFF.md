# Sentinel maintainer handoff

Prepared 12 December 2026. **Milestones 1–4 have completed development acceptance. The next decision is whether and when to activate Milestone 4 on the Pi.** The last verified production baseline is from 26 November. Docker access was unavailable during this handoff, so confirm the live versions before planning a change.

## What you are taking over

Sentinel runs on a Raspberry Pi 5. It tracks devices appearing and disappearing from the network, keeps their history in PostgreSQL, and evaluates security events against detection rules. The integrated Python process runs the monitor, command handlers and, when enabled, notification worker. SQLite supports development and local testing.

| Checkpoint | What it gives the operator |
|---|---|
| Milestone 1 · Inventory | A device can keep its identity when its IP changes. Earlier address assignments remain available for investigation. |
| Milestone 2 · Event history | Source observations and device transitions are stored in a common event format. Collector health records help explain gaps in visibility. |
| Milestone 3 · Detection | Seven rules produce findings linked to their evidence. SSH and local TCP cases were verified in bounded Pi tests. The network policy test used a user-space gateway. Whole-LAN visibility, kernel firewall enforcement and sustained throughput remain unverified. |
| Milestone 4 · Incident handling and notifications | Operators can acknowledge findings, link them to incidents, add notes and review timelines. Device alerts have a durable notification queue, delivery history and controls for repeated alerts. |

The owner's topology places the ISP router upstream of the main mesh access point, which serves the satellite APs. Sentinel's view of Wi-Fi presence depends on what the monitored device reports. A partial poll can establish that a device was seen; missing data alone should not trigger an offline alert. See the [project plan](../Sentinel_Project_Plan.md) and [networking notes](architecture/networking.md).

## Identify the right version

| Item | Last verified value |
|---|---|
| Pi checkout | `/home/melikecatto/Desktop/Sentinel`, branch `codex/router-and-reliability-improvements`. The owner prefers local commits; push only on request. |
| Development checkpoint | `079bef2` records Milestone 4 acceptance. The rehearsed application was built from `cd6b2e8`. |
| Production baseline, 26 November | `sentinel-runtime-1` used image `sha256:0b84cc9f787891b18f6f7a4d00b9620975fad663c51ee0ac44ef1afcafa57010`. Its recorded PostgreSQL application schema was 5. |
| Accepted Milestone 4 candidate | Image `sha256:9a6e5ec6e542f1fe483e82bdb13521c2fa7a196e0050186291a799c42eb8eaf7`. PostgreSQL application schema 15, SQLite schema 19. These numbers describe Sentinel's table layout. |

Start with these read-only checks in the Pi terminal. The Docker command prints only container names, image IDs and service state.

```bash
git -C /home/melikecatto/Desktop/Sentinel status -sb
git -C /home/melikecatto/Desktop/Sentinel log -1 --oneline
docker inspect --format '{{.Name}} image={{.Image}} status={{.State.Status}}' sentinel-runtime-1 sentinel-postgres
```

## Owner decisions to preserve

- **Security findings go to `/findings`.** Operators review and link them to incidents there. Device presence alerts are the messages eligible for chat delivery.
- **Wi-Fi cooldown is ten minutes.** A device's first offline and recovery alerts can each pass. Repeated alerts of the same kind for that device and destination are suppressed for ten minutes; the underlying transitions stay in history. Another device has its own timer.
- **Discord is the selected outbound destination.** One labelled Discord message was confirmed in the intended channel. Routine production delivery needs a rollout decision. Telegram can still serve authorized commands with its bot token and user allowlist.
- **An interrupted send stays uncertain.** The provider may already have received it. After the worker's lease expires, other queued messages may proceed. Use `/outbox` to inspect the attempt. Releasing an explicit provider block requires a Pi administrator, a preview and an audit record. [Operator recovery](development/milestone-4-remote-delivery.md#local-administrator-recovery)

## Next maintenance window

1. **Confirm the baseline and agree on downtime.** Compare the live image ID with the table above. Identify all database writers, including any separately running collector. Record the existing image, settings, scope and schema so rollback has a known target.
2. **Prepare a separate protected configuration.** Set `SENTINEL_NOTIFICATION_MODE=presence-cooldown` and pair the existing Discord webhook with its verified `DISCORD_EXPECTED_CHANNEL_ID`. Omit `TELEGRAM_CHAT_ID` from the outbound configuration and process environment for Discord-only delivery. Preserve bot allowlists. Keep the integrated runtime in scope `default` and the optional SSH collector in `lab`; mixing these scopes can make existing findings appear missing. Keep tokens, webhooks and backups outside Git.
3. **Back up before the first candidate start.** During the approved window, stop all writers, take a fresh PostgreSQL backup, restore it into a separate database and verify representative history with the old binary. Starting the candidate with valid settings can migrate the database immediately.
4. **Activate and verify.** Use the existing Compose project and the exact rehearsed image. Confirm one runtime is active, normal history is visible under `default`, and delivery decisions are visible in `/admissions` and `/outbox`. Keep the previous image, protected settings and backup through verification.
5. **If rollback is needed after migration**, stop writers, preserve the upgraded database and restore the pre-upgrade backup separately. Point the old application at that restored database. Account for events accepted and messages sent since the backup before resuming delivery. The old application rejects schema 15.

Use the [Docker deployment guide](deployment/docker.md) and [final Pi acceptance record](development/milestone-4-remote-delivery.md#final-pi-acceptance) during the window. Milestone 5 is the planned API and dashboard; confirm that scope with the owner before beginning it.

## Where to work and how to validate

| If you need to… | Start here |
|---|---|
| Trace a device disappearing | [Discovery and presence tracking](../services/discovery/) and [device alert behavior](monitoring/alerts.md). Follow the poll, presence transition, then alert. |
| Investigate a security finding | [Canonical events](../services/events/), [detection engine](../services/detection/) and [rule catalog](monitoring/detection-rules.md). Follow the finding's stored evidence references. |
| Diagnose a missing chat message | [Alerting and dispatch](../services/alerting/), [durable storage](../services/storage/) and [operator commands](commands.md). Check admission first, then the queued job and delivery attempts. |
| Change startup or packaging | [Runtime entry point](../scripts/sentinel.py), [mounted configuration loader](../scripts/container_entrypoint.py) and [Docker files](../infrastructure/docker/). |
| Run regressions | Follow [contributing](../CONTRIBUTING.md). Use disposable SQLite for quick feedback and a fresh, dedicated PostgreSQL database for SQL, migration and concurrency changes. The [test audit](development/integration-test-quality-audit.md) explains the historical coverage and its limits. |

The accepted 26 November run passed **1,012 tests, including 338 PostgreSQL executions**, with zero failures, errors or skips. The final rehearsal verified that a missing Discord channel ID leaves schema 5 intact, valid settings preserve the seeded event through upgrade, and a restarted worker keeps an uncertain message at one attempt. The previous binary successfully read the restored schema-5 backup. Private results are retained on the Pi under `~/sentinel-acceptance/m4-pre-migration-K31AcIKV/`, in `results/` and `full-suite/results/`.
