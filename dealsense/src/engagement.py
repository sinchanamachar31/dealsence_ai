from typing import Dict, Any, Tuple, List


TIER_BENCHMARKS = {
    "nano": 4.5,
    "micro": 3.0,
    "macro": 1.8,
    "mega": 1.1
}


def analyze_engagement_quality(influencer: Dict[str, Any]) -> Tuple[float, str, List[str], List[str]]:
    """
    Evaluates organic engagement quality, audience responsiveness, and authenticity.
    Returns:
        (engagement_score [0-100], status, strengths, limitations)
    """
    tier = influencer.get("follower_tier", "micro")
    benchmark_er = TIER_BENCHMARKS.get(tier, 3.0)
    
    er = influencer.get("engagement_rate")
    fake_pct = influencer.get("fake_followers_pct", 0.0) or 0.0
    likes = influencer.get("average_likes")
    comments = influencer.get("average_comments")

    strengths = []
    limitations = []

    # 1. Base score derived from ER relative to tier benchmark
    if er is None:
        # Missing ER: neutral penalty, do not treat as 100% or 0%
        base_score = 45.0
        limitations.append("Engagement rate missing from source data; assigned conservative baseline")
    else:
        ratio = er / benchmark_er
        if ratio >= 1.5:
            base_score = 85.0 + min(15.0, (ratio - 1.5) * 10.0)
            strengths.append(f"Outstanding engagement rate ({er}%) exceeds {tier} benchmark ({benchmark_er}%)")
        elif ratio >= 1.0:
            base_score = 70.0 + (ratio - 1.0) * 30.0
            strengths.append(f"Healthy engagement rate ({er}%) above industry average for {tier} creator")
        elif ratio >= 0.6:
            base_score = 50.0 + (ratio - 0.6) * 50.0
            limitations.append(f"Engagement rate ({er}%) slightly below average ({benchmark_er}%)")
        else:
            base_score = max(20.0, ratio * 75.0)
            limitations.append(f"Low engagement ({er}%) indicates potential audience fatigue or passive followers")

    # 2. Fake followers deduction
    if fake_pct > 20.0:
        base_score -= 25.0
        limitations.append(f"Elevated fake/bot followers ({fake_pct}%); dilutes real reach")
    elif fake_pct > 10.0:
        base_score -= 10.0
        limitations.append(f"Moderate bot presence ({fake_pct}%)")
    elif fake_pct <= 4.0 and fake_pct > 0:
        base_score += 5.0
        strengths.append(f"High audience authenticity (only {fake_pct}% non-organic followers)")

    # 3. Comment-to-like ratio check (organic health indicator)
    if likes and comments and likes > 0:
        comment_ratio = comments / likes
        if 0.015 <= comment_ratio <= 0.12:
            base_score += 5.0
            strengths.append("Balanced like-to-comment ratio indicates genuine community conversation")
        elif comment_ratio < 0.005:
            base_score -= 10.0
            limitations.append("Disproportionately low comments compared to likes (potential pod engagement)")
    elif likes is None or comments is None:
        limitations.append("Missing detailed like/comment distributions")

    final_score = round(max(10.0, min(100.0, base_score)), 2)

    if final_score >= 80.0:
        status = "Exceptional Organic Quality"
    elif final_score >= 65.0:
        status = "Healthy Engagement"
    elif final_score >= 50.0:
        status = "Average Engagement"
    else:
        status = "High Engagement Risk"

    return final_score, status, strengths, limitations
