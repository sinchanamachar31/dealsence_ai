# DS-02F.3C isolated compatibility and recovery

SQLite remains the default. The existing SIM_DATABASE_URL and DEALSENSE_DATABASE_URL (or CORE_DATABASE_URL) choose the legacy SQLite pair. In that mode the existing SQLite startup and API paths apply. Supply an isolated writable clone for tests to protect the source files.

Select PostgreSQL explicitly with DEALSENSE_DB_MODE=postgresql. DEALSENSE_PG_DATABASE must name a DS-02F.3C recovered integration target that the owner runner has validated and marked. Provide DEALSENSE_PG_SOCIAL_PASSWORD and DEALSENSE_PG_CORE_PASSWORD only through trusted process memory or a secure local startup wrapper. Do not store them in files. The runtime derives the login names from the target suffix. The roles have no inheritance, superuser, schema ownership, CREATEROLE or CREATEDB. They assume only their named social or core read capability. Request transactions are explicitly read-only; startup checks the marked database, required Alembic revision and compatibility projections.

The recovery runner provisions those credentials in memory, starts the legacy and PostgreSQL applications sequentially for parity, and attempts a separate CRA real-browser check. Run it yourself in a regular local Windows PowerShell from the development worktree:

~~~powershell
& .\.venv\Scripts\python.exe -B -m backend.scripts.validate_postgres_integration
~~~

Enter the authorized maintenance password once at the hidden Python prompt. The runner authenticates SQLAlchemy first and passes the same credential only in each native utility's child-process environment. The tools cannot prompt or retry. No password enters command arguments, the parent environment, audit output, or password files. The guarded --resume-backup path preserves both previous results and checks the unused recovery name against the maintenance catalog. The existing foundation is read-only throughout. The custom archive remains in a verified private LocalAppData directory. The runner restores only into a fresh marked disposable target, recreates scoped role ownership and privileges, then verifies all field hashes, seven identity states, foreign keys, checks, indexes, and triggers. A database-local archive excludes cluster roles; the runner creates separate capabilities and login identities explicitly. The archived dump cannot stand in for operational recovery, media, credentials, separately retained consent revocations, recurring RPO or failure-domain coverage. Local restore timing only informs the provisional one-hour RTO. Consent remains deferred and must never be reinstated from stale restores.

## Supported integration behavior

Reuses FastAPI routes, SQLAlchemy ORM, username registry, diversified feed algorithm and SmartMatchingEngine. PostgreSQL legacy-shaped SQL views only exist on the recovery target. The supported read-only creator, spotlight, stats, feed, current comment and Instagram AI discovery routes preserve public IDs, media paths and response shapes. The PostgreSQL timestamps use aware UTC values. Private login email and imported intent labels are masked. Archived identifiers remain reserved and excluded from public active lookups. Content and comments enter the public projections only for active, published content with a resolved timestamp. The 69 unknown archival values stay unchanged in storage. React continues using CRA with its existing API base configuration.

Integration recommendation output identifies discovery-only results. Imported comments do not supply authorized demand evidence. Existing product analysis, classification and ranking code is unchanged. Enterprise, demo login, internal monitoring and social writes return explicit unavailable responses rather than creating or changing state. No future account, campaign or AI evidence tables are introduced.

Temporary owner-run browser ports are 8303 for FastAPI and 3303 for CRA. The runner skips their use if occupied. DS-02C may build on the verified feed offsets/through_id, stable creator links and existing inline comment payloads after review. Any future operational cutover requires a separate deployment decision and complete data, media and authorization recovery review.


If recovery passed and parity stopped, --resume-parity revalidates the saved dump checksum, source and restored snapshots, catalog and restricted role memberships. It rotates only the task-created runtime login credentials and reuses the existing recovery database without another dump or restore.
