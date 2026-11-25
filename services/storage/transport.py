"""Remote binding pins and shared limits; helpers compose within outbox transactions."""
from datetime import datetime, timedelta

from services.alerting.transport import RemoteBinding
from services.detection.models import aware_utc
from .base import StorageError


def _time(value):
    return value.isoformat(timespec='microseconds')


class RemoteBindingConflict(StorageError):
    pass


def get_binding(connection, scope, destination):
    row = connection.execute('SELECT * FROM notification_remote_bindings WHERE network_scope=? AND destination=?', (scope, destination)).fetchone()
    if row is None:return None
    return RemoteBinding(**{name: row[name] for name in ('provider', 'identity_digest', 'resource_group', 'account_group', 'provider_group')})


def lock_limits(connection, binding):
    states = {}
    for key in binding.groups:
        connection.execute('UPDATE notification_transport_limits SET blocked=blocked WHERE group_key=?', (key,))
        row = connection.execute('SELECT * FROM notification_transport_limits WHERE group_key=?', (key,)).fetchone()
        if row is None or row['blocked'] not in (0, 1):raise StorageError('transport guard is unavailable')
        when = aware_utc(datetime.fromisoformat(row['next_allowed_at']), 'provider next slot')
        states[key] = (when, bool(row['blocked']))
    return states


def configure(connection, scope, destination, binding, now):
    profile = connection.execute('SELECT provider FROM notification_admission_policies WHERE network_scope=? AND destination=?', (scope, destination)).fetchone()
    cadence = connection.execute('SELECT provider FROM notification_dispatch_cadence WHERE network_scope=? AND destination=?', (scope, destination)).fetchone()
    if profile is None or cadence is None or profile['provider'] != binding.provider or cadence['provider'] != binding.provider:
        raise RemoteBindingConflict('remote binding requires a matching admission and cadence profile')
    prior = get_binding(connection, scope, destination)
    if prior is not None:
        if prior != binding:raise RemoteBindingConflict('remote destination changed; use a new destination version')
        lock_limits(connection, prior)
        return prior
    used = connection.execute('SELECT job_id FROM notification_outbox WHERE network_scope=? AND destination=? AND attempt_count>0 LIMIT 1', (scope, destination)).fetchone()
    if used is not None:raise RemoteBindingConflict('cannot attach a new remote identity to previously attempted work')
    connection.execute('INSERT INTO notification_remote_bindings (network_scope, destination, provider, identity_digest, resource_group, account_group, provider_group, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (scope, destination, binding.provider, binding.identity_digest, binding.resource_group, binding.account_group, binding.provider_group, _time(now)))
    for key in binding.groups:
        connection.execute('INSERT INTO notification_transport_limits (group_key, next_allowed_at, blocked, updated_at) VALUES (?, ?, 0, ?) ON CONFLICT(group_key) DO NOTHING', (key, _time(now), _time(now)))
    lock_limits(connection, binding)
    return binding


def claim_ready(connection, binding, states, now):
    if any(blocked or when > now for when, blocked in states.values()):return False
    # A conservative account/egress group serializes aliases across scopes as well.
    active = connection.execute("SELECT job.job_id FROM notification_outbox AS job JOIN notification_remote_bindings AS pin ON pin.network_scope=job.network_scope AND pin.destination=job.destination WHERE pin.provider_group=? AND job.status='in_flight' LIMIT 1", (binding.provider_group,)).fetchone()
    return active is None


def reserve(connection, binding, now, interval):
    for key in binding.groups:
        connection.execute('UPDATE notification_transport_limits SET next_allowed_at=?, updated_at=? WHERE group_key=?', (_time(now + timedelta(seconds=interval)), _time(now), key))


def feedback(connection, binding, states, value, now):
    if value is None:return
    key = getattr(binding, value.limit_scope + '_group')
    if value.blocked:
        connection.execute(
            "INSERT INTO notification_block_versions (group_key, generation) VALUES (?, 1) "
            "ON CONFLICT(group_key) DO UPDATE SET generation=notification_block_versions.generation+1",
            (key,),
        )
    prior, blocked = states[key]
    until = max(prior, now + timedelta(seconds=value.wait_seconds))
    connection.execute('UPDATE notification_transport_limits SET next_allowed_at=?, blocked=?, updated_at=? WHERE group_key=?',
                       (_time(until), int(blocked or value.blocked), _time(now), key))


def inspect(connection, scope, destination):
    binding = get_binding(connection, scope, destination)
    if binding is None:return None
    states = []
    for key in binding.groups:
        row = connection.execute('SELECT next_allowed_at, blocked FROM notification_transport_limits WHERE group_key=?', (key,)).fetchone()
        if row is None or row['blocked'] not in (0, 1):raise StorageError('transport guard is unavailable')
        states.append((aware_utc(datetime.fromisoformat(row['next_allowed_at']), 'provider next slot'), bool(row['blocked'])))
    return dict(provider=binding.provider, blocked=any(value[1] for value in states), next_allowed_at=max(value[0] for value in states).isoformat())
