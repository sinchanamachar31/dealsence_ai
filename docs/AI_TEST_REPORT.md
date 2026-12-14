# Integration verification

## Reproduce the safe regression selection

From the root of the integration worktree use PowerShell. The integration
interpreter contains the combined runtime dependencies; do not append
`D:\sinchu\dealsense-ml-env` or any other external environment to `PYTHONPATH`.

```powershell
Set-Location D:\sinchu\dealsence-integration
$env:TEMP = "$PWD\.local\tmp"
$env:TMP = $env:TEMP
$env:TMPDIR = $env:TEMP
$env:DEALSENSE_TEST_LIBS = ''
$env:DEALSENSE_EMBEDDING_CACHE_PATH = Join-Path $PWD '.local\test-cache\influencer_embeddings_minilm.npz'
.\.venv\Scripts\python.exe -B -m backend.scripts.check_integration
$env:npm_config_cache = "$PWD\.local\npm-cache"
$env:BUILD_PATH = "$PWD\.local\build-$([guid]::NewGuid())"
$env:CI = 'true'
Set-Location frontend
npm.cmd test -- --watchAll=false --runInBand --silent --no-cache
npm.cmd run build
````

## Measured results

| Check | Observed |
| --- | --- |
| Python 3.13.12 regression selection | 228 passed, 1 explicitly deselected in 101.92 seconds |
| Collection across backend/tests, dealsense/ai_engine/tests and dealsense/tests | 247 cases; 18 migration-dependent cases were not selected |
| React tests | 8 suites, 27 passed |
| Production build | Compiled successfully; main JS 343.04 kB and CSS 9.58 kB gzip |
| Headless browser responsive checks | No horizontal overflow across 24 checks: six routes at 320, 390, 768 and 1440 px |
| Local browser/API integration | Community feed, Explore, Reels, creator profile and Studio loaded; observed API responses were 200 |
| Studio recommendation | API returned 200 and 8 hybrid matches; strict budget was sent as true and all displayed estimates were within ₹50,000 |
| Studio explanations and access boundary | Match Autopsy and Trust Radar rendered; anonymous Enterprise, Creator Hub and Admin paths redirected to login |
| Offline model/artifact provenance | Local MiniLM digest and bundled cache digest matched pinned SHA-256 values; offline load returned shape `(1, 384)`; Git LFS integrity passed |

Nineteen collected cases did not run: 18 that depend on migrated snapshots or
migration workflows were not selected, and one explicit migration case was
deselected. The runner executes unchanged assertions against fresh tables for
Instagram, accounts and monitoring. The combined pool uses the reviewed
simulated roster. No production connection, migration, live PostgreSQL role or
real consent grant was required. Tests use temporary tables and synthetic data.

The browser exercised the locally running UI and recorded actual API responses.
It also opened the Enterprise demo workspace and observed its read requests;
anonymous requests to Enterprise, Creator Hub and Admin routes returned to the
login page. Browser testing did not submit write operations, to preserve the
currently running manual-demo database. These checks do not cover a deployed
network, TLS or cross-origin server settings.

The Python run recorded 4,220 UTC datetime deprecation warnings and two AnyIO
pytest rewrite warnings. Migrate timestamp defaults only after checking
database timezone expectations. The build reported an outdated Browserslist
database and a deprecated Node filesystem constant. No dependency upgrades
were made to suppress them.
