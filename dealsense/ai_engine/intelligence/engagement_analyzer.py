from typing import Dict, Any, Tuple, List, Optional


# Standard industry engagement rate benchmarks per follower tier:
# Nano (1k-10k): ~4.5%
# Micro (10k-100k): ~3.0%
# Macro (100k-1M): ~1.8%
# Mega (>1M): ~1.1%
TIER_BENCHMARKS = {
    "nano": 4.5,
    "micro": 3.0,
    "macro": 1.8,
    "mega": 1.1
}


def calculate_engagement_rate(likes: Optional[int], comments: Optional[int], followers: int) -> Optional[float]:
    """
    Calculates the standard Instagram engagement rate percentage.
    
    Formula:
        ER = ((Average Likes + Average Comments) / Total Followers) * 100
        
    Denominator Used:
        Total Followers count (Total followers of the creator profile).
        This measures the percentage of total audience actively interacting with content.
    """
    if followers <= 0 or likes is None or comments is None:
        return None
    return round(((likes + comments) / followers) * 100.0, 2)


def analyze_engagement_health(influencer: Dict[str, Any]) -> Dict[str, Any]:
    """
    Evaluates engagement quality, authenticity, and audience responsiveness.
    
    Important Rule:
    Does NOT automatically label an influencer as fake based only on a low ER.
    A low ER can stem from passive audiences, algorithmic distribution changes,
    or broad reach in macro tiers.
    Also prevents missing engagement data from receiving near-perfect scores.
    """
    tier = influencer.get("follower_tier", "micro")
    benchmark = TIER_BENCHMARKS.get(tier, 3.0)
    
    raw_er = influencer.get("engagement_rate")
    raw_reported_er = influencer.get("reported_engagement_rate")
    raw_fake_pct = influencer.get("fake_followers_pct")
    fake_pct = float(raw_fake_pct or 0.0)
    likes = influencer.get("average_likes")
    comments = influencer.get("average_comments")
    followers = int(influencer.get("followers", 0) or 0)

    strengths = []
    limitations = []
    anomaly_flags = []
    missing_core_metrics = 0
    missing_optional_metrics = 0

    computed_er = calculate_engagement_rate(likes, comments, followers)
    reported_er = (
        float(raw_reported_er)
        if raw_reported_er is not None and not isinstance(raw_reported_er, bool)
        else (
            float(raw_er)
            if raw_er is not None and not isinstance(raw_er, bool)
            else None
        )
    )
    er = computed_er if computed_er is not None else reported_er
    if er is None:
        missing_core_metrics += 1

    if likes is None or comments is None:
        missing_core_metrics += 1
        limitations.append("Average likes or comments missing; engagement verification incomplete")

    # 1. Base engagement score calculation using authoritative ER
    if er is None:
        base_score = 40.0
        limitations.append("Engagement rate not recorded; conservative baseline applied")
    else:
        er = round(float(er), 2)
        ratio = er / benchmark
        if ratio >= 1.5:
            base_score = 85.0 + min(15.0, (ratio - 1.5) * 10.0)
            strengths.append(f"High engagement rate ({er}%) exceeds {tier} industry average ({benchmark}%)")
        elif ratio >= 1.0:
            base_score = 70.0 + (ratio - 1.0) * 30.0
            strengths.append(f"Healthy engagement rate ({er}%) aligns with {tier} standards")
        elif ratio >= 0.6:
            base_score = 52.0 + (ratio - 0.6) * 45.0
            limitations.append(f"Moderate engagement rate ({er}% vs {benchmark}% benchmark)")
        else:
            # Low ER: penalize score gracefully without making false accusations of fraud
            base_score = max(20.0, ratio * 80.0)
            limitations.append(f"Subdued engagement rate ({er}%); indicates passive audience or broad content reach")

        if computed_er is not None and reported_er is not None and reported_er > 0:
            rel_diff = abs(reported_er - computed_er) / max(reported_er, 0.01)
            if rel_diff > 0.15:
                anomaly_flags.append(
                    f"Reported ER ({round(reported_er, 2)}%) differs from calculated ER ({computed_er}%)"
                )
                limitations.append("Reported vs. calculated engagement rate difference noted (calculated ER used)")

    # 2. Fake followers / non-organic audience analysis (Evaluated independently of ER)
    if raw_fake_pct is None:
        missing_optional_metrics += 1
        limitations.append("Estimated non-organic follower percentage unavailable (optional telemetry)")
    elif fake_pct > 25.0:
        base_score -= 20.0
        anomaly_flags.append(f"Elevated non-organic follower estimate ({round(fake_pct, 2)}%); review audience reach quality")
        limitations.append(f"Elevated non-organic followers ({round(fake_pct, 2)}%)")
    elif fake_pct > 12.0:
        base_score -= 8.0
        anomaly_flags.append(f"Moderate non-organic follower indicator ({round(fake_pct, 2)}%)")
        limitations.append(f"Moderate non-organic follower estimate ({round(fake_pct, 2)}%)")
    elif 0.0 <= fake_pct <= 4.0 and likes is not None and comments is not None:
        base_score += 5.0
        strengths.append(f"High audience authenticity (only {round(fake_pct, 2)}% estimated non-organic followers)")

    # 3. Comment-to-like conversation ratio (neutral manual-review thresholds; avoid double penalty on low-sample feeds)
    if likes and comments and likes > 0:
        comment_ratio = comments / likes
        if 0.015 <= comment_ratio <= 0.12:
            base_score += 5.0
            strengths.append("Balanced comment-to-like ratio confirms active community conversation")
        elif comment_ratio < 0.0005:
            base_score -= 4.0
            anomaly_flags.append("Very low comment volume relative to likes (< 0.0005); metrics warranting manual review")
            limitations.append("Very low comment-to-like ratio")

    # Prevent profiles with missing core metrics or missing optional audit telemetry from reaching 100
    if missing_core_metrics >= 2:
        max_cap = 65.0
    elif missing_core_metrics == 1:
        max_cap = 82.0
    elif missing_optional_metrics > 0:
        max_cap = 88.0
    else:
        max_cap = 100.0
    final_score = round(max(10.0, min(max_cap, base_score)), 2)

    if final_score >= 80.0:
        status = "Exceptional Organic Quality"
    elif final_score >= 65.0:
        status = "Healthy Engagement"
    elif final_score >= 50.0:
        status = "Average Engagement"
    else:
        status = "Subdued Engagement / Attention Needed"

    return {
        "engagement_score": final_score,
        "engagement_status": status,
        "calculated_er": computed_er if computed_er is not None else er,
        "tier_benchmark_er": benchmark,
        "strengths": strengths,
        "limitations": limitations,
        "anomaly_flags": anomaly_flags,
        "formula_documentation": "ER = ((Average Likes + Average Comments) / Total Followers) * 100"
    }
