from typing import Dict, Any, List


def generate_recommendation_explanation(
    creator: Dict[str, Any],
    niche_score: float,
    audience_score: float,
    engagement_score: float,
    budget_score: float,
    location_score: float,
    weights: Dict[str, float],
    all_strengths: List[str],
    all_limitations: List[str],
    rank: int,
    confidence_penalty: float = 0.0,
    price_is_estimated: bool = False,
    collab_bonus: float = 0.0
) -> Dict[str, Any]:
    """
    Constructs explainable AI breakdown (Match Autopsy) for an influencer recommendation.
    """
    w_niche = weights.get("niche_weight", 0.30)
    w_aud = weights.get("audience_weight", 0.25)
    w_eng = weights.get("engagement_weight", 0.20)
    w_bud = weights.get("budget_weight", 0.15)
    w_loc = weights.get("location_weight", 0.10)

    contrib_niche = round(niche_score * w_niche, 2)
    contrib_aud = round(audience_score * w_aud, 2)
    contrib_eng = round(engagement_score * w_eng, 2)
    contrib_bud = round(budget_score * w_bud, 2)
    contrib_loc = round(location_score * w_loc, 2)

    contributions = {
        "niche_contribution": contrib_niche,
        "audience_contribution": contrib_aud,
        "engagement_contribution": contrib_eng,
        "budget_contribution": contrib_bud,
        "location_contribution": contrib_loc
    }
    if collab_bonus > 0:
        contributions["brand_collab_bonus"] = round(collab_bonus, 2)
    if confidence_penalty > 0:
        contributions["data_completeness_penalty"] = round(-confidence_penalty, 2)

    factors = [
        ("Niche Similarity", contrib_niche, niche_score),
        ("Audience Demographic Fit", contrib_aud, audience_score),
        ("Organic Engagement Quality", contrib_eng, engagement_score),
        ("Budget Compatibility", contrib_bud, budget_score),
        ("Geographic Proximity", contrib_loc, location_score)
    ]
    sorted_factors = sorted(factors, key=lambda x: x[1], reverse=True)

    primary_drivers = [
        f"{f[0]} contributed +{f[1]:.1f} pts ({f[2]:.1f}/100)"
        for f in sorted_factors[:2]
    ]

    score_penalties = [
        f"{f[0]} constrained overall score (Only {f[2]:.1f}/100)"
        for f in sorted_factors if f[2] < 60.0
    ]
    if confidence_penalty > 0:
        score_penalties.append(
            f"Incomplete profile / lower evidence confidence reduced score by -{confidence_penalty:.1f} pts"
        )
    if price_is_estimated:
        score_penalties.append("Collaboration price is estimated rather than a verified rate card")
    if not score_penalties:
        score_penalties.append("Balanced multi-factor alignment across all evaluated dimensions")

    missing = creator.get("missing_fields", [])
    missing_summary = f"Missing {len(missing)} fields: {', '.join(missing)}" if missing else "Complete profile evidence"

    # Counterfactual what-if analysis grounded in weakest dimension or missing info
    lowest_factor = sorted(factors, key=lambda x: x[2])[0]
    if missing:
        what_if = (
            f"Verifying missing profile fields ({', '.join(missing[:3])}) would remove the "
            f"-{confidence_penalty:.1f} pt uncertainty penalty and unlock higher ranking confidence."
        )
    elif "Budget" in lowest_factor[0]:
        what_if = "Increasing marketing budget by 15% would elevate this creator's budget fit and overall rank."
    elif "Location" in lowest_factor[0]:
        what_if = "Expanding geographic scope from city-level to Pan-India would raise geographic alignment."
    elif "Audience" in lowest_factor[0]:
        what_if = "Closer demographic and target-interest alignment could raise audience contribution noticeably."
    elif "Niche" in lowest_factor[0]:
        what_if = "Stronger keyword and category alignment in recent posts would boost niche relevance."
    else:
        what_if = "Higher organic engagement consistency relative to tier benchmarks would improve ranking position."

    return {
        "niche_score": round(niche_score, 1),
        "audience_score": round(audience_score, 1),
        "engagement_score": round(engagement_score, 1),
        "budget_score": round(budget_score, 1),
        "location_score": round(location_score, 1),
        "weighted_contributions": contributions,
        "primary_drivers": primary_drivers,
        "score_penalties": score_penalties,
        "missing_information_summary": missing_summary,
        "price_is_estimated": price_is_estimated,
        "confidence_penalty": round(confidence_penalty, 2),
        "counterfactual_insight": what_if,
        "rank_position": rank
    }


def compare_two_influencers(
    inf_a: Dict[str, Any],
    eval_a: Dict[str, Any],
    inf_b: Dict[str, Any],
    eval_b: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Performs head-to-head comparison explaining why Creator A scored higher/lower than Creator B.
    """
    score_a = eval_a["match_score"]
    score_b = eval_b["match_score"]

    diff = round(score_a - score_b, 1)
    if diff > 0:
        winner = inf_a["instagram_handle"]
        loser = inf_b["instagram_handle"]
        margin = f"{winner} ranked higher by +{abs(diff)} points"
    elif diff < 0:
        winner = inf_b["instagram_handle"]
        loser = inf_a["instagram_handle"]
        margin = f"{winner} ranked higher by +{abs(diff)} points"
    else:
        winner = "Tied"
        loser = "Tied"
        margin = "Identical match score"

    component_deltas = {
        "niche_diff": round(eval_a["niche_score"] - eval_b["niche_score"], 1),
        "audience_diff": round(eval_a["audience_score"] - eval_b["audience_score"], 1),
        "engagement_diff": round(eval_a["engagement_score"] - eval_b["engagement_score"], 1),
        "budget_diff": round(eval_a["budget_score"] - eval_b["budget_score"], 1),
        "location_diff": round(eval_a["location_score"] - eval_b["location_score"], 1)
    }

    key_reasons = []
    if component_deltas["niche_diff"] > 5.0:
        key_reasons.append(f"{inf_a['instagram_handle']} has stronger semantic product & niche relevance (+{component_deltas['niche_diff']})")
    elif component_deltas["niche_diff"] < -5.0:
        key_reasons.append(f"{inf_b['instagram_handle']} has superior niche alignment (+{abs(component_deltas['niche_diff'])})")

    if component_deltas["engagement_diff"] > 5.0:
        key_reasons.append(f"{inf_a['instagram_handle']} exhibits healthier organic engagement (+{component_deltas['engagement_diff']})")
    elif component_deltas["engagement_diff"] < -5.0:
        key_reasons.append(f"{inf_b['instagram_handle']} demonstrates better engagement quality (+{abs(component_deltas['engagement_diff'])})")

    if component_deltas["budget_diff"] > 5.0:
        key_reasons.append(f"{inf_a['instagram_handle']} offers significantly better budget ROI (+{component_deltas['budget_diff']})")
    elif component_deltas["budget_diff"] < -5.0:
        key_reasons.append(f"{inf_b['instagram_handle']} is more affordable for the campaign budget (+{abs(component_deltas['budget_diff'])})")

    if component_deltas["audience_diff"] > 5.0:
        key_reasons.append(f"{inf_a['instagram_handle']} has closer audience demographic & interest fit (+{component_deltas['audience_diff']})")
    elif component_deltas["audience_diff"] < -5.0:
        key_reasons.append(f"{inf_b['instagram_handle']} has closer audience demographic & interest fit (+{abs(component_deltas['audience_diff'])})")

    if component_deltas["location_diff"] > 5.0:
        key_reasons.append(f"{inf_a['instagram_handle']} has stronger geographic alignment (+{component_deltas['location_diff']})")
    elif component_deltas["location_diff"] < -5.0:
        key_reasons.append(f"{inf_b['instagram_handle']} has stronger geographic alignment (+{abs(component_deltas['location_diff'])})")

    return {
        "influencer_a": {
            "handle": inf_a["instagram_handle"],
            "tier": inf_a.get("follower_tier"),
            "match_score": score_a,
            "cost": eval_a.get("estimated_collaboration_cost", eval_a.get("estimated_cost"))
        },
        "influencer_b": {
            "handle": inf_b["instagram_handle"],
            "tier": inf_b.get("follower_tier"),
            "match_score": score_b,
            "cost": eval_b.get("estimated_collaboration_cost", eval_b.get("estimated_cost"))
        },
        "comparison_verdict": margin,
        "component_differences": component_deltas,
        "differentiating_factors": key_reasons if key_reasons else ["Close competitive alignment across all parameters"]
    }
