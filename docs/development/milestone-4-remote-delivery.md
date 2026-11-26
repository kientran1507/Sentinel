# Milestone 4: pinned remote adapters and shared rate-limit state

Development slice prepared on 2026-11-19. This adds explicit Discord/Telegram
queue adapters, durable remote identity pins and shared transport cooldowns.
Only synthetic HTTP replies and disposable databases are used for validation.
No live credentials, API probes, notification sends or production changes occur.

## Provider contracts and conservative choices

Discord supports fetching a webhook with its token, exposes its channel identity,
and can return a created message when execution uses `wait=true`. The adapter
requires that confirmation rather than relying on an empty response. Webhooks
can be moved between channels, so a webhook ID alone is insufficient to establish
the intended channel. [Official webhook reference](https://docs.discord.com/developers/resources/webhook)

Discord documents variable route/global limits, 429 delays, optional remaining
budget/reset headers and a global indicator. The adapter rounds valid fractional
delays upward and honors the longer supplied delay. It does not infer a fixed
provider quota from the development pacing interval.
[Official rate-limit reference](https://docs.discord.com/developers/topics/rate-limits)

Telegram identifies successful responses with `ok=true`; unsuccessful replies
can include an error code, a retry delay or a migrated chat ID. The adapter
requires numeric bot/chat identity and explicit message confirmation, honors a
valid flood-control delay, and refuses automatic chat migration.
[Official Bot API](https://core.telegram.org/bots/api#responseparameters)

These documents establish response formats. Treating an uncertain message POST
as unsafe to retry, blocking unverifiable destinations and pausing a wider shared
group are conservative Sentinel policy choices, not provider delivery guarantees.

## Explicit immutable adapters

`DiscordQueueSender` requires a standard HTTPS `discord.com` incoming-webhook
URL and an expected numeric channel ID. Thread/query variants, custom hosts,
userinfo, ports and redirects are unsupported. Before every POST it fetches
webhook metadata and compares webhook ID, channel ID and incoming-webhook type.
The POST uses `wait=true`, disables allowed mentions and verifies returned
message/webhook/channel identifiers. A changed destination stops dispatch.

`TelegramQueueSender` requires an explicit bot token and numeric chat ID. Mutable
username aliases are rejected. Before every POST, `getMe` must identify the bot
encoded by the token's numeric prefix. The returned message must confirm the
configured numeric chat. Neither migrated IDs nor unexpected response identities
replace the configured destination. There is no metadata cache or probe during
construction; metadata GETs happen only inside an explicitly invoked send.

Credentials stay in frozen in-memory adapter fields and are omitted from their
normal representations. Constructors read no environment or credential files.
Remote identities derive only from canonical public identifiers, not token text.
Rotating a token without changing its remote identity preserves the binding and
shared rate state. Configuration still needs protection: hashed IDs are not an
anonymity guarantee, and live server permissions are not verified offline.

The default HTTPS transport uses normal TLS verification, no environment proxy,
no redirects, no automatic retries and bounded response reads of 64 KiB. Its
timeout is explicit and bounded to 30 seconds per socket operation. JSON parsing
rejects duplicate keys, non-finite numbers and non-object replies. Exception
messages contain fixed categories rather than URLs, tokens, bodies or provider
descriptions. Direct HTTPS access is required; proxy/custom-endpoint deployments
need a separate reviewed transport. Slow responses can exceed a whole-request
wall-clock budget even with socket timeouts.

## Durable pins and explicit configuration

The caller first admits work under its explicit scope/destination/provider and
configures cadence, then explicitly pins the sender's `RemoteBinding` with
`configure_remote_binding()`. No remote pin is inferred from environment values,
an SDK label or the mere presence of a sender object. First pinning is refused
if any retained job for that label has already consumed an attempt, preventing
silent assignment of old attempted work to a new identity.

An identical pin is idempotent. Changing the identity/provider requires a new
reviewed destination version. Both dispatcher lookup and the public claim path
require the supplied immutable binding to match the stored pin. A legacy sender
without a binding cannot claim pinned work; a new HTTPS adapter cannot dispatch
unpinned work. No call or attempt is consumed for a mismatched mapping.

Pins contain digests for the recipient, resource, account and controlled provider
group, plus scope/label/provider/time. They store no tokens, URLs, raw remote IDs
or message bodies. They do not prove that the owner chose the correct remote
recipient; configuration must still be reviewed. Server-side channel changes
between verification and POST remain a race: a mismatched POST confirmation is
uncertain and blocks later work, but cannot undo an already delivered message.

## Outcome policy

| Result | Queue behavior |
| --- | --- |
| Verified message confirmation | `sent`; still not a human receipt |
| Metadata GET transport/5xx failure | Bounded retry is safe because no message POST occurred |
| Explicit valid 429 rejection | Retry after the later of provider delay and job backoff |
| Explicit selected 4xx rejection | Fail this job; authorization/not-found failures also block the affected group |
| Metadata identity mismatch or chat migration | Fail and block for review; never retarget |
| POST timeout/5xx, malformed confirmation or unknown response | `uncertain`; never automatically resend |
| Unusable 429 delay/scope | `uncertain` and block a conservative shared group; do not clamp and resume early |

A provider wait is an integer number of seconds after rounding, bounded here to
one day. Longer, missing or invalid rate instructions block instead of being
shortened. A retry still uses at most three original attempt slots. Metadata
verification counts as part of an attempt, even when no message POST follows.
The underlying transport performs one request invocation at a time, without an
internal retry loop. Discord metadata responses that indicate an exhausted route
stop before POST; successful message reset headers can pause later work as well.

## Shared pacing, cooldowns and blocks

Shared group keys are independent of logical label and network scope within the
same database. Telegram resource groups identify bot/chat and account groups
identify the bot. Because a Telegram flood response may not establish its precise
scope, it pauses that bot's controlled work. Discord resource groups identify
the webhook; a conservative common group coordinates all controlled Discord
webhooks/egress. This may pause more work than necessary and favors low-volume
safety over throughput. Separate databases and external clients are not included.

Claim reservations serialize on the destination profile, then sorted shared group
rows, then the job. Matching completions use the same lock order. All configured
aliases share the next-slot checks and at most one in-flight claim in the broader
controlled group. A claim reserves its destination's interval in these groups;
provider waits extend it. Alias creation, token rotation, process restart,
configuration replay and clock regression cannot reopen an existing future slot.

Provider feedback, outcome, retry due time and delivery audit commit together.
Even an exhausted/failed job retains the shared cooldown for other work. Claim
or completion rollback preserves prior state. Lost completion acknowledgement
does not reset a committed pause or resend terminal work. First outcome replay
retains its original effects and ignores later feedback for that same outcome.

The original remote-delivery slice stored persistent blocks. The subsequent
local administrator recovery procedure appears below. Repair/release requires a separately reviewed recovery workflow; a new
alias is not a workaround. Unknown in-flight work also blocks its shared group
until explicit existing claim expiry/recovery. Before releasing an unknown claim,
review whether an uncommitted rate response or live slow sender might remain.
No automatic expiry, worker or recovery service is enabled here.

This is controlled reservation pacing and response-driven backoff, not a complete
Discord bucket scheduler, Telegram quota certification or exactly-once delivery.
An expired sender can resume late, wall clocks can jump, and a response cannot
establish human receipt. Production worker shutdown, leases, fairness, reviewed
block release, cutover and real platform acceptance still need validation.

## Inspection and schemas

Scoped `/outbox-job` adds pin status, shared next-eligible time and a persistent
blocked-for-review indicator. Structured output omits the binding/group digests
and raw IDs. Shared timing may reflect other controlled scopes using the same
account; no other scope's job or alert records are returned. Reading metadata
does not configure, unlock, expire or send anything; read failures discard the
partial response and hide diagnostics.

PostgreSQL migration **14** / SQLite schema **18** add two empty tables,
`notification_remote_bindings` and `notification_transport_limits`, plus a group
lookup index. No existing work is automatically pinned or throttled. Older schema
fixtures remove the newer dependent pin table before dropping admission profiles.
Upgrade/rollback testing uses disposable databases only. Production still needs
backup, stopped writers and compatible code; no schema change is deployed here.

The current immediate sender and queue-only intake remain unchanged. Payload
formatters were extracted for reuse without changing legacy payloads. New adapters
are not registered in environment-based sending, CLI startup or a background
worker. Queue intake does not automatically configure remote pins or pacing.

## Runtime follow-up

The opt-in device notification runtime now polls the dispatcher. A stop request
during a send allows its outcome to commit before cleanup. A local process
rehearsal delivered SIGTERM inside a fixture sender and observed one sent job
and one queued job in SQLite. A separate abrupt-exit regression observed the
interrupted job become uncertain after lease expiry. Single-dispatcher rotation
was also checked with two backlogged destinations sharing one provider limit.
The isolated Pi run at commit `46495e5` passed all 998 cases, including
336 PostgreSQL executions, with zero skips. The shared-limit rotation test
passed on both databases. The process-exit and graceful-stop tests used SQLite.
Both labelled containers and the socket volume were cleaned up successfully. [Runtime workflow](../monitoring/alerts.md#device-reconnect-notifications)

### Before rollout

Check the service manager's configured stop grace period against the time needed
to finish a send and drain the runtime. Each remote sender makes a verification
request followed by a send request. The default 10-second socket timeout applies
to individual blocking operations. It supplies no end-to-end shutdown deadline.
Command threads and the monitor also have separate shutdown waits. The default
60-second job lease tracks an outstanding claim and serves a different purpose.
Measure shutdown in the intended deployment before choosing a grace period.

For a delivery marked uncertain, check the destination and the attempt history.
For a persistent provider block, inspect the job's block status and verify the
configured recipient. A block can cover multiple destinations or network scopes.
Keep automatic sending paused for that group pending operator review. Clearing a
shared block requires a recovery procedure with authority over the affected
group. The scoped job inspection command grants read access only.

### Local administrator recovery

On Debian, root or a process in the Pi's `sudo` group can run
`sentinel notification review-block`. Chat users have inspection access only.
Use a trusted installation and the intended database connection. Database
credentials and host file permissions still govern direct database access.
Development schema versions are SQLite 19 and PostgreSQL 15. The recovery CLI
opens an existing, matching schema and performs no migration. PostgreSQL uses
`SENTINEL_DATABASE_URL` from the administrator's process environment. For
SQLite, replace `--postgresql` with `--sqlite /path/to/existing.db`.

1. Verify the pinned recipient and investigate the original block. Quiesce all
   dispatchers that can use the affected provider before release. Check the
   provider for any uncertain delivery and keep that job's recorded outcome.
2. Preview the group. For example, run
   `sentinel notification review-block --postgresql --scope lab --destination discord-ops --level provider`.
   Select the resource, account or provider group that was blocked. Some levels
   map to the same group. Review every listed scope and destination.
3. To release that group, repeat the command with
   `--apply PREVIEW_ID --reason "Recipient and provider limits verified"`.
   Changed membership or a new block invalidates the preview. An affected
   in-flight job prevents release. The release and its audit row commit together.
4. To check the outcome after an interrupted terminal session, repeat the
   original preview command with `--receipt PREVIEW_ID`. It reports the local
   UID, time, reason and affected destinations for a committed release.
5. Resume the workers after reviewing the receipt and any remaining blocks.
   The provider wait, job states, attempt counts and delivery history survive
   release. A previously uncertain send stays uncertain.

### Pi acceptance on 25 November 2026

The owner inspected the running container and confirmed a 45-second stop timeout
with no custom stop signal. A disposable subprocess received SIGTERM from its
parent during a four-second simulated send and exited in 4.12 seconds. Reopening
SQLite showed one sent job and one queued job. This measured the CLI loop,
dispatch and database close with fixture services. Full deployment shutdown
under slow network and database conditions still needs a rehearsal.

The pinned Discord sender verified the intended channel and webhook, posted one
labelled fixture notification, and validated the provider's message confirmation.
The owner independently saw it in the intended channel. The expected channel ID
was supplied for this run only. Queue rollout and Telegram delivery were outside
this check.

The 1,002-case recovery suite passed on the Pi, including all 337 PostgreSQL
executions. An earlier run exhausted its disposable database disk during setup
for five cases. The successful rerun used the same source and a fresh 240 MiB
database filesystem. Both runs completed cleanup.

A separate PostgreSQL rehearsal backed up a schema-14 database with queued
work, an uncertain send and a provider block. The restored copy upgraded to
schema 15 and retained the delivery state. Two concurrent release requests for
one preview produced one winner and one audit record. The CLI used a fixture
administrator identity. The original backup source was checked afterwards.

If a worker disappears during delivery, its claim holds the shared slot until
expiry. In the PostgreSQL rehearsal another job waited at 59 seconds and could
send at 60 seconds. The interrupted job stayed uncertain through another poll.
An explicit provider block still requires the administrator review above.

## Validation

Twelve HTTP/model tests passed entirely with synthetic replies, including URL and
ID validation, metadata mismatch, reply confirmation, rate scope/delays, redirect
and proxy refusal, bounded reads and safe diagnostics. Seventeen new temporary
SQLite checks and 82 related backend regressions passed through real repositories
with the optional package facade bypassed. Those narrow backend checks do not
establish full package or PostgreSQL integration. Nothing was installed.

The owner-executed frozen SQLite/PostgreSQL run passed **973 tests**: **332
PostgreSQL** and **641 other unit/SQLite cases**, with zero skips, errors or
failures. Test client/container exits were 0 and guarded cleanup succeeded.
Images/reports were retained, and production was untouched. The network guard
blocked Scapy's import-time AF_NETLINK bind before OS execution; this does not
validate live packet operations.

All 135 tested Python files match the working source. Report SHA-256:
`7140f13b5b9f7342501aad11377c81c2f8ed5d62dcccd4683f745530b14000b0`.
Frozen source, execution review and private results are retained in
`sentinel-acceptance/milestone-4-remote-delivery-20261119.qz_c8_c7`.
It uses existing pinned images, network none, fixture credentials/transports,
temporary databases and a 640 MiB combined memory limit, with guarded cleanup.
Wrapper syntax, nine isolation/cleanup checks and Python 3.10 syntax/compilation
passed. This historical run used fixture credentials. The later Discord confirmation is recorded above.

## Deployment baseline check on 26 November 2026

Read-only inspection on the Pi identified the running Sentinel and PostgreSQL
images as the same images used for isolated acceptance. The runtime ran with
UID 10001, GID 1000, a read-only root filesystem and a 45-second stop timeout.
Its entry point runs `tini`, then Python's `scripts.container_entrypoint`, which
loads mounted configuration and executes `sentinel start`. The earlier
schema-14 upgrade rehearsal covered an intermediate development version. The
recorded deployed application's PostgreSQL schema is 5.

The current branch now includes the mounted configuration loader and the optional
collector's `--journal-directory` argument from the accepted deployment archive.
Both runtime and collector profiles rendered with example settings. A local run
passed 674 unit/SQLite executions, including startup with a missing recipient
pin. A separate rehearsal used the old SQLite implementation to create a schema-9
backup with a synthetic device event. With the candidate wheel, a missing Discord
channel ID left the candidate database byte-for-byte unchanged. Supplying the
fixture channel ID allowed schema 19 initialization and preserved the event. The
old implementation reopened a restored schema-9 copy and read the same event.

The first Docker rehearsal used the confirmed deployed base image and an offline
candidate wheel from commit `96ad898`. With the deployed UID/GID, read-only root
filesystem and 45-second stop timeout, the default entry point started the service
twice against a restored PostgreSQL fixture. The candidate upgraded application
schema 5 to 15 and retained a synthetic device event. The second start marked an
expired delivery uncertain with exactly one attempt. Both stops exited normally.
The old image rejected the upgraded schema and reopened a separately restored
schema-5 backup. The original fixture also stayed at schema 5. The runner
reported successful cleanup. This run predates the missing-channel validation fix.

### Intended Discord configuration

In the saved runtime configuration, both providers have outbound settings, the
expected Discord channel ID is absent, and the notification mode is unset. This
describes the saved file. Process environment settings take precedence. For a
future Discord-only cooldown rollout, prepare a **separate protected configuration**
with these changes:

- Select `SENTINEL_NOTIFICATION_MODE=presence-cooldown`.
- Pair the existing Discord webhook with the independently verified numeric
  `DISCORD_EXPECTED_CHANNEL_ID`.
- Omit `TELEGRAM_CHAT_ID` from both the candidate file and its process
  environment. A Telegram bot token and user allowlist can still serve commands.
  Preserve the command allowlists and existing monitoring scope.
- Keep the integrated runtime in `default` and the optional SSH lab in `lab`.
  Rendering the old Compose file with the saved settings would inject `lab`
  into the runtime environment and override its protected file. The corrected
  Compose file takes the runtime scope from that file and still passes `lab`
  to the SSH collector.

The live Discord acceptance covered one labelled test message. Enabling routine
delivery, selecting a maintenance window and applying the database upgrade are
separate deployment decisions. Security findings remain in `/findings`.

### Final Pi acceptance

On 26 November 2026 the owner ran the final rehearsal with the application from
commit `cd6b2e8` and image
`sha256:9a6e5ec6e542f1fe483e82bdb13521c2fa7a196e0050186291a799c42eb8eaf7`.
A missing expected Discord channel ID left PostgreSQL application schema 5
intact. Valid settings upgraded the restored database to schema 15 and preserved
the seeded event. After worker restart the interrupted message stayed uncertain
with one attempt. Shutdown exited cleanly. The old image rejected schema 15
and read the event from the separately restored schema-5 backup.

The full suite passed all 1,012 cases, including 338 PostgreSQL executions, with
zero failures, errors or skips. Both fixtures reported successful cleanup.
This closes Milestone 4 development acceptance. Production activation requires
a separate maintenance window, backup and deployment decision.
