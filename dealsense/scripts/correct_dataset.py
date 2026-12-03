# correct_dataset.py
"""Phase 9 Dataset Integrity Correction for DealSense AI.

Applies deterministic, backup-safe quality corrections to the existing 1,200
simulated influencer records without altering dataset size, IDs, handles, or
generating synthetic campaign outcome labels:

1. Engagement rate:
   Uses ER = ((average_likes + average_comments) / followers) * 100 rounded to
   2 decimal places. Recalculates only when source fields are valid (non-null
   likes/comments >= 0 and followers > 0) and relative divergence exceeds 5%.
2. Dataset source identification:
   Sets `data_source_type = "SYNTHETIC"` on all simulated records (never "REAL").
3. Price field consistency:
   Removes the erroneous `collaboration_price: 0` field injected by legacy
   `fix_missing_fields.py`, preserves `estimated_collaboration_price`, and
   sets explicit boolean `price_is_estimated` (`True` or `False`).
4. Synchronizes the canonical `ai_engine/datasets/processed/unified_influencers.json`
   and legacy mirror `data/processed/unified_influencers.json`.
"""

import json
import pathlib
import shutil
from typing import Any, Dict, List, Optional, Tuple

ROOT = pathlib.Path(__file__).resolve().parents[1]
CANONICAL_PATH = ROOT / "ai_engine" / "datasets" / "processed" / "unified_influencers.json"
LEGACY_MIRROR_PATH = ROOT / "data" / "processed" / "unified_influencers.json"


def calculate_safe_engagement_rate(
    likes: Optional[Any],
    comments: Optional[Any],
    followers: Optional[Any],
) -> Optional[float]:
    """Safely computes ((average_likes + average_comments) / followers) * 100 rounded to 2 decimals.

    Returns None if any required source field is missing, non-numeric, negative,
    or if followers <= 0.
    """
    if likes is None or comments is None or followers is None:
        return None
    if isinstance(likes, bool) or isinstance(comments, bool) or isinstance(followers, bool):
        return None
    try:
        likes_val = float(likes)
        comments_val = float(comments)
        followers_val = float(followers)
    except (TypeError, ValueError):
        return None
    if followers_val <= 0 or likes_val < 0 or comments_val < 0:
        return None
    return round(((likes_val + comments_val) / followers_val) * 100.0, 2)


def compute_synthetic_price(followers: float, engagement_rate: float) -> float:
    """Deterministic fallback estimate when estimated_collaboration_price is null."""
    return round(followers * 0.5 + engagement_rate * 100, 2)


def apply_dataset_integrity_corrections(
    records: List[Dict[str, Any]],
    relative_er_threshold: float = 0.05,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Applies Phase 9 integrity fixes in-memory and returns (corrected_records, stats)."""
    stats = {
        "total_records": len(records),
        "er_corrected_count": 0,
        "er_skipped_invalid_source": 0,
        "source_marker_added_or_fixed": 0,
        "removed_legacy_zero_collab_price": 0,
        "price_filled_count": 0,
        "price_is_estimated_true_count": 0,
        "price_is_estimated_false_count": 0,
    }

    corrected: List[Dict[str, Any]] = []
    for orig in records:
        rec = dict(orig)

        # 1. Price field consistency
        if "collaboration_price" in rec:
            rec.pop("collaboration_price", None)
            stats["removed_legacy_zero_collab_price"] += 1

        if rec.get("estimated_collaboration_price") is None:
            fol = float(rec.get("followers") or 0)
            er_val = float(rec.get("engagement_rate") or 0.0)
            rec["estimated_collaboration_price"] = compute_synthetic_price(fol, er_val)
            rec["price_is_estimated"] = True
            stats["price_filled_count"] += 1
        else:
            rec["price_is_estimated"] = bool(rec.get("price_is_estimated") is True)

        if rec["price_is_estimated"]:
            stats["price_is_estimated_true_count"] += 1
        else:
            stats["price_is_estimated_false_count"] += 1

        # 2. Engagement-rate correction when source metrics are valid & divergence > 5%
        calc_er = calculate_safe_engagement_rate(
            rec.get("average_likes"),
            rec.get("average_comments"),
            rec.get("followers"),
        )
        if calc_er is None:
            stats["er_skipped_invalid_source"] += 1
        else:
            reported_er = rec.get("engagement_rate")
            if isinstance(reported_er, (int, float)) and not isinstance(reported_er, bool):
                rel_diff = abs(calc_er - float(reported_er)) / max(calc_er, 0.01)
                if rel_diff > relative_er_threshold:
                    rec["engagement_rate"] = calc_er
                    stats["er_corrected_count"] += 1
            elif reported_er is None:
                rec["engagement_rate"] = calc_er
                stats["er_corrected_count"] += 1

        # 3. Explicit synthetic source marker (never mark simulated records as REAL)
        if rec.get("data_source_type") != "SYNTHETIC":
            rec["data_source_type"] = "SYNTHETIC"
            stats["source_marker_added_or_fixed"] += 1

        corrected.append(rec)

    return corrected, stats


def main() -> Dict[str, int]:
    if not CANONICAL_PATH.exists():
        raise FileNotFoundError(f"Canonical dataset not found: {CANONICAL_PATH}")

    backup_dir = CANONICAL_PATH.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_canonical = backup_dir / "unified_influencers_phase9_latest_backup.json"
    shutil.copy2(CANONICAL_PATH, backup_canonical)

    if LEGACY_MIRROR_PATH.exists():
        legacy_backup_dir = LEGACY_MIRROR_PATH.parent / "backups"
        legacy_backup_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(LEGACY_MIRROR_PATH, legacy_backup_dir / "unified_influencers_phase9_latest_backup.json")

    with open(CANONICAL_PATH, "r", encoding="utf-8") as f:
        records = json.load(f)

    corrected, stats = apply_dataset_integrity_corrections(records)

    with open(CANONICAL_PATH, "w", encoding="utf-8") as f:
        json.dump(corrected, f, indent=2, ensure_ascii=False)

    # Synchronize legacy mirror copy used by src/engine.py and tests/test_engine.py
    LEGACY_MIRROR_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LEGACY_MIRROR_PATH, "w", encoding="utf-8") as f:
        json.dump(corrected, f, indent=2, ensure_ascii=False)

    print("Phase 9 correction stats:", json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    main()
