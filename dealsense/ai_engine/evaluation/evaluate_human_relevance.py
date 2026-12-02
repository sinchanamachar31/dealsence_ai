"""Human-grounded offline ranking evaluation for DealSense AI.

Computes IR ranking metrics against independently completed human relevance
labels (`0 = Not relevant`, `1 = Partially relevant`, `2 = Highly relevant`):
- Precision@5
- Precision@10
- Recall@5
- NDCG@5
- NDCG@10

This module NEVER generates or modifies human labels. If `reviewer_label` cells
are empty, evaluation stops and reports that human labeling is required first.
"""

import csv
import json
import math
import os
import sys
from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from ai_engine.recommendation.matching_engine import SmartMatchingEngine

DEFAULT_CSV_PATH = "ai_engine/datasets/evaluation/human_relevance_labels.csv"
DEFAULT_PRODUCTS_PATH = "ai_engine/datasets/evaluation/evaluation_products.json"
DEFAULT_DATASET_PATH = "ai_engine/datasets/processed/unified_influencers.json"
DEFAULT_REPORT_PATH = "ai_engine/evaluation/human_relevance_evaluation_report.json"


def precision_at_k(
    ranked_labels: Sequence[int],
    k: int,
    relevance_threshold: int = 1,
) -> float:
    """Computes Precision@K for binary relevance defined by `label >= relevance_threshold`."""
    if k <= 0:
        return 0.0
    hits = sum(1 for rel in ranked_labels[:k] if rel >= relevance_threshold)
    return hits / float(k)


def recall_at_k(
    ranked_labels: Sequence[int],
    all_ground_truth_labels: Sequence[int],
    k: int,
    relevance_threshold: int = 1,
) -> float:
    """Computes Recall@K over all relevant candidates in the product's ground-truth pool."""
    if k <= 0:
        return 0.0
    total_relevant = sum(1 for rel in all_ground_truth_labels if rel >= relevance_threshold)
    if total_relevant == 0:
        return 0.0
    hits = sum(1 for rel in ranked_labels[:k] if rel >= relevance_threshold)
    return hits / float(total_relevant)


def dcg_at_k(labels: Sequence[int], k: int) -> float:
    """Computes Discounted Cumulative Gain at cutoff K using graded gain (2^rel - 1)."""
    if k <= 0:
        return 0.0
    dcg = 0.0
    for idx, rel in enumerate(labels[:k]):
        dcg += ((2 ** int(rel)) - 1) / math.log2(idx + 2)
    return dcg


def ndcg_at_k(
    ranked_labels: Sequence[int],
    all_ground_truth_labels: Sequence[int],
    k: int,
) -> float:
    """Computes Normalized DCG@K using the full ground-truth pool for IDCG@K."""
    if k <= 0:
        return 0.0
    actual = dcg_at_k(ranked_labels, k)
    ideal_labels = sorted(all_ground_truth_labels, reverse=True)
    ideal = dcg_at_k(ideal_labels, k)
    return (actual / ideal) if ideal > 0.0 else 0.0


def _load_products_map(products_path: Optional[str]) -> Dict[str, Dict[str, Any]]:
    if not products_path or not os.path.exists(products_path):
        return {}
    with open(products_path, "r", encoding="utf-8") as f:
        items = json.load(f)
    return {p["product_id"]: p for p in items if "product_id" in p}


def evaluate_from_human_labels(
    csv_path: str = DEFAULT_CSV_PATH,
    products_path: Optional[str] = DEFAULT_PRODUCTS_PATH,
    dataset_path: str = DEFAULT_DATASET_PATH,
    report_path: Optional[str] = DEFAULT_REPORT_PATH,
    relevance_threshold: int = 1,
    engine: Optional[SmartMatchingEngine] = None,
    require_complete_labels: bool = True,
) -> Dict[str, Any]:
    """Evaluates SmartMatchingEngine rankings against completed human relevance labels."""
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Human relevance CSV not found: {csv_path}")

    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    if not rows:
        raise ValueError(f"Human relevance CSV is empty: {csv_path}")

    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        pid = (row.get("product_id") or "").strip()
        if pid:
            grouped[pid].append(row)

    # Validate human labels cleanly without auto-generating anything
    labeled_products: Dict[str, Dict[str, Any]] = {}
    missing_label_rows = 0
    for pid, cand_rows in grouped.items():
        labels_by_inf: Dict[str, int] = {}
        incomplete = False
        for row in cand_rows:
            raw_lbl = (row.get("reviewer_label") or "").strip()
            if raw_lbl == "":
                incomplete = True
                missing_label_rows += 1
                continue
            try:
                val = int(raw_lbl)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid non-integer reviewer_label '{raw_lbl}' for {pid} / {row.get('influencer_id')}"
                ) from exc
            if val not in {0, 1, 2}:
                raise ValueError(
                    f"reviewer_label must be 0, 1, or 2 (got {val} for {pid} / {row.get('influencer_id')})"
                )
            labels_by_inf[row["influencer_id"]] = val

        if not incomplete and labels_by_inf:
            labeled_products[pid] = {
                "rows": cand_rows,
                "labels": labels_by_inf,
            }

    if require_complete_labels and missing_label_rows > 0:
        raise ValueError(
            f"Missing human relevance labels for {missing_label_rows} of {len(rows)} rows. "
            "Human reviewers must complete all `reviewer_label` values (0, 1, or 2) before running evaluation."
        )

    if not labeled_products:
        raise ValueError(
            "No fully labeled products found in human relevance CSV. "
            "Human reviewers must complete `reviewer_label` (0, 1, or 2) before running evaluation."
        )

    products_map = _load_products_map(products_path)
    matcher = engine or SmartMatchingEngine(dataset_path=dataset_path)

    per_product: List[Dict[str, Any]] = []
    p5_list, p10_list, r5_list, r5_oracle_list, ndcg5_list, ndcg10_list = [], [], [], [], [], []
    zero_relevant_products = 0

    for pid, pdata in sorted(labeled_products.items()):
        sample_row = pdata["rows"][0]
        labels_map = pdata["labels"]
        cand_ids = set(labels_map.keys())

        product_profile = dict(products_map.get(pid, {}))
        if not product_profile:
            product_profile = {
                "product_id": pid,
                "product_name": sample_row.get("product_name") or sample_row.get("product_category") or pid,
                "product_category": sample_row.get("product_category", ""),
                "product_description": sample_row.get("product_description", ""),
                "target_location": sample_row.get("target_location") or "India",
            }
            if sample_row.get("marketing_budget"):
                product_profile["marketing_budget"] = float(sample_row["marketing_budget"])

        # Rank all influencers then restrict to this product's candidate pool
        all_recs = matcher.recommend(
            product_profile=product_profile,
            top_k=max(len(matcher.influencers), 1),
            strict_budget=False,
        )
        candidate_ranked = [rec for rec in all_recs if rec["influencer_id"] in cand_ids]

        # Append any candidate IDs missing from engine output at the bottom
        ranked_ids = [rec["influencer_id"] for rec in candidate_ranked]
        for cid in labels_map:
            if cid not in ranked_ids:
                ranked_ids.append(cid)

        ranked_labels = [labels_map[cid] for cid in ranked_ids]
        all_gt_labels = list(labels_map.values())
        rel_total = sum(1 for v in all_gt_labels if v >= relevance_threshold)

        p5 = precision_at_k(ranked_labels, 5, relevance_threshold)
        p10 = precision_at_k(ranked_labels, 10, relevance_threshold)
        r5 = recall_at_k(ranked_labels, all_gt_labels, 5, relevance_threshold)
        ndcg5 = ndcg_at_k(ranked_labels, all_gt_labels, 5)
        ndcg10 = ndcg_at_k(ranked_labels, all_gt_labels, 10)

        p5_list.append(p5)
        p10_list.append(p10)
        ndcg5_list.append(ndcg5)
        ndcg10_list.append(ndcg10)

        if rel_total > 0:
            r5_list.append(r5)
            r5_oracle_list.append(min(5, rel_total) / float(rel_total))
        else:
            zero_relevant_products += 1

        per_product.append({
            "product_id": pid,
            "product_category": product_profile.get("product_category"),
            "candidates_evaluated": len(ranked_labels),
            "relevant_candidates_total": rel_total,
            "Precision@5": round(p5, 4),
            "Precision@10": round(p10, 4),
            "Recall@5": round(r5, 4) if rel_total > 0 else None,
            "NDCG@5": round(ndcg5, 4),
            "NDCG@10": round(ndcg10, 4),
        })

    n = len(per_product)
    n_recall = len(r5_list)
    overall = {
        "Precision@5": round(sum(p5_list) / n, 4),
        "Precision@10": round(sum(p10_list) / n, 4),
        "Recall@5": round(sum(r5_list) / n_recall, 4) if n_recall > 0 else 0.0,
        "NDCG@5": round(sum(ndcg5_list) / n, 4),
        "NDCG@10": round(sum(ndcg10_list) / n, 4),
    }

    report = {
        "evaluation_type": "HUMAN_GROUNDED_RANKING_EVALUATION",
        "ranking_scope": "Pooled candidate re-ranking (20 sampled candidates per product out of 1,200)",
        "products_evaluated": n,
        "products_with_relevant_candidates": n_recall,
        "products_with_zero_relevant_candidates": zero_relevant_products,
        "relevance_threshold": relevance_threshold,
        "oracle_max_Recall@5_ceiling": round(sum(r5_oracle_list) / n_recall, 4) if n_recall > 0 else 0.0,
        "overall_metrics": overall,
        "metric_definitions": {
            "Precision@K": f"Fraction of top-K candidates in product pool with label >= {relevance_threshold}",
            "Recall@5": f"Fraction of all label >= {relevance_threshold} pool candidates appearing in top-5 (excludes queries with 0 relevant candidates in pool)",
            "NDCG@K": "Threshold-independent graded NDCG over {0, 1, 2} labels using gain (2^rel - 1) and full-pool IDCG@K",
        },
        "per_product_metrics": per_product,
    }

    if report_path:
        os.makedirs(os.path.dirname(report_path), exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

    return report


if __name__ == "__main__":
    try:
        res = evaluate_from_human_labels()
        print("=== Human-Grounded Recommendation Evaluation ===")
        for metric_name, val in res["overall_metrics"].items():
            print(f"{metric_name}: {val}")
    except ValueError as err:
        print(f"[AWAITING HUMAN LABELS] {err}")
