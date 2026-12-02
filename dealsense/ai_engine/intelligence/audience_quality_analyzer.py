"""Audience Authenticity & Quality Analyzer for DealSense AI (Phase 14).

Complements Trust Radar and InfluencerAnomalyDetector without replacing or duplicating them.
Evaluates observable audience signals (fake-follower estimate, ER vs. tier benchmark,
likes/comments/views, like-to-comment ratio, demographic & geographic distributions,
cross-metric consistency, and profile completeness) with transparent weighted scoring.

Key Governance Rules:
- Missing or unavailable signals are treated as `unknown`, NEVER as suspicious/fraud evidence.
- Scores are heuristic quality indicators derived from available profile data, never
  ground-truth labels of real-world conversion or authenticity.
"""

import math
from typing import Any, Dict, List, Optional, Tuple

from ai_engine.intelligence.engagement_analyzer import (
    TIER_BENCHMARKS,
    analyze_engagement_health,
    calculate_engagement_rate,
)
from ai_engine.intelligence.fraud_detector import (
    _safe_non_negative_float,
    detect_influencer_anomalies,
)

AUDIENCE_QUALITY_DISCLAIMER = (
    "Audience quality and authenticity scores are transparent heuristic indicators computed "
    "from available profile signals; missing values indicate unknown coverage, not fraud."
)

DEFAULT_AUDIENCE_QUALITY_WEIGHTS = {
    "audience_authenticity": 0.35,
    "audience_engagement_quality": 0.30,
    "audience_consistency": 0.20,
    "audience_demographic_completeness": 0.15,
}


def validate_audience_quality_weights(weights: Optional[Dict[str, Any]]) -> Dict[str, float]:
    """Validates and normalizes custom sub-score weights so they sum to 1.0."""
    if weights is None:
        return dict(DEFAULT_AUDIENCE_QUALITY_WEIGHTS)
    if not isinstance(weights, dict):
        raise ValueError("'weights' must be a dictionary of non-negative numbers.")

    merged = dict(DEFAULT_AUDIENCE_QUALITY_WEIGHTS)
    for k, v in weights.items():
        if k not in DEFAULT_AUDIENCE_QUALITY_WEIGHTS:
            raise ValueError(f"Unknown audience quality weight key '{k}'.")
        if isinstance(v, bool):
            raise ValueError(f"Weight '{k}' must be numeric.")
        try:
            num = float(v)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Weight '{k}' must be numeric.") from exc
        if not math.isfinite(num) or num < 0.0:
            raise ValueError(f"Weight '{k}' must be finite and non-negative.")
        merged[k] = num

    total = sum(merged.values())
    if total <= 0.0:
        raise ValueError("Sum of audience quality weights must be greater than zero.")
    return {k: v / total for k, v in merged.items()}


def _parse_distribution_shares(raw: Any) -> Tuple[Optional[Dict[str, float]], Optional[float]]:
    """Parses age or gender share dicts (0..1 or 0..100) into normalized proportions and raw sum."""
    if not isinstance(raw, dict) or not raw:
        return None, None
    parsed: Dict[str, float] = {}
    for k, v in raw.items():
        val = _safe_non_negative_float(v)
        if val is not None:
            parsed[str(k).strip()] = val
    if not parsed:
        return None, None
    total = sum(parsed.values())
    if total <= 0.0:
        return None, None
    normalized = {k: val / total for k, val in parsed.items()}
    return normalized, total


def _score_fake_follower_signal(fake_pct: Optional[float]) -> Tuple[Optional[float], str]:
    """Maps non-negative fake_followers_pct to a 0-100 authenticity component or None if unknown."""
    if fake_pct is None:
        return None, "unknown"
    bounded = min(100.0, max(0.0, fake_pct))
    if bounded <= 4.0:
        score = 100.0 - bounded * 1.25  # 95..100
        status = "strong_organic_signal"
    elif bounded <= 12.0:
        score = 95.0 - ((bounded - 4.0) / 8.0) * 20.0  # 75..95
        status = "low_to_moderate_noise"
    elif bounded <= 25.0:
        score = 75.0 - ((bounded - 12.0) / 13.0) * 30.0  # 45..75
        status = "elevated_noise_review"
    else:
        score = max(10.0, 45.0 - ((bounded - 25.0) / 75.0) * 35.0)  # 10..45
        status = "high_non_organic_estimate"
    return round(score, 2), status


def _score_like_comment_balance(
    likes: Optional[float],
    comments: Optional[float],
) -> Tuple[Optional[float], Optional[float], Optional[float], str]:
    """Returns `(balance_score, like_to_comment_ratio, comment_to_like_ratio, status)`."""
    if likes is None or comments is None or likes <= 0.0:
        return None, None, None, "unknown"

    c2l = comments / likes
    l2c = (likes / comments) if comments > 0.0 else None
    if 0.015 <= c2l <= 0.12:
        return 92.0, round(l2c, 2) if l2c is not None else None, round(c2l, 4), "balanced_conversation"
    if 0.008 <= c2l < 0.015 or 0.12 < c2l <= 0.25:
        return 76.0, round(l2c, 2) if l2c is not None else None, round(c2l, 4), "acceptable_variation"
    if c2l < 0.005:
        return 42.0, round(l2c, 2) if l2c is not None else None, round(c2l, 4), "very_low_comment_share"
    if c2l > 0.25:
        return 58.0, round(l2c, 2) if l2c is not None else None, round(c2l, 4), "unusually_high_comment_share"
    return 66.0, round(l2c, 2) if l2c is not None else None, round(c2l, 4), "mildly_low_comment_share"


def _evaluate_location_granularity(raw_loc: Any) -> Tuple[float, str, Optional[str]]:
    if isinstance(raw_loc, dict) and raw_loc:
        top_keys = [str(k).strip() for k, v in raw_loc.items() if str(k).strip() and _safe_non_negative_float(v) is not None]
        if top_keys:
            return 24.0, "available", ", ".join(top_keys[:3])
        return 0.0, "unknown", None
    loc_str = str(raw_loc or "").strip()
    if not loc_str:
        return 0.0, "unknown", None
    parts = [p.strip() for p in loc_str.split(",") if p.strip()]
    pts = 24.0 if len(parts) >= 2 else 18.0
    return pts, "available", loc_str


def analyze_audience_quality(
    influencer: Dict[str, Any],
    eng_health: Optional[Dict[str, Any]] = None,
    anomaly_report: Optional[Dict[str, Any]] = None,
    weights: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Computes explainable Audience Authenticity & Quality sub-scores and breakdown."""
    w = validate_audience_quality_weights(weights)
    eng = eng_health if eng_health is not None else analyze_engagement_health(influencer)
    anom = anomaly_report if anomaly_report is not None else detect_influencer_anomalies(influencer)

    raw_tier = influencer.get("follower_tier")
    tier = (str(raw_tier).strip().lower() if raw_tier is not None else "") or "unknown"
    tier_bench = TIER_BENCHMARKS.get(tier, 3.0)

    followers = _safe_non_negative_float(influencer.get("followers"))
    er = _safe_non_negative_float(influencer.get("engagement_rate"))
    likes = _safe_non_negative_float(influencer.get("average_likes"))
    comments = _safe_non_negative_float(influencer.get("average_comments"))
    views = _safe_non_negative_float(influencer.get("average_views"))
    fake_pct = _safe_non_negative_float(influencer.get("fake_followers_pct"))

    unknown_signals: List[str] = []
    strengths: List[str] = []
    observations: List[str] = []
    unknown_notes: List[str] = []

    calc_er = (
        calculate_engagement_rate(likes, comments, followers)
        if (likes is not None and comments is not None and followers is not None and followers > 0.0)
        else None
    )
    eff_er = er if er is not None else calc_er

    # ------------------------------------------------------------------
    # 1. Audience Authenticity Score (0-100)
    # ------------------------------------------------------------------
    fake_score, fake_status = _score_fake_follower_signal(fake_pct)
    l2c_score, l2c_ratio, c2l_ratio, l2c_status = _score_like_comment_balance(likes, comments)

    if fake_pct is None:
        unknown_signals.append("fake_followers_pct")
        unknown_notes.append("Estimated fake/bot follower percentage unavailable (treated as unknown).")
    elif fake_score >= 85.0:
        strengths.append(f"Low non-organic audience indicator ({fake_pct}% estimated)")
    elif fake_score < 60.0:
        observations.append(f"Elevated non-organic follower estimate ({fake_pct}%) warrants review")

    if l2c_score is None:
        unknown_signals.append("like_to_comment_ratio")
        unknown_notes.append("Average likes or comments unavailable for like-to-comment check.")
    elif l2c_status == "balanced_conversation":
        strengths.append(f"Balanced like-to-comment ratio ({l2c_ratio}:1 / c2l={c2l_ratio})")
    elif l2c_status in {"very_low_comment_share", "unusually_high_comment_share"}:
        observations.append(f"Comment interaction ratio ({c2l_ratio}) sits outside typical organic band")

    auth_parts: List[Tuple[float, float]] = []
    if fake_score is not None:
        auth_parts.append((fake_score, 0.70))
    if l2c_score is not None:
        auth_parts.append((l2c_score, 0.30))

    if auth_parts:
        raw_auth = sum(sc * wt for sc, wt in auth_parts) / sum(wt for _sc, wt in auth_parts)
        # Apply gentle non-duplicative statistical anomaly adjustment only if multivariate pattern triggered
        if anom.get("anomaly_status") == "High Review Priority":
            raw_auth -= 8.0
        elif anom.get("anomaly_status") == "Minor Statistical Deviation":
            raw_auth -= 3.0
        auth_score = round(min(100.0, max(10.0, raw_auth)), 1)
    else:
        auth_score = 50.0  # Unknown authenticity metrics -> neutral baseline, never flagged as fraud

    # ------------------------------------------------------------------
    # 2. Audience Engagement Quality Score (0-100)
    # ------------------------------------------------------------------
    if eff_er is None:
        unknown_signals.append("engagement_rate")
        unknown_notes.append("Engagement rate unavailable (treated as unknown).")

    if followers is None or followers <= 0.0:
        unknown_signals.append("followers")
        unknown_notes.append("Follower count missing or zero; benchmark comparison incomplete.")

    v2f_ratio = round(views / followers, 4) if (views is not None and followers is not None and followers > 0.0) else None
    v2l_ratio = round(views / likes, 2) if (views is not None and likes is not None and likes > 0.0) else None

    if views is None:
        unknown_signals.append("average_views")
        unknown_notes.append("Average views unavailable (treated as unknown, not suspicious).")

    if eff_er is not None:
        base_eng_quality = float(eng.get("engagement_score", 50.0))
        # Adjust slightly for view-to-follower reach responsiveness when average_views is populated
        if v2f_ratio is not None:
            if 0.04 <= v2f_ratio <= 0.35:
                base_eng_quality += 4.0
                strengths.append(f"Healthy view-to-follower reach ratio ({v2f_ratio * 100:.1f}%)")
            elif v2f_ratio < 0.015:
                base_eng_quality -= 5.0
                observations.append(f"Low view-to-follower ratio ({v2f_ratio * 100:.2f}%)")
        eng_quality_score = round(min(100.0, max(10.0, base_eng_quality)), 1)
    else:
        eng_quality_score = 50.0  # Unknown engagement baseline

    # ------------------------------------------------------------------
    # 3. Audience Demographic Completeness Score (0-100)
    # ------------------------------------------------------------------
    age_norm, age_sum = _parse_distribution_shares(influencer.get("audience_age"))
    gender_norm, gender_sum = _parse_distribution_shares(influencer.get("audience_gender_distribution"))
    loc_pts, loc_status, loc_summary = _evaluate_location_granularity(influencer.get("audience_location"))
    raw_interests = [str(i).strip() for i in (influencer.get("audience_interests") or ()) if str(i).strip()]

    comp_score = 0.0
    if age_norm is not None:
        comp_score += 28.0 if len(age_norm) >= 2 else 18.0
    else:
        unknown_signals.append("audience_age")
        unknown_notes.append("Audience age distribution unavailable (treated as unknown).")

    if gender_norm is not None:
        comp_score += 24.0 if len(gender_norm) >= 2 else 16.0
    else:
        unknown_signals.append("audience_gender_distribution")
        unknown_notes.append("Audience gender distribution unavailable (treated as unknown).")

    comp_score += loc_pts
    if loc_status == "unknown":
        unknown_signals.append("audience_location")
        unknown_notes.append("Audience geographic location unavailable (treated as unknown).")

    if len(raw_interests) >= 2:
        comp_score += 18.0
    elif len(raw_interests) == 1:
        comp_score += 10.0
    else:
        unknown_signals.append("audience_interests")

    missing_fields = list(influencer.get("missing_fields") or ())
    if not missing_fields and str(influencer.get("data_completeness") or "").lower() == "high":
        comp_score += 6.0
    elif not missing_fields:
        comp_score += 4.0

    demographic_completeness_score = round(min(100.0, max(0.0, comp_score)), 1)
    if demographic_completeness_score >= 85.0:
        strengths.append("Comprehensive audience demographic, geographic, and interest profile")

    # ------------------------------------------------------------------
    # 4. Audience Consistency Score (0-100)
    # ------------------------------------------------------------------
    consistency_checks: List[Tuple[str, float, str]] = []

    if eff_er is not None and calc_er is not None and eff_er > 0.0:
        er_rel_diff = abs(eff_er - calc_er) / max(eff_er, 0.01)
        if er_rel_diff <= 0.05:
            consistency_checks.append(("er_formula", 98.0, "aligned"))
        elif er_rel_diff <= 0.15:
            consistency_checks.append(("er_formula", 80.0, "minor_rounding_variance"))
        else:
            consistency_checks.append(("er_formula", 42.0, "er_formula_divergence"))
            observations.append(
                f"Reported ER ({eff_er}%) diverges from likes+comments ER ({calc_er}%)"
            )
    else:
        er_rel_diff = None

    if v2l_ratio is not None:
        # Normally views >= likes (v2l >= 1.0); extreme collapsed views (<0.8 likes) reduces coherence
        if v2l_ratio >= 1.5:
            consistency_checks.append(("views_vs_likes", 94.0, "coherent_views_to_likes"))
        elif v2l_ratio >= 0.9:
            consistency_checks.append(("views_vs_likes", 76.0, "borderline_views_to_likes"))
        else:
            consistency_checks.append(("views_vs_likes", 38.0, "low_views_relative_to_likes"))
            observations.append(
                f"Average views ({int(views)}) are unusually low relative to average likes ({int(likes)})"
            )

    if l2c_score is not None:
        consistency_checks.append(("likes_vs_comments", l2c_score, l2c_status))

    for dist_name, dist_sum in (("audience_age", age_sum), ("audience_gender", gender_sum)):
        if dist_sum is not None:
            # Accept either ~1.0 (0.85..1.15) or ~100.0 (85..115)
            is_unit = 0.85 <= dist_sum <= 1.15
            is_pct = 85.0 <= dist_sum <= 115.0
            if is_unit or is_pct:
                consistency_checks.append((f"{dist_name}_sum", 95.0, "valid_distribution"))
            else:
                consistency_checks.append((f"{dist_name}_sum", 60.0, "unnormalized_share_sum"))

    if consistency_checks:
        consistency_score = round(
            sum(sc for _name, sc, _st in consistency_checks) / len(consistency_checks), 1
        )
    else:
        consistency_score = 50.0  # Unknown consistency baseline

    # ------------------------------------------------------------------
    # 5. Overall Weighted Audience Quality Score (0-100)
    # ------------------------------------------------------------------
    sub_scores = {
        "audience_authenticity": auth_score,
        "audience_engagement_quality": eng_quality_score,
        "audience_consistency": consistency_score,
        "audience_demographic_completeness": demographic_completeness_score,
    }
    contributions = {
        k: round(sub_scores[k] * w[k], 2) for k in DEFAULT_AUDIENCE_QUALITY_WEIGHTS
    }
    raw_overall = sum(sub_scores[k] * w[k] for k in DEFAULT_AUDIENCE_QUALITY_WEIGHTS)

    # Cap scores gently when critical evidence is largely unknown so empty profiles never look 95+
    critical_unknowns = sum(
        1 for sig in ("fake_followers_pct", "engagement_rate", "like_to_comment_ratio") if sig in unknown_signals
    )
    if critical_unknowns >= 3:
        max_cap = 55.0
    elif critical_unknowns == 2:
        max_cap = 72.0
    elif critical_unknowns == 1:
        max_cap = 86.0
    else:
        max_cap = 100.0

    overall_score = round(min(max_cap, max(0.0, raw_overall)), 1)

    if critical_unknowns >= 2 and overall_score <= 65.0:
        quality_band = "Insufficient Data (Unknown Signals)"
    elif overall_score >= 80.0:
        quality_band = "Strong Audience Quality"
    elif overall_score >= 65.0:
        quality_band = "Moderate Audience Quality"
    elif overall_score >= 50.0:
        quality_band = "Mixed Audience Quality (Review Observations)"
    else:
        quality_band = "Subdued Quality / Elevated Noise Indicators"

    total_tracked_signals = 9
    observed_count = max(0, total_tracked_signals - len(unknown_signals))

    return {
        "influencer_id": str(influencer.get("influencer_id") or ""),
        "instagram_handle": influencer.get("instagram_handle"),
        "scores": {
            **sub_scores,
            "overall_audience_quality": overall_score,
        },
        "quality_band": quality_band,
        "weights_used": {k: round(v, 4) for k, v in w.items()},
        "weighted_contributions": contributions,
        "uncertainty_cap_applied": max_cap if raw_overall > max_cap else None,
        "observed_signals_count": observed_count,
        "unknown_signals_count": len(unknown_signals),
        "unknown_signals": unknown_signals,
        "signal_breakdown": {
            "fake_followers_pct": {
                "value": fake_pct,
                "status": fake_status,
                "score": fake_score,
            },
            "engagement_rate_vs_tier": {
                "reported_or_derived_er": eff_er,
                "calculated_er": calc_er,
                "follower_tier": tier,
                "tier_benchmark_er": tier_bench,
                "status": eng.get("engagement_status") if eff_er is not None else "unknown",
            },
            "likes_comments_views": {
                "average_likes": likes,
                "average_comments": comments,
                "average_views": views,
                "view_to_follower_ratio": v2f_ratio,
                "view_to_like_ratio": v2l_ratio,
                "views_status": "available" if views is not None else "unknown",
            },
            "like_to_comment_ratio": {
                "likes_per_comment": l2c_ratio,
                "comment_to_like_ratio": c2l_ratio,
                "status": l2c_status,
            },
            "audience_age": {
                "status": "available" if age_norm is not None else "unknown",
                "brackets": influencer.get("audience_age") if age_norm is not None else None,
            },
            "audience_gender": {
                "status": "available" if gender_norm is not None else "unknown",
                "distribution": (
                    influencer.get("audience_gender_distribution") if gender_norm is not None else None
                ),
            },
            "audience_location": {
                "status": loc_status,
                "value": loc_summary,
            },
            "consistency_checks": [
                {"check": name, "score": sc, "status": st} for name, sc, st in consistency_checks
            ]
            if consistency_checks
            else [{"check": "overall_consistency", "score": None, "status": "unknown"}],
            "completeness": {
                "data_completeness": influencer.get("data_completeness", "unknown"),
                "missing_fields": missing_fields,
                "audience_interests_count": len(raw_interests),
            },
        },
        "explanations": {
            "strengths": strengths,
            "observations": observations,
            "unknown_notes": unknown_notes,
        },
        "complementary_context": {
            "trust_radar_compatible": True,
            "anomaly_status": anom.get("anomaly_status", "Normal Pattern"),
            "anomaly_risk_score": anom.get("anomaly_risk_score", 0.0),
        },
        "disclaimer": AUDIENCE_QUALITY_DISCLAIMER,
    }
