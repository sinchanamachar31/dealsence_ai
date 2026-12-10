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

## Deployment and legacy service

The `Procfile` runs the integrated backend on the platform-provided `PORT`, defaulting to 8000. Configure separate persistent simulation and core database URLs on the backend. Set `CORS_ORIGINS` to the deployed frontend origin, and set `REACT_APP_API_URL` before building the frontend. Supply local model files and a writable embedding-cache path on the backend host for semantic matching.

Run the legacy backend with `uvicorn Instagram.main:app` only when working on its standalone user, authentication, post, or comment routes. Configure its separate `DATABASE_URL` and private `SECRET_KEY` through the environment. See [the standalone AI documentation](dealsense/README.md) for the standalone AI API.
