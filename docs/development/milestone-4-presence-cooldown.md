# Milestone 4: quiet repeated device connection alerts

Owner-selected behavior, 2026-11-19: allow the first offline alert and first
recovery alert, then limit repeats for that device for ten minutes. This
development policy is prepared and tested offline; production remains unchanged.

## Behavior

The opt-in admission setting is `presence_cooldown_seconds=600`. Each identified
device has separate offline and recovery timers for each network scope and
logical notification destination. A successful admission starts that transition's
timer. A repeat before 600 seconds is suppressed; at exactly 600 seconds it is
eligible again, subject to the other admission limits. Suppressed repeats do not
extend the timer. No delayed summary or catch-up notification is scheduled.

For example, if the first offline notification is accepted at 14:00:00 Vietnam
time and recovery at 14:00:30, repeated offline alerts are suppressed until
14:10:00 and repeated recovery alerts until 14:10:30. These are rolling intervals,
not clock-aligned ten-minute buckets. A device that remains unstable can produce
at most one ordinary offline and one ordinary recovery admission per destination
in each transition's rolling interval. The timers are independent, so subsequent
recovery messages are not promised to pair one-for-one with offline messages.

An admission is permission to queue a notification, not proof it was delivered.
Provider failure does not clear the timer; retries belong to the existing job's
bounded dispatch policy. All alert/event recording and presence-state changes
remain separate. A fixture with twenty alternating transitions must retain all
twenty original alerts while queueing only the first offline and recovery pair.

The additional cooldown applies only to the normal matched combinations:

| Alert | Originating event | Severity |
| --- | --- | --- |
| `DEVICE_OFFLINE` | `DEVICE_OFFLINE` | `WARNING` |
| `DEVICE_RECOVERED` | `DEVICE_ONLINE` / `DEVICE_RECOVERED` | `INFO` |

A valid normalized device MAC is required. Renaming the device or changing its
IP does not reset the timer. MAC-less/invalid-MAC alerts skip this additional
cooldown rather than merging unidentified devices. Different MACs, scopes,
destinations and transition types remain independent. This is MAC-based device
identity, not a guarantee across randomized/changed MACs.

Critical alerts, discovery alerts and mismatched/custom transition/severity
combinations do not use this extra limit. The existing severity, outstanding
capacity and fixed-window destination/group budgets still apply to every new
admission. This policy does not bypass those budgets or certify that all other
alerts will always be delivered.

## Development configuration and audit

```python
AdmissionPolicy(presence_cooldown_seconds=600)
```

Default and legacy profiles use **0**, meaning disabled. Accepted bounds are
0–3,600 integer seconds; booleans and malformed values are rejected. Old stored
profiles without this field decode as disabled and their recorded decisions are
preserved. Once a destination's admission profile is pinned, changing this field
conflicts instead of resetting its timer. Use a separately reviewed destination
version for activation or policy changes. Do not mutate stored profiles manually.

The lookup uses accepted admission history and an indexed, bounded newest-row
query while holding the existing destination policy lock. Competing writers
cannot admit two repeats together. Only committed accepted decisions anchor the
timer: rejected, rolled-back and replayed requests cannot move it. Restart does
not reset it. Terminal sent/failed jobs also retain their admission-based timer.

Pre-policy jobs have no fabricated decision or timer. They are preserved and
still count in the older capacity/window budgets; the first new tracked admission
starts the additional cooldown. Admission history must not be pruned independently
of replay and cooldown requirements. No retention or deletion is introduced here.

Suppression uses the existing `group-rate` audit reason. `/admissions --status
rejected --reason group-rate` lists repeated-alert budget or device reconnect
cooldown rejections; it does not distinguish those two causes. The displayed
window bounds describe the existing fixed-window admission budget, not the
rolling cooldown expiry. No snapshot/body is added to inspection output.

PostgreSQL migration **12** / SQLite schema **16** add only the accepted-group
lookup index. No table rewrite, backfill or production migration is performed.
Production rollout still needs compatible code, a backup and stopped writers.

## Validation and activation boundary

Seven pure policy tests passed. Eleven temporary SQLite backend checks passed
using the real repositories while bypassing the optional inventory/vendor package
facade; that narrower smoke is not full application integration evidence. Direct
host package discovery lacks `mac_vendor_lookup`; nothing was installed.

The frozen accepted-image suite passed all shared contracts on both
SQLite and a disposable PostgreSQL server, including parallel writers, full
decision replay/restart, exact rolling boundaries, unchanged alert history,
legacy policy compatibility, metadata inspection and upgrade rollback.
Owner execution passed **871 tests**, including **291 PostgreSQL** and **580
other unit/SQLite cases**, with zero skips, errors or failures. Test client and
container exits were 0; guarded cleanup passed and images were retained. The
Scapy import-time AF_NETLINK bind was blocked before OS execution; live packet
operations are outside this result. All 126 tested Python files match the source.
Report SHA-256:
`3c3cb0214489cf2c39e2c31879a5e23ff9108bc256e074a314f0c51b0f84aa81`.

Frozen source, review and private results:
`sentinel-acceptance/milestone-4-presence-cooldown-20261119.drezlsra`.
The fixture uses existing pinned images, network none, no credentials, a private
Unix socket and at most 640 MiB combined container memory. Wrapper syntax and
nine offline isolation/cleanup guard tests passed.

The running immediate notification sender is unchanged. No setting, bot command
or runtime queue integration enables this policy yet. Deployment and live
notification validation remain a separate reviewed step after the outbox sender
is integrated without duplicate immediate/outbox sends. Milestone 4 is ongoing.
