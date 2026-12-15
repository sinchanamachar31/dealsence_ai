"""Non-persistent analytical views for the simulated creator source."""
from math import isfinite, fsum


def distribution(raw):
    result = dict(original=raw, original_total=None, status="missing", normalized=None, method=None)
    if not raw:
        return result
    result["status"] = "invalid"
    if not isinstance(raw, dict) or not all(type(x) in (int, float) and isfinite(x) and x >= 0
                                            for x in raw.values()):
        return result
    total = fsum(raw.values())
    result["original_total"] = total
    if total > 0:
        valid = abs(total - 100) < 1e-8
        result.update(status="valid" if valid else "normalized",
                      normalized=dict(raw) if valid else {k: v / total * 100 for k, v in raw.items()},
                      method="identity" if valid else "share_of_original_total")
    return result


def engagement(ratio, followers, posts, observed_at):
    # Observation time is the read time, never a claim about when a counter changed.
    metrics = dict(stored_ratio=ratio, display_percent=round(ratio * 100, 6) if ratio is not None else None,
                   follower_percent=None, view_interaction_ratio=None)
    if posts and all(p.likes is not None and p.comments_count is not None for p in posts):
        likes = sum(p.likes for p in posts)
        comments = sum(p.comments_count for p in posts)
        if followers and followers > 0:
            metrics["follower_percent"] = round((round(likes/len(posts)) + round(comments/len(posts))) /
                                                followers * 100, 2)
        if all(p.views is not None for p in posts):
            views = sum(p.views for p in posts)
            if views > 0:
                metrics["view_interaction_ratio"] = (likes + comments) / views
    missing = [k for k, v in metrics.items() if v is None]
    return dict(**metrics, formula_version="sim-v1", source="sim_creators+sim_content",
                observed_at=observed_at, missing=missing, status="partial" if missing else "complete")
