# Alerts and Notifications

`PresenceTracker -> DeviceEvent -> EventBus -> AlertEngine -> AlertHistory + persistence + notifications`

Security findings follow a separate canonical-event → detection → finding-storage
path and are reviewed through commands. A stored finding does not automatically
enter the presence-alert pipeline shown here. See the
[detection runtime boundary](../architecture/detection-engine.md#runtime-boundary).

The first complete monitor snapshot establishes a baseline. A partial router snapshot can confirm presence and cannot increment offline counters. The default alert rules apply to subsequent transitions:

| Event | Alert | Severity |
| --- | --- | --- |
| `DEVICE_DISCOVERED` (serialized as `NEW_DEVICE`) | `UNKNOWN_DEVICE` | `WARNING` |
| `DEVICE_OFFLINE` | `DEVICE_OFFLINE` | `WARNING` |
| `DEVICE_RECOVERED` (serialized as `DEVICE_ONLINE`) | `DEVICE_RECOVERED` | `INFO` |

Offline transitions are debounced; a continuously missing device does not alert every poll. Offline/recovered notification delivery is further filtered by the [presence notification policy](presence-notifications.md), which suppresses short flaps and supports a quiet-device list. Other change events can be persisted without a default alert rule. Discovery alerts do not imply a persistent trust policy.

## Providers

| Delivery | Required settings |
| --- | --- |
| Discord webhook | `DISCORD_WEBHOOK_URL` |
| Telegram Bot API | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` |

Providers receive device identity, event time, severity, and alert description. Provider failures are logged and isolated so another provider can continue. Zero providers is valid. Alert persistence is attempted before outbound delivery.

Milestone 4 development adds [scoped send-attempt history](../development/milestone-4-delivery-history.md)
to the integrated runtime. Each provider invocation has a separate start and
outcome record. Success means the provider call returned, not that a person read
the alert. A started row without an outcome means completion is unknown. Audit
failure preserves existing best-effort sending; no retry queue or automatic
resend is enabled. These changes are not deployed to the accepted running image.

An [explicit outbox](../development/milestone-4-outbox.md) adds frozen message
snapshots, logical destination identity, atomic claims and bounded dispatch in
development. Selecting `presence-cooldown` connects it to the runtime dispatch loop.
Generic transport errors stop as uncertain; real adapters have not been changed
to claim guaranteed non-acceptance for retries. Tests use fixture senders only.

Development [admission controls](../development/milestone-4-notification-policy.md)
now filter new outbox jobs by severity, active capacity and fixed-window noise
budgets, with durable rejection reasons. They do not rewrite alerts, resolve
findings or throttle HTTP attempts. No admission policy is connected to the
running immediate sender.

The owner-selected [device reconnect policy](../development/milestone-4-presence-cooldown.md)
adds an optional ten-minute rolling limit to ordinary offline/recovery admissions
for each MAC-identified device. The first offline and recovery are eligible
independently; repeats are suppressed while their original alerts remain in
history. Other devices and non-connection alerts retain existing admission rules.
This development policy is not enabled in the running sender.

The [queue-only intake slice](../development/milestone-4-queue-intake.md) adds an
explicit programmatic `create_runtime(queued_delivery=...)` option for integration
tests. It reuses live/durable history and selects queue admission instead of
immediate senders. Suppression or unavailable storage never falls back to sending.
Receipts mean admission, not delivery. The default CLI mode uses immediate sending. The following opt-in mode combines admission and dispatch.

Separate [destination dispatch pacing](../development/milestone-4-dispatch-cadence.md)
limits claim reservations for already admitted jobs. Its development policy uses
a ten-second interval and one in-flight claim per configured logical destination,
including across independent workers and restarts. This is not a shared-account
provider API quota. Cooldown mode configures pacing for its own destinations.

[Explicit remote adapters](../development/milestone-4-remote-delivery.md) add
immutable recipient checks, conservative retry/uncertain outcomes and persistent
shared provider waits/blocks. Their transports are tested only with synthetic
responses. The `presence-cooldown` mode pins configured recipients at startup and verifies their identity again before each send.

### Device reconnect notifications

Before opening the database, Sentinel checks the notification mode and validates
the configured cooldown recipients. For example, a missing expected Discord
channel ID causes startup to exit before it can upgrade an older database.

At startup, Sentinel saves the configured recipients, cooldown policies and send
intervals in one database transaction. If a saved recipient conflicts with the
configuration, startup fails and the database rolls back the whole set. Correct
the conflicting setting and retry startup.

Set `SENTINEL_NOTIFICATION_MODE=presence-cooldown` in the configuration for a future rollout.
Discord requires both the webhook and its expected numeric channel ID. Telegram requires the bot token and numeric chat ID.
The runtime keeps device transitions in history, admits the first offline and first recovery per device and destination,
and suppresses repeats of each for ten minutes. Existing severity, queue capacity and rate limits still apply.
The main loop services one due job per configured destination per sweep. An interrupted or ambiguous send stays available
for inspection through `/outbox`; a restart preserves the timer and pending jobs. A change to an already pinned recipient
fails configuration. Falling back to `immediate` stops queue processing and bypasses the cooldown for new alerts.
Security findings stay in `/findings`.

On a normal service stop (SIGTERM or Ctrl+C in the main CLI), the dispatcher
finishes recording the current send and checks for shutdown before starting
another job. Allow the service manager enough time for the provider call and
storage cleanup. A forced exit can still leave a job in flight.

Within one running dispatcher, the destination after the first attempted send
gets the first turn on the next sweep. Idle sweeps preserve that turn while
a provider is rate-limited. Restart resets the polling order. The database
continues to enforce the shared sending limit across restarts.

If the worker exits while a sender is handling a message, the job can still
show `in_flight` after restart. Once its lease expires, the next poll marks it
`uncertain`. The original attempt stays in the delivery history and subsequent
polls skip this job. Check the destination before deciding how to follow up.

A disposable SQLite regression exercises the process exit immediately after a
fixture sender records receipt. It reopens the database and checks the job and
attempt before expiry, at expiry and an hour after the original claim.


```text
sentinel notification test --provider discord
sentinel notification test --provider telegram
sentinel notification test --provider all
```

These commands send real connectivity-test messages.

## Live and Durable History

`AlertHistory` keeps at most 100 live alerts by default; `/alerts` shows the latest 10. `/status` also uses the live buffer. `/alert-history` queries SQL, which survives restart independently of the buffer.

Discord commands use a bot token, separate from its outbound webhook. Telegram uses the same bot token for polling and outbound delivery, but command authorization uses user IDs rather than the notification chat ID. See [commands](../commands.md), [storage](../architecture/persistent-storage.md), and [monitoring](monitoring.md).
