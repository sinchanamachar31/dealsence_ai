# Phase 11 – Evaluation Integrity Audit Report

**Project Root:** `d:\dealsense`  
**Date:** 2026-12-01  
**Status:** **AUDIT COMPLETE & METHODOLOGY REFINED – EXPLORATORY (AI-ASSISTED) BENCHMARK ONLY**

---

> ### Critical Governance Distinction
> All metrics in `ai_engine/evaluation/ai_assisted_relevance_evaluation_report.json` are **AI-assisted exploratory metrics** derived from `ai_assisted_relevance_labels.csv` and synthetic creator profiles. They are **not** independently human-validated metrics and **must not** be cited as real-world human ground-truth accuracy. The blank human template `ai_engine/datasets/evaluation/human_relevance_labels.csv` (`0 / 300` filled) remains untouched.

---

## 1. Eight-Point Audit Verification Findings

### 1. Uses Actual DealSense Recommendation Ranking & Rank Positions — **VERIFIED (With Pooled Scope Clarification)**
- `evaluate_human_relevance.py` invokes `SmartMatchingEngine.recommend(product_profile, top_k=len(matcher.influencers), strict_budget=False)` to score and rank all `1,200` creators in descending `match_score` order, then retains the exact relative ranking order of each product's `20` judged candidates (`candidate_ranked = [rec for rec in all_ranked if rec["influencer_id"] in cand_ids]`).
- **Important scope note:** Cutoffs `@5` and `@10` evaluate **pooled re-ranking positions (`1..20`) within each product's 20-candidate pool**, not global ranks `1..10` across all `1,200` influencers (e.g., `eval_prod_01`'s pooled top 5 correspond to global `1,200`-catalog ranks `[34, 36, 42, 61, 92]`).

### 2. CSV Candidate Ordering Independence — **VERIFIED (`100%` Order-Independent)**
- Shuffling all `300` rows of `ai_assisted_relevance_labels.csv` with `random.Random(999).shuffle(...)` produced **identical** `overall_metrics` (`Precision@5: 0.8933`, `Precision@10: 0.7267`, `Recall@5: 0.5431`, `NDCG@5: 0.9205`, `NDCG@10: 0.9219`).
- Candidate ordering in the CSV has zero effect on ranking because order comes strictly from `SmartMatchingEngine.recommend()` (`all_recs`).

### 3. Candidate Count Per Product — **VERIFIED**
- Checked all `15` product profiles (`eval_prod_01`–`eval_prod_15`): every product has **exactly `20` candidates** (`min = 20`, `max = 20`, total = `300` rows, `0` duplicate pairs, `100%` IDs present in `unified_influencers.json`).

### 4. Mathematical Correctness of Precision, Recall, and NDCG — **VERIFIED (With Zero-Positive Denominator Refinement)**
- `Precision@K = hits_in_top_K / K`
- `Recall@K = hits_in_top_K / total_relevant_in_pool`
- `DCG@K = sum_{i=0}^{K-1} (2^rel_i - 1) / log2(i + 2)`
- `NDCG@K = DCG@K / IDCG@K` using the full per-product `20`-candidate pool sorted descending for `IDCG@K`.
- **Methodology Fix Applied (`evaluate_human_relevance_pre_audit_backup.py` backup saved):**
  - Previously, when `total_relevant == 0` under `relevance_threshold == 2` (`5` products: `eval_prod_04`, `eval_prod_05`, `eval_prod_09`, `eval_prod_13`, `eval_prod_14`), `evaluate_from_human_labels` averaged `0.0` for those undefined `0/0` queries into the `15`-product `Recall@5` mean (`0.6533`).
  - Updated `evaluate_human_relevance.py` so macro-averaged `Recall@5` excludes queries with `relevant_candidates_total == 0` (`None` in per-product `Recall@5`), reports `products_with_relevant_candidates` vs. `products_with_zero_relevant_candidates`, and computes `oracle_max_Recall@5_ceiling`.

### 5. Why Strict (`threshold == 2`) and Ordinary (`threshold >= 1`) NDCG Are Identical (`0.9205`, `0.9219`)
- **Mathematically Expected:** `ndcg_at_k()` evaluates the **graded** label sequence `{0, 1, 2}` directly via exponential gain `2^rel - 1` (`0 -> 0`, `1 -> 1`, `2 -> 3`) and full-pool `IDCG@K`.
- `relevance_threshold` only binarizes labels for `Precision@K` and `Recall@K`. Graded `NDCG@5` (`0.9205`) and `NDCG@10` (`0.9219`) do not depend on `relevance_threshold`.
- Updated the regenerated report JSON so `strict_highly_relevant_threshold_2_overall` no longer duplicates threshold-independent graded `NDCG` metrics.

### 6. Why Strict `Recall@5` Exceeded Ordinary `Recall@5` & Denominator Verification
- Under **ordinary relevance (`label >= 1`)**, pools contain **`5` to `14` relevant candidates** (`mean = 8.93`). With cutoff `K = 5`, `Recall@5` is mathematically capped at `min(5, total_rel) / total_rel <= 0.50` whenever `total_rel >= 10` (oracle maximum across the 15 products is **`0.6239`**, vs. measured **`0.5431`** = `87.0%` of the theoretical ceiling!).
- Under **strict relevance (`label == 2`)**, each of the `10` products containing `2`s has **`1` to `5` items** (`<= 5`, so the oracle `Recall@5` ceiling is **`1.0000`**!).
  - Across those `10` evaluable products, `9/10` achieved `1.0000` and `eval_prod_03` achieved `4/5 = 0.8000`: **true evaluable strict `Recall@5 = 0.9800`** (while the legacy zero-padded average across all 15 including the `5` zero-`2` pools had produced `9.8 / 15 = 0.6533` — still above `0.5431` because the `2`-pools were small `1..5` while `1+2`-pools were large `5..14`!).

### 7. Independence of AI-Assisted Labels From Recommendation Scores — **VERIFIED**
- Audited `generate_ai_assisted_labels.py`: zero imports or calls to `SmartMatchingEngine`, `ranking_engine`, `audience_matcher`, or `explainability`; zero reads of `match_score`, `niche_score`, or rank positions.
- Empirical evidence of non-circular divergence: `SmartMatchingEngine` placed `label=1` or `label=0` above higher-labeled candidates in multiple products (e.g., `eval_prod_03` rank 2 = `1`, `eval_prod_07` rank 1 = `1`, `eval_prod_05` rank 4 = `0`, `eval_prod_11` rank 4 = `0`, `eval_prod_13` rank 3 = `0`).

### 8. Product-Level Metrics & Overall Aggregation — **VERIFIED**
- For `relevance_threshold >= 1`, all `15` products have `5..14` relevant items, and macro-averages (`sum / 15`) match `per_product_metrics` (`Precision@5 = 0.8933`, `Precision@10 = 0.7267`, `Recall@5 = 0.5431`, `NDCG@5 = 0.9205`, `NDCG@10 = 0.9219`).

---

## 2. Regenerated Metrics Summary (AI-Assisted Exploratory Benchmark)

| Scope | Precision@5 | Precision@10 | Recall@5 | Oracle Max Recall@5 | Graded NDCG@5 | Graded NDCG@10 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Relevant (`label >= 1`, all 15 products)** | **`0.8933`** | **`0.7267`** | **`0.5431`** | `0.6239` | **`0.9205`** | **`0.9219`** |
| **Strict (`label == 2`, P over 15 / R over 10 w/ `2`s)** | `0.4000` | `0.2067` | **`0.9800`** | `1.0000` | *(same graded `{0,1,2}`)* | *(same graded `{0,1,2}`)* |

---

## 3. Post-Audit Test Verification (`44 / 44` Passed)

- **Added Regression Test:** `test_zero_relevant_query_excluded_from_recall_denominator` in `ai_engine/tests/test_evaluation_metrics.py`.
- **`ai_engine/tests` (`unittest discover -v -s ai_engine/tests`):** **`27 / 27` passed** (`0.527 s`).
- **Root `tests/` (`unittest discover -v -s tests`, `BypassSandbox: true`):** **`17 / 17` passed** (`0.684 s`).
- **Untouched Assets:** `human_relevance_labels.csv` (`0/300` blank), `ai_assisted_relevance_labels.csv` (`300` rows), `unified_influencers.json` (`1,200` records), and all ML model artifacts remain preserved.
