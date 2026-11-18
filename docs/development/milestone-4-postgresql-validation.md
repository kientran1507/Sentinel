# Milestone 4: isolated cross-backend validation

Owner host-console execution completed on 2026-11-18: **819 passed**, comprising
**267 PostgreSQL integration cases** and **552 other unit/SQLite cases**.
There were **no skips, failures or errors**. Guarded cleanup passed; all newly
created lab containers and the private socket volume were removed. Existing
images and reports were retained. Production deployment, credentials and database
resources were not changed. Checkpoints remain local at the owner's request.

This closes the previously skipped PostgreSQL gate for acknowledgement,
incidents, delivery history, outbox dispatch and admission policy in the tested
source. It does not complete runtime integration or all Milestone 4 work.

## Fixture and execution boundary

The test used existing pinned images:

- Sentinel: `sha256:0b84cc9f787891b18f6f7a4d00b9620975fad663c51ee0ac44ef1afcafa57010`.
- PostgreSQL: `sha256:d3e673e76d3f2cc80b80c2339e7325a5baccf26b0ddba6688e82e508e153ad6a`.

Both lab containers used network `none`, read-only root filesystems, unique run
labels and no published ports. A new private Unix-socket volume connected the
test runner only to a fresh PostgreSQL cluster, with a disposable role/database
and a fresh schema per test. No production socket, Docker socket, Compose file,
credential directory or data volume was mounted. Server TCP listening was
disabled. No image pull/build or package install was needed.

The final fixture capped each container at 320 MiB (640 MiB combined) and 0.5
CPU, with a 1,152 MiB available-memory preflight floor. PostgreSQL data used a
192 MiB tmpfs and bounded WAL/checkpoint settings. The initial larger plan
stopped at its memory preflight and created no containers or volume; it was
preserved before preparing the smaller revision. No running service was stopped
to free memory.

The runner cleared inherited configuration and used temporary HOME/cwd. Its
only database DSN selected `/pgsocket` and the new `sentinel_test` role/database.
Fixture provider calls sent no real notifications. The network guard retained
its Scapy import-time AF_NETLINK bind denial. Psycopg's C extension performed
Unix-socket operations without Python socket-connect audit events; OS isolation,
fixed connection settings and the uniquely mounted socket provided the boundary.

SQL fault/session-termination cases affected only the newly created database's
owned sessions. This is test-database recovery/concurrency acceptance, not a
production outage, network-partition, restore or sustained-capacity certification.

## Defect found and corrected

The first database run completed 815 cases with 814 passes and one incident
concurrency error. PostgreSQL reported a duplicate on `(network_scope, case_key)`
while the insert ignored only conflicts on `incident_id`. The table intentionally
has both uniqueness rules.

The insert now uses `ON CONFLICT DO NOTHING` so either rule coalesces a duplicate.
It still reads the deterministic incident ID, checks the immutable title and
saves a creation event only for the winning insert. A changed title remains a
conflict. No schema or uniqueness constraint was removed.

Two shared regression cases exercise repeated simultaneous creation with
different actor/timestamp proposals, and competing titles where exactly one
complete case/audit wins. They run on SQLite and PostgreSQL, increasing the full
suite by four cases. The revised run passed all 819. This was a source fix;
memory limits and database isolation were unchanged from the smaller fixture.

## Evidence and cleanup

Private preserved reviews:

| Review | Result |
| --- | --- |
| `milestone-4-postgresql-20261118.py047xo6` | Memory preflight stopped; nine offline guards passed; no lab resources created |
| `milestone-4-postgresql-r2-20261118.3zumekw_` | 814/815 passed, one incident race; cleanup passed |
| `milestone-4-postgresql-r3-20261118.9p3y3n8c` | 819/819 passed, no skips; client/container exit 0; cleanup passed |

All directories are under the owner's private `sentinel-acceptance` directory.
Their frozen source, manifests, reports and private logs are retained. All 123
Python files in the successful copy match the working source; follow-up edits
were documentation-only. Four Unix-socket guard tests and five cleanup-function
tests also passed without real daemon mutation during preparation.

The wrapper recorded full owned resource IDs and verified image/run/role/network
metadata before stopping/removing them. It removed only the matching socket
volume and recorded successful cleanup. No prune operation occurred.

Report SHA-256:
`7368ff707742ffef5203988106041e363511e3e5d7f1e1e34fff78c27540e524`.

Cleanup report SHA-256:
`85ecb5b73db1521d25e5f51f51a63abdbaabf51cc9c5b3f18a9f6d25e0333647`.

Successful review manifest SHA-256:
`dd957340f1386da4572105a2c4b1624ecc3ca5ec84bdf5cf810cd2b300c5082b`.

## Remaining work

The outbox remains outside the immediate runtime sender. Operator inspection of
queued/uncertain work, reviewed live destination bindings and adapter failure
classification, dispatch cadence/provider throttling and a transition that
prevents sending through both paths remain unfinished. Automatic cross-finding
correlation, production retention/backup/upgrade decisions and rollout acceptance
also remain explicit follow-up work. No live notification acceptance, scheduler
activation or production migration is implied by this test result.
