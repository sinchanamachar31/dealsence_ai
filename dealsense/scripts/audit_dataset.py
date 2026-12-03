# audit_dataset.py
"""Audit the synthetic influencer dataset.
Produces a JSON report at `datasets/audit_report.json` and prints a summary.
Checks:
1. Total records.
2. Duplicate influencer IDs / Instagram handles.
3. Missing or invalid values (required fields, numeric ranges).
4. Distribution across the 10 content niches.
5. Follower‑tier distribution.
6. Engagement‑rate sanity (likes+comments should roughly match the reported rate).
7. Collaboration price validity (non‑negative, reasonable range).
8. Proxy‑label leakage suspicion: high correlation (>0.95) between any feature and the synthetic target `influencer_performance_score`.
"""
import json
import pathlib
import math
from collections import Counter
from typing import Dict, Any, List

DATASET_PATH = pathlib.Path(__file__).resolve().parents[1] / "ai_engine" / "datasets" / "processed" / "unified_influencers.json"
REPORT_PATH = pathlib.Path(__file__).resolve().parents[1] / "datasets" / "audit_report.json"

REQUIRED_FIELDS = [
    "influencer_id",
    "instagram_handle",
    "name",
    "platform",
    "content_niche",
    "followers",
    "follower_tier",
    "engagement_rate",
    "average_likes",
    "average_comments",
    "estimated_collaboration_price",
    "influencer_performance_score",
]
VALID_TIERS = {"nano", "micro", "macro", "mega"}

def is_missing(v):
    return v is None or (isinstance(v, str) and not v.strip())

def compute_engagement_rate(likes: int, comments: int, followers: int) -> float:
    if followers <= 0:
        return 0.0
    return round((likes + comments) / followers * 100, 2)

def main():
    with open(DATASET_PATH, "r", encoding="utf-8") as f:
        records: List[Dict[str, Any]] = json.load(f)

    total = len(records)

    # Duplicate detection
    id_counts = Counter(r.get("influencer_id") for r in records)
    handle_counts = Counter(r.get("instagram_handle") for r in records)
    duplicate_ids = [i for i, c in id_counts.items() if c > 1]
    duplicate_handles = [h for h, c in handle_counts.items() if c > 1]

    # Missing/invalid checks
    records_with_issues: Dict[int, List[str]] = {}
    for idx, rec in enumerate(records):
        issues = []
        # required fields
        for f in REQUIRED_FIELDS:
            if f not in rec or is_missing(rec[f]):
                issues.append(f"missing_{f}")
        # tier validation
        tier = rec.get("follower_tier")
        if tier and tier not in VALID_TIERS:
            issues.append("invalid_follower_tier")
        # numeric ranges
        followers = rec.get("followers")
        if isinstance(followers, (int, float)):
            if followers < 0:
                issues.append("negative_followers")
        else:
            issues.append("invalid_followers_type")
        likes = rec.get("average_likes")
        comments = rec.get("average_comments")
        if isinstance(likes, (int, float)) and likes < 0:
            issues.append("negative_likes")
        if isinstance(comments, (int, float)) and comments < 0:
            issues.append("negative_comments")
        # engagement_rate sanity
        if isinstance(followers, (int, float)) and followers > 0:
            calc_rate = compute_engagement_rate(likes or 0, comments or 0, followers)
            reported = rec.get("engagement_rate")
            if isinstance(reported, (int, float)) and abs(calc_rate - reported) > 5.0:
                issues.append("engagement_rate_mismatch")
        # collaboration price
        price = rec.get("estimated_collaboration_price")
        if price is None:
            issues.append("missing_collaboration_price")
        elif isinstance(price, (int, float)):
            if price < 0:
                issues.append("negative_collaboration_price")
            elif price > 1_000_000:
                issues.append("collaboration_price_out_of_range")
        else:
            issues.append("invalid_collaboration_price_type")
        if issues:
            records_with_issues[idx] = issues

    # Niche distribution (expect 10 distinct niches)
    niche_counts = Counter(rec.get("content_niche", "UNKNOWN") for rec in records)
    unique_niches = len(niche_counts)

    # Follower‑tier distribution
    tier_counts = Counter(rec.get("follower_tier", "UNKNOWN") for rec in records)

    # Proxy‑label leakage suspicion – compute Pearson correlation of each numeric feature
    # with influencer_performance_score
    numeric_features = ["followers", "average_likes", "average_comments", "estimated_collaboration_price", "engagement_rate"]
    target_vals = []
    feature_vectors: Dict[str, List[float]] = {f: [] for f in numeric_features}
    for rec in records:
        target = rec.get("influencer_performance_score")
        if isinstance(target, (int, float)):
            target_vals.append(float(target))
            for f in numeric_features:
                val = rec.get(f)
                feature_vectors[f].append(float(val) if isinstance(val, (int, float)) else math.nan)
    # compute correlation (skip nan)
    def pearson(x, y):
        # simple implementation ignoring nan
        xs = [a for a, b in zip(x, y) if not math.isnan(a) and not math.isnan(b)]
        ys = [b for a, b in zip(x, y) if not math.isnan(a) and not math.isnan(b)]
        if len(xs) < 2:
            return None
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
        den = math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))
        return None if den == 0 else num / den
    correlations = {}
    for f, vec in feature_vectors.items():
        corr = pearson(vec, target_vals)
        if corr is not None:
            correlations[f] = round(corr, 3)
    # detect high correlation (>0.95)
    leakage_features = [f for f, c in correlations.items() if abs(c) > 0.95]

    report = {
        "total_records": total,
        "duplicate_influencer_ids": duplicate_ids,
        "duplicate_instagram_handles": duplicate_handles,
        "records_with_issues": records_with_issues,
        "niche_distribution": dict(niche_counts),
        "unique_niches": unique_niches,
        "follower_tier_distribution": dict(tier_counts),
        "engagement_rate_correlations": correlations,
        "potential_leakage_features": leakage_features,
    }
    # write report
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print("Audit report written to", REPORT_PATH)

if __name__ == "__main__":
    main()
