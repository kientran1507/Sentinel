# Test validation profiles after the integration-quality review

The measured-profile checkpoint has **980 runnable cases**:
the original 973 plus seven additive methods. All 980 passed in the isolated
SQLite/PostgreSQL regression, including 332 PostgreSQL cases. Existing tests and
application source were unchanged. See the [follow-up evidence](integration-quality-followup.md).

The two selections below were executed successfully. This document does not
change CI, remove tests or grant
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

Both measured selector lists are derived from the unchanged baseline inventory
and the actual seven additive class/method definitions. Each selector is unique;
the 356-case selection is a subset of the 648-case selection. Both exclude
`TestPostgreSQLStorage`. A runner must fail on missing selectors, import errors,
unexpected count changes or skips rather than silently shrinking the selection.
The [profile metadata](test-validation-profiles/profiles.json) and SHA-256
manifest record the measured checkpoint, results and current one-case addition.

**Owner-measured results on 19 November 2026:**

| Frozen 980-case checkpoint selection | Passed | Errors/failures/skips | Seconds, including imports |
|---|---:|---|---:|
| Fast feedback | 356 | 0 / 0 / 0 | 10.384749 |
| Complete non-PostgreSQL | 648 | 0 / 0 / 0 | 16.569295 |

Both ran in separate fresh interpreters/disposable directories inside one
accepted-image container, network none, capped at 320 MiB/0.5 CPU. Guarded
cleanup passed; no production configuration loaded, messages sent or images
pruned. Each profile recorded one denied import-time socket bind, not a test
failure or a permitted network operation. These are single-run measurements,
not a p95 or repeated timing/flake estimate. They exclude Docker startup time.

The [fast result](test-validation-profiles/fast-feedback-measured-result.json)
and [complete non-PG result](test-validation-profiles/sqlite-complete-measured-result.json)
retain exact summaries and hashes. The private review is
`/home/melikecatto/sentinel-acceptance/test-profile-validation-20261119.wqts4fv3`;
its existing source, selectors and reports are preserved without rerunning.

**Current accepted parser correction:** one new pure-parser regression now
passes locally and in the full 981-case regression, including the unchanged
332 PostgreSQL cases, with zero errors/failures/skips and successful cleanup. Keep the measured selector
files above unchanged as checkpoint evidence. Add the one selector in
[approved-parser-addition.txt](test-validation-profiles/approved-parser-addition.txt)
when testing the current code: 357 fast-feedback or 649 complete non-PG cases.
The enlarged selections have not been timed separately, so the 356/648 durations
are not presented as 357/649 measurements.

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
