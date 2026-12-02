# Recommendation Engine Audit – DealSense AI

**Project root:** `d:\dealsense`

## 1. Files examined
- `ai_engine/recommendation/matching_engine.py`
- `ai_engine/recommendation/ranking_engine.py`
- `ai_engine/recommendation/audience_matcher.py`
- `ai_engine/recommendation/explainability.py`

## 2. Core formulas & weights
| Component | Formula / Logic | Default weight |
|-----------|----------------|----------------|
| **Niche similarity** | `raw_sim (cosine) * 80 + niche_bonus (20/10/0)` → `final_score = clamp(5, 100, base+bonus)` (rounded to 0.1) | 0.30 (30 %) |
| **Audience score** (`match_demographics_and_interests`) | Age score ↔ sum of age‑bracket percentages × 140, clamped 20‑100; missing age → 50.\nGender score: 100 if target gender = all/any, else `share*135` (capped 100). Missing → 50.\nInterest overlap → `overlap_pct * 100` clamped 15‑100; missing → 40 or 60.\nComposite: `final = 0.40*demographics + 0.60*interest_score` where `demographics = 0.5*age + 0.5*gender`. | 0.25 (25 %) |
| **Engagement score** (`analyze_engagement_health` – external) | Returns `engagement_score` (0‑100) based on likes/comments ratio and health flags. | 0.20 (20 %) |
| **Budget / ROI score** (`match_budget_roi`) | If `estimated_collaboration_price` available → `cost = price`. Otherwise estimated from followers, tier and engagement rate.\nIf `cost <= budget` → `ratio = cost/budget`; if `ratio >= 0.35` then `budget_score = 90 + min(10, (1‑ratio)*15)` else `82`.\nIf over budget → `budget_score = max(10, 80‑overrun*70)`; with `strict_budget` it becomes `0`. | 0.15 (15 %) |
| **Location score** (`match_location`) | Returns 95‑100 for India‑wide match, 70 for non‑India, 45‑65 for missing or partial matches. | 0.10 (10 %) |
| **Collaboration‑brand bonus** | `+5` points if any past brand matches the current product brand. | added after weighted sum |
| **Weighted composite** | `raw = Σ component_score * weight` + `collab_bonus`.\n`match_score = clamp(15, 99, round(raw,1))`. | – |

## 3. Scoring pipeline (high‑level)
1. Validate product profile (new `_validate_product_profile`).
2. Load influencer dataset (JSON).   
3. Compute niche scores via TF‑IDF cosine similarity.
4. For each influencer (deduped handles):
   - Skip tier if not matching `preferred_tier`.
   - Compute audience, engagement, budget, location scores via helper functions.
   - Add brand‑collaboration bonus.
   - Compute weighted raw score → clamp → `match_score`.
   - Build `evaluation_details` (incl. reason string).
5. Sort candidates by `match_score` descending, return top‑k.
6. `RankingEngine` simply calls `SmartMatchingEngine.recommend` for top‑10 and slices top‑5.

## 4. Duplicate / redundant code
- In `recommend` the **raw_score** calculation and **match_score** rounding are performed *twice* (lines 148‑155 and 173‑180). The second block overwrites the first without any change – unnecessary CPU work.
- The reason strings are built twice (once before the second raw_score block, then again after). Only the latter is used for the final output.
- The `RankingEngine.rank_by_category` sorts by `influencer_performance_score`, which is a **synthetic proxy label** that should never be used for production ranking (contradicts Phase 6 requirement).

## 5. Handling of missing / unknown values
| Field | Current handling | Issue |
|-------|------------------|-------|
| `estimated_collaboration_price` | If `None` → estimated from followers/tier/ER. | No explicit flag indicating “estimated”; downstream code treats all prices uniformly, potentially inflating confidence.
| `audience_age` missing | Returns flat `age_score = 50`. | Gives a moderate score despite zero information, may over‑reward missing data.
| `audience_gender_distribution` missing | Returns `gender_score = 50` and adds limitation. | Acceptable but combined with age_score may still yield a decent overall audience score.
| `audience_interests` missing | Returns `interest_score = 40` (or 60 if product has no interests). | Might be too generous for completely unknown interests.
| `budget` missing | Defaults to 50 000. | Hidden assumption; should raise warning.
| `content_text` missing for TF‑IDF | Uses empty string – niche similarity falls to 0 → base score 0 → final min 5, which is acceptable.
| `evidence_confidence_score` missing | Defaults to 70.0. | May mask low‑confidence profiles.

## 6. Scoring inconsistencies / edge cases
- **Niche score lower bound** is 5, but later weighted into the composite; an influencer with virtually no similarity still contributes to the final score.
- **Audience composite** caps interest score at 100 but multiplies by 0.60, while demographics (age+gender) contribute only 0.40 – this heavily favors interest overlap.
- **Budget score** gives a *fixed* 82 points for any cost ≤ budget with ratio < 0.35, regardless of how low the cost is.
- **Location score** can be as high as 100 even when the influencer’s audience location is ambiguous (`""`), because missing location defaults to a neutral 45 in the helper but never gets boosted; however, for India‑wide targets a missing location returns 45, which after weighting (10 %) adds little.
- **Collaboration bonus** is always added *after* clamping, then the raw score is recomputed (including the bonus) but clamped again – this can push scores above 99 only up to 99, but the bonus may still be lost if raw_score > 99 before clamping.
- **Duplicate raw_score** blocks make the code harder to maintain and increase chances of divergence if changes are made in only one block.

## 7. Potential improvements identified (Phase 2 preview)
- Remove duplicated score computation and reason generation.
- Expose and configure the **niche bonus** and **minimum niche score** via parameters.
- Distinguish **estimated** vs **verified** collaboration price (add flag `price_is_estimated`).
- Penalise missing audience demographics more aggressively (raise lower bounds).
- Use a more granular budget scoring that rewards lower cost ratios.
- Avoid using `influencer_performance_score` in any ranking (except for debugging).
- Consolidate the `collab_bonus` handling to a single place.
- Add explicit handling for `evidence_confidence_score` – low confidence should reduce final score.

---
**Next steps**
- Phase 2: implement the improvement plan while preserving existing architecture (currently frozen per user instruction not to modify `matching_engine.py` further yet).
- Phase 3 onward: generate evaluation and performance reports.

## 8. Post-Fix Verification Update (2026-12-01)
- **Legacy validation & duplicate method cleanup:** The unindented legacy validation block (which caused `NameError: name 'profile' is not defined`) and duplicate `recommend()` definition were removed from `ai_engine/recommendation/matching_engine.py` (backup preserved at `ai_engine/recommendation/matching_engine_backup.py`).
- **Finalized `_validate_product_profile(self, profile)` behavior:**
  - Checks `isinstance(profile, dict)`.
  - Requires non-empty string fields: `product_name`, `product_category`, `product_description` (`product_id` is optional).
  - Accepts either `budget` or `marketing_budget` when present and enforces a positive numeric value (`> 0`).
  - Validates `preferred_tier` (when non-`None`) against `{"any", "all", "", "nano", "micro", "macro", "mega"}`.
- **Verified test results:**
  - `ai_engine/tests` (`test_all_modules.py`): **6 / 6 passed** (`0.397s`).
  - `tests/` (`test_api.py`, `test_endpoints_direct.py`, `test_engine.py`): **13 / 13 passed** (`0.466s` outside Windows sandbox; async `IsolatedAsyncioTestCase` suites require `BypassSandbox: true` on Windows due to `ProactorEventLoop._make_self_pipe()` loopback socket restrictions).

*Report updated on 2026-12-01.*

## 9. Phase 2 Recommendation Quality Improvements Implemented
1. **Product-to-Influencer Matching ([matching_engine.py](file:///d:/dealsense/ai_engine/recommendation/matching_engine.py)):**
   - Removed the duplicate `raw_score` / `match_score` / `reason` block inside `recommend()` and removed the dead `rank=0` pre-autopsy call.
   - Added `stop_words="english"` to `TfidfVectorizer` and expanded the fallback query text to include `brand_name` and `target_customer_interests`.
   - Added `confidence_penalty` (`min(12.0, max(0.0, 85.0 - evidence_confidence_score) * 0.15 + len(missing_fields) * 1.0)`) and score ceilings (`88.0` if `missing_fields`, `93.0` if `price_is_estimated`, else `99.0`).
2. **Niche, Audience & Budget Compatibility ([audience_matcher.py](file:///d:/dealsense/ai_engine/recommendation/audience_matcher.py)):**
   - Fixed age-bracket matching via `_compute_age_bracket_share` so combined ranges like `"18-34"` accurately sum overlapping brackets (`18-24` + `25-34`).
   - Prevented missing gender/age/interest disclosures from returning `100.0` sub-scores and capped overall `audience_score` (`80.0` for 1 missing dimension, `62.0` for 2+ missing dimensions).
   - Honored both `budget` and `marketing_budget` keys, replaced the silent `50000.0` default when budget is omitted with a neutral `55.0` baseline + limitation, smoothed the affordable ROI curve, and enforced `strict_budget=True` disqualification (`0.0`).
3. **Estimated vs. Verified Price Separation ([audience_matcher.py](file:///d:/dealsense/ai_engine/recommendation/audience_matcher.py), [influencer_analyzer.py](file:///d:/dealsense/ai_engine/intelligence/influencer_analyzer.py)):**
   - Checked `price_is_estimated` explicitly rather than treating all non-`None` prices as `"Historical rate card"`; estimated prices are labeled `"Synthetic benchmark estimate (unverified)"`, capped at `88.0` on budget score, and surfaced via `"price_is_estimated"` in outputs.
4. **Engagement-Quality Scoring ([engagement_analyzer.py](file:///d:/dealsense/ai_engine/intelligence/engagement_analyzer.py)):**
   - Cross-checked reported `engagement_rate` against `calculate_engagement_rate(likes, comments, followers)` (flagging `>15%` relative divergence with a `-5.0` penalty and anomaly flag).
   - Required verified `likes`, `comments`, and `fake_followers_pct` for full authenticity bonus and capped engagement score (`82.0` for 1 missing metric, `65.0` for 2+ missing metrics).
5. **Explainability & Proxy-Label Removal ([explainability.py](file:///d:/dealsense/ai_engine/recommendation/explainability.py), [ranking_engine.py](file:///d:/dealsense/ai_engine/recommendation/ranking_engine.py)):**
   - Fixed `compare_two_influencers` to read `estimated_collaboration_cost` (was `None`), surfaced `confidence_penalty` and `price_is_estimated` in `Match Autopsy`, and updated `what_if` counterfactuals across all 5 dimensions + missing fields.
   - Updated `RankingEngine.rank_by_category()` to rank by organic `influencer_quality_score` via `analyze_influencer_profile()` instead of the synthetic proxy label `influencer_performance_score`.
6. **Phase 2 Verification Tests ([test_phase2_improvements.py](file:///d:/dealsense/ai_engine/tests/test_phase2_improvements.py)):**
   - `ai_engine/tests`: **12 / 12 passed** (`0.430s`).
   - `tests/`: **13 / 13 passed** (`0.404s`, outside sandbox).
   - Live smoke test on 1,200 records passed with strict budget and `price_is_estimated` tracking verified.