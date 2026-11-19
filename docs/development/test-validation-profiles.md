# Test validation profiles after the integration-quality review

The current accepted development checkpoint has **980 runnable cases**:
the original 973 plus seven additive methods. All 980 passed in the isolated
SQLite/PostgreSQL regression, including 332 PostgreSQL cases. Existing tests and
application source were unchanged. See the [follow-up evidence](integration-quality-followup.md).

This document proposes selections; it does not change CI, remove tests or grant
permission for live service/provider tests.

## Recommended use

| Profile | Cases | Purpose | Limits |
|---|---:|---|---|
| [Fast feedback](test-validation-profiles/fast-feedback.txt) | 356 | The historical 269 unit cases and 80 selected integration executions, plus all seven new regression methods. Useful while editing or for an early failure signal. | Samples subsystem integration. It omits substantial SQL/history/migration coverage. A passing run is not a merge or release acceptance by itself. |
| [Complete non-PostgreSQL](test-validation-profiles/sqlite-complete.txt) | 648 | Recommended default on each code change when a disposable PostgreSQL fixture is unavailable. Retains all existing unit, SQLite and standalone process/fixture coverage, plus the seven new methods. | Excludes all 332 PostgreSQL cases; it cannot certify PostgreSQL SQL, locks, migrations or reconnect behavior. |
| Full isolated cross-backend | 980 | Before accepting storage/SQL/migration/concurrency changes; scheduled validation and release checkpoints. Use a fresh owned PostgreSQL fixture and disposable SQLite. | Still in-process/fixture integration. No true live SIEM source-to-provider service acceptance, sustained load or process-crash certification. |

If a complete cross-backend run taking roughly 76 seconds is convenient, retain
it on every code change: that duration is already reasonable. The smaller
selections are a feedback option, not a reason to discard backend contracts.
Run the full suite immediately when a failure concerns concurrency, SQL,
initialization/upgrades, transaction boundaries or backend-specific behavior.

The 356-case profile retains all previously classified unit cases, so it is not
a claim that all unit cases are equally valuable. It deliberately avoids making
unsupported deletion decisions during an audit. Some real SQL/history paths are
absent from this small profile; this is why the 648-case selection is the safer
default. No additional test cases are created by listing existing selectors.

## Measurements and selection integrity

The historical normal full-suite runs were about 76–77 seconds. Summed baseline
per-method medians were approximately 60.40 seconds for PostgreSQL, 6.00 seconds
for SQLite and 4.75 seconds for the no-database/fixture group. These sums omit
discovery/import/setup outside measured methods and are **not measured wall
times for the proposed selections**. The seven additive methods are also outside
those historical timings. Do not advertise a six-second or eleven-second job
from those sums alone.

Both current selector lists are derived from the unchanged baseline inventory
and the actual seven additive class/method definitions. Each selector is unique;
the 356-case selection is a subset of the 648-case selection. Both exclude
`TestPostgreSQLStorage`. A runner must fail on missing selectors, import errors,
unexpected count changes or skips rather than silently shrinking the selection.
The [profile metadata](test-validation-profiles/profiles.json) and SHA-256
manifest record the proposed checkpoint and counts.

**Separate profile execution remains pending.** A sealed private review at
`/home/melikecatto/sentinel-acceptance/test-profile-validation-20261119.wqts4fv3`
is prepared to run each selection in a fresh interpreter/disposable working
directory and measure imports plus execution. It uses one accepted-image,
network-disabled container capped at 320 MiB/0.5 CPU and guarded cleanup. Python
and Bash syntax and eight fake-Docker cleanup cases passed locally; the actual
profile runs have not been reported as passed. This is not an instruction to run
the tests against live configuration or a shared database.

## Scheduled validation and separate operational acceptance

- Run the complete 980-case suite on a fresh owned database fixture. Preserve
  failures and cleanup results. Do not reuse an increasingly full temporary
  PostgreSQL cluster across repetitions; the audit's original disk-full run
  demonstrated why fixture capacity is part of measurement validity.
- Repeated runs can reveal instability, but three successes do not establish a
  zero-flake rate. Periodically vary supported Python/database/platform versions
  and, in an isolated reviewed run, execution order and concurrent schedules.
- Measure formal branch coverage separately if approved tooling becomes
  available. The current 90.62% metric is baseline executable-line coverage,
  excluding subprocess source execution, not a security-completeness percentage.
- Keep real source/service, provider identity, durable crash recovery and
  representative labelled detection validation as explicit acceptance activities.
  Routine fixture tests should not acquire production credentials or send real
  messages to impersonate end-to-end confidence.
- Sustained throughput, end-to-end latency and broader mutation campaigns still
  require owner approval and bounded resource/evidence plans. They are not
  implicitly enabled by these manifests or by the prior two-mutant approval.

The [reliability observations](integration-reliability-observations.md) also show
why even a green full suite is not a proof that all malformed-input and
interruption boundaries are correct. Keep specific risk-driven regressions and
independent state/evidence assertions ahead of a target test count.
