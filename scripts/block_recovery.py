"""Local Debian administrator entry point for shared notification block recovery."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3

from services.storage.block_recovery import RecoveryError, release_receipt, review_block
from services.storage.config import get_database_url
from services.storage.sqlite import SCHEMA_VERSION
from services.storage.migrations import MIGRATIONS
from services.storage.postgres import _PostgresConnection


def admin_uid():
    if not hasattr(os, "geteuid"):
        raise RecoveryError("This operation requires a local Pi administrator.")
    uid = os.geteuid()
    if uid:
        import grp
        try:
            admin_gid = grp.getgrnam("sudo").gr_gid
        except KeyError:
            admin_gid = None
        if admin_gid not in {os.getegid(), *os.getgroups()}:
            raise RecoveryError("This operation requires root or membership in the Pi sudo group.")
    return uid


@contextmanager
def recovery_transaction(args):
    applying = args.apply is not None
    if args.sqlite:
        mode = "rw" if applying else "ro"
        uri = Path(args.sqlite).resolve().as_uri() + "?mode=" + mode
        with closing(sqlite3.connect(uri, uri=True)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE" if applying else "BEGIN")
            yield db
    else:
        import psycopg
        from psycopg.rows import dict_row
        dsn = get_database_url()
        if not dsn:
            raise RecoveryError("Set SENTINEL_DATABASE_URL to the intended database.")
        with psycopg.connect(dsn, row_factory=dict_row, connect_timeout=5) as db:
            if not applying:
                db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            db.execute("SET LOCAL lock_timeout = '5s'")
            yield _PostgresConnection(db)


def run(args, output):
    try:
        actor = admin_uid()
        if (args.apply is None) != (args.reason is None):
            raise RecoveryError("Supply --apply and --reason together.")
        with recovery_transaction(args) as db:
            expected = SCHEMA_VERSION if args.sqlite else MIGRATIONS[-1].version
            row = db.execute("SELECT schema_version FROM storage_metadata WHERE id=1").fetchone()
            if row is None or row["schema_version"] != expected:
                raise RecoveryError("Use the recovery command matching the installed database schema.")
            target = dict(scope=args.scope, destination=args.destination, level=args.level)
            if args.receipt:
                result = release_receipt(db, **target, receipt=args.receipt)
            else:
                result = review_block(db, **target, token=args.apply, reason=args.reason, actor_uid=actor)
        print(json.dumps(result), file=output)
        return 0
    except RecoveryError as exc:
        print(str(exc), file=output)
    except Exception as exc:
        print(f"Recovery database unavailable or incompatible ({type(exc).__name__}).", file=output)
    return 1
