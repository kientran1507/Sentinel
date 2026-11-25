"""Local administrator inspection and transactional release of one shared transport block."""
import hashlib
import json
from datetime import datetime, timezone

from .transport import get_binding


class RecoveryError(ValueError):
    pass


def release_receipt(db, *, scope, destination, level, receipt):
    binding = get_binding(db, scope, destination)
    if level not in ("resource", "account", "provider") or binding is None:
        raise RecoveryError("No matching release receipt.")
    row = db.execute(
        "SELECT actor_uid, reason, released_at, affected_destinations "
        "FROM notification_block_releases WHERE preview_id=? AND group_key=?",
        (receipt, getattr(binding, level + "_group")),
    ).fetchone()
    if row is None:
        raise RecoveryError("No matching release receipt.")
    return dict(receipt=receipt, actor_uid=row["actor_uid"], reason=row["reason"],
                released_at=row["released_at"], affected=json.loads(row["affected_destinations"]))


def review_block(db, *, scope, destination, level, token=None, reason=None, actor_uid=None):
    if level not in ("resource", "account", "provider"):
        raise RecoveryError("Unknown block level.")
    if token is not None and (not reason or len(reason) > 240 or not reason.strip()
                              or not reason.isprintable() or type(actor_uid) is not int or actor_uid < 0):
        raise RecoveryError("Release requires an administrator identity and a reason of 1 to 240 printable characters.")
    binding = get_binding(db, scope, destination)
    if binding is None:
        raise RecoveryError("No pinned destination in that scope.")
    key = getattr(binding, level + "_group")
    if token is not None:
        # Same row lock as provider feedback. Recompute the preview after acquiring it.
        db.execute("UPDATE notification_transport_limits SET blocked=blocked WHERE group_key=?", (key,))
    row = db.execute(
        "SELECT blocked, next_allowed_at, COALESCE(generation, 0) AS generation "
        "FROM notification_transport_limits LEFT JOIN notification_block_versions USING (group_key) "
        "WHERE group_key=?", (key,)).fetchone()
    if row is None:
        raise RecoveryError("Shared transport state unavailable.")
    pairs = db.execute("SELECT network_scope, destination FROM notification_remote_bindings "
                       "WHERE resource_group=? OR account_group=? OR provider_group=? "
                       "ORDER BY network_scope, destination LIMIT 101", (key, key, key)).fetchall()
    if len(pairs) > 100:
        raise RecoveryError("More than 100 destinations share this block. Release requires further review.")
    affected = [(p["network_scope"], p["destination"]) for p in pairs]
    preview = dict(scope=scope, destination=destination, level=level, blocked=bool(row["blocked"]),
                   generation=row["generation"], next_allowed_at=row["next_allowed_at"], affected=affected)
    digest = hashlib.sha256(json.dumps([key, preview], sort_keys=True).encode()).hexdigest()
    if token is None:
        return dict(preview, preview_id=digest)
    if not row["blocked"] or token != digest:
        raise RecoveryError("Block is clear or the preview has changed. Request a fresh preview.")
    active = db.execute(
        "SELECT 1 FROM notification_outbox AS j JOIN notification_remote_bindings AS b "
        "ON b.network_scope=j.network_scope AND b.destination=j.destination "
        "WHERE j.status='in_flight' AND (b.resource_group=? OR b.account_group=? OR b.provider_group=?) LIMIT 1",
        (key, key, key)).fetchone()
    if active:
        raise RecoveryError("An affected send is still in flight. Inspect it before release.")
    db.execute("INSERT INTO notification_block_releases "
               "(preview_id, group_key, generation, actor_uid, reason, released_at, affected_destinations) "
               "VALUES (?, ?, ?, ?, ?, ?, ?)", (token, key, row["generation"], str(actor_uid), reason.strip(),
                                               datetime.now(timezone.utc).isoformat(), json.dumps(affected)))
    db.execute("UPDATE notification_transport_limits SET blocked=0 WHERE group_key=?", (key,))
    return dict(released=True, receipt=token, affected=affected)
