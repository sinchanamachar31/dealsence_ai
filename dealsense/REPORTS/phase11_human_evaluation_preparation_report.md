# Phase 11 – Human Relevance Evaluation Preparation Report

**Project Root:** `d:\dealsense`  
**Date:** 2026-12-01  
**Status:** **PREPARED & VERIFIED – AWAITING MANUAL HUMAN LABELS**

---

## 1. Pre-Modification Inspection Findings & Backups

Inspected all five Phase 11 target files prior to editing:
1. `ai_engine/datasets/evaluation/human_relevance_labels.csv` (`300` rows = `15` products × `20` candidates; `0` human labels filled; `0` duplicate pairs; `0` missing `influencer_id`s).
   - **Discrepancy Caught During Inspection:** `183 / 300` CSV rows still carried pre-Phase-9 `engagement_rate` values that differed from the Phase 9 corrected `unified_influencers.json`.
2. `ai_engine/datasets/evaluation/evaluation_products.json` (`15` synthetic products `eval_prod_01`–`eval_prod_15` covering all `10` niches and budgets `₹10,000–₹120,000`).
3. `ai_engine/datasets/evaluation/human_relevance_instructions.md` (concise rubric; lacked worked examples and step-by-step evaluation criteria).
4. `ai_engine/evaluation/evaluate_human_relevance.py` (computed `Precision@5`, `Precision@10`, `Recall@5`, `NDCG@5`, `NDCG@10` correctly, **but** previously skipped incomplete products silently if any subset of products had labels rather than refusing whenever labels are missing).
5. `REPORTS/phase10_performance_optimization_report.md` (verified `13.45 ms` optimized sequential engine latency and `1,200`-record integrity).

### Backups Created Before Modification
- `ai_engine/datasets/evaluation/backups/human_relevance_labels_pre_phase11_backup.csv`
- `ai_engine/datasets/evaluation/backups/human_relevance_instructions_pre_phase11_backup.md`
- `ai_engine/evaluation/evaluate_human_relevance_pre_phase11_backup.py`

---

## 2. Evaluation Template Verification (`300` Rows)

After refreshing `scripts/create_human_relevance_template.py` (`seed=42`) against the Phase 9 dataset:

| Check | Result |
| :--- | :--- |
| Total evaluation rows | **`300`** (`15` products × `20` candidates per product; min=`20`, max=`20`) |
| Unique influencer IDs sampled | `268` (all `300` rows verified present in `1,200`-record `unified_influencers.json`) |
| Duplicate `(product_id, influencer_id)` pairs | **`0`** |
| Influencer niche coverage (`10` niches) | All `10` covered (`Beauty & Skincare: 35`, `Fashion & Lifestyle: 46`, `Fitness & Health: 37`, `Technology & Gadgets: 35`, `Food & Culinary: 31`, `Home & Interior: 26`, `Gaming & Esports: 25`, `Finance & Investing: 24`, `Travel & Adventure: 21`, `Parenting & Family: 20`) |
| Product category coverage (`10` niches) | All `10` categories covered across `15` profiles (`eval_prod_01`–`eval_prod_15`) |
| Human labels filled (`reviewer_label`, `audience_compatibility`, `reviewer_explanation`) | **`0 / 300`** (100% blank; never auto-generated) |
| Stale `engagement_rate` vs. Phase 9 dataset | **`0 / 300`** (all `300` rows now match Phase 9 corrected `engagement_rate`) |
| Source `unified_influencers.json` modified? | **No** (`1,200` synthetic records preserved) |

---

## 3. Grading Scale & Independent Human-Review Guide

Updated `ai_engine/datasets/evaluation/human_relevance_instructions.md` (and synced `datasets/evaluation/human_relevance_instructions.md`) with clear independent labeling guidance:
- **Relevance Scale (`reviewer_label`):**
  - `0` = **Not relevant**: Niche mismatch, mismatched audience demographics, or severely unaligned budget.
  - `1` = **Partially relevant**: Adjacent niche or partial audience fit, or relevant niche with budget overrun / unverified estimated rate (`price_is_estimated=True`).
  - `2` = **Highly relevant**: Direct niche match, healthy engagement rate for tier, and price comfortably within `marketing_budget` (especially when `price_is_estimated=False`).
- **Independence Rules:** Reviewers must never run `SmartMatchingEngine`, inspect `match_score`, or copy automated outputs; pre-filled product and influencer columns must not be edited.
- Includes a 4-step review checklist and 3 worked illustrative decision examples.

---

## 4. Evaluation Metric & Missing-Label Safeguards (`evaluate_human_relevance.py`)

- **Metrics Verified:**
  - `Precision@5` and `Precision@10` (`label >= 1` threshold)
  - `Recall@5` (against full per-product relevant candidate pool)
  - `NDCG@5` and `NDCG@10` (graded gain `2^rel - 1` with `IDCG@K` over the full per-product candidate pool)
- **Strict Missing-Label Guard (`require_complete_labels: bool = True`):**
  - Refuses to compute metrics when **all** or **any** `reviewer_label` cells are missing (`Missing human relevance labels for 300 of 300 rows...`), and rejects non-integer or out-of-range labels (`not in {0, 1, 2}`).
  - CLI check confirmed output: `[AWAITING HUMAN LABELS] Missing human relevance labels for 300 of 300 rows...`

---

## 5. Test Results (`43 / 43` Passed)

- **Added Phase 11 Tests (`ai_engine/tests/test_evaluation_metrics.py`):**
  - `test_manual_verified_metrics_example`: Exact hand-calculated `Precision@5`, `Precision@10`, `Recall@5`, `NDCG@5`, and `NDCG@10` verified to 6 decimal places.
  - `test_empty_template_refuses_evaluation`: Confirms blank `human_relevance_labels.csv` raises `ValueError`.
  - `test_partially_missing_labels_refuses_evaluation`: Confirms partially blank labels also raise `ValueError`.
  - `test_phase11_template_integrity_and_dataset_linkage`: Confirms `300` rows, `15 × 20` layout, valid `1,200`-dataset IDs, blank human fields, and exact `engagement_rate` sync.
  - `test_end_to_end_mini_manual_labeled_csv`: Confirms end-to-end CSV ranking and metric computation on a manually labeled mini fixture.
- **`ai_engine/tests` (`unittest discover -v -s ai_engine/tests`):** **`26 / 26` passed** (`0.895 s`).
- **Root `tests/` (`unittest discover -v -s tests`, `BypassSandbox: true`):** **`17 / 17` passed** (`0.546 s`).

---

## 6. Governance Statement & Next Step

- **No accuracy claimed:** Recommendation accuracy metrics (`Precision@K`, `Recall@5`, `NDCG@K`) are intentionally **not** reported yet because all `300` human relevance labels remain blank (`0 / 300` labeled).
- **Next Action (Requires Human Input):** Complete all `300` rows in `ai_engine/datasets/evaluation/human_relevance_labels.csv` following `human_relevance_instructions.md`, then run `python ai_engine/evaluation/evaluate_human_relevance.py`.
