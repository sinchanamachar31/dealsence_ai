# Phase 7 – DealSense AI Integration and Reliability Audit

**Project Root:** `d:\dealsense`  
**Audit Date:** 2026-12-01  
**Scope:** End-to-end backend, AI engine, dashboard integration readiness, dataset integrity, 100+ request performance, and training governance audit (read-only audit; no architecture or dataset replacements applied).

---

## 1. Executive Summary

| Audit Domain | Status | Summary |
| :--- | :---: | :--- |
| **Seller / Influencer / Analytics Dashboards** | **DISCONNECTED / ABSENT IN REPO** | No frontend UI code or dashboard routes for collaboration requests or campaign analytics exist inside `d:\dealsense`. Only 6 AI/health FastAPI endpoints are present. |
| **AI Engine Integration (`ai_engine/`)** | **PARTIAL PASS (With Gaps)** | `SmartMatchingEngine` powers `/recommend-influencers` cleanly (with Phase 2 budget/estimated-price/missing-data fixes), but **Trust Radar** is missing from `/recommend-influencers` and `/analyze-influencer`, and `/analyze-product` outputs are not piped into `/recommend-influencers`. |
| **API Schema & Error Handling** | **CRITICAL BUGS FOUND** | Whitespace strings and negative `marketing_budget` trigger **HTTP `500`** on `/recommend-influencers`; invalid tier returns **`200`** with `0` hits; unknown `influencer_id` on `/analyze-influencer` returns **`200`** with fabricated defaults instead of `404`. |
| **Dataset Quality (`1,200` records)** | **WARNINGS FOUND** | `0` duplicate IDs/handles, all `10` niches covered, `124` `price_is_estimated: True` preserved; however `collaboration_price: 0` exists on all `1,200` records, `717` records show `>5%` relative ER divergence, `data_source_type` is `None`, and `data/processed/` is stale. |
| **Performance (100+ Requests & Concurrency)** | **PASS** | `105` engine runs avg `75.70 ms` (`13.21 req/s`); `100` sequential API runs avg `78.81 ms` (`12.69 req/s`); `20`-concurrent ASGI burst `20/20` OK (`14.14 req/s`). |
| **Training Governance** | **WARNINGS FOUND** | `train_influencer_model.py` blocks synthetic-only training (`0` `REAL` records), **but** legacy `src/trainer.py` remains unguarded on `influencer_performance_score` and `/health` + `README.md` still display `R² = 0.9425` / `0.9429`. |

---

## 2. Dashboard Integration Status (Audit Areas 1, 2, 6, 7, 9)

A full workspace scan across `d:\dealsense` confirmed **zero frontend UI files** (`.html`, `.js`, `.jsx`, `.tsx`, `.css`, or Streamlit/Dash apps) exist in this repository. Only the FastAPI backend (`src/app.py` -> `ai_engine/api/routes.py`) is present.

1. **Seller Dashboard (Product Input -> Analysis -> Recommendations):**
   - **What works:** `POST /analyze-product` and `POST /recommend-influencers` both accept `ProductInput` (`src/schemas.py`). Recommendation outputs (`SmartMatchingEngine.recommend()`) include `match_score`, all 5 sub-scores, `estimated_collaboration_cost`, `price_is_estimated`, `cost_estimation_basis`, `evidence_confidence_score`, `strengths`, `possible_limitations`, and full `match_autopsy`.
   - **Disconnect found:** `/analyze-product` computes `cleaned_search_text`, `extracted_keywords`, `related_niches`, and `recommended_influencer_tier`, **but** `/recommend-influencers` (`routes.py:126-149`) passes raw `request.product.model_dump()` directly to `engine.recommend()` without calling `preprocess_product_input()` or `analyze_product_requirements()`. External Seller UI clients must pass `cleaned_search_text` manually or `/recommend-influencers` relies on raw field concatenation.
   - **Missing from Seller recommendation payload:** `trust_radar` and `audience_information` (defined in `src/schemas.py`, implemented in `src/trust_radar.py` and `src/engine.py`) are **not** included in `ai_engine/api/routes.py` responses for `/recommend-influencers`.
2. **Influencer Dashboard (Collaboration Request Flow):**
   - **Status: Not implemented in `d:\dealsense`.** No API routes, schemas, or persistence handlers exist for sending, viewing, accepting, or declining brand-to-influencer collaboration requests. Only a static `previous_brand_collaborations` array exists in synthetic profiles, and `ai_engine/data_collection/instagram_api/` contains unmounted SQLAlchemy modules (`database.py`, `db_comment.py`, etc.).
3. **Analytics Dashboard (Campaign Metrics & Data Flow):**
   - **Status: Heuristic-only (`POST /predict-campaign`); historical analytics missing.** No database or endpoint aggregates completed campaign spend, impressions, clicks, or conversions. `/predict-campaign` returns `EXPERIMENTAL_HEURISTIC_ESTIMATE` reach/click ranges and explicitly marks conversions and ROI as `CANNOT_ACCURATELY_PREDICT`.

---

## 3. AI Engine & API Schema Audit (Audit Areas 3, 4, 5, 8, 9, 10)

### Architecture Duplication (`src/` vs. `ai_engine/`)
The codebase maintains **two parallel, partially diverged stacks**:
- **Live FastAPI Stack (`src/app.py` -> `ai_engine/api/routes.py`):** Uses `SmartMatchingEngine`, `ai_engine/recommendation/*`, `ai_engine/intelligence/*`, `ai_engine/datasets/processed/unified_influencers.json`, and `ai_engine/artifacts/*`.
- **Legacy `src/` Stack (`src/engine.py`, `src/audience.py`, `src/autopsy.py`, `src/trust_radar.py`, `src/nlp_matcher.py`, `src/trainer.py`):** Reads `data/processed/unified_influencers.json` and `models/artifacts/*`. Still tested by `tests/test_engine.py` (`5/5` passing), **but unused by the running FastAPI server**. `RankingEngine` (`ai_engine/recommendation/ranking_engine.py`) is also unused by `routes.py`.

### Live Endpoint Schema & Error Handling Probes (`httpx.ASGITransport`)
All 6 endpoints responded (`200 OK` on valid payloads), but edge-case probes exposed severe error-handling flaws:

| Probe | Endpoint | Expected | Actual Status | Finding |
| :--- | :--- | :---: | :---: | :--- |
| Whitespace `product_name: "   "` | `POST /recommend-influencers` | `400` / `422` | **`500`** | **CRITICAL:** `routes.py` does not catch `ValueError` from `_validate_product_profile()`. |
| Negative `marketing_budget: -100.0` | `POST /recommend-influencers` | `400` / `422` | **`500`** | **CRITICAL:** `ProductInput.marketing_budget` lacks `gt=0`; `ValueError` leaks as `500`. |
| Invalid `preferred_influencer_type: "invalid_tier"` | `POST /recommend-influencers` | `400` / `422` | **`200`** (`0` results) | **BUG:** `_validate_product_profile()` checks `preferred_tier`, whereas `ProductInput` sends `preferred_influencer_type`. |
| Unknown `influencer_id: "nonexistent_id"` | `POST /analyze-influencer` | `404` | **`200`** | **CRITICAL:** Falls back to `target_inf = payload` and returns fabricated baseline (`followers: 0`, `estimated_collaboration_price: 3500.0`, `predicted_performance_score: 49.41`). |
| Unknown `influencer_id_a` | `POST /compare-influencers` | `404` | `404` | Handled properly. |
| Missing `product` field | `POST /recommend-influencers` | `422` | `422` | Caught by FastAPI/Pydantic. |

### Schema Mismatches (`src/schemas.py` vs. `ai_engine/api/routes.py`)
- `RecommendationRequest` (`src/schemas.py`) defines `filter_budget` and `RecommendationResponse` defines `product_name` + `total_candidates_evaluated` + `trust_radar` + `audience_information`, while `routes.py` (`RecommendationAPIRequest`) uses `strict_budget`, `preferred_influencer_type`, `product`, `total_evaluated`, and omits `trust_radar` and `audience_information`.
- `POST /analyze-product` returns `analyze_product_requirements()` keys (`product_category`, `marketing_budget`, `strategic_recommendation`), which differ from `ProductAnalysisResponse` in `src/schemas.py` (`category`, `budget_tier`, `summary`).
- `POST /analyze-influencer` omits `trust_radar`, whereas `InfluencerAnalysisResponse` in `src/schemas.py` expects it.

---

## 4. Phase 2 Revisit – Dataset Validation (`1,200` Records)

Ran `scripts/validate_dataset.py` (wrote `datasets/validation_report.json`) and audited both dataset copies:

| Check | `ai_engine/datasets/processed/unified_influencers.json` | `data/processed/unified_influencers.json` (Legacy) |
| :--- | :---: | :---: |
| Total records | `1,200` | `1,200` |
| Duplicate `influencer_id` / `instagram_handle` | `0` / `0` | `0` / `0` |
| Niche coverage (`10` niches) | `10` (`100`–`136` each) | `10` (`100`–`136` each) |
| Follower tiers | `micro: 623, nano: 286, macro: 227, mega: 64` | Same |
| `estimated_collaboration_price == None` | `0` | `124` (**stale!**) |
| `price_is_estimated == True` | `124` (`1,076` `None`) | `0` (`1,200` `None` – **stale!**) |
| `estimated_collaboration_price == 0` | `0` | `0` |
| `collaboration_price == 0` | **`1,200` (all records!)** | `0` (`1,200` `None`) |
| `data_source_type` field | `None` on all `1,200` | `None` on all `1,200` |
| Null `audience_age` / `gender` / `views` / `location` | `119` / `119` / `191` / `59` | Same |
| Records with `>5%` relative ER divergence | **`717 / 1,200`** | `717 / 1,200` |

**Root Causes Found in Dataset Scripts:**
1. **`scripts/fix_missing_fields.py` & `scripts/validate_dataset.py`:** Both inspected `"collaboration_price"` instead of `"estimated_collaboration_price"`, causing `fix_missing_fields.py` to write `"collaboration_price": 0` onto all `1,200` records. (`SmartMatchingEngine` reads `estimated_collaboration_price`, so recommendation prices are unaffected, but `datasets/validation_report.json` validates the wrong field.)
2. **`scripts/correct_dataset.py` line 49:** Used `abs(calc - reported) > 5.0` (absolute 5.0 percentage points) instead of relative `> 5%`. Because `src/dataset_generator.py` generated `avg_likes` using `0.85..0.95` of `ER * followers`, `717` records retain a ~5%–15% relative gap between stored `engagement_rate` and `((average_likes + average_comments) / followers) * 100`.
3. **Dataset Sync Drift:** `data/processed/unified_influencers.json` was not updated with the Phase 2 synthetic price imputation (`124` `None` prices remain in legacy `src/engine.py`).

---

## 5. Phase 5 Revisit – Performance & Concurrency Findings

Executed fresh benchmarks across all `15` synthetic evaluation products (`evaluation_products.json`):

1. **Direct Engine Benchmark (`SmartMatchingEngine.recommend()`, `105` sequential requests = `15` products × `7` rounds):**
   - **Latency:** Avg **`75.70 ms`** | Median p50 `72.06 ms` | p95 `111.02 ms` | Min `46.96 ms` | Max `143.31 ms`
   - **Throughput:** **`13.21 req/s`** (`0` errors)
   - **Process RSS Memory (`psutil`):** `164.07 MB` initial -> `170.93 MB` loaded -> `174.02 MB` final (`+3.09 MB` over 105 requests).
2. **HTTP ASGI Sequential Benchmark (`POST /recommend-influencers`, `100` sequential requests):**
   - **Latency:** Avg **`78.81 ms`** | Median p50 `63.16 ms` | p95 `160.93 ms`
   - **Throughput:** **`12.69 req/s`** (`100/100` HTTP `200`)
3. **HTTP ASGI Concurrent Wave (`20` simultaneous `asyncio.gather` requests on `POST /recommend-influencers`):**
   - **Success Rate:** **`20 / 20` HTTP `200`**
   - **Total Wall Time:** `1,414.35 ms` (**Effective Throughput: `14.14 req/s`**)
   - **Concurrency Notes:** `recommend_influencers_endpoint` is a synchronous `def` route (dispatched to AnyIO's worker threadpool), sharing read-only `self.influencers` and `self.corpus_matrix` safely, though single-process Python GIL + TF-IDF transformation limits parallel speedup to `~14 req/s` per worker. For production multi-user load, benchmark with multi-worker `uvicorn --workers 4` using Locust or k6 outside the sandbox.

---

## 6. Model Artifact & Training Governance Audit (Audit Areas 11, 12 & Phase 6)

- **Artifact Loading:** Verified all artifacts exist and load cleanly:
  - `ai_engine/artifacts/`: `score_predictor.joblib` (`302,632 B`, `GradientBoostingRegressor`), `scaler.joblib` (`831 B`), `feature_names.joblib` (`211 B`), `nlp_vectorizer.joblib` (`144,724 B`).
  - `models/artifacts/`: `score_predictor.joblib` (`302,056 B`), `scaler.joblib` (`831 B`), `nlp_vectorizer.joblib` (`144,724 B`).
- **Guarded Training Scripts:** `ai_engine/training/train_influencer_model.py` cleanly blocks synthetic-only training (`TRAINING_SKIPPED_SYNTHETIC_ONLY` since `REAL == 0` and `campaign_success_score == 0`), and `ai_engine/training/train_campaign_model.py` documents heuristic status.
- **Governance & Accuracy Display Bugs Found:**
  1. **`src/trainer.py` (Critical Governance Risk):** Still trains `score_predictor.joblib` directly on synthetic `influencer_performance_score` without any `data_source_type == "REAL"` guard.
  2. **`ai_engine/api/routes.py:72` (`/health`):** Displays `"score_predictor": "GradientBoostingRegressor (R² = 0.9425)"` without warning that `R² = 0.9425` comes from synthetic proxy-target reconstruction (target leakage), not real-world accuracy.
  3. **`README.md:113-115` & `ai_engine/evaluation/model_training_report.json` & `models/evaluation_report.json`:** Still advertise `R² = 0.9425` / `0.9429` from proxy-target runs as benchmark model accuracy.

---

## 7. Prioritized Issues & Recommended Fixes

### Critical Bugs
1. **HTTP `500` on Invalid Seller Inputs (`ai_engine/api/routes.py`):** Catch `ValueError` around `engine.recommend()` and return HTTP `400`/`422`; enforce `gt=0` / `min_length` in `src/schemas.py` (`ProductInput`).
2. **Fabricated `200` Response on Unknown `influencer_id` (`ai_engine/api/routes.py:116-122`):** Raise `HTTPException(404)` when `influencer_id` or `instagram_handle` is provided in `/analyze-influencer` and not found in `engine.influencers` (instead of scoring an empty dict).
3. **Missing `trust_radar` in Live API Responses (`ai_engine/api/routes.py`):** Attach `evaluate_trust_radar()` output to `/recommend-influencers` and `/analyze-influencer` payloads so frontend/Trust Radar panels work as specified in `src/schemas.py`.
4. **Missing Dashboard Code & Collaboration / Analytics Endpoints:** Frontend Seller/Influencer/Analytics dashboards and backend routes for collaboration requests and campaign analytics are absent from `d:\dealsense` and must be integrated or added in a dedicated backend/frontend milestone.

### Warnings
1. **Invalid Tier Silently Returns `0` Results (`200 OK`):** Map `preferred_influencer_type` -> `preferred_tier` before `_validate_product_profile()` (or validate `preferred_influencer_type` in Pydantic `Literal`).
2. **Duplicate Parallel Stacks & Dataset Drift (`src/` vs `ai_engine/`):** Synchronize `data/processed/unified_influencers.json` or retire legacy `src/engine.py` duplicates once tests migrate.
3. **`/analyze-product` -> `/recommend-influencers` Pipeline Gap:** Pipe `preprocess_product_input()` into `SmartMatchingEngine.recommend()` automatically inside `routes.py` when `cleaned_search_text` is absent.
4. **Dataset `collaboration_price: 0`, Missing `data_source_type`, & `717` ER Divergences:** Fix `scripts/validate_dataset.py` to validate `estimated_collaboration_price`, remove dummy `collaboration_price: 0` if unused, add `"data_source_type": "SYNTHETIC"` to all 1,200 records, and clarify relative vs. absolute ER correction policy.
5. **Misleading `R² = 0.9425` / Unchecked `src/trainer.py`:** Add the `"REAL"`-only guard to `src/trainer.py`, replace `"R² = 0.9425"` in `/health` (`routes.py:72`) with governance-accurate status, and annotate `README.md` / `model_training_report.json` so proxy reconstruction R² is never mistaken for real accuracy.

---

## 8. Phase 7 Remediation Applied & Post-Fix Verification (2026-12-01)

The following targeted reliability, explainability, schema, and governance fixes were implemented without replacing the 1,200-record dataset or retraining any models:

1. **API Error Handling & Pipeline Fixes (`ai_engine/api/routes.py`, `ai_engine/recommendation/matching_engine.py`):**
   - Wrapped `engine.recommend()` calls in `POST /recommend-influencers` and `POST /compare-influencers` with `try/except ValueError -> HTTPException(400)`.
   - Updated `_validate_product_profile()` to validate both `preferred_tier` and `preferred_influencer_type` (including the keyword parameter `preferred_tier`), turning invalid tiers into HTTP `400` instead of `200` with `0` results.
   - Updated `POST /analyze-influencer` to return HTTP `404` when an `influencer_id` or `instagram_handle` is provided without custom creator metrics and is not found in `engine.influencers` (or `400` if no ID/handle/metrics are provided).
   - Wired `preprocess_product_input()` into `/recommend-influencers` and `/compare-influencers` to supply `cleaned_search_text` automatically when omitted.
2. **Trust Radar & Audience Information Restored (`ai_engine/intelligence/influencer_analyzer.py`, `ai_engine/recommendation/matching_engine.py`):**
   - Added `build_trust_radar()` and attached `"trust_radar"` to `analyze_influencer_profile()` / `POST /analyze-influencer` and both `"trust_radar"` and `"audience_information"` to every recommendation in `SmartMatchingEngine.recommend()` / `POST /recommend-influencers`.
3. **Training Governance & Accuracy Display Fixes (`src/trainer.py`, `ai_engine/api/routes.py`, `ai_engine/evaluation/model_training_report.json`, `README.md`):**
   - Backed up `src/trainer.py` to `src/trainer_backup.py` and added the strict `data_source_type == "REAL"` + `campaign_success_score` guard to `train_score_predictor()`.
   - Replaced `"GradientBoostingRegressor (R² = 0.9425)"` in `GET /health` with `"Legacy Synthetic-Only Artifact (Retraining required on REAL campaign outcomes)"`.
   - Added explicit proxy-target leakage warnings to `model_training_report.json` and `README.md`.
4. **Dataset Validator Fixed (`scripts/validate_dataset.py`):**
   - Updated field validation from `collaboration_price` to `estimated_collaboration_price` (`> 0`) and surfaced `price_is_estimated_true_count` (`124`), `legacy_collaboration_price_zero_warnings` (`1200`), `missing_data_source_type_count` (`1200`), and `er_relative_divergence_gt5pct_count` (`717`) in `datasets/validation_report.json`.
5. **Post-Fix Test Suites Passing (`36 / 36` Total):**
   - `ai_engine/tests` (including `test_phase7_reliability.py`): **19 / 19 passed** (`0.706s`).
   - `tests/` (including `test_phase7_api_reliability.py`, `BypassSandbox: true`): **17 / 17 passed** (`1.939s`).
   - Remaining out-of-scope architecture items: Seller/Influencer/Analytics frontend UI code and backend collaboration-request / campaign-analytics storage endpoints remain absent from `d:\dealsense` and must be built in a dedicated integration repo/milestone.
