# Phase 9 – DealSense AI Dataset Integrity Report

**Project Root:** `d:\dealsense`  
**Date:** 2026-12-01  
**Canonical Dataset:** `ai_engine/datasets/processed/unified_influencers.json` (`1,200` simulated records; `0` added/removed)

---

## 1. Backup Locations (Created Prior to Modification)

| Copy | Pre-Phase-9 Backup Path | Original Backup Preserved |
| :--- | :--- | :--- |
| Canonical dataset (`ai_engine/datasets/processed/unified_influencers.json`) | `ai_engine/datasets/processed/backups/unified_influencers_pre_phase9.json` (`2,110,592` bytes)<br>`ai_engine/datasets/processed/backups/unified_influencers_phase9_latest_backup.json` | `ai_engine/datasets/processed/unified_influencers_backup.json` (`2,106,128` bytes, untouched) |
| Legacy mirror (`data/processed/unified_influencers.json`) | `data/processed/backups/unified_influencers_pre_phase9.json` (`1,790,994` bytes)<br>`data/processed/backups/unified_influencers_phase9_latest_backup.json` | — |

All `1,200` `influencer_id` values, `1,200` `instagram_handle` values, and legacy `influencer_performance_score` reference values were verified 100% identical to the pre-Phase-9 backup, with zero `campaign_success_score` labels generated.

---

## 2. Root Causes & Number of Corrected Records

| Correction Area | Root Cause | Corrected Records (`1,200` Total) |
| :--- | :--- | :---: |
| **Engagement Rate (`engagement_rate`)** | `src/dataset_generator.py` synthesized `average_likes` using `0.85..0.95` of `engagement_rate * followers / 100`, creating up to `15.34%` relative divergence. Legacy `scripts/correct_dataset.py` checked `abs(calc - reported) > 5.0` percentage points instead of `> 5%` relative divergence (`0` records updated). Recalculated with `round(((average_likes + average_comments) / followers) * 100.0, 2)` safely (guarding missing/zero/negative/bool inputs) for records with `> 5%` relative divergence. | **`717`** (`0` skipped for invalid source) |
| **Source Identification (`data_source_type`)** | `data_source_type` was `None` on all `1,200` records despite schema registry requirement. Set explicitly to `"SYNTHETIC"` across all `1,200` records (`0` marked `"REAL"`). | **`1,200`** |
| **Price Field Consistency (`collaboration_price`, `price_is_estimated`)** | `scripts/fix_missing_fields.py` injected `"collaboration_price": 0` onto all `1,200` records due to checking `collaboration_price` instead of `estimated_collaboration_price`. Removed `"collaboration_price": 0` (`fix_missing_fields.py` deprecated) and normalized `"price_is_estimated"` to strict boolean (`True` for `124` estimated records, `False` for `1,076` original records). | **`1,200`** (`collaboration_price` removed; `0` prices invented) |

---

## 3. Before-and-After Validation Results (`datasets/validation_report.json`)

| Metric | Before Phase 9 | After Phase 9 |
| :--- | :---: | :---: |
| Total records | `1,200` | **`1,200`** |
| Duplicate `influencer_id` / `instagram_handle` | `0` / `0` | **`0` / `0`** |
| Unique content niches (`100`–`136` each) | `10` | **`10`** |
| Follower tiers (`nano: 286, micro: 623, macro: 227, mega: 64`) | Valid | **Valid** |
| `data_source_type == "SYNTHETIC"` | `0` (`1,200` `None`) | **`1,200`** (`0` `"REAL"`) |
| `er_relative_divergence_gt5pct_count` | **`717`** | **`0`** |
| `legacy_collaboration_price_zero_warnings` | **`1,200`** | **`0`** |
| `price_is_estimated == True` / `False` | `124` `True` / `1,076` `None` | **`124` `True` / `1,076` `False`** |
| Canonical & legacy mirror in sync | **`false`** | **`true`** |
| `records_with_issues_count` | — | **`0`** |

---

## 4. Missing-Value Statistics (`1,200` Records Preserved)

Optional profile gaps remain intentionally preserved (never fabricated):
- `audience_age` is `None`: **`119`** (`9.92%`)
- `audience_gender_distribution` is `None`: **`119`** (`9.92%`)
- `average_views` is `None`: **`191`** (`15.92%`)
- `audience_location` is `None`: **`59`** (`4.92%`)
- `average_likes` is `None`: **`0`**
- `average_comments` is `None`: **`0`**
- `estimated_collaboration_price` is `None`: **`0`** (`124` carry `price_is_estimated: true` and are labeled `"Synthetic benchmark estimate (unverified)"` by `audience_matcher.py` and `influencer_analyzer.py`)

---

## 5. Price-Field Decisions

- **Authoritative engine price field:** Code inspection confirmed `SmartMatchingEngine` -> `match_budget_roi()`, `influencer_analyzer.estimate_collaboration_rate()`, `CampaignPerformancePredictor`, `src/audience.py`, `src/schemas.py`, and all tests read **`estimated_collaboration_price`** alongside **`price_is_estimated`**.
- **Ambiguity removed:** Deprecated `scripts/fix_missing_fields.py` and removed `"collaboration_price": 0` from all `1,200` records.
- **Estimated vs. original rate cards:** `124` records whose prices were synthetically imputed retain `price_is_estimated: true` (and `"estimated_collaboration_price"` remains listed in their `missing_fields` metadata); `1,076` original baseline records now carry `price_is_estimated: false`. Neither is presented as an authenticated live creator quote in recommendations or Match Autopsy.

---

## 6. Dataset Synchronization Status

| Path | Role | Phase 9 Status |
| :--- | :--- | :--- |
| `ai_engine/datasets/processed/unified_influencers.json` | **Authoritative canonical dataset** (FastAPI / `SmartMatchingEngine` / evaluation / training) | **Updated (`1,200` records, `0` issues)** |
| `data/processed/unified_influencers.json` | **Legacy `src/` mirror** (read by `src/engine.py` and `tests/test_engine.py`) | **Synchronized byte-for-byte with canonical dataset** |
| `datasets/processed/unified_influencers.json` | Referenced in prompt audit check | **Does not exist (`datasets/processed_copy_exists: false`)** — documented as non-existent rather than creating a third duplicate copy |

---

## 7. Test Results (`41 / 41` Passing)

- **New Phase 9 suite (`ai_engine/tests/test_phase9_dataset_integrity.py`):** `5 / 5` tests passed covering ER calculation/rounding, zero/missing followers, missing/invalid likes & comments, `SYNTHETIC` source marker, `price_is_estimated` flags, duplicate IDs/handles, and canonical-to-mirror synchronization.
- **`ai_engine/tests` (`unittest discover -v -s ai_engine/tests`):** **`24 / 24` passed** in `1.020s` (`test_all_modules`, `test_evaluation_metrics`, `test_phase2_improvements`, `test_phase7_reliability`, `test_phase9_dataset_integrity`).
- **Root `tests/` (`unittest discover -v -s tests`, `BypassSandbox: true`):** **`17 / 17` passed** in `1.566s` (`test_api`, `test_endpoints_direct`, `test_engine`, `test_phase7_api_reliability`).

---

## 8. Remaining Limitations

1. All `1,200` creator profiles remain internally simulated (`data_source_type: "SYNTHETIC"`); no real Instagram profiles or verified rate cards exist in the dataset.
2. No `campaign_success_score` or real click/conversion outcome labels exist; supervised ML training remains blocked until real campaign data is ingested.
3. Human relevance labels in `ai_engine/datasets/evaluation/human_relevance_labels.csv` (`300` pairs) are intentionally blank and await manual human review.
