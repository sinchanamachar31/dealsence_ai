# Phase 10 – DealSense AI Performance Optimization Report

**Project Root:** `d:\dealsense`  
**Date:** 2026-12-01  
**Dataset Pool:** `1,200` simulated influencer records (unchanged; zero models retrained)

---

## 1. Backups Created Before Optimization

- `ai_engine/recommendation/matching_engine_pre_phase10_backup.py`
- `ai_engine/recommendation/audience_matcher_pre_phase10_backup.py`
- `ai_engine/api/routes_pre_phase10_backup.py` (`routes.py` ultimately required no edits)

---

## 2. Baseline Metrics & Bottlenecks Identified (`cProfile`)

Baseline testing executed **224 sequential recommendation requests** (`16` product scenarios covering all 10 niches, varied budgets `₹10,000–₹120,000`, `strict_budget=False/True`, and missing optional audience fields) plus **20 / 50 / 100 concurrent ASGI bursts** on `POST /recommend-influencers`.

### Measured `cProfile` Bottlenecks (10 Calls to `SmartMatchingEngine.recommend`)
- **Total profiled time / calls:** `1.775 s` across **`2,713,814` function calls**.
- **Top Bottleneck — `match_demographics_and_interests()` (`1.015 s` / `57.2%` of runtime):**
  - Re-ran `re.findall(r"\w+", ...)` **`266,933` times** (`0.469 s`) and `re._compile()` **`288,563` times** (`0.187 s`) inside nested per-influencer / per-interest loops, plus **`271,494`** repeated `.lower()` calls.
- **Secondary Bottleneck — Repeated Static Creator Evaluation:**
  - `analyze_engagement_health(inf)` ran **`12,000` times** (`0.149 s`) even though creator engagement health is 100% independent of product queries.
  - `_compute_age_bracket_share()` ran `re.search` **`21,620` times** (`0.115 s`) re-parsing the query's `target_customer_age` on every creator.
  - `match_budget_roi()` (`0.096 s`) and `match_location()` (`0.071 s`) formatted explanation strings and `round()`/`min()` lists across all `1,200` candidates only to discard `1,190` non-top-`k` rows.
- **Cosine Similarity Overhead (`0.105 s`):**
  - `sklearn.metrics.pairwise.cosine_similarity` executed repeated `check_array` / `_param_validation` wrappers on already L2-normalized sparse TF-IDF matrices.
- **Concurrent Threadpool Contention:**
  - Because `POST /recommend-influencers` is a sync FastAPI route dispatched to AnyIO worker threads, `271k` Python regex/object operations per request triggered heavy GIL contention under `20/50/100` concurrent waves (`4.57–5.38 req/s`).

---

## 3. Optimizations Implemented

1. **Precompiled Regex & Product/Influencer Matching Contexts (`ai_engine/recommendation/audience_matcher.py`):**
   - Compiled `_WORD_RE`, `_AGE_RANGE_RE`, and `_AGE_PLUS_RE` at module scope.
   - Added `prepare_product_matching_context()` (parses age brackets, lowercase gender/location tokens, budget, and interest `frozenset` tokens **once per query**).
   - Added `prepare_influencer_matching_context()` (precomputes normalized gender map, lowercased location tokens, `frozenset` interest tokens, and cost/basis **once per creator**).
2. **Immutable Startup Caching & Thread-Safe Shared State (`ai_engine/recommendation/matching_engine.py`):**
   - Added `_build_influencer_cache()` (with `_ensure_cache()` guard if `engine.influencers` changes dynamically in tests) precomputing immutable tuples of `(inf_ctx, eng_analysis, trust_radar, audience_information, past_brands_lower, confidence_penalty, max_score_cap)`.
   - Concurrent worker threads only read immutable cached tuples and `frozenset`s—no shared mutable state is modified during requests.
3. **Two-Pass Top-K Explanation Deferral (`matching_engine.py`, `audience_matcher.py`):**
   - Pass 1 evaluates pure numeric component scores (`include_explanations=False`) across all candidates (`0` per-candidate explanation string formatting).
   - Pass 2 computes full `strengths`, `limitations`, `reason`, `Match Autopsy`, and `Trust Radar` **only for the `top_k` (`10`) ranked winners**.
4. **Direct Sparse L2 Matrix Product (`_compute_raw_sims`):**
   - Replaced `cosine_similarity(query_vec, self.corpus_matrix)` with `(self.corpus_matrix @ query_vec.T).toarray().ravel()` on unit-L2-normalized `TfidfVectorizer` matrices.

---

## 4. Before-and-After Performance Comparison

### A. Sequential Recommendation Engine (`224` Requests: `16` Products × `14` Rounds)

| Metric | Baseline | Optimized | Change / Speedup |
| :--- | ---: | ---: | :--- |
| Engine Init (`1,200` records + cache/TF-IDF) | `64.72 ms` | `129.91 ms` | `+65.19 ms` (one-time startup precompute) |
| Profiled Calls (`10` `recommend()` calls) | `2,713,814` calls (`1.775 s`) | `400,371` calls (`0.304 s`) | **`-85.2%` calls / `5.84x` faster** |
| **Average Latency** | `79.64 ms` | **`13.45 ms`** | **`5.92x` faster (`-83.1%`)** |
| **Median P50 Latency** | `74.19 ms` | **`14.17 ms`** | **`5.24x` faster** |
| **P95 Latency** | `146.09 ms` | **`20.06 ms`** | **`7.28x` faster** |
| **P99 Latency** | `197.29 ms` | **`21.22 ms`** | **`9.30x` faster** |
| Min / Max Latency | `12.28 / 228.58 ms` | `3.72 / 22.64 ms` | Much tighter tail |
| **Sequential Throughput** | `12.56 req/s` | **`74.35 req/s`** | **`5.92x` (`+492%`)** |
| Sequential Error Rate | `0.0%` (`0/224`) | **`0.0%` (`0/224`)** | Preserved |

### B. Concurrent ASGI API Bursts (`POST /recommend-influencers`)

| Concurrency Wave | Baseline Avg / P95 / Wall / Throughput | Optimized Avg / P95 / Wall / Throughput | Speedup | Error Rate |
| :--- | :--- | :--- | :--- | :---: |
| **20 Concurrent** | `3,521.36 ms` / `4,358.30 ms` / `4,375.89 ms` / **`4.57 req/s`** | **`342.79 ms`** / **`374.25 ms`** / **`381.65 ms`** / **`52.40 req/s`** | **`11.47x`** | `0.0%` (`0/20`) |
| **50 Concurrent** | `7,705.66 ms` / `9,649.62 ms` / `9,703.67 ms` / **`5.15 req/s`** | **`843.40 ms`** / **`947.62 ms`** / **`976.64 ms`** / **`51.20 req/s`** | **`9.94x`** | `0.0%` (`0/50`) |
| **100 Concurrent** | `12,580.88 ms` / `18,412.83 ms` / `18,593.27 ms` / **`5.38 req/s`** | **`1,382.80 ms`** / **`1,913.57 ms`** / **`2,026.19 ms`** / **`49.35 req/s`** | **`9.17x`** | `0.0%` (`0/100`) |

### C. CPU, Memory (`psutil`) & Invalid Input Handling

| Measurement | Baseline | Optimized |
| :--- | :--- | :--- |
| Process User CPU Time (full benchmark) | `48.844 s` | **`6.203 s`** (`-87.3%`) |
| Process System CPU Time | `2.234 s` | **`0.875 s`** (`-60.8%`) |
| Process CPU % (`cpu_percent`) | `94.9%` | `99.9%` |
| RSS Memory (Start -> Loaded -> End) | `198.31 -> 205.20 -> 248.03 MB` (`+42.83 MB` delta) | `204.61 -> 217.86 -> 231.45 MB` (**`+13.59 MB` delta**, `-16.58 MB` lower peak) |
| Invalid API Input Probes (whitespace name, negative budget, bad tier, missing `product`) | `[400, 400, 400, 422]` | **`[400, 400, 400, 422]`** |

---

## 5. Regression Test Results (`100%` Output Parity + `41 / 41` Tests Passing)

1. **Exact Output & Ranking Parity Check:**
   - Diffed all `16` benchmark products × top `10` recommendations (`160` recommendations including `influencer_id`, `match_score`, all `5` sub-scores, `estimated_collaboration_cost`, `price_is_estimated`, and `trust_radar`) before vs. after optimization: **100% exact JSON match (`0` discrepancies)**.
2. **`ai_engine/tests` (`unittest discover -v -s ai_engine/tests`):**
   - **`24 / 24` passed** in **`0.284 s`** (down from `1.020 s`), verifying recommendation quality, missing-data handling, `strict_budget` filtering, `Trust Radar`, Phase 7 governance, and Phase 9 dataset integrity.
3. **Root `tests/` (`unittest discover -v -s tests`, `BypassSandbox: true`):**
   - **`17 / 17` passed** in **`1.116 s`** (down from `1.566 s`), verifying FastAPI `/health`, `/analyze-product`, `/analyze-influencer`, `/recommend-influencers`, and `400`/`404` error handling.

---

## 6. Remaining Limitations

1. Concurrency tests used single-process ASGI (`httpx.ASGITransport`) on one machine rather than distributed network traffic across multi-worker `uvicorn --workers N` / gunicorn processes; production scalability across networked workers has not yet been tested.
2. Under high concurrency (`100` simultaneous requests in a single Python process), Python's GIL still constrains per-request tail latency (`P95 = 1,913.57 ms`); horizontal scaling across multiple worker processes is required for higher concurrent SLAs.
3. All benchmarks reflect the current `1,200`-creator catalog; scaling to `50,000+` creators would benefit from pre-filtering by niche/tier or approximate vector indexing before scoring.
