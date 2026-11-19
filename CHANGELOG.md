# Changelog

## Unreleased

- Applied the owner-approved per-record host JSON RecursionError isolation fix,
  retaining valid records around a malformed line. The new parser regression
  passes locally and in the 981-case cross-backend run (332 PostgreSQL), with no
  skips/errors/failures and successful guarded cleanup.
- Recorded measured 356/648-case feedback profiles (10.38/16.57 seconds) and
  actual SQLite/PostgreSQL interruption observations with successful fixture
  cleanup; transaction correction remains a separate owner decision.

- Audited all 973 baseline tests and 704 integration executions; added six focused regressions for durable shutdown/replay, real sender/transport/outbox composition and owned-child cleanup. Isolated validation passed 979 tests with no production-code or existing-test changes; detection-to-notification forwarding remains outside the implemented pipeline.

- Added explicit pinned Discord/Telegram queue adapters with pre-send identity checks, bounded no-redirect HTTPS, conservative send outcomes and durable shared rate-limit waits/blocks. PostgreSQL 14 / SQLite 18 add empty pin/limit tables; isolated regression passed all 973 tests (332 PostgreSQL), with no skips and successful cleanup; production remains unchanged.
- Added explicit queue-only notification intake and a programmatic runtime construction option with metadata receipts, independent destination failures and no immediate-send fallback. Isolated regression passed all 927 tests (315 PostgreSQL), with no skips and successful cleanup; normal CLI startup and production remain unchanged.
- Added explicit durable destination dispatch pacing, atomic shared claim slots, retry-gap enforcement and metadata-only inspection; PostgreSQL 13 / SQLite 17 add an empty cadence table. Isolated regression passed all 900 tests (305 PostgreSQL), with no skips and successful cleanup; no sender, scheduler or production policy is activated.
- Added an opt-in rolling device-presence cooldown: independent offline/recovery limits preserve original alerts, survive restart and leave critical/discovery alerts under their existing admission rules. PostgreSQL 12 / SQLite 16 add one lookup index. Isolated regression passed all 871 tests (291 PostgreSQL), with no skips; production policy and sending remain unchanged.
- Added scoped read-only queue/job/admission inspection with metadata-only SQL, bounded filtered pagination, linked attempt history and safe platform rendering; PostgreSQL 11 / SQLite 15 add pagination indexes only. Isolated regression passed all 847 tests (280 PostgreSQL), with no skips; no runtime dispatch or production upgrade is activated.
- Fixed concurrent PostgreSQL incident creation to handle both identity and scoped case-key uniqueness without losing the winning audit; isolated cross-backend regression passed all 819 cases (267 PostgreSQL), with no skips and successful guarded fixture cleanup.
- Added atomic notification admission controls for severity, outstanding capacity and fixed-window destination/repeated-alert budgets, with durable rejection decisions and replay protection; PostgreSQL 10 / SQLite 14 remain development-only and no runtime activation occurs.
- Added an explicit durable notification outbox and bounded dispatcher with immutable message snapshots, scoped destination labels, atomic claims/history, three-attempt budgets and conservative uncertain-outcome handling; no runtime scheduler or live binding is activated. PostgreSQL 9 / SQLite 13 remain development-only.
- Added scoped notification send-attempt history, explicit uncertain outcomes, sanitized audit failure isolation and read-only paginated history commands; PostgreSQL 8 / SQLite 12 schemas are development-only, with automatic retries still disabled.
- Added scoped investigation cases, immutable timelines, finding references, notes and resolution through authorized Discord/Telegram commands; case closure preserves original findings. PostgreSQL 7 / SQLite 11 schemas are development-only.
- Started Milestone 4 with scoped first-review acknowledgement, authorized Telegram/Discord commands, bounded audit display and additive development-only SQLite/PostgreSQL migrations; production is unchanged.
- Fixed regular-package discovery so built distributions include the service modules, and aligned the Python minimum with the source (3.10).
- Removed unused command-state flags and unreachable ARP fallback code; isolated ARP packet construction in unit tests.
- Classified Telegram transport/HTTP failures without echoing token-bearing diagnostics and rejected malformed response objects consistently.
- Completed bounded Milestone 3 Pi acceptance for SSH, local TCP and owner-approved equivalent gateway policy evidence, with replay and isolated fault checks; broader firewall/IDS and deployment coverage remain separate.
- Removed unused internal imports and redundant placeholders from populated directories.
- Added SQLite device, event, and alert repositories with historical queries and commands.
- Added asset inventory, address summaries, observation records, vendor enrichment, and PostgreSQL initialization.
- Added persistent inventory with a live-state overlay to the bot `/devices` command.
- Added optional hostname enrichment to discovery persistence.
- Added backend and network-scope configuration, an identity contract, and a storage ADR.

These changes are implemented on the development branch. Historical disposable PostgreSQL/identity/migration acceptance and remaining production recovery/deployment limits are distinguished in [project status](docs/PROJECT_STATUS.md). No production rollout is implied.

## v0.1.0

- Established the repository, architecture documentation, diagrams, and development scaffolding.
- Developed ICMP/ARP discovery, hostname enrichment, and authenticated ZTE collection.
- Added presence tracking, typed events, alert rules, notifications, and authorized Discord/Telegram commands.
- Added a shared monitor/command runtime and platform-specific rendering.

See [release notes](docs/releases/v0.1.0.md) for the historical scope.
