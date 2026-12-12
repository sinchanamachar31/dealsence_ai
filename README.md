# DealSense AI

DealSense uses its own Instagram simulation to show creator content and provide campaign recommendations. The integrated API is `backend.main:app`. The standalone legacy Instagram routes remain available through `Instagram.main:app`.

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

The `Procfile` runs the integrated backend on the platform-provided `PORT`, defaulting to 8000. Configure separate persistent simulation and core database URLs on the backend. Set `CORS_ORIGINS` to the deployed frontend origin, and set `REACT_APP_API_URL` before building the frontend. Supply local model files and a writable embedding-cache path on the backend host for semantic matching.

Run the legacy backend with `uvicorn Instagram.main:app` only when working on its standalone user, authentication, post, or comment routes. Configure its separate `DATABASE_URL` and private `SECRET_KEY` through the environment. See [the standalone AI documentation](dealsense/README.md) for the standalone AI API.
