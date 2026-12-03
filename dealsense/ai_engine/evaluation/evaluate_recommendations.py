import json
import os
import sys
import math
from typing import List, Dict, Any

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ai_engine.recommendation.matching_engine import SmartMatchingEngine


# Test Evaluation Scenarios with Ground-Truth Relevance Definitions
EVALUATION_SCENARIOS = [
    {
        "scenario_name": "Smartwatch Tech Product",
        "product": {
            "product_name": "Noise Pulse 2 Smartwatch",
            "product_category": "Technology & Gadgets",
            "product_description": "Fitness tracking smartwatch with Bluetooth calling, AMOLED display, and 100 sports modes.",
            "brand_name": "Noise",
            "target_customer_age": "18-34",
            "target_customer_gender": "all",
            "target_customer_interests": ["smartwatch", "gadgets", "wearables", "tech review"],
            "target_location": "India",
            "marketing_budget": 50000.0,
            "campaign_objective": "Direct Conversions"
        },
        "relevant_niche": "Technology & Gadgets"
    },
    {
        "scenario_name": "Skincare Radiance Serum",
        "product": {
            "product_name": "Vitamin C Glow Face Serum",
            "product_category": "Beauty & Skincare",
            "product_description": "Clean, vegan brightening serum with niacinamide and hyaluronic acid for glowing skin.",
            "brand_name": "Minimalist",
            "target_customer_age": "18-34",
            "target_customer_gender": "female",
            "target_customer_interests": ["skincare routine", "clean beauty", "serums", "glow up"],
            "target_location": "India",
            "marketing_budget": 40000.0,
            "campaign_objective": "Brand Awareness"
        },
        "relevant_niche": "Beauty & Skincare"
    },
    {
        "scenario_name": "Mechanical Gaming Keyboard",
        "product": {
            "product_name": "ROG Strix Mechanical Keyboard",
            "product_category": "Gaming & Esports",
            "product_description": "RGB mechanical keyboard with hot-swappable optical switches and ultra-low latency.",
            "brand_name": "Asus ROG",
            "target_customer_age": "18-24",
            "target_customer_gender": "all",
            "target_customer_interests": ["pc build", "valorant", "rgb setup", "gaming"],
            "target_location": "Bengaluru, India",
            "marketing_budget": 65000.0,
            "campaign_objective": "Product Launch"
        },
        "relevant_niche": "Gaming & Esports"
    },
    {
        "scenario_name": "Athletic Whey Protein",
        "product": {
            "product_name": "Biozyme Whey Isolate",
            "product_category": "Fitness & Health",
            "product_description": "Labdoor certified whey isolate protein powder designed for muscle recovery and lean mass.",
            "brand_name": "MuscleBlaze",
            "target_customer_age": "18-34",
            "target_customer_gender": "all",
            "target_customer_interests": ["workout routines", "whey protein", "gym motivation", "nutrition"],
            "target_location": "India",
            "marketing_budget": 45000.0,
            "campaign_objective": "Direct Conversions"
        },
        "relevant_niche": "Fitness & Health"
    },
    {
        "scenario_name": "Streetwear Oversized Hoodie",
        "product": {
            "product_name": "Heavyweight Drop-Shoulder Hoodie",
            "product_category": "Fashion & Lifestyle",
            "product_description": "100% French terry cotton oversized streetwear graphic hoodie.",
            "brand_name": "Snitch",
            "target_customer_age": "18-24",
            "target_customer_gender": "all",
            "target_customer_interests": ["streetwear", "ootd", "styling tips", "wardrobe essentials"],
            "target_location": "Mumbai, India",
            "marketing_budget": 35000.0,
            "campaign_objective": "Brand Awareness"
        },
        "relevant_niche": "Fashion & Lifestyle"
    }
]


def dcg_at_k(relevance_scores: List[int], k: int) -> float:
    dcg = 0.0
    for i in range(min(k, len(relevance_scores))):
        rel = relevance_scores[i]
        dcg += (2**rel - 1) / math.log2(i + 2)
    return dcg


def ndcg_at_k(relevance_scores: List[int], k: int) -> float:
    actual_dcg = dcg_at_k(relevance_scores, k)
    ideal_scores = sorted(relevance_scores, reverse=True)
    ideal_dcg = dcg_at_k(ideal_scores, k)
    return (actual_dcg / ideal_dcg) if ideal_dcg > 0 else 0.0


def evaluate_engine_recommendations(
    report_path: str = "ai_engine/evaluation/recommendation_evaluation_report.json"
) -> Dict[str, Any]:
    engine = SmartMatchingEngine(
        dataset_path="ai_engine/datasets/processed/unified_influencers.json",
        nlp_model_path="ai_engine/artifacts/nlp_vectorizer.joblib"
    )

    precisions_3, precisions_5, precisions_10 = [], [], []
    recalls_3, recalls_5, recalls_10 = [], [], []
    ndcgs_3, ndcgs_5, ndcgs_10 = [], [], []
    hit_rates_3, hit_rates_5, hit_rates_10 = [], [], []
    mrr_list = []

    scenario_summaries = []

    for sc in EVALUATION_SCENARIOS:
        target_niche = sc["relevant_niche"]
        
        # Ground truth relevant universe in dataset for recall calculation
        total_relevant_in_pool = sum(
            1 for inf in engine.influencers
            if inf.get("content_niche") == target_niche
        )

        recs = engine.recommend(
            product_profile=sc["product"],
            top_k=10,
            strict_budget=False
        )

        # Binary relevance: creator niche matches target category
        relevance_flags = [
            1 if r["content_niche"] == target_niche else 0
            for r in recs
        ]

        # Precision@K
        p3 = sum(relevance_flags[:3]) / 3.0
        p5 = sum(relevance_flags[:5]) / 5.0
        p10 = sum(relevance_flags[:10]) / 10.0

        # Recall@K
        r3 = (sum(relevance_flags[:3]) / total_relevant_in_pool) if total_relevant_in_pool > 0 else 0.0
        r5 = (sum(relevance_flags[:5]) / total_relevant_in_pool) if total_relevant_in_pool > 0 else 0.0
        r10 = (sum(relevance_flags[:10]) / total_relevant_in_pool) if total_relevant_in_pool > 0 else 0.0

        # NDCG@K
        ndcg3 = ndcg_at_k(relevance_flags, 3)
        ndcg5 = ndcg_at_k(relevance_flags, 5)
        ndcg10 = ndcg_at_k(relevance_flags, 10)

        # Hit Rate@K
        hit3 = 1.0 if sum(relevance_flags[:3]) > 0 else 0.0
        hit5 = 1.0 if sum(relevance_flags[:5]) > 0 else 0.0
        hit10 = 1.0 if sum(relevance_flags[:10]) > 0 else 0.0

        # MRR (Mean Reciprocal Rank)
        reciprocal_rank = 0.0
        for rank, flag in enumerate(relevance_flags, start=1):
            if flag == 1:
                reciprocal_rank = 1.0 / rank
                break

        precisions_3.append(p3); precisions_5.append(p5); precisions_10.append(p10)
        recalls_3.append(r3); recalls_5.append(r5); recalls_10.append(r10)
        ndcgs_3.append(ndcg3); ndcgs_5.append(ndcg5); ndcgs_10.append(ndcg10)
        hit_rates_3.append(hit3); hit_rates_5.append(hit5); hit_rates_10.append(hit10)
        mrr_list.append(reciprocal_rank)

        scenario_summaries.append({
            "scenario": sc["scenario_name"],
            "target_niche": target_niche,
            "precision_at_3": round(p3, 3),
            "precision_at_5": round(p5, 3),
            "precision_at_10": round(p10, 3),
            "ndcg_at_10": round(ndcg10, 3),
            "reciprocal_rank": round(reciprocal_rank, 3)
        })

    avg_metrics = {
        "Precision@3": round(sum(precisions_3) / len(precisions_3), 4),
        "Precision@5": round(sum(precisions_5) / len(precisions_5), 4),
        "Precision@10": round(sum(precisions_10) / len(precisions_10), 4),
        "Recall@3": round(sum(recalls_3) / len(recalls_3), 4),
        "Recall@5": round(sum(recalls_5) / len(recalls_5), 4),
        "Recall@10": round(sum(recalls_10) / len(recalls_10), 4),
        "NDCG@3": round(sum(ndcgs_3) / len(ndcgs_3), 4),
        "NDCG@5": round(sum(ndcgs_5) / len(ndcgs_5), 4),
        "NDCG@10": round(sum(ndcgs_10) / len(ndcgs_10), 4),
        "HitRate@3": round(sum(hit_rates_3) / len(hit_rates_3), 4),
        "HitRate@5": round(sum(hit_rates_5) / len(hit_rates_5), 4),
        "HitRate@10": round(sum(hit_rates_10) / len(hit_rates_10), 4),
        "Mean_Reciprocal_Rank_MRR": round(sum(mrr_list) / len(mrr_list), 4)
    }

    report = {
        "evaluation_type": "OFFLINE_RANKING_BENCHMARK",
        "scenarios_evaluated": len(EVALUATION_SCENARIOS),
        "overall_benchmark_metrics": avg_metrics,
        "scenario_details": scenario_summaries,
        "evaluation_notes": [
            "Evaluated against defined test scenarios covering 5 diverse product categories.",
            "Relevance was defined by category-to-niche ground truth correspondence.",
            "Results reflect reproducible matching on the standardized 1,200 creator dataset."
        ]
    }

    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("=== Recommendation Ranking Evaluation Report ===")
    for k, v in avg_metrics.items():
        print(f"{k}: {v}")

    return report


if __name__ == "__main__":
    evaluate_engine_recommendations()
