# Human Relevance Evaluation – Reviewer Instructions

## Overview
This file contains **300 product-influencer pairs**: **15 synthetic products** paired with **20 candidate influencers per product** (`15 x 20 = 300` rows).
All 10 influencer niches and diverse campaign budgets (`₹10,000` to `₹120,000`) are represented.

## Grading Scale (`reviewer_label`)
Assign an integer relevance score in the `reviewer_label` column for every row:
- `0` = **Not relevant**: Clear niche mismatch, mismatched audience demographics, or severely unaligned budget/profile.
- `1` = **Partially relevant**: Adjacent niche or partial audience/interest alignment, or good niche fit with notable budget/completeness gaps.
- `2` = **Highly relevant**: Strong alignment across product category/niche, target audience fit, healthy organic engagement, and campaign budget feasibility.

## Columns You Need to Fill
1. `audience_compatibility`: Short note (`high`, `medium`, or `low`) reflecting target audience & niche alignment.
2. `reviewer_label`: `0`, `1`, or `2` (see scale above).
3. `reviewer_explanation`: 1-2 sentences explaining your rating (mention niche match, follower tier/engagement rate, collaboration price vs. `marketing_budget`, and whether `price_is_estimated` is `True`).

## Rules
- **Do not** modify any pre-filled product or influencer columns.
- **Do not** leave `reviewer_label` empty for rows belonging to a product you review.
- **Never** copy automated `match_score` values; evaluate independently based on campaign merit.
- Save the completed CSV at `ai_engine/datasets/evaluation/human_relevance_labels.csv` before running `python ai_engine/evaluation/evaluate_human_relevance.py`.
