"""Generate deterministic synthetic historical posts for the 1,200 synthetic creators.

Reads `dealsense/ai_engine/datasets/processed/unified_influencers.json` read-only
and outputs `dealsense/ai_engine/datasets/synthetic/synthetic_post_history_v1.json`.
Never modifies `unified_influencers.json` or trained model artifacts.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List

DEFAULT_INPUT_PATH = (
    Path(__file__).resolve().parents[1]
    / "ai_engine"
    / "datasets"
    / "processed"
    / "unified_influencers.json"
)
DEFAULT_OUTPUT_PATH = (
    Path(__file__).resolve().parents[1]
    / "ai_engine"
    / "datasets"
    / "synthetic"
    / "synthetic_post_history_v1.json"
)

NICHE_SPREAD = {
    "Beauty & Skincare": 0.22,
    "Fashion & Lifestyle": 0.26,
    "Fitness & Health": 0.24,
    "Food & Culinary": 0.21,
    "Technology & Gadgets": 0.25,
    "Home & Interior": 0.20,
    "Travel & Adventure": 0.30,
    "Gaming & Esports": 0.29,
    "Finance & Investing": 0.19,
    "Parenting & Family": 0.20,
}

TIER_SPREAD_FACTOR = {
    "nano": 1.15,
    "micro": 1.00,
    "macro": 0.90,
    "mega": 0.80,
}


def generate_synthetic_post_history(
    input_path: Path = DEFAULT_INPUT_PATH,
    output_path: Path = DEFAULT_OUTPUT_PATH,
    seed: int = 42,
    posts_per_creator: int = 10,
) -> Dict[str, Any]:
    """Generate deterministic post-level history aligned with each creator's profile metrics."""
    creators: List[Dict[str, Any]] = json.loads(input_path.read_text(encoding="utf-8"))
    rng = random.Random(seed)
    anchor_end = date(2026, 11, 27)
    posts: List[Dict[str, Any]] = []

    for creator in creators:
        creator_id = str(creator["influencer_id"])
        creator_handle = str(creator["instagram_handle"])
        niche = str(creator.get("content_niche") or "General")
        tier = str(creator.get("follower_tier") or "micro").lower()
        avg_likes = max(0, int(creator.get("average_likes") or 0))
        avg_comments = max(0, int(creator.get("average_comments") or 0))
        raw_views = creator.get("average_views")
        avg_views = max(0, int(raw_views)) if raw_views is not None else None

        base_spread = NICHE_SPREAD.get(niche, 0.23) * TIER_SPREAD_FACTOR.get(tier, 1.0)
        creator_volatility = base_spread * rng.uniform(0.55, 1.45)

        raw_mults = [
            max(0.35, min(2.15, rng.gauss(1.0, creator_volatility)))
            for _ in range(posts_per_creator)
        ]
        # Ensure non-identical post series while normalizing mean near 1.0
        mean_m = sum(raw_mults) / len(raw_mults)
        norm_mults = [m / mean_m for m in raw_mults]
        if len({round(m, 3) for m in norm_mults}) < 3:
            norm_mults = [
                1.0 + (idx - (posts_per_creator - 1) / 2.0) * 0.06
                for idx in range(posts_per_creator)
            ]

        # Build strictly ascending valid ISO dates spaced cleanly
        end_offset = rng.randint(0, 6)
        step_days = [rng.randint(4, 10) for _ in range(posts_per_creator - 1)]
        total_span = sum(step_days)
        start_dt = anchor_end - timedelta(days=end_offset + total_span)
        post_dates: List[date] = [start_dt]
        for delta in step_days:
            post_dates.append(post_dates[-1] + timedelta(days=delta))

        for idx, (mult, p_date) in enumerate(zip(norm_mults, post_dates), start=1):
            like_mult = max(0.30, mult * rng.uniform(0.94, 1.06))
            comm_mult = max(0.25, mult * rng.uniform(0.85, 1.15))

            likes = max(1, int(round(avg_likes * like_mult))) if avg_likes > 0 else 0
            comments = max(0, int(round(avg_comments * comm_mult)))
            if likes == avg_likes and idx % 2 == 0 and avg_likes > 2:
                likes += 1 if idx % 4 == 0 else -1

            if avg_views is not None:
                view_mult = max(0.35, mult * rng.uniform(0.90, 1.12))
                views = max(likes + comments, int(round(avg_views * view_mult)))
            else:
                views = None

            posts.append(
                {
                    "post_id": f"syn_post_{creator_id}_{idx:02d}",
                    "creator_id": creator_id,
                    "creator_handle": creator_handle,
                    "likes": likes,
                    "comments": comments,
                    "views": views,
                    "post_date": p_date.isoformat(),
                    "content_category": niche,
                    "data_source": "synthetic",
                }
            )

    payload = {
        "schema_version": "1.0.0",
        "dataset_id": "synthetic_post_history_v1",
        "data_source": "synthetic",
        "generation_seed": seed,
        "creator_count": len(creators),
        "posts_per_creator": posts_per_creator,
        "total_posts": len(posts),
        "posts": posts,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return {
        "creator_count": len(creators),
        "total_posts": len(posts),
        "output_path": str(output_path),
    }


if __name__ == "__main__":
    summary = generate_synthetic_post_history()
    print(json.dumps(summary))
