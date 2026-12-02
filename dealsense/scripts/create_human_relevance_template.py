"""Generate a 15-product x 20-candidate human relevance evaluation template.

Creates:
- ai_engine/datasets/evaluation/human_relevance_labels.csv (300 rows)
- ai_engine/datasets/evaluation/human_relevance_instructions.md
- ai_engine/datasets/evaluation/evaluation_products.json
- datasets/evaluation/human_relevance_labels.csv (synced copy)
- datasets/evaluation/human_relevance_instructions.md (synced copy)

All human review columns (`audience_compatibility`, `reviewer_label`,
`reviewer_explanation`) are intentionally left empty and are NEVER
auto-filled by the recommendation engine.
"""

import csv
import json
import pathlib
import random
from collections import defaultdict
from typing import Any, Dict, List

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "ai_engine" / "datasets" / "processed" / "unified_influencers.json"
PRIMARY_OUT_DIR = ROOT / "ai_engine" / "datasets" / "evaluation"
SECONDARY_OUT_DIR = ROOT / "datasets" / "evaluation"

SEED = 42
CANDIDATES_PER_PRODUCT = 20

EVALUATION_PRODUCTS: List[Dict[str, Any]] = [
    {
        "product_id": "eval_prod_01",
        "product_name": "Noise Pulse 2 Smartwatch",
        "product_category": "Technology & Gadgets",
        "product_description": "Fitness tracking smartwatch with Bluetooth calling, AMOLED display, and 10-day battery life.",
        "brand_name": "Noise",
        "target_customer_age": "18-34",
        "target_customer_gender": "all",
        "target_customer_interests": ["smartwatch", "gadgets", "wearables", "tech review"],
        "target_location": "India",
        "marketing_budget": 45000.0,
        "related_niches": ["Fitness & Health", "Gaming & Esports"],
    },
    {
        "product_id": "eval_prod_02",
        "product_name": "Minimalist 10% Vitamin C Serum",
        "product_category": "Beauty & Skincare",
        "product_description": "Clean daily brightening facial serum with vitamin C and hyaluronic acid for glowing skin.",
        "brand_name": "Minimalist",
        "target_customer_age": "18-34",
        "target_customer_gender": "female",
        "target_customer_interests": ["skincare", "clean beauty", "serums", "glow up"],
        "target_location": "India",
        "marketing_budget": 25000.0,
        "related_niches": ["Fashion & Lifestyle", "Fitness & Health"],
    },
    {
        "product_id": "eval_prod_03",
        "product_name": "Biozyme Whey Isolate Protein",
        "product_category": "Fitness & Health",
        "product_description": "Lab-tested whey protein isolate for muscle recovery, strength training, and daily nutrition.",
        "brand_name": "MuscleBlaze",
        "target_customer_age": "18-34",
        "target_customer_gender": "all",
        "target_customer_interests": ["workout routines", "whey protein", "gym", "nutrition"],
        "target_location": "India",
        "marketing_budget": 40000.0,
        "related_niches": ["Technology & Gadgets", "Food & Culinary"],
    },
    {
        "product_id": "eval_prod_04",
        "product_name": "Heavyweight Oversized Streetwear Hoodie",
        "product_category": "Fashion & Lifestyle",
        "product_description": "100% French terry cotton drop-shoulder streetwear hoodie designed for urban everyday wear.",
        "brand_name": "Snitch",
        "target_customer_age": "18-24",
        "target_customer_gender": "all",
        "target_customer_interests": ["streetwear", "ootd", "styling tips", "fashion"],
        "target_location": "Mumbai, India",
        "marketing_budget": 30000.0,
        "related_niches": ["Beauty & Skincare", "Travel & Adventure"],
    },
    {
        "product_id": "eval_prod_05",
        "product_name": "Single-Estate Artisanal Cold Brew Coffee",
        "product_category": "Food & Culinary",
        "product_description": "Smooth medium-roast Arabica cold brew concentrate crafted in Chikmagalur with zero added sugar.",
        "brand_name": "Blue Tokai",
        "target_customer_age": "25-34",
        "target_customer_gender": "all",
        "target_customer_interests": ["coffee", "recipes", "foodie", "cafe hopping"],
        "target_location": "Bengaluru, India",
        "marketing_budget": 18000.0,
        "related_niches": ["Fashion & Lifestyle", "Home & Interior"],
    },
    {
        "product_id": "eval_prod_06",
        "product_name": "Alpine 45L Waterproof Trekking Backpack",
        "product_category": "Travel & Adventure",
        "product_description": "Lightweight ergonomic trekking rucksack with rain cover and padded laptop sleeve for backpackers.",
        "brand_name": "Wildcraft",
        "target_customer_age": "18-34",
        "target_customer_gender": "all",
        "target_customer_interests": ["solo travel", "trekking", "backpacking", "weekend getaways"],
        "target_location": "India",
        "marketing_budget": 55000.0,
        "related_niches": ["Fitness & Health", "Technology & Gadgets"],
    },
    {
        "product_id": "eval_prod_07",
        "product_name": "Zero-Commission Mutual Fund & SIP App",
        "product_category": "Finance & Investing",
        "product_description": "Simple mobile wealth-building app for automated SIPs, tax-saving ELSS funds, and goal tracking.",
        "brand_name": "Groww",
        "target_customer_age": "25-44",
        "target_customer_gender": "all",
        "target_customer_interests": ["personal finance", "investing", "mutual funds", "budgeting"],
        "target_location": "India",
        "marketing_budget": 50000.0,
        "related_niches": ["Technology & Gadgets", "Parenting & Family"],
    },
    {
        "product_id": "eval_prod_08",
        "product_name": "ROG Strix RGB Mechanical Gaming Keyboard",
        "product_category": "Gaming & Esports",
        "product_description": "Hot-swappable optical-mechanical gaming keyboard with ultra-low latency and per-key RGB.",
        "brand_name": "Asus ROG",
        "target_customer_age": "18-24",
        "target_customer_gender": "all",
        "target_customer_interests": ["pc build", "valorant", "esports", "gaming setup"],
        "target_location": "India",
        "marketing_budget": 75000.0,
        "related_niches": ["Technology & Gadgets", "Fashion & Lifestyle"],
    },
    {
        "product_id": "eval_prod_09",
        "product_name": "Gentle Oat & Chamomile Baby Skincare Kit",
        "product_category": "Parenting & Family",
        "product_description": "Pediatrician-tested tear-free baby wash and soothing oat lotion for sensitive newborn skin.",
        "brand_name": "Mamaearth",
        "target_customer_age": "25-34",
        "target_customer_gender": "female",
        "target_customer_interests": ["parenting", "baby care", "family routines", "gentle skincare"],
        "target_location": "Delhi, India",
        "marketing_budget": 22000.0,
        "related_niches": ["Beauty & Skincare", "Home & Interior"],
    },
    {
        "product_id": "eval_prod_10",
        "product_name": "Minimalist Handcrafted Ceramic Table Lamp",
        "product_category": "Home & Interior",
        "product_description": "Warm ambient linen-shade ceramic bedside lamp crafted by Jaipur artisans for modern apartments.",
        "brand_name": "Chumbak",
        "target_customer_age": "25-44",
        "target_customer_gender": "all",
        "target_customer_interests": ["home decor", "interior styling", "apartment makeover", "minimalist living"],
        "target_location": "India",
        "marketing_budget": 35000.0,
        "related_niches": ["Fashion & Lifestyle", "Parenting & Family"],
    },
    {
        "product_id": "eval_prod_11",
        "product_name": "Matte SPF 50 Daily Gel Sunscreen",
        "product_category": "Beauty & Skincare",
        "product_description": "Lightweight zero-white-cast broad-spectrum SPF 50 sunscreen suitable for humid Indian summers.",
        "brand_name": "The Derma Co",
        "target_customer_age": "18-24",
        "target_customer_gender": "all",
        "target_customer_interests": ["sunscreen", "skincare", "daily routine", "acne care"],
        "target_location": "Pune, India",
        "marketing_budget": 10000.0,
        "related_niches": ["Travel & Adventure", "Fitness & Health"],
    },
    {
        "product_id": "eval_prod_12",
        "product_name": "Studio Pro ANC Wireless Headphones",
        "product_category": "Technology & Gadgets",
        "product_description": "Over-ear active noise-canceling headphones with spatial audio and 40-hour USB-C battery life.",
        "brand_name": "Sony",
        "target_customer_age": "18-34",
        "target_customer_gender": "all",
        "target_customer_interests": ["audio gear", "tech unboxing", "gadgets", "productivity"],
        "target_location": "India",
        "marketing_budget": 120000.0,
        "related_niches": ["Gaming & Esports", "Travel & Adventure"],
    },
    {
        "product_id": "eval_prod_13",
        "product_name": "Fabric Resistance Band Home Workout Kit",
        "product_category": "Fitness & Health",
        "product_description": "Set of 3 non-slip progressive fabric resistance bands for glute, mobility, and home strength workouts.",
        "brand_name": "Boldfit",
        "target_customer_age": "18-34",
        "target_customer_gender": "female",
        "target_customer_interests": ["home workout", "pilates", "yoga", "wellness"],
        "target_location": "Hyderabad, India",
        "marketing_budget": 15000.0,
        "related_niches": ["Fashion & Lifestyle", "Beauty & Skincare"],
    },
    {
        "product_id": "eval_prod_14",
        "product_name": "Structured Vegan Leather Work Tote Bag",
        "product_category": "Fashion & Lifestyle",
        "product_description": "Spacious 15-inch laptop work tote crafted from cruelty-free pebbled vegan leather with organizer pockets.",
        "brand_name": "Zouk",
        "target_customer_age": "25-34",
        "target_customer_gender": "female",
        "target_customer_interests": ["workwear", "office outfits", "handbags", "sustainable fashion"],
        "target_location": "India",
        "marketing_budget": 60000.0,
        "related_niches": ["Home & Interior", "Finance & Investing"],
    },
    {
        "product_id": "eval_prod_15",
        "product_name": "70% Single-Origin Dark Chocolate Bars",
        "product_category": "Food & Culinary",
        "product_description": "Bean-to-bar vegan dark chocolate sweetened lightly with organic coconut sugar and roasted almonds.",
        "brand_name": "Paul And Mike",
        "target_customer_age": "18-34",
        "target_customer_gender": "all",
        "target_customer_interests": ["healthy snacks", "desserts", "food review", "vegan treats"],
        "target_location": "India",
        "marketing_budget": 28000.0,
        "related_niches": ["Fitness & Health", "Parenting & Family"],
    },
]

INSTRUCTIONS_MD = """# Human Relevance Evaluation – Independent Reviewer Guide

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
"""


def sample_candidates_for_product(
    product: Dict[str, Any],
    by_niche: Dict[str, List[Dict[str, Any]]],
    rng: random.Random,
) -> List[Dict[str, Any]]:
    """Samples 20 diverse candidates (exact niche, related niches, and unrelated niches) without using the recommender."""
    primary_niche = product["product_category"]
    related_niches = product.get("related_niches", [])
    other_niches = [
        n for n in by_niche.keys()
        if n != primary_niche and n not in related_niches
    ]

    chosen: List[Dict[str, Any]] = []
    chosen_ids = set()

    def pick_from_pool(pool: List[Dict[str, Any]], count: int) -> None:
        avail = [inf for inf in pool if inf["influencer_id"] not in chosen_ids]
        k = min(count, len(avail))
        for inf in rng.sample(avail, k):
            chosen.append(inf)
            chosen_ids.add(inf["influencer_id"])

    # 8 from target niche, 5 from related niches, 7 from unrelated niches = 20
    pick_from_pool(by_niche.get(primary_niche, []), 8)

    related_pool = [inf for rn in related_niches for inf in by_niche.get(rn, [])]
    pick_from_pool(related_pool, 5)

    unrelated_pool = [inf for on in other_niches for inf in by_niche.get(on, [])]
    pick_from_pool(unrelated_pool, CANDIDATES_PER_PRODUCT - len(chosen))

    rng.shuffle(chosen)
    return chosen[:CANDIDATES_PER_PRODUCT]


def main() -> None:
    with open(DATASET_PATH, "r", encoding="utf-8") as f:
        influencers = json.load(f)

    by_niche: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for inf in influencers:
        by_niche[inf.get("content_niche", "UNKNOWN")].append(inf)

    rng = random.Random(SEED)
    fieldnames = [
        "product_id",
        "product_name",
        "product_category",
        "product_description",
        "marketing_budget",
        "target_location",
        "influencer_id",
        "influencer_niche",
        "followers",
        "follower_tier",
        "engagement_rate",
        "estimated_collaboration_price",
        "price_is_estimated",
        "audience_compatibility",
        "reviewer_label",
        "reviewer_explanation",
    ]

    rows: List[Dict[str, Any]] = []
    for prod in EVALUATION_PRODUCTS:
        candidates = sample_candidates_for_product(prod, by_niche, rng)
        for inf in candidates:
            rows.append({
                "product_id": prod["product_id"],
                "product_name": prod["product_name"],
                "product_category": prod["product_category"],
                "product_description": prod["product_description"],
                "marketing_budget": prod["marketing_budget"],
                "target_location": prod["target_location"],
                "influencer_id": inf.get("influencer_id"),
                "influencer_niche": inf.get("content_niche"),
                "followers": inf.get("followers"),
                "follower_tier": inf.get("follower_tier"),
                "engagement_rate": inf.get("engagement_rate"),
                "estimated_collaboration_price": inf.get("estimated_collaboration_price"),
                "price_is_estimated": bool(inf.get("price_is_estimated")),
                "audience_compatibility": "",
                "reviewer_label": "",
                "reviewer_explanation": "",
            })

    clean_products = [
        {k: v for k, v in prod.items() if k != "related_niches"}
        for prod in EVALUATION_PRODUCTS
    ]

    for out_dir in [PRIMARY_OUT_DIR, SECONDARY_OUT_DIR]:
        out_dir.mkdir(parents=True, exist_ok=True)
        csv_path = out_dir / "human_relevance_labels.csv"
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

        instr_path = out_dir / "human_relevance_instructions.md"
        with open(instr_path, "w", encoding="utf-8") as f:
            f.write(INSTRUCTIONS_MD)

    prod_json_path = PRIMARY_OUT_DIR / "evaluation_products.json"
    with open(prod_json_path, "w", encoding="utf-8") as f:
        json.dump(clean_products, f, indent=2)

    print(
        f"Generated {len(rows)} rows ({len(EVALUATION_PRODUCTS)} products x "
        f"{CANDIDATES_PER_PRODUCT} candidates) in {PRIMARY_OUT_DIR} and {SECONDARY_OUT_DIR}"
    )


if __name__ == "__main__":
    main()
