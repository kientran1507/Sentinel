# Docker Deployment

The [Compose file](../../infrastructure/docker/compose.yaml) defines two profiles.
`runtime` starts the integrated Sentinel process. The optional `ssh` profile reads
an explicitly mounted system journal. Select profiles deliberately. Both use the
[container entry point](../../scripts/container_entrypoint.py) to load a bounded
key/value configuration file before running the selected command. Existing process
environment values take precedence over file entries. Keep credential files outside
the build context and readable by the configured service UID or GID.

Set `SENTINEL_NETWORK_SCOPE` in the runtime configuration to the scope that owns
the existing findings and inventory observations. The optional collector uses
`SENTINEL_SCOPE` from Compose settings for its own command. Earlier deployment
templates injected the collector setting into the runtime environment. When
moving from one of those templates, verify the runtime file contains the intended
scope. With an absent or empty runtime scope, Sentinel defaults to `default`.

The [Dockerfile](../../infrastructure/docker/Dockerfile) builds the Python package
with locked dependencies. The [settings example](../../infrastructure/docker/compose.settings.example)
lists the nonsecret values needed to render both profiles. On a Pi, validate the
Compose file with the intended settings before enabling a service. The runtime
expects a separately provisioned PostgreSQL database and a database URL in its
mounted configuration. It uses host networking for access to the configured router
and providers.

For an offline upgrade rehearsal, the [upgrade Dockerfile](../../infrastructure/docker/Dockerfile.upgrade)
accepts a wheel built from the candidate revision and a local, verified Sentinel
base image with compatible dependencies. Its build context should contain only the
wheel and that Dockerfile. It replaces the installed Sentinel distribution, runs
`pip check`, and inherits the baseline entry point and default command. Record the
resulting image ID before testing or selecting it for deployment. For an approved
cutover, give that image a unique local tag, set `SENTINEL_IMAGE` in a copy of
the Compose settings, and compare `docker image inspect --format '{{.Id}}'
CANDIDATE_TAG` with the rehearsed ID. Render the runtime profile using the
copied settings. Review the image, command, UID/GID, stop timeout, scope source
and protected file reference. During activation use the existing Compose project
and the selected local image with `--no-build --pull never`. Starting a second
runtime against the same database and bot accounts can duplicate monitoring
events or command responses.

## Rollback boundary

Stop every writer before the final production backup, including any separately
running collectors. Record the old image ID, effective runtime settings and schema
version. Keep the old configuration and backup private. Rehearse restoration into
a separate database and verify representative history with the old binary. Keep
external notification delivery paused during migration and rollback verification.

Once the candidate upgrades a database, returning to the prior schema requires
restoring the pre-upgrade backup and pointing the old binary to that restored
database. Preserve the upgraded database for investigation. A rollback to a backup
also rolls data back to its timestamp. If the new runtime has accepted events or
sent messages, reconcile that interval and any uncertain deliveries before
resuming dispatch. A database restore cannot recall a delivered message.

See the [device notification settings](../monitoring/alerts.md#device-reconnect-notifications)
and [storage architecture](../architecture/persistent-storage.md).
