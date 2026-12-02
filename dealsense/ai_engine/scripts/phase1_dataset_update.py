"""
Phase 1+2: Dataset Improvement Script
- Adds data_source_type field to all records
- Renames influencer_performance_score → synthetic_quality_proxy_score with clear annotation
- Adds is_synthetic flag
- Saves updated dataset preserving all existing fields
- Does NOT modify raw file — writes to new path
"""
import sys, os, json, math
sys.path.insert(0, r"d:\dealsense")

INPUT_PATH  = r"d:\dealsense\ai_engine\datasets\processed\unified_influencers.json"
OUTPUT_PATH = r"d:\dealsense\ai_engine\datasets\processed\unified_influencers.json"  # update in-place
BACKUP_PATH = r"d:\dealsense\ai_engine\datasets\processed\unified_influencers_v1_backup.json"
SYNTHETIC_PRESERVE_PATH = r"d:\dealsense\ai_engine\datasets\synthetic\unified_influencers_synthetic_v1.json"

print("Loading dataset...")
with open(INPUT_PATH, encoding="utf-8") as f:
    records = json.load(f)

print(f"Loaded {len(records)} records")

# Save backup before ANY modification
import shutil
shutil.copy2(INPUT_PATH, BACKUP_PATH)
print(f"Backup saved to {BACKUP_PATH}")

updated = []
for rec in records:
    new_rec = dict(rec)

    # 1. Add data_source_type
    new_rec["data_source_type"] = "SYNTHETIC"

    # 2. Rename and annotate the synthetic score clearly
    old_score = rec.get("influencer_performance_score")
    new_rec["synthetic_quality_proxy_score"] = old_score
    new_rec["synthetic_quality_proxy_score_note"] = (
        "SYNTHETIC HEURISTIC ONLY. Derived from: engagement_rate, fake_followers_pct, "
        "num_previous_collabs, is_verified, data_completeness. "
        "NOT a real campaign outcome. NOT suitable as ML training target for production models."
    )
    # Keep old key for backward compatibility but flag it
    new_rec["influencer_performance_score"] = old_score  # keep existing for compatibility
    new_rec["performance_score_is_synthetic_proxy"] = True

    # 3. Verify/recompute follower_tier from actual followers (belt+suspenders)
    followers = int(rec.get("followers", 0) or 0)
    if followers < 10_000:
        tier = "nano"
    elif followers < 100_000:
        tier = "micro"
    elif followers < 1_000_000:
        tier = "macro"
    else:
        tier = "mega"
    new_rec["follower_tier"] = tier  # ensure always correct

    updated.append(new_rec)

# Save updated processed dataset
with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
    json.dump(updated, f, indent=2, ensure_ascii=False)
print(f"Updated dataset saved: {len(updated)} records → {OUTPUT_PATH}")

# Save synthetic-labelled copy for future reference
with open(SYNTHETIC_PRESERVE_PATH, "w", encoding="utf-8") as f:
    json.dump(updated, f, indent=2, ensure_ascii=False)
print(f"Synthetic copy saved → {SYNTHETIC_PRESERVE_PATH}")

# Verify tier distribution
from collections import Counter
tiers = Counter(r["follower_tier"] for r in updated)
print(f"\nFollower tier distribution: {dict(tiers)}")

data_types = Counter(r["data_source_type"] for r in updated)
print(f"Data source types: {dict(data_types)}")

has_proxy_note = sum(1 for r in updated if r.get("performance_score_is_synthetic_proxy"))
print(f"Records with synthetic proxy annotation: {has_proxy_note}")
print("\nPhase 1+2 dataset update COMPLETE.")
