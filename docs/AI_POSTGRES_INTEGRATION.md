# PostgreSQL discovery boundary

Studio uses `backend.database.sim_db.get_sim_db`. In PostgreSQL mode the
existing runtime validates the restricted target, opens a social session with
autoflush disabled, sets its transaction read-only and selects the scoped
social role. The Studio router uses the existing Instagram read path. Only
reviewed, read-only Instagram analysis POST routes are allowlisted; other
mutations remain blocked. No schema or view definitions are changed by Studio.

| Social projection | Adapter use |
| --- | --- |
| id, handle, display_name | Stable external identity, display and Community links |
| bio, niche | Creator text and inferred topics |
| follower_count, engagement_rate | Reach and engagement, normalized by the bridge |
| audience_age, audience_gender_distribution, audience_location | Optional audience evidence |
| is_active | Eligibility filter |

The projection uses `sim_creators` over `instagram_sim.creator_profiles`.
Rows with blank handles or niches are omitted. The status count includes all
active rows, so it can exceed the eligible count. Unlike the general Instagram
loader, the Studio query never joins post or comment relationships. No login
email, feedback, ingestion queue or synchronization record is requested.
Consent-controlled monitoring remains a separate workflow.

## Checked-in SQLite development fixtures

The root `dealsense_sim.db` and `dealsense_core.db` files are verified synthetic
development snapshots. Keep them as immutable source fixtures for local
integration checks; `scripts/init_dev_databases.py` copies them into isolated
`.local/dealsense-data/` working databases. Do not initialize, seed, migrate,
or run application startup against the tracked snapshots.

## Run on a provisioned, disposable PostgreSQL target

Use only an approved development target that already passes the checks in
[the PostgreSQL guide](../backend/postgres_migrations/README.md). The database
owner must provision the restricted credentials and correct revision first.
Supply the social and core passwords, approved database name and Studio read
token through a private process environment. Do not use the migration role.
From the integration root in PowerShell with a combined runtime installed:

```powershell
$env:DEALSENSE_DB_MODE = 'postgresql'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
.\.venv\Scripts\python.exe -B -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In another terminal run `npm start` from `frontend` and open
`http://localhost:3000/studio`. Confirm discovery results refer to active
IDs and verify that legacy feedback, synchronization and promotion writes
stay blocked. No live PostgreSQL target was used during integration testing.
Avoid default SQLite startup for a no-migration check because the legacy
lifespan initializes tables. Use the [fixture runner](AI_TEST_REPORT.md) instead.
