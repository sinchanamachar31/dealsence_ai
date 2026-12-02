# validate_dataset.py
"""Dataset validation script for DealSense AI (Phase 9 updated).

Generates `datasets/validation_report.json` validating:
- Total record count (expected 1,200 simulated records)
- Duplicate influencer IDs or Instagram handles
- Required fields including `estimated_collaboration_price`, `price_is_estimated`, `data_source_type`
- Absence of deprecated dummy `collaboration_price == 0`
- Coverage across all 10 influencer niches and 4 follower tiers
- Engagement-rate consistency against ((average_likes + average_comments) / followers) * 100
- Consistency between canonical `ai_engine/datasets/processed/unified_influencers.json`
  and synchronized mirror `data/processed/unified_influencers.json`
"""

import json
import pathlib
from collections import Counter
from typing import Any, Dict, List

ROOT = pathlib.Path(__file__).resolve().parents[1]
CANONICAL_PATH = ROOT / "ai_engine" / "datasets" / "processed" / "unified_influencers.json"
LEGACY_MIRROR_PATH = ROOT / "data" / "processed" / "unified_influencers.json"
NONEXISTENT_COPY_PATH = ROOT / "datasets" / "processed" / "unified_influencers.json"
OUT_REPORT_PATH = ROOT / "datasets" / "validation_report.json"


def load_dataset(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def is_missing(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def validate_record(rec: Dict[str, Any]) -> List[str]:
    issues = []
    required = [
        "influencer_id",
        "instagram_handle",
        "name",
        "platform",
        "content_niche",
        "followers",
        "follower_tier",
        "engagement_rate",
        "estimated_collaboration_price",
        "data_source_type",
    ]
    for f in required:
        if f not in rec or is_missing(rec[f]):
            issues.append(f"missing_{f}")

    if rec.get("data_source_type") != "SYNTHETIC":
        issues.append("invalid_data_source_type")

    if not isinstance(rec.get("price_is_estimated"), bool):
        issues.append("invalid_price_is_estimated_flag")

    if "collaboration_price" in rec:
        issues.append("legacy_collaboration_price_present")

    if "follower_tier" in rec and rec["follower_tier"] not in {"nano", "micro", "macro", "mega"}:
        issues.append("invalid_follower_tier")

    if "followers" in rec:
        fol = rec["followers"]
        if isinstance(fol, bool) or not isinstance(fol, (int, float)) or fol <= 0:
            issues.append("invalid_followers")

    if "engagement_rate" in rec:
        er = rec["engagement_rate"]
        if isinstance(er, bool) or not isinstance(er, (int, float)) or not (0 <= er <= 100):
            issues.append("invalid_engagement_rate")

    if "estimated_collaboration_price" in rec:
        price = rec["estimated_collaboration_price"]
        if isinstance(price, bool) or not isinstance(price, (int, float)) or price <= 0:
            issues.append("invalid_estimated_collaboration_price")

    likes = rec.get("average_likes")
    comments = rec.get("average_comments")
    followers = rec.get("followers", 0)
    er = rec.get("engagement_rate")
    if (
        likes is not None
        and comments is not None
        and isinstance(followers, (int, float))
        and followers > 0
        and isinstance(er, (int, float))
    ):
        calc_er = round(((likes + comments) / followers) * 100.0, 2)
        if abs(calc_er - er) / max(calc_er, 0.01) > 0.05:
            issues.append("engagement_rate_divergence_gt5pct")

    return issues


def check_dataset_copy_consistency(
    canonical_path: pathlib.Path = CANONICAL_PATH,
    mirror_path: pathlib.Path = LEGACY_MIRROR_PATH,
) -> Dict[str, Any]:
    canonical_exists = canonical_path.exists()
    mirror_exists = mirror_path.exists()
    in_sync = False
    if canonical_exists and mirror_exists:
        in_sync = load_dataset(str(canonical_path)) == load_dataset(str(mirror_path))
    return {
        "canonical_exists": canonical_exists,
        "legacy_mirror_exists": mirror_exists,
        "datasets_processed_copy_exists": NONEXISTENT_COPY_PATH.exists(),
        "canonical_and_legacy_mirror_in_sync": in_sync,
    }


def main() -> Dict[str, Any]:
    data = load_dataset(str(CANONICAL_PATH))
    total = len(data)
    id_counts = Counter(rec.get("influencer_id") for rec in data)
    handle_counts = Counter(rec.get("instagram_handle") for rec in data)
    dup_ids = [i for i, c in id_counts.items() if c > 1]
    dup_handles = [h for h, c in handle_counts.items() if c > 1]

    records_with_issues: Dict[int, List[str]] = {}
    estimated_true = 0
    estimated_false = 0
    legacy_zero_collab = 0
    er_rel_gt5_count = 0
    source_counts: Counter = Counter()
    null_optional_counts = {
        "audience_age": 0,
        "audience_gender_distribution": 0,
        "average_views": 0,
        "audience_location": 0,
        "average_likes": 0,
        "average_comments": 0,
    }

    for idx, rec in enumerate(data):
        issues = validate_record(rec)
        if issues:
            records_with_issues[idx] = issues
            if "engagement_rate_divergence_gt5pct" in issues:
                er_rel_gt5_count += 1
        if rec.get("price_is_estimated") is True:
            estimated_true += 1
        elif rec.get("price_is_estimated") is False:
            estimated_false += 1
        if rec.get("collaboration_price") == 0:
            legacy_zero_collab += 1
        source_counts[rec.get("data_source_type")] += 1
        for k in null_optional_counts:
            if rec.get(k) is None:
                null_optional_counts[k] += 1

    niche_counts = Counter(rec.get("content_niche", "UNKNOWN") for rec in data)
    tier_counts = Counter(rec.get("follower_tier", "UNKNOWN") for rec in data)
    sync_status = check_dataset_copy_consistency()

    report = {
        "total_records": total,
        "duplicate_influencer_ids": dup_ids,
        "duplicate_instagram_handles": dup_handles,
        "records_with_issues_count": len(records_with_issues),
        "records_with_issues": records_with_issues,
        "data_source_type_distribution": dict(source_counts),
        "price_is_estimated_true_count": estimated_true,
        "price_is_estimated_false_count": estimated_false,
        "legacy_collaboration_price_zero_warnings": legacy_zero_collab,
        "er_relative_divergence_gt5pct_count": er_rel_gt5_count,
        "optional_missing_field_counts": null_optional_counts,
        "niche_distribution": dict(niche_counts),
        "tier_distribution": dict(tier_counts),
        "unique_niches": len(niche_counts),
        "dataset_synchronization": sync_status,
    }

    OUT_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print("Validation report written to", OUT_REPORT_PATH)
    return report


if __name__ == "__main__":
    main()
