# Bounded reliability observations after the integration audit

Date: 19 November 2026. Application source remains the unchanged audited
`77c9f91` source; the development branch has additive tests and audit documents.
These are small, controlled observations, **not extra passed suite cases,
production incidents, load tests or an additional mutation campaign**.

The [integration audit](integration-test-quality-audit.md) remains a historical
973-case assessment. The [follow-up](integration-quality-followup.md) records
980 accepted cases and the two separately approved copied-source mutations.
These observations expose limits that a high line-coverage percentage cannot
exclude.

## 1. One deeply invalid JSON record discards a host collection batch

**Verified on the actual unchanged parser with a fixture command runner.**
Five valid synthetic journal records produce five events. Prefixing one JSON
array nested 1,100 levels deep changes the result to `unavailable`,
`reason=RecursionError`, zero events and zero rejected records. The entire input
is only 3,481 bytes; this was a single bounded input check, not a throughput or
memory-exhaustion experiment.

At [collect_host](../../services/telemetry/host.py#L199), each line is parsed
inside a per-record exception handler. Its tuple at line 206 excludes
`RecursionError`. That error reaches the outer handler at line 222, which
returns a new empty `HostCollection`. Consequently the source reports an error,
but its promised per-record isolation does not retain the otherwise valid batch.

Observed control and result, input sizes and hashes:
[host-recursion-observation.json](integration-reliability-observations/host-recursion-observation.json).
No real source command, journal read, login or database operation occurred.

**Scope and risk:** this is a parser/export-input isolation defect. It has not
been shown that a remote SSH client can cause journalctl's JSON serialization
to contain an arbitrarily nested array. A later overlapping poll may reread
valid records; permanent loss is not established. If malformed input recurs or
the records leave the lookback window, detection can miss available evidence.
That latter operational consequence is an inference, not an executed incident.

**Proposed correction, awaiting owner approval:** add `RecursionError` to that
one inner exception tuple. Add one parameterized regression with the bad record
before, between and after five valid records. Assert `partial/invalid_records`,
one rejection and exact equality of all five canonical payloads. This tests
isolation rather than merely asserting an error status. The exact one-line
patch and new test are staged for review outside the repository at
`/home/melikecatto/sentinel-acceptance/host-json-isolation-review-20261119.3rpqm0bi`.
They have not been applied; the audit's production-code restriction still holds.

## 2. SQLite control-flow interruption leaves a transaction open

**Verified for SQLite only, with the actual unchanged adapter and sqlite3.**
A unique temporary database was initialized through `SQLiteStorage`. A dedicated
probe table was committed before each case. A write then raised one controlled
exception inside `storage.transaction()`. The caller caught it and reused the
same storage instance for a read. An independent connection checked visibility.

| Exception raised inside the write | Transaction remains open | Independent rows before the next operation | Rows committed by the following read context |
|---|---|---|---|
| `RuntimeError` control | No | 0 | 0 |
| `KeyboardInterrupt` | Yes | 0 | 1 |
| `SystemExit` | Yes | 0 | 1 |

The [SQLite transaction context](../../services/storage/sqlite.py#L270) catches
`Exception`, so the last two `BaseException` subclasses bypass rollback.
A later successful context on the same connection commits the pending write.
The [abstract storage contract](../../services/storage/base.py#L36) promises a
transaction that commits or rolls back as needed; the existing
[TestSQLiteStorage.test_transaction_rolls_back_on_error](../../tests/test_storage.py#L109)
checks only a `ValueError` and therefore does not cover this path.

The actual adapter, base, configuration and migration modules were loaded
unchanged. The host lacks an optional vendor-lookup dependency in the storage
package's aggregate re-export initializer, so this probe bypassed **only that
initializer** using package search paths. It did not replace the adapter,
SQLite driver, migration statements or transaction methods. It is a direct
adapter observation, not a complete application import acceptance result.

[sqlite-control-flow-observation.json](integration-reliability-observations/sqlite-control-flow-observation.json)
records the module path/hash, independent-connection results and loader limit.
All probe databases were private and temporary. No operating-system signal,
process kill, production connection or application edit was used.

**Scope and risk:** the reproduction requires the caller to catch the
control-flow exception and reuse the connection. The current
[host_watch shutdown](../../scripts/sentinel.py#L297) closes its monitor/storage
in `finally`; this probe does not establish that this CLI commits an interrupted
write. Actual process death, SQLite crash durability and provider interruption
are different scenarios. The risk is an aborted transaction leaking into a later
successful operation when the public storage instance is reused.

**PostgreSQL: source-based concern, not a reproduced result.** Its
[transaction context](../../services/storage/postgres.py#L67) uses the same
`except Exception` boundary, with additional reconnect handling. A real
PostgreSQL fixture must verify transaction state, independent visibility,
subsequent reuse and recovery. SQLite results must not be presented as proof of
PostgreSQL behavior.

**Recommended next correction, not applied:** ensure rollback and re-raising
also occur for control-flow exceptions. Preserve PostgreSQL's original-error
and reconnect rules. A small backend contract should cover an ordinary error,
`KeyboardInterrupt` and `SystemExit`, assert independent visibility and clean
reuse, and prove later legitimate writes can commit. Do not swallow termination
or claim an actual process-crash test. A separate owner decision is required
before any production-module change; approval of the parser fix would not
cover this transaction change.

## 3. Command timeout does not bound inherited-pipe cleanup

**Verified with two finite Python fixture programs and unchanged
[read_command](../../services/telemetry/commands.py#L14).** With a configured
50 ms timeout, a single sleeping child returned `TimeoutError` in about 51 ms.
When that child first spawned a finite 600 ms descendant inheriting stdout and
stderr, the same call returned `TimeoutError` after about 643 ms. These timings
are observations of this bounded check, not a performance benchmark or a flaky
millisecond-level test requirement.

The function kills/reaps its direct `Popen` child on timeout. Its reader futures
are inside a `ThreadPoolExecutor` context, whose exit waits for those reads.
A descendant retaining the pipes prevents EOF until it closes them. The new
[subprocess contract regression](../../tests/test_command_runner_contract.py#L11)
asserts direct-child cleanup and exception types; it does not observe descendant
pipes. A passing direct-child test therefore cannot certify the full timeout
contract for process families.

[command-descendant-observation.json](integration-reliability-observations/command-descendant-observation.json)
records configured/observed times and source hash. The fixture descendant exited
itself after 600 ms. No real collection command, network call, production process,
process group or application source was touched. This is not evidence that the
current journalctl/ip/nft executables normally spawn such a descendant. A
long-lived inherited-pipe descendant could delay source collection and shutdown;
that extension follows from the waiting logic and was not exercised indefinitely.

**Recommended contract:** define whether the advertised deadline covers child
process trees and cleanup. If required, design platform-specific owned-process
isolation and bounded reads/reaping, with a finite inherited-pipe regression.
Never signal an arbitrary or shared process group. No process-management change
or additional mutation is approved or applied here.

## Priorities and acceptance limits

1. Restore malformed-record isolation with the narrow reviewed parser fix if
   approved. Keep the valid-record payload oracle and input accounting.
2. Verify the interruption contract on the isolated PostgreSQL backend, then
   review a transaction cleanup fix and its bounded cross-backend regression.
3. Define the command deadline/owned-descendant cleanup contract and verify it
   with a finite fixture before claiming strict timeout isolation.
4. Address the larger architectural finding-to-alert boundary before promising
   automatic security notifications. A saved finding is not a delivered alert.
5. Plan separately approved process-death and sustained-ingestion acceptance.
   These observations do not certify crash recovery, throughput, latency or
   representative detection precision/recall.

No existing test, production module, CI setting, service, credential, database
configuration or deployment was changed for these observations. No live
messages were sent. The sanitized JSON evidence has a local SHA-256 manifest.
