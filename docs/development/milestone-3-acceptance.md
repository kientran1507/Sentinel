# Milestone 3 Acceptance

Milestone 3 adds a reviewable record of suspicious conditions detected from Sentinel's collected evidence. All seven planned rule IDs are implemented with durable findings and audited operator resolution. Activity rules have a validated canonical import path and controlled synthetic acceptance on both backends. Bounded live producer and lab acceptance completed on 2026-11-17 within the owner-approved equivalent gateway scope. See the [final Pi results and limits](milestone-3-pi-acceptance-20261117.md).

## Closeout Status

The owner requested publication of the reviewed development checkpoint at noon
on 2026-11-13. The [Pi handoff](milestone-3-pi-handoff.md) records safe source
retrieval, operator-reported offline results, and the execution-plan revisions
needed for isolated test approval. The recovery-only Phase 1 subsequently passed
under a separate single-run approval, as recorded below. Publication does not authorize
deployment or close the live acceptance gates.

The 2026-11-13 closeout review found all planned detection features implemented.
Overall Milestone 3 remains open for the live acceptance gates below. Existing
Docker runtime, bot-command, restart, synthetic-rule, and normal-workload results
remain accepted within their recorded boundaries. The newer recovery, watch-summary,
and labelled-review tools are published review source beyond the accepted Pi image.

The remaining sign-off requires:

On 2026-11-15 the owner explicitly deferred live checks and requested completion
of local work. The gates below remain pending; this deferral does not waive them.

- [ ] Labelled live NET-001/002 observations from an approved connection producer,
  with endpoint visibility and negative controls verified.
- [ ] Live AUTH-001/002 scenarios from approved sources/accounts, with distinct
  source addresses and isolated scenario record selections.
- [ ] Individual firewall decisions with owner-approved policy attribution for
  NET-003. Rule counters and NFLOG configuration alone do not supply those decisions.
- [ ] Owner-reviewed live labels, investigated mismatches, and an accepted policy
  baseline for false-positive review.
- [ ] Pi/PostgreSQL ingestion latency, sustained throughput, and saturation results
  against an agreed workload and resource budget.
- [ ] Representative source/storage interruption, shutdown, and recovery results
  using approved isolated resources, including unsaved records and expired gaps.

The local lab now exercises a real clean stop/restart of its own native
PostgreSQL, preserving committed records, buffering unsaved input, reconnecting,
and verifying finding/evidence/state after replay. This supplies local
clean-stop recovery evidence. Representative Pi/load, crash, network partition,
and live source-gap coverage remain part of the open gate above.

The opt-in local `--load-check` adds short, fixed 10/50/100-event-per-second
stages with explicit service/scheduled latency, start lag, retained-count/replay
checks, and deadlines. This provides repeatable local offered-rate measurements.
No production latency objective or saturation threshold is inferred, and the
Pi capacity gate remains open.
[Probe profile and limits](local-lab.md#offered-rate-check)

The additional opt-in `--crash-check` verifies WAL recovery after immediately
stopping only the disposable native lab database. It checks committed records,
buffered recovery, evidence, lifecycle state, and replay separately from the clean
stop case. This supplies local database-process interruption coverage; host
power loss, network partition, live source gaps, and representative Pi results
remain open. [Abrupt interruption procedure](local-lab.md#abrupt-database-interruption)

The local checkout cannot establish these host measurements or supply the missing
source and policy approvals. Keep the existing runtime running while the owner
and Pi operator prepare those inputs. Do not close the milestone or start its
dependent rollout based solely on synthetic regression results.

## November 15–16 Pi Readiness Checkpoint

The owner supplied successful host-console results for the following checks.
These establish readiness and synthetic behavior; no live SSH attempt is recorded.

| Check | Recorded result | Boundary |
| --- | --- | --- |
| Accepted runtime | Pinned image running with zero automatic restarts; CLI and dependency checks passed | Point-in-time inspection, not continuous health certification |
| Database freshness | PostgreSQL schema 5; fresh DHCP and mesh evidence in scope `default` | Read-only queries; no migration performed |
| Mounted SSH journal preview | Three completed polls, each with 3 events, 6 ignored and 0 rejected; no pending/dropped records; clean exit 0 | Preview without apply; repeated observations are not nine unique events |
| Original synthetic SSH workflow | Accepted container imported 7 failures and 1 success, retained one AUTH-002, and preserved full payload/lifecycle/evidence on replay | Disposable SQLite, synthetic input, no AUTH-001 positive or live-source claim |
| Disposable SSH image | Built Linux ARM64 image `sha256:a72c3e36dd35d5d1522528aef26a76116610985d51ec325d014bd697409e2026`; static audit passed | Local image export inspection; no listening server or authentication test |
| Original lab preparation | Disposable files prepared; owner-run network-disabled `sshd -t/-T` checks passed for all three original source contexts | Management SSH untouched; target startup and attempts excluded |
| Namespace variant | Manifest, local collision preflight, network-disabled variant configuration, and accepted-image synthetic checks passed | No namespace or target created; external allocation and live reachability unproved |

The disposable image's package inventory matched its installed package database.
OpenSSH server/client version was `1:9.2p1-2+deb12u10`; no host-key artifacts were
found in its exported layers. The static report SHA-256 was
`07c50060fe8ac7dc8b81166645f1046664ad28d05af6a26cc52edffa79c1d979`.
The auditor relies on a trusted local export; it is not independent layer or
supply-chain attestation.

The namespace variant replaces the iPhone with a proposed Pi network namespace.
It tests three distinct source addresses, not three physical devices or external
LAN paths. Windows independently verified its archive SHA-256
`7b78bcd9a0180c642e4bb114f738739a69856c21c8ab0c545a63b9673dbd4f40`,
manifest, 20 offline tests, shell syntax, and actual SQLite detection/replay.
The owner-run variant synthetic verification SHA-256 was
`674f6e40c21eaead696b36ab0128f125f42e0265521a341352781ae4f59de618`.

The bounded ban-policy review found no authentication-triggered management ban
within its inspected scope, with specific unreadable configuration retained as
residual uncertainty. The subsequent allocation evidence below narrows the
remaining uncertainty to default pools and external reservations. Namespace setup,
target startup and the proposed seven-failure/one-success run remain pending.
iPhone client controls remain unverified separately. The proposed run tests
AUTH-002 only and does not close any other live or workload gate.

The subsequent owner-console allocation collector completed with all recorded
per-check exits, collector exit and report-write exit equal to zero. Its saved
report was read directly through the Pi bridge. Explicit allocations were
disjoint from the proposed test subnet: Docker bridge networks in
`172.17.0.0/16` through `172.22.0.0/16`, Kubernetes node Pod allocation
`10.42.0.0/24`, ServiceCIDR `10.43.0.0/16`, and WireGuard interface subnet
`10.8.0.0/24`. A separate owner-console read of the selected Flannel runtime
fields confirmed the full Pod network `10.42.0.0/16` with IPv4 enabled. The
saved result was read directly through the bridge; no repeated inventory was
needed. None of those explicit ranges overlaps `10.203.77.0/30`.

The Docker default-pool query returned null; it did not enumerate reserved
defaults. External/router reservations remain unconfirmed. These limits do not
invalidate the completed checks or establish blanket allocation freedom.
Do not rerun passed checks merely because an unrelated permission is denied.

The next execution decision is limited to the reviewed namespace setup,
route-only validation and guarded cleanup, after the owner resolves or explicitly
reviews the remaining allocation uncertainty. The current setup script requires
allocation confirmation; do not pass that flag as though unknown reservations
were verified. Target startup and the seven-failure/one-success attempt budget
remain separate, pending actions. The variant validates three source addresses;
it does not require completing the independent iPhone client review.

On November 16 the owner connected the Pi through the desktop SSH bridge and
authorized direct chat coordination. File review and result collection can now
use that bridge. The Pi agent's Docker/protected-host execution restrictions
remain in force; direct coordination does not grant additional execution rights.

## Verified Implementation

| Requirement | Implementation | Regression coverage |
| --- | --- | --- |
| Versioned rule and finding contracts | Validated registry, immutable findings, UTC timestamps, deterministic policy-aware IDs | `TestDetectionContract` in `tests/test_detection.py` |
| Unknown-device detection | ASSET-001 v2 checks current trust for associated startup DHCP/mesh, ARP/ICMP, and presence-discovery evidence | Shared `DetectionIngestionContract`, including trusted/missing identities, promotion, restart, retry, and retained v1 history |
| Repeated collector failures | OPS-001 groups stored failures by source, collector, scope, policy, and fixed UTC window | Thresholds, replay, restart, late arrival, recovery, and time boundaries |
| Network scan and sweep | NET-001 counts distinct ports per source/target/transport and NET-002 counts distinct destinations per source/transport | Shared `ActivityDetectionContract`, duplicate traffic, scope/sensor isolation, late evidence, independent ingestion writers, and timestamp boundaries |
| Authentication failures | AUTH-001 groups one source/target/service/account and AUTH-002 counts distinct sources per target/service/account | Synthetic thresholds, exact account/service/target separation, replay, and restart |
| Restricted-access review | NET-003 evaluates explicit policy-labelled denials per flow/policy/window | Denial thresholds and policy separation with retained canonical evidence |
| Explicit evidence ingestion | Bounded scoped JSONL preflight, preview default, explicit apply, strict replay/conflicts, and isolated detection dispatch | `tests/test_telemetry_import.py`, including no-storage preview, full-file preflight, input limits, partial failures, and real CLI-to-finding flow |
| Confirmed host sources | Read-only SSH journald outcomes, interface statistics, nftables/IPv4/IPv6 iptables counters, and protected export files | `tests/test_host_telemetry.py`, including the supplied accepted/PAM examples, synthetic failures, redaction, unavailable sources, bounds, and host CLI-to-finding flow on both backends |
| Host retention | Configurable 30-day preview, exact scope/source/collector selection, explicit bounded apply | Preview/apply and preserved evidence references on both backends, with CLI failure redaction |
| Periodic host workflow | Explicit preview/apply watch, per-source isolation, bounded retry buffer, fresh-connection recovery, and graceful Ctrl+C/SIGTERM shutdown | `tests/test_host_monitor.py` on both backends, including partial writes, replay, buffer drops, ownership cleanup, and signal restoration |
| Watch coverage summary | Shutdown retains cumulative accepted/rejected/drop counts and source-status counts after later recovery | Shared `HostMonitorContract`, including bounded runs, interrupts, replay totals, and retained database rows |
| Controlled source-gap acceptance | Saturated export tails, byte limits, retained-history reread, and expired unread records | Shared `HostMonitorContract` uses real bounded export reads and SQL persistence on both backends |
| Operator configuration | Both startup commands accept bounded failure-count and window options | `tests/test_sentinel_cli.py` and runtime factory wiring in `tests/test_runtime_persistence.py` |
| Activity policy tuning | Startup, import, and host watching accept bounded per-rule thresholds/windows, reject duplicate IDs, and retain default policies for other rules | Shared custom-policy import and host recovery contracts on both backends, plus CLI validation before side effects |
| Repeatable activity acceptance | Explicit synthetic scenarios check all five activity rules, negative controls, evidence, connection restart, and replay | `tests/test_detection_acceptance.py` and its shared PostgreSQL contract |
| Labelled activity review | Fully partitioned datasets, isolated scenarios, exact expected counts, policy comparison, and strict error handling | `tests/test_activity_evaluation.py` and its shared PostgreSQL contract |
| Controlled recovery acceptance | Process-local injected source/write failures, bounded loss accounting, retained findings/state, and replay | `tests/test_recovery_acceptance.py` and its shared PostgreSQL contract |
| Container operation | Docker image/Compose profiles, mounted configuration, explicit journal-directory reads, and graceful runtime SIGTERM | `tests/test_container_entrypoint.py`, runtime signal tests, journal adapter/CLI tests, and separate image/Compose validation |
| Durable findings and evidence | Atomic first-match insert, retained reference IDs, scoped current-event inspection | Shared `DetectionRepositoryContract` on SQLite and PostgreSQL |
| Lifecycle consistency | Explicit resolution, first committed timestamp wins, evidence preserved | Concurrent resolution, rollback, replay, and restart cases |
| Audited operator resolution | Existing allowlists/rate limits, required bounded reason, scoped atomic state/audit write, inspectable operator attribution | Shared repository and command contracts, independent concurrent writers, old-resolution upgrades, authorization, and failure rollback |
| Finding delivery policy | Command-based finding review with existing legacy alert delivery | Startup findings with zero legacy discovery notifications, followed by one existing notification for a later device |
| Failure isolation | Rule and finding failures are isolated after canonical persistence | Failed rules/writes and retry; monitor paths independently retain findings and existing presence alerts |
| Scoped operator review | Allowlisted `/findings` and `/finding`, bounded cursor paging and display fields | Shared `FindingsCommandContract` in `tests/test_findings_commands.py` |
| Safe upgrades | Detection schema upgrades are transactional; newer unsupported schemas fail initialization | Upgrade/rollback cases and future-schema rejection on both backends |

Shared contracts run against temporary SQLite databases and independently isolated PostgreSQL schemas in a disposable database. Live network sources and notification adapters are mocked. The project status records the latest full-suite result. [Validation results](../PROJECT_STATUS.md#verification-boundaries)

Finding persistence and legacy presence notification are separate outputs of the
monitor paths. This acceptance does not establish automatic finding-to-alert
forwarding or a complete running-source-to-delivered-security-message pipeline.

## Completion Gates

The [offline labelled evaluator](labelled-activity-evaluation.md) provides a
repeatable way to compare approved observations and policy settings. It preserves
original event identities and grouping while isolating scenarios in temporary
in-memory storage. Its synthetic regression coverage establishes tool behavior;
the labelled live false-positive review remains pending.

### Controlled Recovery Check

Run the standalone recovery harness in a separate process after deploying the
script. Preview loads no configuration and opens no storage.

```sh
python -m scripts.validate_host_recovery --scope lab
python -m scripts.validate_host_recovery --scope lab --apply
```

Apply uses the configured backend and its normal schema initialization. It retains
labelled synthetic evidence under a unique `recovery-` collector prefix. Confirm
the backend and scope before applying. No real login attempts or host commands
are issued. Fault injection affects only the acceptance process, so do not import
and run this harness inside the integrated runtime.

| Case | Expected outcome |
| --- | --- |
| Source unavailable | Another source continues persisting; the unavailable source later recovers |
| Storage initialization fails | Five buffered records persist on the next poll |
| Partial write | Two committed records remain; the three unaccepted records retry |
| Ambiguous write | Three records commit before an injected error; retrying the last three creates no duplicates |
| Buffer overflow | A two-record buffer reports three intentional drops; the retained two persist without a finding |
| Pending shutdown | Five unsaved records remain visible at shutdown; a new monitor starts empty and rereads the retained fixture |

A successful run generates 30 records, stores 27 unique records, accounts for
three deliberate drops, and retains five AUTH-001 findings. Independent connections
verify evidence and open lifecycle state before and after replay. Unrelated records
are preserved. Failed runs retain any records already committed.

The shutdown case replaces a monitor within the acceptance process. Its fixture
provides rereadable input; the pending queue remains in memory and is not durable.
These checks do not establish real network-outage timing, OS-process crash
recovery, source retention coverage, or sustained throughput. Those deployment
gates remain open. The current accepted Pi image predates this script; use the
[read-only script mount](../deployment/docker.md#controlled-recovery-check) or a
separately reviewed updated image.

### Pi Phase 1 Recovery Checkpoint

On 2026-11-13 the owner reported a successful recovery-only run against isolated
disposable PostgreSQL, using published source commit
`6a5e4f3b61ee8ec7710402f67e8e988e24e28a96` and run identity
`m3r-20261113-6a5e4f3-e46a2ca2`.

| Case | Retained records | Findings |
| --- | ---: | ---: |
| Source | 5 | 1 |
| Initialize | 5 | 1 |
| Partial write | 5 | 1 |
| Ambiguous write | 5 | 1 |
| Overflow | 2 | 0 |
| Pending shutdown | 5 | 1 |
| Total | 27 | 5 |

The run generated 30 records. Three were deliberately dropped in the overflow
case; they are expected loss and are not claimed recovered. Evidence retention
and replay checks passed. The source case accepted five records initially, then
reported `idle` with zero accepted/pending/dropped. The other five recovered polls
reported `healthy`, zero pending, and zero new drops.

Both test containers stopped with exit code 0 and PID 0. No forced termination
or cleanup failures were reported. All five production-guard samples passed;
the accepted runtime retained restart count 0 and production PostgreSQL stayed
healthy. Credentials, `.env`, bots, and existing database resources were preserved.

The reviewed runner's SHA-256 is
`dd0c850aebd9dad21f0f06b6e4ed3c5a752ff5e37e949544409c864b814aca7a`.
Its test file's SHA-256 is
`ee62d198418cc8b32387900a7d00d2e92a1211fdfdb5e814e267bf7163f72907`.
All 13 offline regression/safety tests also passed during independent Windows
review before execution. Their temporary-SQLite report test adapted only the
backend discriminator; the subsequent Pi run used actual PostgreSQL.

The owner retained checksummed evidence on the Pi at
`/home/melikecatto/sentinel-acceptance/2026-11-13/handoff/phase1/outputs/m3r-20261113-6a5e4f3-e46a2ca2/RESULT.md`.
Both stopped test containers, the internal network, and the data volume remain
retained. The single-run approval is consumed; replaying this phase or removing
those resources requires a separate owner decision.

This closes controlled process-local fault acceptance against disposable
PostgreSQL. Actual database/network interruption, sustained throughput, live
source coverage, and false-positive acceptance remain open.

### Live Acceptance Still Required

The reviewed [live-source proposal](milestone-3-container-live-source-proposal.md)
records the read-only source inventory and owner decisions. Before live SSH apply,
define exact per-scenario record selection because collector labels do not isolate
overlapping journal lookbacks. Actual live endpoints/budgets remain unapproved.
The Phase 1 grant covered only the completed isolated recovery run; additional
fault operations remain pending. Five existing IPv4 NFLOG rules use group 100, with
readable event delivery, consumer ownership, and policy attribution still unverified.

| Gate | Current state | Required next step |
| --- | --- | --- |
| NET-001 and NET-002 | Passed 20 genuine local TCP accepts, nine/ten boundaries, two findings and full replay | No repeat required; LAN/IDS and dropped/refused traffic remain outside this lab |
| AUTH-001 and AUTH-002 | Passed genuine disposable-sshd outcomes, four/five and distinct-source controls, full replay and guarded cleanup | No repeat required; three source addresses do not establish three physical devices |
| NET-003 | Passed explicit owner-approved user-space forwarding policy: deny/no upstream, allow/one upstream, one finding and full replay | Equivalent gateway scope accepted; kernel firewall decision delivery remains unverified |

The rule catalog describes required evidence, false positives, suggested responses, and controlled validation for each rule. [Rule catalog](../monitoring/detection-rules.md)

Gateway enforcement and live IDS collection have their own later roadmap milestones. Milestone 3 acceptance uses bounded genuine source exports and isolated detection imports without changing that sequence. Production deployment, kernel firewall verification and broader visibility are separate work. [Project plan](../../Sentinel_Project_Plan.md)

The Pi confirms journald and interface statistics. Owner-console read-only rule inspection subsequently succeeded; sandbox denials are access limits, not service-health evidence. Individual kernel firewall event delivery remains unverified. No capture or NFLOG subscription was enabled. One-shot collection, least-privilege exports, source availability, privacy, and retention instructions are documented separately. [Host telemetry](../monitoring/host-telemetry.md)

## Pi acceptance update — 2026-11-12

GitHub branch verification returned `d2c3fe9493363e9d691becf32cc8023d4f931653`
for `codex/milestone-3-detection-engine`. The initial checkout was clean. New Pi
work uses local branch `codex/milestone-3-pi-acceptance`; no commit or push was
performed. The unpublished Windows refactor, activity CLI configuration, and
`scripts/validate_detection.py` were absent. Obtain those changes from the owner
before integration; do not recreate the validator or disturb the November 13
09:00 Asia/Saigon Windows snapshot.

Previously owner-verified Pi evidence includes PostgreSQL schema 5, two SSH
failures and one success, 23 interface observations, three successful watcher
apply polls with three unique retained SSH events, synthetic AUTH-001,
fresh-process replay, and authenticated Discord resolution retaining operator,
reason, timestamp, and audit after replay. These results do not establish
operation under a dedicated service account.

The additional approved PostgreSQL lab run used collector
`acceptance-pi-auth002-1ca91af252234ea5bb1ab9c7c56a1111` in scope `lab`:

- 12 failures from one source and two failures from two sources in separate
  synthetic account groups produced no AUTH-002 for either group.
- Three failures from three sources for one target/service/account produced
  exactly one AUTH-002 with three distinct source addresses in its evidence.
- All 17 synthetic records were retained. Full replay after closing and reopening
  the database connection preserved the finding and identical evidence. This was
  connection replay, not a fresh-process or live multi-host SSH experiment.
- Finding ID: `detection:v1:4473d7632ab95a3958ba351e7e0a4468c597905e4854e8564712a9e7686f25c3`.
  Review it only through a runtime in scope `lab`.
- Schema 5 was checked before initialization; no migration, record deletion,
  database reset, or environment-file change was performed. Repeated-source
  failures can also legitimately trigger AUTH-001 under default policy.
- Ingestion plus reconnect/replay took 0.185 seconds for this small run. This
  single measurement does not establish sustained throughput or a workload limit.

New shared regression scenarios cover AUTH-002 repeated attempts, normalized IPv6
sources, excluded successes, collector/source/scope/window isolation, distinct
evidence, and reconnect replay. SQLite activity tests passed (17 tests). The
initial full suite exposed two Discord HTTP-error failures, diagnosed and fixed
as described below. The sandbox additionally prevented Scapy initialization in
five ARP tests; these passed outside it. PostgreSQL integration cases remain
skipped because no dedicated disposable test database was configured; the
configured database was used only for the approved retained lab records.

### Discord HTTP-error compatibility follow-up

Both failures were reproduced individually from the complete tracebacks in
`/tmp/sentinel-pi-suite-unsandboxed.log`. On Pi CPython 3.11.2, constructing
`HTTPError` with `fp=None` substitutes `io.StringIO()`; `read()` returns the text
`""`. Sentinel called `.decode()` unconditionally and raised `AttributeError`
instead of the intended `NotificationError`. Explicit `BytesIO` streams returned
bytes in the same probe. The owner reports Windows CPython 3.12.5; its
[tagged implementation](https://github.com/python/cpython/blob/v3.12.5/Lib/urllib/error.py)
substitutes `io.BytesIO()` for the same missing stream, explaining why the
unchanged fixtures pass there. This is an interpreter behavior difference, not
evidence of a Discord network failure.

Response formatting now accepts bytes and text, preserving UTF-8 replacement,
newline normalization, truncation, and the empty-body marker. Original tests
remain and now require `NotificationError` specifically. Additional cases check
binary/text/empty responses, invalid UTF-8, truncation, safe handling of body-read
errors, and exception chaining without exposing the webhook URL in the wrapper.
No live notifications or bot listeners were started. This preserves existing
response-body formatting; it does not add arbitrary response-body secret scrubbing.

Validation: all 19 event-pipeline tests pass. The full suite outside the sandbox
ran 606 tests: 432 passed and 174 PostgreSQL tests skipped, with no failures.
All skips report `SENTINEL_TEST_DATABASE_URL is not configured`. This is separate
from the successful targeted PostgreSQL lab acceptance above; no schema-creating
integration test was pointed at the runtime database. Compilation and
`git diff --check` passed.

The [Pi deployment proposal](milestone-3-pi-deployment.md) provides concrete
account, journal access, service, source-selection, negative-control, and workload
steps for owner review. No Sentinel Python runtime was observed in the initial
process check, and no bot listener was started. Dedicated-account live operation,
real distinct-source SSH lab validation, approved NET-001/002 producer coverage,
individual policy-attributed NET-003 decisions, and measured workload/false-positive
acceptance remain open. No host changes from the proposal have been authorized
or executed.

## Release Boundaries

The owner selected Docker packaging to continue the deployment checks. The
[Docker guide](../deployment/docker.md) records non-root identity, journal and
secret mounts, PostgreSQL reuse, single-runtime operation, and bounded acceptance.
Host account provisioning alone does not establish successful container access.

Database validation uses disposable data. Raspberry Pi deployment, production upgrades, backup/restore, and real notification delivery require their own deployment checks. The compatibility check added after the frozen batches becomes available when those later changes are committed and deployed.

## Pi acceptance continuation — 2026-11-17

The [final November 17 acceptance update](milestone-3-pi-acceptance-20261117.md)
closes the bounded Milestone 3 detection-engine scope. Genuine AUTH-001/002,
NET-001/002 local TCP and owner-approved equivalent NET-003 forwarding decisions
passed, including negative controls, full replay and clean lab closeout. Isolated
operational failures and a fixed 256-event workload also passed. Earlier incomplete
runs remain incomplete; successful later runs have separate evidence identities.

This is not kernel firewall, LAN/IDS, production outage or sustained capacity
certification. No production deployment or further live attempts are authorized.
The dated update records evidence digests, preservation and test-suite limits.
