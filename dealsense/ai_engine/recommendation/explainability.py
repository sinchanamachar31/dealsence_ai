from typing import Dict, Any, List, Optional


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
    collab_bonus: float = 0.0,
    trust_risk_penalty: float = 0.0,
    tier_guidance_bonus: float = 0.0,
    trust_risk_reason: Optional[str] = None,
    raw_match_score: Optional[float] = None,
    score_cap: Optional[float] = None,
    semantic_similarity: Optional[float] = None,
    tfidf_similarity: Optional[float] = None,
    matching_mode: str = "TF-IDF + category/topic rules",
    tier_compatibility_note: str = "",
    campaign_goal: str = "",
    matched_product_keywords: Optional[List[str]] = None,
    audience_fit: Optional[Dict[str, Any]] = None,
    budget_fit: Optional[Dict[str, Any]] = None,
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
    if tier_guidance_bonus > 0:
        contributions["tier_guidance_bonus"] = round(tier_guidance_bonus, 2)
    if confidence_penalty > 0:
        contributions["data_completeness_penalty"] = round(-confidence_penalty, 2)
    if trust_risk_penalty > 0:
        contributions["trust_risk_penalty"] = round(-trust_risk_penalty, 2)
    if raw_match_score is not None and score_cap is not None and raw_match_score > score_cap:
        contributions["score_cap_adjustment"] = round(score_cap - raw_match_score, 2)
    elif raw_match_score is not None and raw_match_score < 15.0:
        contributions["score_floor_adjustment"] = round(15.0 - raw_match_score, 2)

    factors = [
        ("Niche Similarity", contrib_niche, niche_score),
        ("Audience Demographic Fit", contrib_aud, audience_score),
        ("Organic Engagement Quality", contrib_eng, engagement_score),
        ("Budget Compatibility", contrib_bud, budget_score),
        ("Geographic Proximity", contrib_loc, location_score)
    ]
    if audience_fit is not None:
        if audience_fit["demographics_and_interests_score"] is None:
            factors = [factor for factor in factors if factor[0] != "Audience Demographic Fit"]
        if audience_fit["location_score"] is None:
            factors = [factor for factor in factors if factor[0] != "Geographic Proximity"]
    if budget_fit is not None and budget_fit["score"] is None:
        factors = [factor for factor in factors if factor[0] != "Budget Compatibility"]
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
    if trust_risk_penalty > 0:
        reason = trust_risk_reason or "Trust Radar review signals"
        score_penalties.append(
            f"{reason.capitalize()} triggered a Trust Radar caution and reduced score by -{trust_risk_penalty:.1f} pts"
        )
    if raw_match_score is not None and score_cap is not None and raw_match_score > score_cap:
        score_penalties.append(
            f"Score ceiling ({score_cap:.1f}) reduced the pre-cap score by -{raw_match_score - score_cap:.1f} pts"
        )
    elif raw_match_score is not None and raw_match_score < 15.0:
        score_penalties.append(
            f"Minimum score floor (15.0) raised the pre-floor score by +{15.0 - raw_match_score:.1f} pts"
        )
    if price_is_estimated:
        score_penalties.append("Collaboration price is estimated rather than a verified rate card")
    if not score_penalties:
        score_penalties.append("Balanced multi-factor alignment across all evaluated dimensions")

    from ai_engine.preprocessing.influencer_preprocessing import split_missing_fields

    missing = creator.get("missing_fields", [])
    missing_core, missing_opt = split_missing_fields(missing)
    if missing_core and missing_opt:
        missing_summary = (
            f"Missing {len(missing_core)} core fields ({', '.join(missing_core)}) "
            f"and {len(missing_opt)} optional telemetry fields ({', '.join(missing_opt)})"
        )
    elif missing_core:
        missing_summary = f"Missing {len(missing_core)} core fields: {', '.join(missing_core)}"
    elif missing_opt:
        missing_summary = f"Complete core profile; missing {len(missing_opt)} optional telemetry fields: {', '.join(missing_opt)}"
    else:
        missing_summary = "Complete profile evidence"

    # Counterfactual what-if analysis grounded in weakest dimension or missing info
    lowest_factor = sorted(factors, key=lambda x: x[2])[0]
    if missing_core and confidence_penalty > 0:
        what_if = (
            f"Verifying missing core profile fields ({', '.join(missing_core[:3])}) would remove the "
            f"-{confidence_penalty:.1f} pt uncertainty penalty and unlock higher ranking confidence."
        )
    elif missing_opt and price_is_estimated:
        what_if = (
            f"Supplying optional telemetry ({', '.join(missing_opt[:3])}) or a verified rate card "
            "would raise profile verification confidence."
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
        "trust_risk_penalty": round(trust_risk_penalty, 2),
        "tier_guidance_bonus": round(tier_guidance_bonus, 2),
        "matching_mode": matching_mode,
        "semantic_similarity": (
            round(semantic_similarity, 4) if semantic_similarity is not None else None
        ),
        "tfidf_similarity": round(tfidf_similarity, 4) if tfidf_similarity is not None else None,
        "tier_compatibility_note": tier_compatibility_note,
        "campaign_goal": campaign_goal,
        "matched_product_keywords": list(matched_product_keywords or ()),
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

    comparable_prices = all((record.get("budget_fit") or {}).get("score") is not None
                            for record in (eval_a, eval_b))
    if comparable_prices and component_deltas["budget_diff"] > 5.0:
        key_reasons.append(f"{inf_a['instagram_handle']} offers stronger budget fit (+{component_deltas['budget_diff']})")
    elif comparable_prices and component_deltas["budget_diff"] < -5.0:
        key_reasons.append(f"{inf_b['instagram_handle']} is more affordable for the campaign budget (+{abs(component_deltas['budget_diff'])})")

    if component_deltas["audience_diff"] > 5.0:
        key_reasons.append(f"{inf_a['instagram_handle']} has closer audience demographic & interest fit (+{component_deltas['audience_diff']})")
    elif component_deltas["audience_diff"] < -5.0:
        key_reasons.append(f"{inf_b['instagram_handle']} has closer audience demographic & interest fit (+{abs(component_deltas['audience_diff'])})")

    if component_deltas["location_diff"] > 5.0:
        key_reasons.append(f"{inf_a['instagram_handle']} has stronger geographic alignment (+{component_deltas['location_diff']})")
    elif component_deltas["location_diff"] < -5.0:
        key_reasons.append(f"{inf_b['instagram_handle']} has stronger geographic alignment (+{abs(component_deltas['location_diff'])})")

    radar_a = eval_a.get("trust_radar") or {}
    radar_b = eval_b.get("trust_radar") or {}
    conf_a = float(radar_a.get("evidence_confidence_score", eval_a.get("evidence_confidence_score", 70.0)))
    conf_b = float(radar_b.get("evidence_confidence_score", eval_b.get("evidence_confidence_score", 70.0)))
    if conf_a - conf_b >= 10.0:
        key_reasons.append(f"{inf_a['instagram_handle']} carries higher evidence confidence ({conf_a:.1f} vs {conf_b:.1f})")
    elif conf_b - conf_a >= 10.0:
        key_reasons.append(f"{inf_b['instagram_handle']} carries higher evidence confidence ({conf_b:.1f} vs {conf_a:.1f})")

    for influencer, result in ((inf_a, eval_a), (inf_b, eval_b)):
        if (result.get("budget_fit") or {}).get("basis") == "quoted":
            key_reasons.append(f"{influencer['instagram_handle']} supplied a quote")

    return {
        "influencer_a": {
            "handle": inf_a["instagram_handle"],
            "tier": inf_a.get("follower_tier"),
            "match_score": score_a,
            "cost": eval_a.get("estimated_collaboration_cost", eval_a.get("estimated_cost")),
            "price_is_estimated": eval_a.get("price_is_estimated"),
            "trust_risk_level": radar_a.get("risk_level"),
        },
        "influencer_b": {
            "handle": inf_b["instagram_handle"],
            "tier": inf_b.get("follower_tier"),
            "match_score": score_b,
            "cost": eval_b.get("estimated_collaboration_cost", eval_b.get("estimated_cost")),
            "price_is_estimated": eval_b.get("price_is_estimated"),
            "trust_risk_level": radar_b.get("risk_level"),
        },
        "comparison_verdict": margin,
        "component_differences": component_deltas,
        "differentiating_factors": key_reasons if key_reasons else ["Close competitive alignment across all parameters"]
    }
