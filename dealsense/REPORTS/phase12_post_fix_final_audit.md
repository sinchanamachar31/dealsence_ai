# DealSense AI – Phase 12 Post-Fix Final Audit

**Audit date:** 2026-12-01  
**Scope:** Read-only verification after Phase 12 fixes. No source code or dataset files were edited. The root test suite emitted a save message for the derived artifact `models/artifacts/nlp_vectorizer.joblib`; its pre-audit state was not captured, so this test side effect was not reverted. The benchmark confirmed the existing influencer embedding-cache file was unchanged.

## 1. Automated Test Results

Both full suites were rerun from `D:\dealsense`:

| Command | Result |
|---|---:|
| `D:\dealsense\venv\Scripts\python.exe -m unittest discover -v -s ai_engine/tests` | **47 passed, 0 failed** (`33.980 s`) |
| `D:\dealsense\venv\Scripts\python.exe -m unittest discover -v -s tests` | **22 passed, 0 failed** (`1.200 s`) |
| **Total** | **69 passed, 0 failed** |

Expected output included warnings from tests using a deliberately missing dataset/model and the legacy trainer safety check. No test failures or unexpected errors occurred. The root suite reported fitting/saving `models/artifacts/nlp_vectorizer.joblib`; no source or dataset path was reported as written.

## 2. TF-IDF and Hybrid Performance

### Method

- Used the current 1,200-record canonical dataset and serial `SmartMatchingEngine.recommend(top_k=10)` calls.
- Each scenario recorded 30 timed calls. “Repeated” uses the same full product description; “distinct” uses 30 unique descriptions.
- The hybrid repeated scenario records its first cold call separately, then 30 repeats. Its query cache is cleared before the distinct-description scenario.
- Percentiles use nearest-rank selection (`ceil(q*N)`); with 30 samples, P99 is the sample maximum. Throughput is request count divided by measured scenario wall time.
- TF-IDF ran with semantic matching disabled. Hybrid ran offline with the local model and existing creator-embedding cache. A runtime-only wrapper disabled cache persistence; the embedding-cache file’s size and modification time were unchanged.
- These are single-run, local-process measurements, not production load-test results. They measure engine recommendation calls, not HTTP/API transport overhead.

### Results

| Mode / workload | First call | Avg ms | P50 ms | P95 ms | P99 ms | Throughput req/s |
|---|---:|---:|---:|---:|---:|---:|
| TF-IDF, repeated description (30 warm calls) | 21.943 ms | 23.264 | 25.202 | 31.718 | 31.989 | 42.98 |
| TF-IDF, 30 distinct descriptions | — | 24.624 | 26.490 | 39.583 | 39.807 | 40.61 |
| Hybrid, repeated description (30 warm calls) | **101.227 ms cold** | 17.049 | 13.961 | 37.370 | 44.814 | 58.64 |
| Hybrid, 30 distinct descriptions | — | **32.306** | **28.935** | **74.341** | **112.807** | **30.95** |

Hybrid repeated-query average was about **47% lower** than its distinct-query average after the first query embedding was cached. The cache benefits exact repeated semantic text; it does not avoid encoding distinct descriptions. Hybrid distinct-query average was about **31% slower** than TF-IDF distinct-query average in this run, with a much higher observed P99. The first hybrid query also incurred a 101 ms cold call.

### Initialization and memory

RSS is process resident memory, sampled before engine construction, after initialization, and after the benchmark. The cold/no-corpus-cache run is included to show the cost when creator embeddings must be recomputed.

| Configuration | Initialization | RSS before engine | RSS after initialization | RSS after workload |
|---|---:|---:|---:|---:|
| TF-IDF only | 536 ms | 165.18 MB | 183.23 MB | 183.50 MB |
| Hybrid, valid local embedding cache loaded | **11,965 ms** | 164.96 MB | **481.85 MB** | **529.38 MB** |
| Hybrid, corpus cache disabled (cold diagnostic) | **27,797 ms** | 164.91 MB | **758.67 MB** | 742.26 MB |

The hybrid engine reported `loaded_from_disk_cache=true` in the cached run. The large startup and memory differences are material regressions relative to TF-IDF-only operation. The cold diagnostic is especially expensive; it should not be treated as the normal cached startup.

## 3. Offline Semantic Matching and Fallback

- **Offline semantic path:** The hybrid engine loaded the local model with status `loaded_local_dir`, reported semantic matching available, returned `hybrid` recommendations, and used the existing local creator-embedding cache. The loader defaults to `allow_download=False` and uses local-only model loading; it does not silently download a model.
- **TF-IDF fallback:** A runtime check with a nonexistent local model path returned `unavailable_model_not_cached:FileNotFoundError`; recommendation calls succeeded and reported `tfidf_fallback` for all five returned recommendations.
- The full semantic test suite also passed its missing-model fallback and synonym/paraphrase matching cases.

## 4. Anomaly, Ranking, NLP, Trust Radar, and Explanation Checks

- **Anomaly input probes:** 26 combinations across likes, comments, views, followers, and engagement rate were tested using negative, `NaN`, positive/negative infinity, and `1e308` values; followers also included `1e-308`. Every probe completed without exception, produced JSON-serializable finite scores/robust z-scores, and yielded finite derived ratios or `None`. The focused suite also asserts invalid negative/non-finite data is not itself reported as confirmed suspicious behavior.
- **Ranking and Match Autopsy:** Both matching modes returned ten ranked records in benchmark checks with `match_autopsy` present. The root tests verify recommendation ordering/contracts and API mode selection.
- **Product NLP:** API tests verify the recommendation response’s extracted keywords, primary/related niche, campaign objective, and budget-supported recommended tier; explicit campaign-goal handling is covered.
- **Trust Radar and Fraud Detector:** API and engine tests verify anomaly analysis, risk score, disclaimer, Trust Radar integration, and surfaced recommendation penalties. The anomaly detector reproducibility test passes for original, reversed, and shuffled records.
- No HTTP latency benchmark was run in this audit; API behavior was checked by the full root test suite.

## 5. Dataset Integrity

Current canonical dataset:

- **1,200 records**, all marked `SYNTHETIC`
- **1,200 unique influencer IDs** and **1,200 unique handles**
- Canonical and legacy mirror files are byte-identical; both currently have SHA-256 `c9ec183c359635006755a81759e137d5c52d037b809dbbf84da0f798a5bd5cb8`
- The Phase 9 dataset integrity tests passed, including record validation, expected price-source counts, and copy consistency.

No dataset file was modified during this audit. No pre-Phase-12 dataset hash was available in the workspace, so the current digest and matching mirror verify present integrity but cannot independently prove historical byte-for-byte identity against a pre-fix snapshot.

## 6. Regressions and Remaining Issues

1. **Hybrid startup and memory overhead:** With the valid local embedding cache, initialization measured 11.97 s and RSS after initialization was 481.85 MB, versus 0.54 s and 183.23 MB for TF-IDF-only. Recomputing creator embeddings without the cache measured 27.80 s and 758.67 MB after initialization.
2. **Distinct-query latency:** Hybrid distinct-query average was 32.31 ms, P95 74.34 ms, and P99 112.81 ms in this run. Repeated-query caching does not mitigate unique product descriptions.
3. **Cold first hybrid query:** The first query took 101.23 ms before the query-embedding cache was warm.
4. **Measurement variability:** These are serial 30-call samples on a shared Windows environment. P99 is the maximum of 30 samples; the observed outliers and one-run initialization measurements should be confirmed with repeated, controlled load tests before setting production SLOs.
5. **Historical dataset comparison:** The workspace contains no pre-fix dataset digest, preventing a cryptographic before/after comparison. Current canonical/mirror hashes match, and no dataset write was performed by this audit.
6. **Human relevance ground truth:** Independent relevance labels remain unavailable; this audit makes no claim about real-world recommendation accuracy.

No Phase 13 work or feature implementation was started.
