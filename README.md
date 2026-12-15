# DealSense AI

## Integrated workspaces

Open Community at `/`, the Instagram intelligence workspace at `/ai`,
and Match Studio at `/studio`. Use `/login` for the legacy role console.
Configure the web host to serve the React entry point on direct navigation.
The console role picker does not grant a Community session or database permissions.
Legacy creator, enterprise and match operations are disabled in protected runtimes.

For the combined backend and ML dependencies use `requirements-integration.txt`
in a dedicated virtual environment. Use isolated database copies for local work.
The setup and data preparation instructions below describe separate workflows.
Do not run legacy initialization or seeding on shared databases.

### Match Studio access

The browser uses `REACT_APP_API_URL` and calls `GET /api/instagram/studio/status`
for the active profile count, local model file presence and the saved Phase 6
evaluation. A model file on disk does not establish that inference succeeded.
Check each result's `matching_mode` for hybrid inference or TF-IDF fallback.

`POST /api/instagram/studio/recommend` takes a JSON brief, for example

```json
{"product_name":"Trail watch","category":"Technology & Gadgets","description":"GPS watch for runners","budget":50000,"strict_budget":true,"target_age_range":"18-34","target_interests":["running"]}
```

The server reads only active simulated creator profiles via the existing social
session. The PostgreSQL runtime sets the transaction read-only and selects its
restricted role. This endpoint does not query comments, synchronize listings,
submit feedback or use consent-protected demand signals. Profile topics are a
proxy for interests. The match score measures weighted compatibility. Trust
Radar separately describes evidence quality.

In PostgreSQL and audience modes configure a high-entropy
`DEALSENSE_STUDIO_READ_TOKEN` in the backend process through a secret manager.
Provide the token only to authorized operators over HTTPS. Studio sends it as
a bearer header for the recommendation request. Never bundle it in React or
commit it. Missing configuration disables protected recommendations (503).
Missing or incorrect credentials return 401. Ordinary local SQLite demo mode
does not require a token. Keep that mode local.

The public Community and Studio routes use different sessions from the demo
console. The paths `/creator/content`, `/creator/demand` and `/creator/offers`
are reserved for the console. Other `/creator/<handle>` paths open profiles.

## Role console and matching

DealSense AI is a creator-product matching platform with a FastAPI backend and
an existing Create React App frontend. It provides Enterprise Console, DealSense
Creator Hub, and Admin Matchmaker workspaces.

## Run locally

Use only isolated copies of the checked-in synthetic SQLite snapshots. From the
repository root, prepare the copies before starting the API:

   ```powershell
   .\.venv\Scripts\python.exe -B scripts/init_dev_databases.py
   Copy-Item .env.example .env
   ```

The `.env.example` paths point to those copies under `.local/dealsense-data`.
Never point local application startup or seed commands at the tracked root
snapshots. The SQLite lifespan may create tables and apply additive local
metadata changes.

Start the backend from the repository root:

   ```powershell
   $env:DEALSENSE_DB_MODE = 'sqlite'
   $env:SIM_DATABASE_URL = 'sqlite:///./.local/dealsense-data/dealsense_sim.dev.db'
   $env:DEALSENSE_DATABASE_URL = 'sqlite:///./.local/dealsense-data/dealsense_core.dev.db'
   $env:CORE_DATABASE_URL = $env:DEALSENSE_DATABASE_URL
   .\.venv\Scripts\python.exe -B -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```

Interactive API documentation is at
   [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

In a separate terminal, start the frontend:

   ```powershell
   Set-Location frontend
   $env:REACT_APP_API_URL = 'http://127.0.0.1:8000'
   $env:HOST = '127.0.0.1'
   $env:PORT = '3000'
   npm.cmd start
   ```

The frontend opens at [http://127.0.0.1:3000](http://127.0.0.1:3000).

Open `/login` for the demo-only role picker. Choose an
enterprise or creator record from the API, or enter the Admin Matchmaker
workspace. The selected role is held in React state and guarded browser storage.

## Seed demo data

From the repository root, run:

```powershell
python -m backend.scripts.seed_demo
```

The repeatable seed creates three enterprises, five promotions, and 40 synthetic
creators across five niches, with posts and audience comments. It runs comment
sync and creator-score recomputation. Matching fixtures include a high-reach
creator, a low-fee creator, missing profile details, stale listings, and an
engagement spike. Re-running the seed restores these fixtures.

## Demo flow

1. Start the API and React app as above, then seed the demo database.
2. In Enterprise Console, create a promotion in `Healthy Food & Nutrition` (or
   use the seeded Millet Bowl promotion).
3. Open Admin Matchmaker → Match workbench. Select the enterprise and promotion,
   run `Maximize reach`, then switch the what-if objective to
   `Minimize cost per click`. With the seeded Millet Bowl promotion, the top
   creator changes from `@seed.food01` to `@seed.food02`; the Autopsy and Trust
   Radar explain score factors and evidence quality.
4. Assign a ranked creator to the promotion. In DealSense Creator Hub, select
   that creator, open Promotion offers, and accept the offer.
5. Return to Enterprise Console → My campaigns to see the accepted status.
6. Admin Overview has comment-sync and score-recompute tools. Re-running score
   recomputation refreshes stale timestamps and calculated fees; run the seed
   command again to restore the matching demonstration fixtures.

## Matching engine

The matcher uses one objective-weight configuration in
`backend/services/matching.py`. It combines category/reach relevance,
creator-product text compatibility, promotion fit, engagement history, and
budget compatibility. The returned evidence-confidence value is calculated
separately and never contributes to match score. Engagement anomalies are
reported with a z-score.

When `sentence-transformers` and its model are available, the matcher lazily
uses the `all-MiniLM-L6-v2` sentence embedding model (override with
`DEALSENSE_SENTENCE_MODEL`). If the package or model cannot be loaded, it logs
the condition and uses the in-repository TF-IDF cosine fallback. The current
verified environment does not have `sentence-transformers`, so its active
engine is `tfidf_cosine`.

## Validation

Run the backend unit tests:

```powershell
python -m unittest backend.tests.test_creator_routes backend.tests.test_matching
```

Run the React tests and production build from `frontend`:

```powershell
npm test -- --watchAll=false --runInBand
npm run build
```

See [docs/API.md](docs/API.md) for all backend routes and request/response
examples. Keep `.env`, secrets, and local database files out of version control.

## Community and Instagram intelligence

DealSense uses its own Instagram simulation to show creator content and provide campaign recommendations. The integrated Instagram and AI routes are served through `backend.main:app`.

## Local development on Windows

Run setup from the dedicated development worktree. Use CPython **3.13.5**, as specified in `runtime.txt`, and confirm `python --version` before creating the environment. Materialize the checked-in model from your local Git LFS cache with `git lfs checkout`.

```powershell
python -m venv .venv
$dsPython = '.\.venv\Scripts\python.exe'
& $dsPython -m pip install --only-binary=:all: --no-deps --index-url https://download.pytorch.org/whl/cpu 'torch==2.8.0+cpu'
& $dsPython -m pip install --only-binary=:all: -r requirements-dev.txt
& $dsPython -m pip check
& $dsPython -B scripts/init_dev_databases.py
Set-Location frontend
npm.cmd ci --no-audit --no-fund
```

The database initializer uses SQLite backups and refuses to overwrite existing development files or copy a snapshot with SQLite sidecars. Its default source is the current worktree. To use another verified snapshot, pass `--source` with the directory containing both SQLite files. The original snapshots and the mutable copies are separate.

### Terminal 1 · Integrated API

From the root of the development worktree:

```powershell
$dsData = (Resolve-Path '.local/dealsense-data').Path.Replace('\', '/')
$dsSim = "$dsData/dealsense_sim.dev.db"
$dsCore = "$dsData/dealsense_core.dev.db"
if (!(Test-Path -LiteralPath $dsSim -PathType Leaf) -or !(Test-Path -LiteralPath $dsCore -PathType Leaf)) {
    throw 'Initialize the development databases first.'
}
$env:SIM_DATABASE_URL = "sqlite:///$dsSim"
$env:DEALSENSE_DATABASE_URL = "sqlite:///$dsCore"
$env:CORE_DATABASE_URL = $env:DEALSENSE_DATABASE_URL
$env:DEALSENSE_PRELOAD_AI = 'false'
$env:HF_HUB_OFFLINE = '1'
$env:HF_HOME = Join-Path $PWD '.local/huggingface'
$env:DEALSENSE_EMBEDDING_CACHE_PATH = Join-Path $PWD '.local/embeddings/influencer_embeddings_minilm.npz'
.\.venv\Scripts\python.exe -B -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Swagger is available at [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). Startup creates missing tables and applies the simulation's additive metadata migration. Semantic matching loads lazily from `dealsense/ai_engine/artifacts/models/all-MiniLM-L6-v2` using local files. If the encoder is unavailable, matching falls back to TF-IDF. The configured embedding cache keeps generated embeddings outside tracked artifacts.

### Terminal 2 · React frontend

From the root of the development worktree:

```powershell
Set-Location frontend
$env:REACT_APP_API_URL = 'http://127.0.0.1:8000'
$env:PORT = '3000'
npm.cmd start
```

Open [localhost:3000](http://localhost:3000). The backend allows the default local CRA origins and serves media under `/static`.

### Two-site local integration

The integration database is an isolated copy of the authoritative 120-creator
snapshot under `.local/audience-development/integration`. It preserves the 100
active profiles and 20 archived profiles; the public directory exposes all 120
when `include_inactive=true`, while feeds and matching continue to use active
profiles.

Run these commands from the repository root in three PowerShell terminals.
The backend must be started before either frontend:

**Terminal 1 — backend**

```powershell
$env:DEALSENSE_DB_MODE = 'sqlite'
$env:SIM_DATABASE_URL = 'sqlite:///D:/sinchu/dealsence-integration/.local/audience-development/integration/sim.sqlite'
$env:DEALSENSE_DATABASE_URL = 'sqlite:///D:/sinchu/dealsence-integration/.local/audience-development/integration/core.sqlite'
$env:CORE_DATABASE_URL = $env:DEALSENSE_DATABASE_URL
$env:CORS_ORIGINS = 'http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001'
$env:DEALSENSE_AUDIENCE_DB = 'D:/sinchu/dealsence-integration/.local/audience-development/integration/sim.sqlite'
$env:DEALSENSE_AUDIENCE_ORIGINS = $env:CORS_ORIGINS
$env:DEALSENSE_AUDIENCE_SECRET = 'local-integration-secret-2026-1234567890'
$env:DEALSENSE_AUDIENCE_HTTP = 'loopback'
$env:DEALSENSE_PRELOAD_AI = 'false'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — simulated Instagram**

```powershell
Set-Location frontend
npm.cmd run start:social
```

**Terminal 3 — DealSense AI**

```powershell
Set-Location frontend
npm.cmd run start:dealsense
```

The sites are available at `http://localhost:3000` and
`http://localhost:3001`. The backend API is at `http://localhost:8000`.

The isolated database contains the exact 10 creator accounts listed in
`private/Instagram_Demo_Creator_Accounts.xlsx`: Kiara Sethi, Vihaan Kapoor,
Maya Narayanan, Ishani Hegde, Reyansh Malhotra, Ahan Luthra, Meenal Tiwari,
Ritvik Talwar, Eshan Kohli, and Samaira Chitale. The private workbook is
ignored by Git. Its passwords are migrated to Argon2 hashes in the local
audience database and are never returned by public APIs or written to logs.
The 10 accounts remain distinct from DealSense registrations until an
authorization is approved.

## DS-02B · Creator roster and recovery

The reviewed roster is stored in `backend/database/creator_roster_ds02b.csv`. The original 100 creators are active, including the five demos. The 20 additional fashion creators are archived through `is_active=false`. Archived rows, their media references, posts, and comments stay in SQLite. Active status controls discovery and recommendation eligibility. Creator authorization remains separate.

The reviewed handles use combinations of the stored first and last names and niche terms. The migration preserves IDs and records the previous handle. An old handle can resolve to an active creator while the API returns the current handle. Direct public lookups for inactive creators return 404. The AI bridge uses the existing ID-based mapping and excludes inactive simulated creators, including known matching IDs and aliases in synthetic fixtures. The standalone synthetic engine remains available for research.

### Apply or recover the isolated migration

Stop the development services and confirm that both database files are the isolated copies under `.local/dealsense-data/`. From the worktree root, run:

```powershell
.\.venv\Scripts\python.exe -B -m backend.scripts.migrate_creator_roster --apply
```

The command refuses unrelated or mixed rosters, missing or redirected development paths, and databases with SQLite sidecars. It uses SQLite backups with integrity checks under `.local/backups/`, then opens a single exclusive transaction over the simulation and core SQLite files in DELETE journal mode. The transaction checks preserved records and updates copied core listing handles if necessary. An already applied roster is verified without rewriting its rows. For recovery, stop the services and point both SQLite environment overrides at **fresh copies of the same verified pre-migration backup pair**. Keep the migrated files for comparison. Never replace the tracked snapshots.

### Discovery, spotlight and feed

- `GET /api/sim/creators` returns active creators. `GET /api/sim/stats` returns the live active count along with preserved totals. The React directory and navigation use that count, with unnumbered labels if it is unavailable.
- `GET /api/sim/spotlight` uses the active demo flag and stored spotlight order. The UI distinguishes loading, empty, and failed responses and allows a retry.
- `GET /api/sim/feed` uses descending timestamp then descending content ID. From the next 12 items in the newest-first queue, it emits the first item by a different creator when one exists. Otherwise it emits the head of the queue. This permits bounded departures from chronology while retaining every eligible record. `offset` and `limit` slice the same sequence; an optional `through_id` bounds inserts between requests. Keep the same filters and upper ID across pages. Visibility or timestamp edits can still change an offset sequence.

Run the focused verification using `.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider backend/tests/test_creator_roster.py` from the root and `npm.cmd test -- --watchAll=false --runInBand` from `frontend`. For the broader Python run, configure temporary populated SQLite backups, an isolated `DEALSENSE_EMBEDDING_CACHE_PATH`, and offline model settings before imports. The legacy standalone engine test fits its test vectorizer into a relative path, so use a disposable fixture directory for that test.

Demo photos and reels are reused for evaluation. Final visual quality and narration approval, fictional portraits, and the remaining demo photos belong to the later media task.

## DS-02B.1C · Approved identities and permanent username registry

The approved public names, usernames and biographies for all 120 fictional creators are in
`backend/database/creator_identity_ds02b1c.json`. Its provenance points to the user-approved
DS-02B.1A mapping (SHA-256 `7e0c74b64cb4f02e632e88f2882213e117d23c998974f7a6690455f146dd71e5`).
The historical DS-02B manifest is retained. Stable IDs, niches, visibility and spotlight order carry forward.

The SQLite registry owns the normalized username namespace. It has a foreign key to the creator,
one canonical claim per managed creator, and permanent historical claims. The approved baseline
contains 355 claims (120 canonical, 235 historical). Profile and AI lookups accept case-insensitive
handles, an optional at-sign, stable numeric IDs and `ig_sim_<id>`. Historical lookups return the
current public identity. Archived creators and all their aliases remain hidden on active paths.

For an existing isolated database, run DS-02B first if its roster is still original, then run:

```powershell
.\.venv\Scripts\python.exe -B -m backend.scripts.migrate_creator_identity --apply
```

Stop verified development workers first. The identity command validates source provenance,
takes and verifies paired SQLite backups under `.local/backups/`, and applies the identity and
core listing changes in one exclusive transaction using DELETE journaling. A completed rerun
writes zero database rows. Recovery uses fresh copies of the same verified pre-migration backup
pair and both database overrides. Keep the tracked snapshot files and the failed pair intact.

For a fresh isolated simulation, run `backend.scripts.seed_sim_db` followed by
`backend.scripts.seed_fashion_creators`, using the same database overrides. Base seeding creates
100 approved active creators. The additive seed supplies the remaining 20 approved inactive
fashion creators. A base-only seed has no completed migration marker. With the isolated core
schema initialized and both cohorts present, run the identity command to verify and mark the pair.
Repeated seeds preserve existing rows.

Controlled offline testing showed that public name and handle changes alone preserve scores and
rank order in MiniLM and TF-IDF. Biography changes can affect both paths. The user-approved
brand book remains the DS-02D production direction. Existing media requires editorial, motion,
narration and identity review. The next milestone is the **DS-02B.2 Git checkpoint** after review.

### Creator registry hardening

SQLite simulation connections enable and verify foreign keys and recursive triggers on pool
checkout. The standalone roster and identity migrations use the same settings. Creator writes
use explicit inserts or updates. To retire a creator, set its archive status and retain its
canonical and historical claims. A creator that owns claims cannot be physically deleted.

The version-two registry triggers check the incoming creator ID, login email, handle, and
registered username collisions before SQLite can apply conflict replacement. They also cover
changes made through the SQLite ROWID alias. Use both PRAGMAs on external connections that write
simulation data. The version-two guards also reject creator replacement with default raw SQLite
settings when the schema triggers are intact. Privileged DDL and deliberate disabling of
enforcement are outside these guarantees.

For an existing DS-02B.1C development pair, stop its local workers and run:

```powershell
.\.venv\Scripts\python.exe -B -m backend.scripts.harden_creator_registry --apply
```

This step verifies a new paired backup, installs versioned triggers on the simulation database,
and checks the protected fingerprints before committing. It keeps creator rows, claims,
archive status, and spotlight positions intact. A second execution verifies the schema and
writes zero bytes. Fresh initialization includes the current triggers.

For DS-02F.1, PostgreSQL needs equivalent canonical-owner and immutable-history enforcement,
native Boolean checks, and an ASCII username normalization rule. SQLAlchemy already describes a
partial canonical index for PostgreSQL. The SQLite trigger bodies, PRAGMAs, and attached-file
transaction and backup strategy require a PostgreSQL-specific migration design.

## Deployment and legacy service

The `Procfile` selects PostgreSQL mode and production safeguards; it will not
fall back to the mutable SQLite demo. The current PostgreSQL runtime only
supports read-only creator browsing and AI discovery against a marked,
loopback disposable integration target. Enterprise, persistent account,
Creator Hub offer, and monitoring writes are intentionally unavailable there.
Do not deploy the combined application as production-ready until those
PostgreSQL workflows and a remote PostgreSQL connection configuration are
implemented and verified. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the
current deployment boundary, model packaging, and release gates.

The standalone AI API has separate deployment instructions in
[dealsense/README.md](dealsense/README.md).
