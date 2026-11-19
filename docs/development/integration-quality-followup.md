# Integration-quality follow-up

The [suite audit](test-suite-audit-20261119.md) and
[integration audit](integration-test-quality-audit.md) describe the frozen
973-case baseline at `77c9f91`. Their inventories and measurements remain
historical evidence; the additions below do not rewrite those results.

## Six additive regressions accepted on 19 November 2026

No existing test or production module was edited. Two new test files contain
six methods, using table-driven provider/failure scenarios without multiplying
the inherited backend contracts.

| New test | What it establishes |
|---|---|
| [Interrupted host watch](../../tests/test_integration_quality_followup.py) | Real SSH parsing and CLI watch persistence retain all five complete canonical payloads, one AUTH-001 finding and its exact evidence after shutdown/reopen. Replaying after explicit resolution preserves every database table and the resolved lifecycle. The command runner is a fixture; no journal or SSH service is contacted. |
| Repeated initialization | A persisted outbox job and the entire fixture database survive repeated initialize, close and reopen. This strengthens the final-flag-only idempotence oracle without deleting it. |
| Provider composition success | Actual HTTPSJSONTransport, TelegramQueueSender/DiscordQueueSender, dispatcher and SQLite repositories compose correctly through verified GET/POST responses. Payload destination, disabled mentions, bounded response reads, closed responses, persisted success and no replay send are checked. Only the HTTP opener is replaced. |
| Telegram HTTP-200 rejection matrix | Real response parsing and dispatch persist rejection, migration block or safe retry outcomes for fixture `ok=false` replies. No message POST follows failed verification, and state survives reopen. |
| Malformed exhausted Discord budget | Missing, invalid and overlong reset delays block the real durable binding. Even a day-later explicit dispatch produces no POST or database-state change. |
| [Subprocess failure contract](../../tests/test_command_runner_contract.py) | Specific failure classes/reasons, no diagnostic canary in exceptions, reaped owned child processes and closed pipes. No database or external source is involved. |

The subprocess test also ran directly on the host with the standard library:
one method passed, including its four failure subcases. No host environment or
dependency installation was needed.

The owner-executed isolated accepted-image regression passed **979/979 tests**,
including the existing **332 PostgreSQL cases**, with zero failures, errors or
skips. Both test exits were zero and guarded cleanup passed. Existing pinned
images, network none, a private PostgreSQL Unix socket and disposable databases
were used, with a combined 640 MiB container limit. All original tests stayed
byte-for-byte unchanged. No production database/configuration, service, live
provider, deployment or Git push was involved.

Sanitized result SHA-256:

```text
24ff87e62b3e516ae5b19372390a40558318d5ee0e62d235e22150dcdeef433e
```

The private execution review and raw reports are retained at
`/home/melikecatto/sentinel-acceptance/integration-quality-followup-20261119.ahc7o7pz`.

## Labelled SSH corpus accepted on 19 November 2026

One additional [composition test](../../tests/test_labelled_ssh_corpus.py)
consumes a [hand-labelled fixture corpus](../../tests/fixtures/labelled-ssh-policy-corpus.json):
nine scenarios, 41 raw lines, 35 accepted events, five ignored records and one
rejected malformed line. The real host parser, canonical storage, default
authentication rules, finding evidence and complete-table reopen/replay all run
on disposable SQLite. The source runner returns fixture text; no journal,
listener, SSH login or network is used.

The scenarios cover below-threshold failures, same-source and distributed
positives, successful logins, different-account isolation, equivalent IPv6
spellings, wrong journal-process origin, malformed-plus-valid input and an attack
split across fixed UTC buckets. That last case intentionally produces no finding
under the documented policy: it records a coverage limit rather than calling
the input benign. These curated cases do not establish a population false-positive
or false-negative rate.

Parser-only counts passed locally. The subsequent isolated accepted-image
regression passed **980/980 tests**, including the same **332 PostgreSQL cases**,
with zero errors/failures/skips and successful guarded cleanup. Existing tests,
production code and schemas remain unchanged. The review is retained at
`/home/melikecatto/sentinel-acceptance/labelled-ssh-corpus-20261119.kbmskjxv`.

Result SHA-256:

```text
1d2e2da7a713a97e3699ff928fb2eca345d95c6d5ca8e472e32bb80f9e7ce1b7
```

## Clarification of the subprocess recommendation

The original audit recommended narrowing a broad exception assertion to
`SourceUnavailable`; its recommendation tables now link this correction rather
than recommending that type for every failure. Source inspection and the new passing regression establish
the current distinction: `read_command` raises `SourceUnavailable` for output
limits, nonzero exit and stderr diagnostics, while its future timeout propagates
`concurrent.futures.TimeoutError` (an alias of built-in `TimeoutError` on the
validated Python 3.11 runtime). The host collector classifies either as unavailable. The new
test checks those actual narrow types and owned-child cleanup; it does not
silently change the production exception contract.

Portability review corrected only the newly added subprocess assertion to import
the futures exception explicitly. Python made it a built-in alias in 3.11;
[the documented version change](https://docs.python.org/3.11/library/concurrent.futures.html#concurrent.futures.TimeoutError)
matters because the project's declared minimum is 3.10. The original 973 test
files and application code remain unchanged. The corrected method passed on
the local Python 3.11 runtime; this is not a claim that a full Python 3.10 run
has occurred. Earlier sealed reports retain their original source copies.

A read-only grammar check parsed all 138 tracked Python files with the Python
3.10 grammar target, with zero syntax errors and no application imports. It ran
under Python 3.11.2 and does not establish 3.10 library, dependency or runtime
compatibility. The private result is retained as
`integration-quality-audit-20261119.8ryedjoq/PYTHON310-GRAMMAR-OBSERVATION.json`
under `sentinel-acceptance`. Grammar parsing is not another test-suite case.

## Classification of the additions

The same source-based integration rubric was applied to all seven new methods.
Their [per-method assessment](integration-reliability-observations/additive-test-assessment.csv)
lists exact paths/lines, actual components, doubles, backend and assertion limits.
Two are real subsystem integration (owned subprocess I/O and SQLite initialization
state preservation); five are partial integration with fixture sources/providers.
Six use real SQLite and one has no database. None adds PostgreSQL executions or
true running-service end-to-end acceptance.

| Checkpoint | Unit category (original 269 not reclassified) | Real integration | Partial integration | Mock-heavy | Unit-focused/misclassified integration | Total |
|---|---:|---:|---:|---:|---:|---:|
| Frozen original suite | 269 | 498 | 188 | 4 | 14 | 973 |
| With seven accepted additions | 269 | 500 | 193 | 4 | 14 | 980 |
| Approved parser checkpoint | 270 | 500 | 193 | 4 | 14 | 981 |

The 14 unit-focused cases retain their original inventory placement in this
comparison; they are not also added to the unit column. The 269 original unit
cases were outside the deep per-integration reclassification. Thus this table
does not pretend to certify the purity of every original unit label. Backend
fixture counts become 376 SQLite, 332 PostgreSQL and 272 no-database/fixture
executions across the 980-case checkpoint, including the original unit category.
The approved pure-parser method adds one unit-style/no-database case: the accepted
981-case checkpoint has 273 no-database/fixture executions, with SQLite/PostgreSQL
counts unchanged. The original integration inventory stays a frozen 704-case record.

The additions are not exhaustive. In particular, the labelled corpus checks
documented policy cases rather than a population of real attacks, initialization
seeds one representative job, and direct-child timeout cleanup does not certify
process-family cleanup. The later unchanged-source observations demonstrate
remaining gaps even though all 980 accepted cases passed. No new full-suite line
or branch coverage percentage has been measured for the added methods.

## Remaining scope

These remain in-process/fixture integrations, not running-service end-to-end
acceptance. They do not add finding-to-alert forwarding, an automatic outbox
worker, live credentials or providers, crash-safe source cursors, production
outage recovery, sustained throughput or a population false-positive measure.
The original audit's architectural and operational limits remain in force.

## Two owner-approved copied-source mutations

After explicit owner approval, a separate network-disabled accepted-image
container ran four unchanged control methods and two methods per copied-source
mutation: eight method executions total, using disposable SQLite only.

| Copied-source mutation | Original selected assertion | New assertion |
|---|---|---|
| Canonical ingestion returns its input without writing/evaluating | The original interrupted-watch test passed: exit, closed state and pending count alone did not observe missing durable records. | The new complete-payload/reopen/evidence test failed as intended. |
| Unusable exhausted Discord budget returns no block | The original valid-header test passed; its supplied headers do not enter the changed exception path. | The new invalid-header test failed in its three parameter subcases as intended. |

All four unchanged controls passed. Both mutations were rejected by the intended
new method with assertion failures and zero test/import errors or skips.
The overall reviewed experiment and guarded cleanup exited zero. Source changes
were confined to copies in the container's temporary filesystem; repository
production code, original tests, accepted image and running services were untouched.

This does **not** establish that the entire original 973-test suite would survive
either mutation. Only the two old/new pairs were compared; no general mutation
score or sustained load measurement was produced. No broader mutation campaign
is authorized by this result. No load test has been run.

The sealed plan, private logs and cleanup record are retained at
`/home/melikecatto/sentinel-acceptance/integration-mutation-review-20261119.zzgsvlt0`.
Result SHA-256:

```text
3ea3abfc70807b2cf41e1bd21459399cd2bd32f888567a5115abd029a647d883
```

## Additional unchanged-source observations

The [bounded reliability observations](integration-reliability-observations.md)
separate actual parser/SQLite/concurrency and NUL-service false-grouping
reproductions from source-based recovery
and response-audience limits. They also record finite subprocess/replay-identity
checks and positive PostgreSQL-history/actual historical SQLite-upgrade evidence.
At the original observation checkpoint no production fix was applied. The
later approved parser correction and returned owner results are recorded below;
other contract changes still need their own review. The accepted
suite remains 980 cases, not an inflated count of these extra observations.

[Validation profiles](test-validation-profiles.md) retain every test and recommend
648 non-PostgreSQL cases as the default quick regression, with a 356-case early
feedback option and complete cross-backend acceptance for storage changes. Their
standalone execution/timing was initially pending; the returned results below
now measure the original selections; historical method sums are not
advertised as measured job durations. No CI or deployment configuration changed.

## Owner results and approved parser correction

The owner returned the two-mutant output already retained above; its result hash
remains `3ea3abfc70807b2cf41e1bd21459399cd2bd32f888567a5115abd029a647d883`.
It was not rerun, and it does not authorize more mutants.

The two isolated profiles passed with zero errors/failures/skips: **356 in
10.384749 seconds** and **648 in 16.569295 seconds**, including imports. Guarded
cleanup passed. [Measured profiles and exact reports](test-validation-profiles.md)
replace the earlier estimates for that 980-case checkpoint; repeated timing/flake
statistics and enlarged-profile timings are not claimed.

The actual SQLite/PostgreSQL interruption observer completed all six cases and
cleanup successfully. On both backends an ordinary RuntimeError rolled back;
KeyboardInterrupt/SystemExit left a transaction open and a later read context
committed the interrupted write. [Cross-backend result](integration-reliability-observations/transaction-interruption-cross-backend-observation.json)
confirms a cleanup gap, not a passed rollback guarantee. A separate transaction
source correction remains unapproved and unapplied.

The owner explicitly approved the previously reviewed one-line parser correction
despite the audit's original production-code restriction. The local branch now
catches RecursionError per SSH JSON record and includes one new pure-parser
method. That method passed locally, including all three insertion positions and
exact equality of the five preserved canonical payloads. No original test was
edited, no other production module changed, and nothing was deployed.

The approved parser checkpoint passed **981/981 cases**, including the unchanged
**332 PostgreSQL cases**, with zero errors/failures/skips and successful guarded
cleanup. The measured selector
files stay frozen; adding the new parser selector gives 357 fast-feedback or
649 complete non-PG cases, whose separate durations have not been measured.
[Local approval/application result](integration-reliability-observations/approved-parser-local-result.json)
records source/test hashes and the local exit status. Approval does not cover
transaction, Unicode policy, admission-clock or notification architecture fixes.

## Approved parser full regression completed

The retained owner-executed result from
`/home/melikecatto/sentinel-acceptance/host-json-isolation-regression-20261119.kx82pa1n`
confirms 981 passed and 332 actual PostgreSQL executions. The frozen Python source
matches local code at `ef086b997cb7f236be1ffe78e2faa38692a2a18b`.
Client/container outcome and guarded cleanup exited zero; production was not
touched and images were not pruned. This result closes the parser regression
gate without repeating any completed tests or modifying original cases.

[Full result](integration-reliability-observations/approved-parser-full-regression-result.json),
SHA-256 `9634f439b7cea270d7058cc74bec4969ea063b63ae3d3f048b948a5459ee950e`.
[Cleanup result](integration-reliability-observations/approved-parser-full-regression-cleanup.json),
SHA-256 `dd2ac7bdaaffbced4aec81054df0b3ff95bbb8e8de4c3257e4fcac5488aa016f`.

The script preserves existing output: a repeat invocation stops after checksum
verification when its report files already exist. Do not rerun it to replace
these accepted results. The original 356/648 measured timings remain unchanged;
357/649 enlarged-profile timings and new full-suite coverage are not claimed.
Transaction cleanup, Unicode/grouping, admission ordering and the missing
finding-notification handoff remain separate, unapplied work.
