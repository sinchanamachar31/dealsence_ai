# Human Relevance Evaluation – Independent Reviewer Guide

## 1. Purpose
This file evaluates whether DealSense AI's recommendation rankings match independent human campaign judgment.
It contains **300 product-influencer pairs**: **15 synthetic products** paired with **20 candidate influencers per product** (`15 x 20 = 300` rows), spanning all **10 influencer niches** and budgets from `₹10,000` to `₹120,000`.

## 2. Strict Independence Rules
- **Do not** run the recommendation engine, inspect `match_score`, or copy automated outputs while labeling.
- **Do not** auto-fill, interpolate, or modify pre-filled product/influencer columns (`product_id` through `price_is_estimated`).
- Judge every candidate strictly from the product requirements and the creator's disclosed profile metrics.

## 3. Grading Rubric (`reviewer_label`)
Enter exactly one integer (`0`, `1`, or `2`) in `reviewer_label` for every row:

| Label | Meaning | When to Assign |
| :---: | :--- | :--- |
| **`0`** | **Not relevant** | Clear niche mismatch (unrelated category), unsuitable audience fit, or severe budget mismatch (e.g., `₹150,000` creator for a `₹15,000` campaign). |
| **`1`** | **Partially relevant** | Adjacent/related niche (e.g., `Fitness & Health` creator for a `Noise Smartwatch`), moderate engagement, or good niche fit with a budget overrun or unverified estimated price (`price_is_estimated=True`). |
| **`2`** | **Highly relevant** | Direct niche match, healthy organic engagement rate for tier (`nano ~4.5%`, `micro ~3.0%`, `macro ~1.8%`, `mega ~1.1%`), and collaboration price comfortably within `marketing_budget` (especially when `price_is_estimated=False`). |

## 4. How to Evaluate Each Pair Step-by-Step
1. **Niche & Content Fit:** Compare `product_category` + `product_description` against `influencer_niche`.
2. **Engagement Quality:** Check `engagement_rate` relative to `follower_tier` (very low ER `<1%` in nano/micro reduces campaign effectiveness).
3. **Budget & Price Uncertainty:** Compare `estimated_collaboration_price` against `marketing_budget`. If `price_is_estimated` is `True`, treat the rate as an unverified estimate rather than a guaranteed creator quote.
4. **Target Market Context:** Consider `target_location` (Pan-India vs. city-specific) and `followers` scale relative to budget.

## 5. Columns You Must Fill
1. `audience_compatibility`: Short tag (`high`, `medium`, or `low`) summarizing audience/niche fit.
2. `reviewer_label`: `0`, `1`, or `2` (never leave blank).
3. `reviewer_explanation`: 1–2 concise sentences explaining why you chose `0`, `1`, or `2` (citing niche alignment, ER/tier, budget feasibility, and estimated-price status).

### Example Decisions (Illustrative Only)
- *`Minimalist Vitamin C Serum` (`₹25,000` budget) + `Beauty & Skincare` micro creator (`ER 4.2%`, `₹14,000`, `price_is_estimated=False`)* -> `audience_compatibility: high`, `reviewer_label: 2`, explanation: "Direct skincare niche match with strong micro engagement and verified price well within budget."
- *`Minimalist Vitamin C Serum` (`₹25,000` budget) + `Fashion & Lifestyle` micro creator (`ER 3.1%`, `₹22,000`, `price_is_estimated=True`)* -> `audience_compatibility: medium`, `reviewer_label: 1`, explanation: "Adjacent lifestyle audience within budget, though not skincare-focused and rate is estimated."
- *`Minimalist Vitamin C Serum` (`₹25,000` budget) + `Gaming & Esports` macro creator (`ER 1.5%`, `₹160,000`)* -> `audience_compatibility: low`, `reviewer_label: 0`, explanation: "Unrelated gaming niche and cost exceeds budget by over 6x."

## 6. Running Grounded Evaluation Afterward
Once all **300 rows** are completed and saved to `ai_engine/datasets/evaluation/human_relevance_labels.csv`, run:
```bash
python ai_engine/evaluation/evaluate_human_relevance.py
```
This computes `Precision@5`, `Precision@10`, `Recall@5`, `NDCG@5`, and `NDCG@10` against your completed human labels.
