# DealSense Phase 1 local operations

## Adopted local demo exception · 15 December 2026

The one-time exception in [the ownership policy](DEMO_ENTERPRISE_OWNERSHIP_POLICY.md) supersedes the independent verification requirement below solely for the self-attested local enterprise 1 assignment specified there. All other safeguards remain in force.


Run these commands at the integration root on integration/ai-postgres, with the integration virtual environment. This procedure is for the isolated SQLite audience runtime only. PostgreSQL and Alembic are independent.

## Snapshot and recovery

The active pair lives in .local/audience-development/integration. The verified pre-application backup is in D:\sinchu\dealsence-integration-backups\20261215T101733346352Z. Protect this folder like the live databases. It contains private account data. Do not commit, distribute or serve backups or .local copies.

    .venv\Scripts\python -B -m backend.scripts.phase1_snapshot
    .venv\Scripts\python -B -m backend.scripts.phase1_migrate --rehearse NEW_BACKUP_STAMP
    .venv\Scripts\python -B -m backend.scripts.phase1_migrate --apply

The first two commands are optional for a new application. The third always snapshots both sources while holding writer reservations, checks every existing schema object and all row digests, restores into fresh directories, injects a rollback, and tests migration twice. Use a fresh stamp for each standalone rehearsal. Backup reads committed WAL pages via the SQLite backup API. Atomic attached-file migrations require DELETE journals, FULL synchronization and matching inventories. The migration aborts if either database changed after backup. Quiesce writers before retrying. A failure inside migration rolls back both files.

For recovery after commit, stop writers, take a separate current snapshot, and recover both files to a new directory. Preserve any post-snapshot work for reconciliation. Never mix generations. Example for the pre-application snapshot follows.

    .venv\Scripts\python -B -c "from backend.scripts.phase1_snapshot import BACKUPS,ACTIVE,recover; recover(BACKUPS/'20261215T101733346352Z', ACTIVE.parent/'recovery-20261215')"

Recovery checks SHA-256, integrity, foreign keys, schemas and row hashes. It refuses existing destinations. Validate the restored pair offline. Pre-version-1 data needs compatible application code or a rehearsal of version 1 before reuse. For a controlled cutover, point DEALSENSE_AUDIENCE_DB at the recovered sim.sqlite, SIM_DATABASE_URL at its absolute sqlite:/// URL, and CORE_DATABASE_URL and DEALSENSE_DATABASE_URL at the matching core.sqlite URL. Keep the original trusted origins and signing configuration. The standard startup script and maintenance commands target the original integration directory, so do not run those against a recovery setup. Stop the old runtime before starting a replacement.

## Ownership and maintenance

Register a core enterprise account from the DealSense role screen. An authenticated enterprise may create its own new business. For an existing business, a trusted local database operator must independently verify authority and obtain the stable core account ID from the authenticated session. Never use a demo role, display name, social ID or creator account. Record a non-sensitive verification reference. Replace the example placeholders below.

    .venv\Scripts\python -B -m backend.scripts.phase1_admin link --enterprise ENTERPRISE_ID --account CORE_ACCOUNT_ID --reason "Verification reference"
    .venv\Scripts\python -B -m backend.scripts.phase1_admin provision
    .venv\Scripts\python -B -m backend.scripts.phase1_admin audit

Each command takes a backup first. Link requires an active enterprise account, records local operator, time and reason, and refuses ownership replacement. Provision inserts missing active listings only and rolls back source ORM changes. Audit records effective status differences once per entity, record and status. It does not rewrite consent history. Expiry is enforced on reads and decisions without requiring the audit command. Link existence alone never authorizes monitoring. None of these maintenance operations were applied to live records during Phase 1.

## API and data contract

All route suffixes here are relative to /api/enterprise. GET /creators exposes public inventory without business IDs. GET /overview exposes aggregate counts. Private operations require the authenticated core cookie. Writes require the trusted origin, X-DealSense-Intent account-action and X-CSRF-Token from the core session. Switch role changes the demo view. Use Sign out of enterprise account on the role screen to terminate the core session.

- POST /enterprises creates and links a new business atomically. GET /enterprises and GET /promotions are owner-scoped.
- POST /promotions creates v1. PUT /promotions/{id}?expected_version=N replaces the brief with a complete new version, retaining older versions. GET /promotions/{id}?version=N retrieves the historical matching fields alongside current master title and status. Legacy v1 creation times are migration times. Optional targets remain null until provided.
- GET /promotions/{id}/briefs/{version}/recommend uses that stored context with the Instagram pool and returns both identifiers. A description is required. The endpoint stores no recommendations. Existing free-form discovery remains separate. Stored constraints such as preferred niches are context, not new model weights or guaranteed hard filters.
- POST /creators/{sim_id}/assign-promotion creates a proposal against the latest brief. One open assignment per creator is allowed. An active identity, matching handle, live connection, demand threshold, open promotion and available listing are required. Accept or reject via POST /assignments/{id}/transition with a status from the same linked creator account. An enterprise owner can activate accepted work, complete active work, or cancel open work. Terminal transitions release inventory. GET /assignments scopes history to owned enterprises or live creator links.
- Identity and eligibility reads use the sim transaction first. Writes reserve it until the single core commit finishes. No campaign operation writes both files. No recommendation persistence, generated outcomes or monitoring grants are involved.

## Analytical representations

Sim creator details include engagement_metrics. The stored ratio times 100 yields display percent. The follower percentage uses rounded mean likes plus rounded mean comments divided by followers times 100, matching the existing adapter. The view interaction ratio uses total likes plus comments divided by total views. Missing inputs or unavailable denominators produce null and missing-field metadata. Observation time means read time. The shadow report is .local/audits/phase1/20261215T100355610117Z/shadow.csv. Run backend.scripts.phase1_shadow to produce a new dated report.

Demographics retain the original values and total. Valid distributions use identity. Nonnegative shares with a positive non-100 total are divided by the total and multiplied by 100, with a visible warning. Invalid or missing distributions are withheld from charts.

## Regression checks

Use a disposable migrated trial for SIM_DATABASE_URL, CORE_DATABASE_URL and DEALSENSE_DATABASE_URL. Set PHASE1_TEST_PAIR to the verified pre-migration backup directory for the preservation tests. These tests restore fresh temporary copies. Run the full suite from the repository root and the client commands from frontend.

    .venv\Scripts\python -B -m pytest -q -p no:cacheprovider backend/tests
    npm test -- --watchAll=false --runInBand
    npm run build

Set REACT_APP_SITE to dealsense and REACT_APP_API_URL to http://localhost:8000 for the local client build. Phase 1 evidence is in .local/phase1-all.log, .local/phase1-verified-tests.log and .local/phase1-verified-build.log.

## Phase 1.5 enterprise onboarding

Version 2 adds enterprise_access_requests to core and appends the migration version in both ledgers. GET and POST /api/enterprise/access-request are private to core enterprise accounts. Send an empty JSON object for a review. The server obtains the account from the session. Review requests are idempotent and collect no business name or ID. No ownership is granted by submitting a request.

1. Open http://localhost:3001/login and choose Enterprise, then Register. Choose a unique username of 1–30 letters, digits, underscores or periods. Enter a 12–128 character password and confirm it. Registration signs you in. For a later visit use Sign In.
2. Choose Existing Business and Request verification. Give the trusted operator your username and business name privately. Do not send a password, cookie or session value. New Business creates a separate record and is unavailable while verification is pending.
3. The operator runs the following read-only command from the integration root.

       .venv\Scripts\python -B -m backend.scripts.phase1_admin inspect

4. Verify the account is active, has the enterprise role, has a pending request, and matches the requester. Check the business is unowned. Verify authority independently against trusted business records. The request and knowledge of IDs are insufficient. Present the exact username, account ID, business name, enterprise ID and proposed link command to the owner. Wait for explicit approval of that association.
5. Only after verification and approval, use the Phase 1 link command above with the verified IDs and a non-sensitive reference. The operator identity, timestamp, reason and link are recorded. The request is marked approved in the same transaction. Inspect again to confirm the association.
6. Choose Check approval and Continue to Enterprise. Use Products and promotions to inspect v1. Switch role returns to the picker. Sign out of enterprise account ends the authenticated core session.

The local operator workflow is manual. It sends no email. An erroneous pending request requires operator review. Never use a test account in the live integration pair.
