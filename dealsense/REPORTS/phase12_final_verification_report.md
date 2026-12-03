# DealSense AI – Phase 12 Final Verification Report

**Audit Date:** 2026-12-01  
**Project Root:** `d:\dealsense`  
**Audit Mode:** Read-only code inspection + empirical verification + Phase 10 benchmark replay + exploratory evaluation check *(zero production code, model artifacts, or `1,200` dataset records modified)*

---

## 1. Executive Verdict: Is Phase 12 Ready to Close?

**Yes — Conditionally Ready to Close (All Core Phase 12 Priority 1 & Priority 2 Objectives Verified).**

Phase 12 successfully delivered the statistical/unsupervised Fraud & Anomaly Detector (`fraud_detector.py`), wired Trust Radar anomaly signals and bounded risk penalties into live scoring (`matching_engine.py`, `influencer_analyzer.py`), eliminated misleading static recommendation reasons (`_build_dynamic_reason()`), connected `NICHE_TAXONOMY_MAP` related-niche credits, added negative/invalid weight rejection (`_validate_product_profile()`), scoped `POST /compare-influencers` via `candidate_ids`, and preserved Phase 10 sub-20 ms sequential latency (`11.45 ms` avg, `87.33 req/s`, `0.0%` errors) alongside `54 / 54` passing unit and API tests.

Two non-blocking architecture gaps documented below remain open (`POST /recommend-influencers` still passes `preprocess_product_input()` rather than full `analyze_product_requirements()` outputs like `recommended_influencer_tier`, and independent human labels in `human_relevance_labels.csv` remain unfilled at `0 / 300`), which can be tracked in subsequent phases or pre-production hardening without blocking Phase 12 closure.

---

## 2. Passed Checks

### A. Fraud Detector (`ai_engine/intelligence/fraud_detector.py`)
- **Isolation Forest Training & Inference:** Fits `IsolationForest(n_estimators=100, contamination=0.10, random_state=42)` when candidate count `>= 20` across dimensionless ratios (`log10(followers)`, `er_ratio`, `comment_to_like`, `view_to_follower`, `er_rel_diff`), falling back safely (`iso_forest = None`) when pool `< 20`. Vectorized batch scoring (`analyze_batch`) matches single-record inference (`analyze`).
- **MAD & Tier Normalization:** Computes per-`follower_tier` median and MAD via `_median_and_mad()` (`>= 5` valid samples per tier), falling back cleanly to `global_stats` when samples `< 5` or `MAD <= 1e-9`.
- **Unknown Follower Tiers:** Verified `"celebrity_unknown"` tier safely falls back to `global_stats` and `TIER_BENCHMARKS.get(tier, 3.0)` without raising errors (`risk=12.0`, `Normal Pattern`).
- **Missing & Zero Values:** Completely empty profile (`{"influencer_id": "e_miss"}`) scores `risk=0.0` (`Normal Pattern`). Zero followers (`followers=0`, `likes=0`, `comments=0`) skips zero division safely (`calc_er=None`, `view_to_follower=None`, `risk=12.5`, `Normal Pattern`). Across `191` dataset records missing `average_views`, `173 / 173` profiles with `fake_followers_pct <= 12%` scored `Normal Pattern` (`0` false positives).
- **Synthetic Data Calibration:** Across all `1,200` `SYNTHETIC` records: `1,104` `Normal Pattern` (`92.0%`), `87` `Minor Statistical Deviation` (`7.25%`), and `9` `High Review Priority` (`0.75%`). Although `120 / 1,200` records sit inside the `contamination=0.10` `IsolationForest` tail (`89` with `fake_followers_pct <= 12%`), all `89` clean tail records remain `Normal Pattern` (`0` false anomaly escalations).
- **Reproducibility:** Fitting twice on the same ordered `1,200`-record dataset produces `100%` identical outputs (`exact_match_same_order = True`).
- **Non-Accusatory Governance:** Every report attaches `ANOMALY_DISCLAIMER`: *"Statistical anomaly signals highlight unusual metric patterns for manual review and do not prove fake followers or fraudulent activity."*

### B. Trust Radar (`ai_engine/intelligence/influencer_analyzer.py`, `matching_engine.py`)
- **Single Anomaly Score Integration:** `anomaly_risk_score` is computed once in `InfluencerAnomalyDetector`, returned directly in `build_trust_radar()`, and surfaced alongside `anomaly_analysis` in `analyze_influencer_profile()`.
- **Bounded Ranking Penalties:** `trust_risk_penalty` in `SmartMatchingEngine` is strictly capped (`4.0` pts / cap `84.0` for `High Caution`; `2.5` pts / cap `88.0` for `High Review Priority`), combining with `engagement_analyzer` bot deductions (`<= 4.0` weighted match pts) for a bounded overall impact (`~8.0` pts max + `84.0` score cap).
- **Missing Data Separation:** Profiles missing metrics are never classified as fraudulent (`all_missing` anomaly status is `Normal Pattern`, `risk=0.0`); across the `1,200` dataset, `0` records triggered `High Caution` solely from low evidence confidence (`127 / 127` `High Caution` records have elevated bot/ER flags).
- **Clear High-Risk Explanations:** High-risk profiles surface readable `suspicious_patterns` and `Trust Radar risk/anomaly caution (-4.0 pts)` in `possible_limitations` and `Match Autopsy` (`trust_risk_penalty`).

### C. Recommendation & API Quality (`matching_engine.py`, `explainability.py`, `routes.py`)
- **Related-Niche Taxonomy:** `NICHE_TAXONOMY_MAP` covers `10 / 10` canonical niches in `unified_influencers.json` (`Missing from taxonomy: set()`) and awards `+12.0` niche points for related niches without exact keyword overlap.
- **Weight & Input Validation:** Rejects negative, boolean, unknown, non-numeric, and zero-sum weights with `ValueError` (mapped to HTTP `400` on `POST /recommend-influencers`). Invalid API payload tests returned expected `[400, 400, 400, 422]`.
- **Budget & Estimated Price Handling:** `strict_budget=True` returned `0` over-budget creators in top-`k`; estimated prices (`price_is_estimated: True`) carry `"Synthetic benchmark estimate (unverified)"`, `88.0` budget score cap, `93.0` overall cap, and comparison diffs in `compare_two_influencers()`.
- **`candidate_ids` Comparison Scoping:** `POST /compare-influencers` scores only `{influencer_id_a, influencer_id_b}` via `candidate_ids` and returns `price_is_estimated` and `trust_risk_level` for both creators.
- **API Backward Compatibility:** All existing `/health`, `/analyze-product`, `/analyze-influencer`, `/recommend-influencers`, and `/compare-influencers` tests continue to pass cleanly.

---

## 3. Failed / Partial Checks & Specific Code Nuances Observed

1. **Product NLP Analyzer (`analyze_product_requirements()`) Partially Disconnected from `POST /recommend-influencers` (Partial Check):**
   - `routes.py` (`recommend_influencers_endpoint`) calls `preprocess_product_input(prod_dict)["cleaned_search_text"]`, **not** `analyze_product_requirements(prod_dict)`.
   - While `NICHE_TAXONOMY_MAP` is connected directly inside `SmartMatchingEngine` and cleaned text feeds TF-IDF, `extracted_keywords` weighting and `recommended_influencer_tier` auto-guidance from `product_analyzer.py` do **not** flow into `/recommend-influencers` when `preferred_influencer_type="any"`.
   - *(Note: `RankingEngine` wrapper in `ranking_engine.py` and `nlp_model_path` on-disk joblib loading also remain unused as documented in Phase 12 audit Section 2.)*
2. **Negative Numeric Input Handling in `fraud_detector.py` (Minor Input-Guard Gap):**
   - Passing negative metric counts directly into `InfluencerAnomalyDetector.analyze()` (`comments=-5`, `likes=300`) computes `comment_to_like = -0.0167 < 0.005`, triggering `"Unusually low comment-to-like ratio"`, and negative `engagement_rate=-2.0` yields `z=-4.5` (`followers <= 0` safely avoids division). API Pydantic schemas block negative budgets/weights, though direct Python callers supplying negative raw counts are not sanitized to `None`.
3. **Summary `reason` Phrasing & Nested `elif` Caveat Precedence (`_build_dynamic_reason()`):**
   - When an influencer's `content_niche` matches `product_category` (`+20.0` bonus) but TF-IDF description overlap is sparse so `niche_score < 50.0` (`base_sim_score < 30.0`), `_build_dynamic_reason()` emits `"note limited {content_niche} overlap"`, which can read as if the creator is outside the niche rather than having low keyword alignment.
   - Because `elif price_is_estimated:` sits below `if niche_score < 50.0 / elif bud_score < 55.0 / elif eng_score < 55.0`, the top-line `reason` omits `"unverified estimated price"` whenever one of those higher-priority caveats triggers (though `price_is_estimated: True`, `cost_estimation_basis`, and `match_autopsy` still preserve the warning).

---

## 4. Remaining Risks

1. **No Human-Validated Relevance Ground Truth Yet:** Independent labels in `ai_engine/datasets/evaluation/human_relevance_labels.csv` remain `0 / 300` blank. All ranking quality metrics remain exploratory (`ai_assisted_relevance_labels.csv` only) and must not be represented as real-world human accuracy.
2. **Dataset Row-Order Sensitivity of `IsolationForest`:** Because `IsolationForest` subsamples rows with `random_state=42` (`max_samples=256` default), exact anomaly scores are `100%` deterministic on the fixed canonical dataset order, but reversing the dataset order shifted outlier scores by up to `12.5` pts in testing.
3. **Missing-Confidence Overlap on `"High Caution"` Label:** On hypothetical profiles (none in the `1,200` dataset) where `evidence_confidence_score < 60.0` and `fake_followers_pct == 0%`, `build_trust_radar()` assigns `"High Caution (Incomplete Metrics or Suspicious Engagement)"`, incurring both `confidence_penalty` (`<= 12.0`) and `trust_risk_penalty` (`4.0`), plus `"flagged Trust Radar caution"` in `reason`.
4. **Unused Legacy Artifacts & Single-Process Concurrency:** Legacy synthetic-only `score_predictor.joblib` / `scaler.joblib` remain labeled legacy/non-production (`health` endpoint), and single-process ASGI tail latency under `100` concurrent requests (`P95 = 1,627.36 ms`) reflects Python GIL contention within one worker process.

---

## 5. Performance Comparison (Phase 10 Optimized vs. Phase 12 Replay)

Measured using the exact `phase10_bench.py` workload (`224` sequential requests across `16` product profiles covering all `10` niches + missing optional audience fields, plus `20/50/100` concurrent ASGI bursts on `POST /recommend-influencers` and `cProfile` over `10` `recommend()` calls):

| Metric | Phase 10 Optimized | Phase 12 Final Audit | Delta / Assessment |
| :--- | :---: | :---: | :--- |
| **Engine Init (`1,200` records)** | `129.91 ms` | `324.17 ms` | `+194.26 ms` one-time startup (vectorized `IsolationForest` fit + `1,200` batch analysis) |
| **Profiled Calls (`10` `recommend()`)** | `400,371` calls (`0.304 s`) | **`396,778` calls (`0.298 s`)** | **`-0.9%` calls** (`0` runtime anomaly-model calls in request path; Phase 10 caching intact) |
| **Sequential Avg Latency (`224` reqs)** | `13.45 ms` | **`11.45 ms`** | **Preserved / Slightly Faster** |
| **Sequential P50 Latency** | `14.17 ms` | **`10.45 ms`** | **Preserved** |
| **Sequential P95 Latency** | `20.06 ms` | **`19.32 ms`** | **Preserved** (`< 20 ms`) |
| **Sequential P99 Latency** | `21.22 ms` | `23.70 ms` | `+2.48 ms` (min `3.61 ms`, max `26.33 ms`) |
| **Sequential Throughput** | `74.35 req/s` | **`87.33 req/s`** | **Preserved** (`0.0%` error rate) |
| **20 Concurrent ASGI Wall / Throughput** | `381.65 ms` / `52.40 req/s` | **`368.33 ms` / `54.30 req/s`** | Avg `342.10 ms`, P95 `364.36 ms`, `0` errors |
| **50 Concurrent ASGI Wall / Throughput** | `976.64 ms` / `51.20 req/s` | **`967.67 ms` / `51.67 req/s`** | Avg `842.35 ms`, P95 `948.70 ms`, `0` errors |
| **100 Concurrent ASGI Wall / Throughput** | `2,026.19 ms` / `49.35 req/s` | **`1,695.63 ms` / `58.98 req/s`** | Avg `1,001.56 ms`, P95 `1,627.36 ms`, `0` errors |
| **Process CPU Time (`psutil`)** | `6.203 s` user / `0.875 s` sys (`99.9%`) | **`5.094 s` user / `0.953 s` sys (`94.1%`)** | Low CPU overhead |
| **RSS Memory (`start -> loaded -> end`)** | `204.61 -> 217.86 -> 231.45 MB` | `207.64 -> 222.17 -> 236.53 MB` | **`+4.31 MB` loaded footprint** for `IsolationForest` + anomaly cache; `+14.36 MB` post-load delta |

*(Note: Under an earlier run with transient host CPU starvation at `32.7%` process CPU share, sequential avg reached `74.06 ms` / `20`-concurrent `4.94 req/s`, illustrating expected sensitivity to shared host CPU saturation rather than code lock contention.)*

**Verdict:** All Phase 10 optimizations (two-pass top-`k` explanation deferral, immutable startup creator cache, precompiled `audience_matcher` regexes, and sparse L2 matrix dot-product similarity) remain **100% intact**.

---

## 6. Automated Tests & Exploratory Evaluation Integrity

### Automated Test Suites (`54 / 54` Passing)
- **`ai_engine/tests`** (`D:\dealsense\venv\Scripts\python.exe -m unittest discover -v -s "d:\dealsense\ai_engine\tests"`):
  - **`34 / 34` passed in `3.871 s` (`OK`)**, covering Phase 12 Fraud & Quality (`test_phase12_fraud_and_quality.py`), Phase 11 evaluation metrics, Phase 9 dataset integrity (`1,200` `SYNTHETIC` records unchanged), Phase 7 reliability/governance, Phase 2 quality improvements, and core engine modules.
- **Root `tests/`** (`D:\dealsense\venv\Scripts\python.exe -m unittest discover -v -s "d:\dealsense\tests"`, executed outside Windows sandbox due to `IsolatedAsyncioTestCase` `ProactorEventLoop` pipe constraint):
  - **`20 / 20` passed in `0.846 s` (`OK`)**, covering Phase 12 API routes (`test_phase12_api.py`), Phase 7 API reliability (`400`/`404`/no proxy R² claims), endpoint direct calls, and core recommendation tests.

### Exploratory Ranking Check (`ai_assisted_relevance_labels.csv`)
> **Governance Disclaimer:** Metrics below are **exploratory only**, computed against AI-assisted relevance labels (`ai_engine/datasets/evaluation/ai_assisted_relevance_labels.csv`), **not** independent human ground truth. No supervised ranking or fraud model was trained, and no claims of real-world campaign accuracy are made.

| Mode | Threshold | `Precision@5` | `Precision@10` | `Recall@5` | `NDCG@5` | `NDCG@10` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Ordinary** | `label >= 1` | `0.8800` | `0.7133` | `0.5297` | `0.9153` | `0.9056` |
| **Strict** | `label == 2` | `0.4000` | `0.2067` | `0.9800` | `0.9153` | `0.9056` |

*(Compared with pre-Phase 12 exploratory values `NDCG@5 = 0.9205` / `P@5 = 0.8933`, the `-0.0052` NDCG@5 shift reflects expected Trust Radar caution demotion of higher-bot-noise profiles.)*
