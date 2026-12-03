# DealSense AI – Phase 6 Model Training Decision Report

**Project Root:** `d:\dealsense`  
**Decision:** **DO NOT RETRAIN** supervised ML models on current data (`TRAINING_SKIPPED_SYNTHETIC_ONLY`)  
**Dataset Audited:** `ai_engine/datasets/processed/unified_influencers.json` (`1,200` synthetic records, `0` `REAL` records, `0` `campaign_success_score` labels)

---

## 1. Inspection of Both Training Scripts

### A. `ai_engine/training/train_influencer_model.py`
- **Issue Found During Inspection:**
  - Contained a `SyntaxError: unmatched ')'` at line 156 and a missing `import sys` due to concatenated leftover code blocks.
  - Lines 204–321 still contained the legacy training loop fitting `RidgeRegression`, `GradientBoostingRegressor`, and `RandomForestRegressor` directly against the synthetic proxy target `influencer_performance_score`.
- **Remediation Applied (Backup saved at `ai_engine/training/train_influencer_model_backup.py`):**
  - Cleaned the file so only the guarded `train_influencer_performance_models()` pipeline remains.
  - Enforces strict governance checks:
    1. Filters strictly for `data_source_type == "REAL"`.
    2. Requires verified real target `campaign_success_score` (never `influencer_performance_score`).
    3. Uses a `70/15/15` train/validation/test split and fits `StandardScaler` on training data only.
  - Verified with `py_compile` (`exit code 0`) and temporary-directory dry-run test (`TRAINING_SKIPPED_SYNTHETIC_ONLY`, `train_samples: 0`). Existing saved artifacts were left untouched.

### B. `ai_engine/training/train_campaign_model.py`
- Compiles cleanly (`py_compile` `exit code 0`).
- Does **not** train any fabricated ROI/conversion model; writes `ai_engine/evaluation/campaign_model_status.json` documenting:
  - `status`: `EXPERIMENTAL_HEURISTIC_BASELINE_ACTIVE`
  - `has_real_sales_conversion_labels`: `false`
  - `has_real_click_tracking_labels`: `false`
  - Explicit 8-field `required_schema_for_supervised_roi` (`campaign_id`, `influencer_id`, `product_price_inr`, `total_spend_inr`, `verified_impressions`, `verified_clicks`, `verified_conversions`, `gross_revenue_generated`).

### C. Legacy & Endpoint Findings Requiring Attention
1. **`src/trainer.py`:** Still contains the legacy `train_score_predictor()` routine targeting `data/processed/unified_influencers.json` and `influencer_performance_score`. Do not run it for production modeling.
2. **Stale Proxy-Label Artifacts & Accuracy Claims:**
   - `ai_engine/evaluation/model_training_report.json` records a prior `GradientBoostingRegressor` run on `960` train / `240` test synthetic samples predicting `influencer_performance_score` with `R2 = 0.9425` (`fake_followers_pct` importance `0.4837`, `engagement_rate` `0.2693`, `num_previous_collabs` `0.183`).
   - `ai_engine/api/routes.py` line 72 (`/health`) still reports `"score_predictor": "GradientBoostingRegressor (R² = 0.9425)"`.
   - **Governance Notice:** That `0.9425` R² reflects reconstructing a synthetic proxy formula from its input features (target leakage), **not** `90%–95%` real-world prediction accuracy. No accuracy or ROI prediction claim should be made without held-out real ground-truth validation.

---

## 2. Model Training Readiness Decision

| Model Component | Current State | Ready for Retraining? | Reason / Blocking Prerequisite |
| :--- | :--- | :---: | :--- |
| Influencer Performance Model (`score_predictor.joblib`) | Legacy artifact trained on synthetic proxy target | **NO** | `0` `REAL` records and `0` `campaign_success_score` outcomes in `unified_influencers.json`. |
| Campaign Outcome / ROI Predictor (`CampaignPerformancePredictor`) | Experimental heuristic benchmark | **NO** | `has_real_sales_conversion_labels: false` and `has_real_click_tracking_labels: false`. |
| Hybrid Recommendation Engine (`SmartMatchingEngine`) | Rule + TF-IDF + weighted scoring (Phase 2 improved) | **N/A (Non-ML / Heuristic)** | Ready for offline ranking evaluation once human reviewers fill `ai_engine/datasets/evaluation/human_relevance_labels.csv` (`300` pairs). |

---

## 3. Exact Prerequisites Before Supervised Retraining
1. Collect/ingest verified `REAL` creator profiles (`data_source_type == "REAL"`) with confirmed dataset/API licensing.
2. Attach actual historical campaign outcomes (`campaign_success_score` and the 8-field conversion schema in `campaign_model_status.json`).
3. Complete independent human relevance labels in `ai_engine/datasets/evaluation/human_relevance_labels.csv` (`15 × 20 = 300` rows) and run `ai_engine/evaluation/evaluate_human_relevance.py` for grounded `Precision@5/10`, `Recall@5`, and `NDCG@5/10` benchmarks.
4. Update `ai_engine/api/routes.py` (`/health` line 72) when ready to replace the legacy `R² = 0.9425` label with verified metadata.
