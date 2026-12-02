# Phase 12 – DealSense AI Recommendation Engine Audit

**Project Root:** `d:\dealsense`  
**Audit Date:** 2026-12-01  
**Dataset:** `1,200` simulated influencer records (`ai_engine/datasets/processed/unified_influencers.json`, `data_source_type: "SYNTHETIC"`)  
**Code Modifications Applied in This Audit:** **None** (read-only audit + test execution only)

---

## 1. Executive Summary

DealSense AI operates a low-latency (`13.45 ms` sequential / `52.4 req/s` at 20 concurrent ASGI requests) hybrid recommendation backend built around `SmartMatchingEngine` (`ai_engine/recommendation/matching_engine.py`) and FastAPI (`ai_engine/api/routes.py`). Core matching, demographic/interest alignment, budget filtering, estimated-price separation, Trust Radar, and Match Autopsy are implemented and connected to live API endpoints.

However, this audit identified **3 missing/partial components** and several quality/explainability gaps:
1. **No dedicated statistical/ML Fraud & Anomaly Detector:** Only threshold heuristics exist (split across `influencer_preprocessing.py` and `engagement_analyzer.py`), with no tier-normalized outlier detection (`MAD` / robust z-score) or multivariate anomaly model (`IsolationForest`).
2. **Product NLP Analyzer (`analyze_product_requirements`) & `RankingEngine` disconnected from `/recommend-influencers`:** `/recommend-influencers` bypasses `NICHE_TAXONOMY_MAP` related-niche expansion and `RankingEngine`, using only `preprocess_product_input()["cleaned_search_text"]`.
3. **Explainability & Trust Radar Coupling Gaps:** `SmartMatchingEngine.recommend()` constructs a fixed template `reason` string (`"Strong {niche} niche alignment..."`) that does not reflect cases where niche or engagement scored poorly, and `Trust Radar` (`risk_level` / `anomaly_flags` / `build_trust_radar(inf)` without `eng_health`) does not materially penalize high-risk bot profiles beyond the `-4.0` max weighted engagement adjustment.

---

## 2. Feature-by-Feature Implementation Audit (All 12 Features)

| # | Feature | Status | Location & Live API Endpoint | Algorithm, Inputs & Outputs | Gaps / Missing Components |
| :---: | :--- | :---: | :--- | :--- | :--- |
| 1 | **Product NLP Analyzer** | **Partial** | `ai_engine/intelligence/product_analyzer.py`, `ai_engine/preprocessing/product_preprocessing.py`<br>**API:** `POST /analyze-product` | Regex cleaning, stopword-filtered unigram frequency keywords, keyword-set niche inference (`CATEGORY_KEYWORDS`), static `NICHE_TAXONOMY_MAP`, budget-tier heuristic (`<20k` nano, `<80k` micro, `<350k` macro, else mega). | Not semantic/embedding NLP (unigram frequency + manual 10-word category dict); `related_niches` and `recommended_influencer_tier` are **not** piped into `/recommend-influencers`. |
| 2 | **Product-to-Influencer Semantic Matching** | **Partial** | `ai_engine/recommendation/matching_engine.py` (`_fit_nlp_vectorizer`, `_compute_raw_sims`)<br>**API:** `POST /recommend-influencers` | Unigram + bigram TF-IDF (`max_features=5000`, `sublinear_tf=True`, `stop_words="english"`) + unit-L2 dot product against creator `content_text`. | Lexical TF-IDF only (misses synonyms/paraphrases unless exact tokens match); `nlp_model_path` constructor argument is unused (`_fit_nlp_vectorizer` fits fresh in memory rather than loading/saving the `.joblib`). |
| 3 | **Niche & Keyword Similarity** | **Implemented** | `ai_engine/recommendation/matching_engine.py` (`recommend`, `compute_niche_similarities`)<br>**API:** `POST /recommend-influencers` | Combines TF-IDF cosine score (`raw_sim * 80.0`) + exact/substring category bonus (`+20.0`) or `>3`-char word match (`+10.0`), clamped `[5.0, 100.0]`. | Does not leverage `NICHE_TAXONOMY_MAP` related-niche partial credit when exact category tokens differ (e.g. `Gaming & Esports` for a gaming-adjacent tech accessory). |
| 4 | **Audience Compatibility Scoring** | **Implemented** | `ai_engine/recommendation/audience_matcher.py` (`match_demographics_and_interests`)<br>**API:** `POST /recommend-influencers` | Precomputed bracket-range parser (`_resolve_matching_age_brackets` supporting `"18-34"`, `"25-44"`, `"25+"`), gender share (`*135`), `frozenset` interest token overlap; `0.40 * demographics + 0.60 * interest`; caps at `80.0` (1 missing dim) or `62.0` (2+ missing). | Assumes target age applies uniformly across overlapped brackets; interest overlap relies on exact/token substring match rather than semantic similarity. |
| 5 | **Engagement Quality Analysis** | **Implemented** | `ai_engine/intelligence/engagement_analyzer.py` (`analyze_engagement_health`, `calculate_engagement_rate`)<br>**API:** `POST /analyze-influencer`, `/recommend-influencers` | Compares ER against `TIER_BENCHMARKS` (`nano: 4.5%`, `micro: 3.0%`, `macro: 1.8%`, `mega: 1.1%`), checks `((likes + comments) / followers) * 100` (`>15%` divergence flagged with `-5.0`), penalizes `fake_followers_pct` (`>25%: -20`, `>12%: -8`), rewards balanced comment/like ratio (`0.015–0.12`), caps missing metrics (`82`/`65`). | `average_views` (`1,009 / 1,200` records populated) is ignored in engagement health; no statistical distribution outlier detection across tier peers. |
| 6 | **Budget-Aware Influencer Ranking** | **Implemented** | `ai_engine/recommendation/audience_matcher.py` (`match_budget_roi`), `matching_engine.py`<br>**API:** `POST /recommend-influencers` | Accepts `budget` or `marketing_budget`; piecewise ROI curve peaking `92–100` for `0.25 <= cost/budget <= 0.85`; hard pruning when `strict_budget=True` and `cost > budget`; separates `price_is_estimated=True` (capped `88.0`, labeled `"Synthetic benchmark estimate (unverified)"`). | Very cheap creators (`cost/budget < 0.25`, e.g., ₹2,000 nano for ₹100,000 budget) still score `84–92`, allowing tiny accounts to rank high unless `preferred_tier` is specified. |
| 7 | **Influencer Location Matching** | **Implemented** | `ai_engine/recommendation/audience_matcher.py` (`match_location`)<br>**API:** `POST /recommend-influencers` | Token-set overlap for city/region (`100.0`), Pan-India match (`95.0`), India-based mismatch to city (`65.0`), missing (`45.0`), outside India (`35.0`). | String-token match only; no state-to-city hierarchy (e.g., `"Bengaluru"` vs. `"Karnataka"` if city name differs). |
| 8 | **Trust Radar** | **Implemented (Partially Coupled)** | `ai_engine/intelligence/influencer_analyzer.py` (`build_trust_radar`), `src/trust_radar.py`<br>**API:** `POST /recommend-influencers`, `POST /analyze-influencer` | Outputs `evidence_confidence_score`, `is_verified`, `data_freshness`, `missing_fields`, `anomaly_flags`, `price_is_estimated`, and 3-tier `risk_level` (`Low Risk`, `Moderate Attention`, `High Caution`). | In `matching_engine.py`, `build_trust_radar(inf)` omits `eng_health` (unlike `analyze_influencer_profile`), and `Trust Radar` risk level (`High Caution`) only impacts `match_score` indirectly via `evidence_confidence_score` / `engagement_score`. |
| 9 | **Match Autopsy / Explainability** | **Partial (Template Reason Gap)** | `ai_engine/recommendation/explainability.py` (`generate_recommendation_explanation`), `matching_engine.py`<br>**API:** `POST /recommend-influencers` | Returns all 5 component scores, `weighted_contributions`, `primary_drivers` (top 2 by pts), `score_penalties`, `confidence_penalty`, `price_is_estimated`, `missing_information_summary`, `counterfactual_insight`, and `rank_position`. | Top-level `reason` string in `matching_engine.py` always claims `"Strong {content_niche} niche alignment and {engagement_status}"` regardless of actual `niche_score` or `engagement_score`; `counterfactual_insight` is qualitative text rather than computed rank/score delta. |
| 10 | **Fraud & Anomaly Detector** | **Missing (Rule Snippets Only)** | Threshold rules scattered in `ai_engine/preprocessing/influencer_preprocessing.py` and `engagement_analyzer.py`<br>**API:** Surfaces strings in `anomaly_flags` only | Fixed cutoffs only (`fake_followers_pct > 12 / 25`, `comment_ratio < 0.005`, `ER < 0.4%`, `ER calc divergence > 15%`). | **No dedicated anomaly-detection module.** No multivariate anomaly model (`IsolationForest`), no peer-tier statistical outlier check (`MAD`/z-score), and `average_views` is completely unused. (Dataset check: `0` records trigger `comment_ratio < 0.005`; `127` trigger `fake_followers_pct > 12%` or `ER < 0.4%`.) |
| 11 | **Influencer Comparison** | **Implemented** | `ai_engine/recommendation/explainability.py` (`compare_two_influencers`)<br>**API:** `POST /compare-influencers` | Evaluates full catalog via `engine.recommend`, extracts both IDs, computes `match_score` delta + all 5 component diffs + differentiating factor narratives + `estimated_collaboration_cost`. | Does not compare `Trust Radar` risk, `price_is_estimated`, or `confidence_penalty` deltas; re-ranks all `1,200` creators instead of scoring just the two requested creators. |
| 12 | **Campaign Performance Prediction** | **Partial (Heuristic Only)** | `ai_engine/prediction/campaign_predictor.py`, `ai_engine/models/campaign_model.py`<br>**API:** `POST /predict-campaign` | Tier-based impression reach (`TIER_REACH_RATIOS`), ER interactions, benchmark CTR clicks (`0.8%–1.8%`), CPM calculation; refuses conversion/ROI claims (`CANNOT_ACCURATELY_PREDICT`). | Appropriately transparent heuristic; cannot produce supervised ROI/conversion predictions because no real campaign outcome data exists; returns CPM `None` when passed partial profile without rate. |

*(Note: `RankingEngine` in `ai_engine/recommendation/ranking_engine.py` is implemented and clean of `influencer_performance_score`, **but is not called anywhere by the FastAPI endpoints**.)*

---

## 3. Fraud & Anomaly Detector Audit & Design Proposal

### Current State Across the `1,200`-Record Dataset
- Inspection of `unified_influencers.json` shows:
  - `127 / 1,200` records currently carry `anomaly_flags` (`127` have `fake_followers_pct > 12%`, `116 > 20%`, and `2` have `ER < 0.4%`).
  - `1,009 / 1,200` records contain `average_views` (`view / follower` ratio `0.0089` to `0.2558`), which is **not analyzed anywhere**.
  - `0 / 1,200` records fall below `comment / like < 0.005` (`dataset_generator.py` generated comments at `2%–8%` of likes).
- No genuine statistical outlier detector or unsupervised anomaly detection model exists.

### Recommended Architecture (`ai_engine/intelligence/fraud_detector.py` – Proposal)
To flag suspicious patterns cleanly on the `1,200` synthetic records **without making definitive accusations of fraud** (and without supervised fake-label leakage):

1. **Tier-Normalized Statistical Outlier Detection (Median & MAD Robust Z-Score):**
   - Compute per-`follower_tier` medians and Median Absolute Deviations (MAD) for:
     - `engagement_rate`
     - `comment_to_like_ratio = average_comments / average_likes`
     - `view_to_follower_ratio = average_views / followers` (when `average_views` is present)
     - `view_to_like_ratio = average_views / average_likes`
   - Flag extreme deviations (`|robust_z| > 3.0`, e.g. high likes alongside abnormally collapsed views, or extreme ER spikes relative to tier peers).
2. **Unsupervised Multivariate Anomaly Detection (`sklearn.ensemble.IsolationForest`):**
   - Fit unsupervised `IsolationForest(contamination=0.10, random_state=42)` strictly on dimensionless behavioral/consistency features (excluding `influencer_performance_score`):
     - `log10(followers)`
     - `er_to_tier_benchmark_ratio`
     - `comment_to_like_ratio`
     - `view_to_follower_ratio` (with median-imputed fallback + `has_views` indicator)
     - `er_reporting_rel_diff = |reported_er - calc_er| / max(calc_er, 0.01)`
   - Notice: Excluding `fake_followers_pct` from `IsolationForest` features (or treating it separately in rule checks) tests whether engagement/view/follower *relationships* look anomalous independently! Alternatively, include `fake_followers_pct` as a bounded behavioral risk signal if clearly documented.
3. **Deterministic Consistency Rules:**
   - ER calculation divergence (`> 15%`), `fake_followers_pct` tiers (`> 12%` moderate, `> 25%` high), extreme comment spikes/drops (`< 0.005` or `> 0.25`), and missing verification data (`average_views is None`, `audience_age is None`).
4. **Calibrated, Non-Accusatory Output Contract:**
   - Return `anomaly_risk_score` (`0–100`), `anomaly_status` (`"Normal Pattern"`, `"Minor Statistical Deviation"`, `"High Review Priority"`), `suspicious_patterns` (neutral phrasing: e.g. `"Engagement/view ratio deviates from micro-tier peers; recommend manual post audit"`), and `disclaimer: "Statistical anomaly signals highlight patterns for manual review and do not prove fraudulent activity."`
   - Integrate directly into `build_trust_radar()` and `POST /analyze-influencer` / `POST /recommend-influencers`.

---

## 4. Recommendation Engine Quality Verification (Phase 10 Baseline)

| Quality Check | Audit Finding |
| :--- | :--- |
| **Configurable Weights** | **PASS:** Default `30/25/20/15/10` (`_DEFAULT_WEIGHTS`), accepts caller overrides via `weights`, auto-normalizes sum to `1.0`. *(Minor guard missing: negative weights are not explicitly rejected in `_validate_product_profile`.)* |
| **Missing Audience Data Handling** | **PASS:** `audience_matcher.py` assigns conservative priors (`age=45.0`, missing gender `45.0/55.0`, missing interests `35.0`), caps `audience_score` at `80.0` (1 missing) / `62.0` (2+), and `matching_engine.py` applies `confidence_penalty` (`<= 12.0`) + score cap (`88.0`). |
| **Estimated Price Identification** | **PASS:** All `124` estimated-price profiles in `unified_influencers.json` (`price_is_estimated: True`) are capped at `88.0` on `budget_score`, capped at `93.0` overall, labeled `"Synthetic benchmark estimate (unverified)"`, and surfaced via `price_is_estimated: True`. |
| **Budget Constraints** | **PASS:** Honors both `budget` and `marketing_budget`, excludes `cost > budget` cleanly when `strict_budget=True`, and falls back to neutral `55.0` when budget is omitted. *(Minor nuance: ultra-low cost ratios `< 0.25` still score `84–92`.)* |
| **Duplicate Calculations** | **PASS (Resolved in Phase 10):** Phase 2 removed duplicate `raw_score`/reason computation; Phase 10 deferred explanation string generation strictly to `top_k`, eliminated `2.31M` redundant calls (`79.64 ms -> 13.45 ms`). |
| **Trust Radar Impact on Recommendations** | **PARTIAL GAP:** `Trust Radar` is attached to every recommendation, and `confidence_penalty` reduces scores for missing fields, **but** high suspected bot flags (`fake_followers_pct > 25%` / `risk_level == "High Caution"`) only subtract up to `4.0` weighted points via `engagement_score`, allowing `High Caution` accounts to still rank high without a dedicated risk penalty or warning badge in `reason`. |
| **Explanations Match Scoring Decisions** | **PARTIAL GAP:** `Match Autopsy` (`weighted_contributions`, `primary_drivers`, `score_penalties`) matches the exact weights and scores accurately, **but** the summary `reason` string in `matching_engine.py` lines 295–302 hardcodes `"Strong {content_niche} niche alignment and {engagement_status}"` even when niche or engagement scored low, and `compare_two_influencers` omits `Trust Radar` and `price_is_estimated` diffs. |

---

## 5. Evaluation & Governance Status

- **Phase 9 Dataset (`1,200` records):** `0` duplicates, `0` schema errors, `data_source_type == "SYNTHETIC"` on all `1,200` records, `0` `er_relative_divergence > 5%`, `124` `price_is_estimated: True` / `1,076` `False`.
- **Phase 10 Performance Baseline:** `13.45 ms` avg (`74.35 req/s` sequential over `224` requests); `381.65 ms` wall (`52.40 req/s`) at `20` concurrent ASGI requests; `2,026.19 ms` wall (`49.35 req/s`) at `100` concurrent requests; `0.0%` error rate.
- **Phase 11 Exploratory Benchmark (`ai_assisted_relevance_labels.csv`):** `Precision@5 = 0.8933`, `Precision@10 = 0.7267`, `Recall@5 = 0.5431` (oracle max `0.6239`), graded `NDCG@5 = 0.9205`, `NDCG@10 = 0.9219` across `15 × 20` pooled candidates.
  - **Exploratory Only:** Independent human labels in `ai_engine/datasets/evaluation/human_relevance_labels.csv` remain `0 / 300` blank. No human-validated accuracy claims may be made yet.
- **Model Training Governance:** `train_influencer_model.py`, `src/trainer.py`, and `train_campaign_model.py` block training on synthetic data or `influencer_performance_score`. Legacy `score_predictor.joblib` / `scaler.joblib` remain untouched synthetic-era artifacts.

---

## 6. Prioritized Implementation Roadmap & Testing Strategy

### Priority 1 (High Value / Low Risk)
1. **Build `ai_engine/intelligence/fraud_detector.py` (Anomaly & Bot Pattern Detector):**
   - Combine tier-normalized robust z-score (MAD) + unsupervised `IsolationForest` on dimensionless ratios (`er/benchmark`, `comments/likes`, `views/followers`, ER calc divergence) + rule checks, with non-accusatory framing; wire into `build_trust_radar()`.
2. **Fix Recommendation `reason` & `Trust Radar` Synchronization (`matching_engine.py`, `explainability.py`):**
   - Pass `eng_health=eng_analysis` into `build_trust_radar()` so live ER/comment/anomaly flags appear in recommendation `trust_radar`.
   - Generate `reason` dynamically from actual `Match Autopsy` `primary_drivers` + risk/price caveats (never claiming `"Strong niche alignment"` when `niche_score < 50`).
   - Apply a gentle, explicit `high_caution_risk_penalty` or ceiling when `trust_radar["risk_level"]` is `"High Caution"` (or `fake_followers_pct > 25%`) so high-bot profiles don't sit at the top unpenalized.
   - Include `Trust Radar` & `price_is_estimated` comparison in `compare_two_influencers()`.

### Priority 2 (Architecture & Relevance Quality)
3. **Connect `Product NLP Analyzer` (`related_niches` taxonomy) into `SmartMatchingEngine`:**
   - Replace hardcoded `+10` word overlap with `NICHE_TAXONOMY_MAP` related-niche semantic credit (`+10` / `+12` pts) so complementary categories (e.g., `Fitness & Health` for smartwatches, `Fashion & Lifestyle` for skincare) score consistently.
4. **Reject negative/invalid weights in `_validate_product_profile` (`matching_engine.py`)** and optimize `POST /compare-influencers` to score the `2` target creators rather than re-ranking all `1,200` unnecessarily (while still returning accurate component scores).
5. **Reconcile unused `nlp_model_path` & `RankingEngine`:** Either persist/load the fitted TF-IDF artifact consistently or document runtime in-memory fitting clearly, and wire `RankingEngine` or deprecate duplicate wrapper confusion.

### Testing Strategy for Future Implementation
- **Unit Tests:** Test `fraud_detector.py` on planted statistical outliers (high likes / near-zero views, bot-heavy profiles, tier peers, missing `average_views`) ensuring non-accusatory flags and `0–100` bounded scores; test dynamic `reason` consistency when niche/engagement are weak; test weight validation (`< 0` rejected).
- **Integration & Regression Tests:** Re-run full `ai_engine/tests` and `tests/` ASGI suite (`Trust Radar` anomaly propagation across `/analyze-influencer` and `/recommend-influencers`).
- **Performance Guard:** Re-run Phase 10 benchmark (`>= 200` sequential + `20/50/100` concurrent) ensuring cached anomaly signals preserve `< 20 ms` sequential latency.
- **Exploratory Benchmark Re-check:** Re-run `evaluate_human_relevance.py` on `ai_assisted_relevance_labels.csv` after tuning to verify no ranking regression before independent human review.

---

## 7. Current Verification Test Results (`44 / 44` Passing)

Executed on unmodified codebase during this audit:
- **`ai_engine/tests` (`unittest discover -v -s ai_engine/tests`):** **`27 / 27` passed** in **`0.380 s`** (`OK`).
- **Root `tests/` (`unittest discover -v -s tests`, `BypassSandbox: true`):** **`17 / 17` passed** in **`0.737 s`** (`OK`).
