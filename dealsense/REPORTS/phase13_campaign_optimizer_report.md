# DealSense AI – Phase 13: Intelligent Campaign Optimizer Report

**Completion Date:** 2026-12-01  
**Project Root:** `d:\dealsense`  
**Governance & Constraints:** All `1,200` `SYNTHETIC` creator records remain unmodified; no real Instagram data/scraping; no supervised campaign prediction or ROI/conversion model trained; offline `all-MiniLM-L6-v2` + TF-IDF fallback preserved; Phase 2 dataset quality & Phase 5 performance monitoring preserved.

---

## 1. Architecture & Optimization Algorithm

### System Architecture
The Phase 13 Campaign Optimizer is implemented as a modular layer (`ai_engine/recommendation/campaign_optimizer.py`) composed directly on top of the existing Phase 10/12 `SmartMatchingEngine` (hybrid `all-MiniLM-L6-v2` + TF-IDF similarity, audience demographics, engagement health, budget fit, location matching, Trust Radar, Fraud & Anomaly Detector) and `CampaignPerformancePredictor` heuristic benchmarks:

1. **Pre-Filtering (`_prefilter_eligible_ids`):**
   - Reads immutable cached records on `SmartMatchingEngine._cached_records` to filter deduplicated creators whose price fits `0 < cost <= total_budget` and matches optional `preferred_tiers`, `min_confidence`, and optional `exclude_high_risk`.
2. **Candidate Scoring & Single-Pass Evaluation (`optimize_campaign`, `_score_candidates`):**
   - Evaluates the top feasible candidates once via `SmartMatchingEngine.recommend(..., top_k=min(len(eligible_ids), 80), tier_guidance_enabled=False)` using objective-aligned engine weights (with an adaptive tail fetch of up to `40` cheaper creators **only** if the initial slice cannot satisfy `target_count` under `total_budget`).
   - Combines `SmartMatchingEngine` hybrid match quality, `CampaignPerformancePredictor` tier-benchmark reach/interaction log-scales, and Trust Radar / anomaly risk penalties (`<= 14.0` objective penalty) according to the chosen objective:
     - `maximum_reach`
     - `maximum_engagement`
     - `best_audience_match`
     - `balanced_campaign`
3. **Constrained Cardinality-Feasible Optimization + 2-Opt Swap Refinement (`_select_bundle`):**
   - Computes `_max_feasible_count` from ascending costs to avoid collapsing into a single expensive creator when `preferred_influencer_count > 1` is achievable.
   - Iteratively picks the candidate maximizing marginal objective gain (`base_utility * diversity_decay + new_tier_bonus + mild_cost_efficiency`), enforcing a strict **minimum-reserve lookahead check** (`spent + cost + reserve_min_cost <= total_budget`) so remaining budget is preserved to complete the target count.
   - Runs a bounded (`<= 3` passes) **1-for-1 2-opt local swap refinement** over top unselected candidates while maintaining creator count and `total_allocated_budget <= total_budget`.
   - Generates up to `2` valid distinct `alternative_combinations` (anchor-rotated diverse mix + alternate objective mix).

---

## 2. Modified & Created Files

### Backups Created Before Edits
- `src/schemas_pre_phase13_backup.py`
- `ai_engine/api/routes_pre_phase13_backup.py`

### Files Added & Modified
- **Created:** `ai_engine/recommendation/campaign_optimizer.py` — `CampaignOptimizer`, objective/tier normalizers, cardinality-feasible marginal-gain + 2-opt optimizer, allocation formatter, and alternative plan builder.
- **Modified:** `src/schemas.py` — added `CampaignOptimizeAPIRequest` supporting nested `product` or direct product/audience/budget fields cleanly alongside existing schemas.
- **Modified:** `ai_engine/api/routes.py` — wired singleton `optimizer = CampaignOptimizer(engine, predictor)` and added `POST /optimize-campaign` plus `/optimize-campaign` entry in `GET /health` `"supported_endpoints"`.
- **Created Tests:** `ai_engine/tests/test_phase13_campaign_optimizer.py` and `tests/test_phase13_api.py`.

---

## 3. Live API Example (`POST /optimize-campaign`)

### Sample Request
```json
{
  "product": {
    "product_name": "Radiance Vitamin C Serum",
    "product_category": "Beauty & Skincare",
    "product_description": "Gentle brightening vitamin C face serum formulated with niacinamide and hyaluronic acid for glowing daily skincare.",
    "brand_name": "PureGlow",
    "target_customer_age": "18-30",
    "target_customer_gender": "female",
    "target_customer_interests": ["skincare", "beauty", "glow"],
    "target_location": "India",
    "marketing_budget": 50000.0
  },
  "campaign_objective": "maximum_engagement",
  "preferred_influencer_count": 5
}
```

### Observed Output Summary (`task-2093`)
```json
{
  "status": "optimized",
  "campaign_objective": "maximum_engagement",
  "selected_count": 5,
  "total_budget": 50000.0,
  "total_allocated_budget": 49887.0,
  "remaining_budget": 113.0,
  "budget_utilization_pct": 99.77,
  "tier_distribution": {"nano": 4, "micro": 1},
  "plan_explanation": "Optimized 5 creators (1 micro, 4 nano) for 'maximum_engagement' allocating ₹49,887.00 of ₹50,000.00 (99.77% utilization, ₹113.00 unallocated).",
  "trust_warnings": [
    "@tanvichronicles_584: Moderate Attention (Some Missing Metrics or Minor Bot Noise)",
    "@arjun.beauty_601: Moderate Attention (Some Missing Metrics or Minor Bot Noise)",
    "@arjun.beauty_601: Collaboration price (₹1,387) is an unverified synthetic benchmark estimate."
  ],
  "estimated_campaign_metrics": {
    "prediction_type": "EXPERIMENTAL_HEURISTIC_ESTIMATE",
    "estimated_organic_reach_range": {"min": 13810, "max": 25091},
    "estimated_interactions_range": {"min": 3201, "max": 4710},
    "actual_roi_and_conversions": "CANNOT_ACCURATELY_PREDICT"
  },
  "allocations": [
    {"influencer_id": "inf_1484", "handle": "@aditi.vibe_484", "tier": "nano", "allocated": 2500.0, "share_pct": 5.0, "score": 77.5, "sem_sim": 0.4008, "price_is_estimated": false},
    {"influencer_id": "inf_1585", "handle": "@kabir_mehta_585", "tier": "micro", "allocated": 40000.0, "share_pct": 80.0, "score": 77.1, "sem_sim": 0.3817, "price_is_estimated": false},
    {"influencer_id": "inf_1464", "handle": "@ananya.vibe_464", "tier": "nano", "allocated": 4500.0, "share_pct": 9.0, "score": 75.2, "sem_sim": 0.4358, "price_is_estimated": false},
    {"influencer_id": "inf_1584", "handle": "@tanvichronicles_584", "tier": "nano", "allocated": 1500.0, "share_pct": 3.0, "score": 73.4, "sem_sim": 0.3585, "price_is_estimated": false},
    {"influencer_id": "inf_1601", "handle": "@arjun.beauty_601", "tier": "nano", "allocated": 1387.0, "share_pct": 2.77, "score": 70.7, "sem_sim": 0.4306, "price_is_estimated": true}
  ],
  "alternative_combinations_count": 1
}
```

---

## 4. Automated Test Results (`76 / 76` Passing)

- **`ai_engine/tests`** (`D:\dealsense\venv\Scripts\python.exe -m unittest discover -v -s "d:\dealsense\ai_engine\tests"`):
  - **`51 / 51` passed in `20.498 s` (`OK`)** — includes `test_phase13_campaign_optimizer.py` (budget caps, allocation arithmetic, duplicate prevention, all 4 objectives, tier diversity, optional tier restrictions, Trust Radar & `exclude_high_risk`, missing data, empty/infeasible pools, invalid inputs, alternative combinations) alongside all Phase 2–12 tests.
- **Root `tests/`** (`D:\dealsense\venv\Scripts\python.exe -m unittest discover -v -s "d:\dealsense\tests"`, run outside Windows sandbox due to `IsolatedAsyncioTestCase` pipe constraint):
  - **`25 / 25` passed in `1.116 s` (`OK`)** — includes `test_phase13_api.py` covering nested and flat `POST /optimize-campaign` payloads, `400`/`422` validation, `/health`, and all prior `/recommend-influencers`, `/compare-influencers`, `/analyze-influencer`, `/analyze-product` checks.

---

## 5. Performance Benchmarks & Historical Comparison (`phase13_bench.py`)

Measured after final edits across `224` sequential `SmartMatchingEngine.recommend()` calls, `120` sequential `CampaignOptimizer.optimize_campaign()` calls (covering all 4 objectives & budgets `₹25k/₹50k/₹120k`), and `20/50/100` concurrent ASGI bursts on `POST /optimize-campaign`:

| Benchmark Track | Avg Latency | P50 Latency | P95 Latency | P99 Latency | Throughput | Error Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Phase 10 Optimized (`recommend`, TF-IDF)** | `13.45 ms` | `14.17 ms` | `20.06 ms` | `21.22 ms` | `74.35 req/s` | `0.0%` |
| **Phase 12 Final Fixes (`recommend`, TF-IDF)** | `12.49 ms` | `12.40 ms` | `19.00 ms` | `21.12 ms` | `80.07 req/s` | `0.0%` |
| **Phase 12 Semantic (`recommend`, Hybrid MiniLM)** | `17.43 ms` | `15.94 ms` | `30.59 ms` | `33.35 ms` | `57.37 req/s` | `0.0%` |
| **Phase 13 Existing `recommend()` Check (`224` reqs)** | **`15.85 ms`** | **`14.23 ms`** | **`27.19 ms`** | **`31.42 ms`** | **`63.08 req/s`** | **`0.0%`** |
| **Phase 13 `optimize_campaign()` (`120` seq calls)** | **`30.59 ms`** | **`31.02 ms`** | **`45.93 ms`** | **`50.36 ms`** | **`32.69 req/s`** | **`0.0%`** |

### Concurrent ASGI API Performance (`POST /optimize-campaign`)
| Concurrency Wave | Avg Latency | P50 | P95 | P99 | Wall Time | Throughput | Error Rate |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **20 Concurrent** | `650.72 ms` | `651.93 ms` | `994.98 ms` | `994.98 ms` | `1,020.36 ms` | **`19.60 req/s`** | `0.0%` (`0/20`) |
| **50 Concurrent** | `1,157.48 ms` | `1,098.14 ms` | `1,441.08 ms` | `1,496.26 ms` | `1,509.23 ms` | **`33.13 req/s`** | `0.0%` (`0/50`) |
| **100 Concurrent** | `2,118.16 ms` | `2,202.89 ms` | `3,608.39 ms` | `3,655.51 ms` | `3,685.59 ms` | **`27.13 req/s`** | `0.0%` (`0/100`) |

- **Initialization & Memory (`psutil`):** Engine + optimizer initialization: **`368.90 ms`**; RSS memory `488.84 MB` start -> `507.35 MB` loaded (`+18.51 MB`) -> `618.81 MB` end after `100`-concurrent burst (`+111.46 MB` peak delta); Process CPU time `22.531 s` user / `9.047 s` sys (`226.2%` PyTorch intra-op threads).
- *(Optimization Note: Eliminating an always-on second `recommend()` pass and redundant `CampaignPerformancePredictor` loop inside `optimize_campaign()` reduced sequential optimizer latency from `132.57 ms` down to `30.59 ms` (`4.33x` faster) and improved `100`-concurrent API throughput from `3.04` to `27.13 req/s` (`8.93x` faster).)*

---

## 6. Limitations

1. **No Audience Deduplication Across Selected Creators:** Because the `1,200` synthetic records lack cross-creator follower overlap matrices, aggregate `estimated_organic_reach_range` sums per-creator tier heuristic reach ranges rather than discounting shared followers between two creators in the same niche.
2. **Heuristic Reach/Engagement Projections Only:** Without real post-campaign UTM/pixel conversion data, actual campaign sales, ROAS, and conversions cannot be predicted (`actual_roi_and_conversions = "CANNOT_ACCURATELY_PREDICT"`).
3. **Top-80/Tail-40 Candidate Horizon for Large Pools:** Calling `recommend(..., top_k=80)` keeps optimizer latency at `~30.6 ms` while bounding Pass-2 explanation work; edge cases requiring very large bundles (`preferred_influencer_count > 10`) on tight per-creator budgets fall back to the `40`-item affordable tail fetch.
4. **Human Evaluation Still Pending:** Real-world recommendation and bundle selection quality remains unvalidated by human campaign strategists until `ai_engine/datasets/evaluation/human_relevance_labels.csv` (`0 / 300`) is annotated.
