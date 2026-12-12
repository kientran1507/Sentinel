# Presence flap hold

Phones and other power-saving Wi-Fi clients often vanish from the router's client
list for a minute or two (Wi-Fi sleep, roaming between mesh nodes) and then come
back. The presence tracker records those transitions as `DEVICE_OFFLINE` and
`DEVICE_RECOVERED` events after three missed 30-second polls. The owner-selected
[ten-minute presence cooldown](../development/milestone-4-presence-cooldown.md)
limits repeats, but still lets the first offline and recovery pair of every
unstable period through, so a phone that naps every half hour still sends two
messages per nap.

`PresenceNotificationPolicy` (`services/alerting/presence_policy.py`) sits between
alert persistence and the notification manager (immediate providers or the
queued admission path). It changes only what is handed on for delivery: device
events, alert records and `/alerts` history are unchanged.

| Situation | Handed on for delivery |
| --- | --- |
| Offline alert | Held for the offline delay (default 300 s) |
| Device returns before the delay ends | Neither alert (flap) |
| Delay ends while the device is still gone | The held offline alert |
| Recovery after a handed-on offline alert | Recovery |
| Recovery with no known offline alert (for example after restart) | Recovery |
| Device in the quiet list | No offline or recovery alert |
| Unknown-device and every other alert type | Immediately, as before |

In `presence-cooldown` (queued) mode, held alerts then go through durable
admission, which applies the ten-minute per-device cooldown and records its
decisions in `/admissions`. Flap-held alerts never reach admission, so they do not
appear there; they are logged at INFO as `Presence notification suppressed`.
In `immediate` mode, where no admission exists, the policy applies the same
ten-minute repeat cooldown itself (offline alerts and their recoveries).

Held alerts are released by the monitor's after-poll hook, so the effective delay
rounds up to the next poll. They live in memory: a restart drops them, consistent
with the in-memory presence registry starting a new baseline.

## Settings

All are validated before storage opens; invalid values stop startup.

| Variable | Default | Meaning |
| --- | --- | --- |
| `SENTINEL_OFFLINE_NOTIFY_DELAY_SECONDS` | `300` | Hold time for offline alerts; `0` restores the previous behavior |
| `SENTINEL_OFFLINE_REPEAT_COOLDOWN_SECONDS` | `600` | Immediate mode only; queued modes always use admission's cooldown |
| `SENTINEL_QUIET_PRESENCE_MACS` | empty | Comma-separated MACs that never send presence alerts |

Values must be 0–86400 seconds; quiet entries must be valid MAC addresses.

## Randomized (private) MAC addresses

Android and iOS use a per-network randomized MAC by default (second hex digit
2, 6, A or E, for example `3a:b3:...`). It is usually stable for one network, so
it can go in the quiet list. If the phone re-randomizes, it appears as a new device
instead; turn that off for the home network in the phone's Wi-Fi settings.
