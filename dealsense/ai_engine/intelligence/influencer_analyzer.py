from typing import Dict, Any, List, Optional, Tuple
from ai_engine.intelligence.audience_quality_analyzer import analyze_audience_quality
from ai_engine.intelligence.engagement_analyzer import analyze_engagement_health
from ai_engine.intelligence.fraud_detector import (
    ANOMALY_DISCLAIMER,
    detect_influencer_anomalies,
)
from ai_engine.preprocessing.influencer_preprocessing import split_missing_fields


def estimate_collaboration_rate(influencer: Dict[str, Any]) -> Tuple[float, str]:
    """Estimates commercial rate card based on Indian creator market benchmarks."""
    price = influencer.get("estimated_collaboration_price")
    is_estimated = bool(influencer.get("price_is_estimated"))
    followers = int(influencer.get("followers", 10_000) or 10_000)
    tier = influencer.get("follower_tier", "micro")
    er = float(influencer.get("engagement_rate", 3.0) or 3.0)

    if price is not None:
        basis = (
            "Synthetic benchmark estimate (unverified)"
            if is_estimated
            else "Verified rate card"
        )
        return float(price), basis

    er_factor = max(0.75, er / 3.0)
    if tier == "nano":
        est = round(followers * 0.50 * er_factor / 100) * 100
    elif tier == "micro":
        est = round(followers * 0.35 * er_factor / 500) * 500
    elif tier == "macro":
        est = round(followers * 0.22 * er_factor / 1000) * 1000
    else:
        est = round(followers * 0.15 * er_factor / 5000) * 5000

    return max(1500.0, float(est)), f"Industry benchmark for {tier} creator"


def calculate_influencer_quality_score(
    influencer: Dict[str, Any],
    eng_health: Dict[str, Any]
) -> float:
    """
    Computes holistic Influencer Quality Score (0-100).
    Combines:
    - Organic engagement score (35%)
    - Audience authenticity (100 - fake_pct * 1.5) (25%)
    - Collaboration track record (20%)
    - Profile data completeness & verification (20%)
    """
    eng_score = eng_health["engagement_score"]
    
    fake_pct = float(influencer.get("fake_followers_pct", 0.0) or 0.0)
    auth_score = max(0.0, min(100.0, 100.0 - (fake_pct * 2.2)))

    collabs = influencer.get("previous_brand_collaborations", []) or []
    is_verified = bool(influencer.get("verified", False))
    collab_score = min(100.0, len(collabs) * 18.0 + (25.0 if is_verified else 0.0))

    comp_score = float(influencer.get("evidence_confidence_score", 70.0))

    quality = (eng_score * 0.35) + (auth_score * 0.25) + (collab_score * 0.20) + (comp_score * 0.20)
    return round(max(15.0, min(99.0, quality)), 1)


def build_trust_radar(
    influencer: Dict[str, Any],
    eng_health: Optional[Dict[str, Any]] = None,
    anomaly_report: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Constructs Trust Radar evidence completeness & anomaly summary with deduplicated signals."""
    confidence_score = float(influencer.get("evidence_confidence_score", 70.0))
    missing_fields = list(influencer.get("missing_fields") or [])
    missing_core_fields = (
        list(influencer["missing_core_fields"])
        if "missing_core_fields" in influencer
        else split_missing_fields(missing_fields)[0]
    )

    anomaly_data = anomaly_report if anomaly_report is not None else detect_influencer_anomalies(influencer)
    existing_flags: List[str] = list(influencer.get("anomaly_flags") or [])

    def _flag_topic(flag_text: str) -> str:
        low = flag_text.lower()
        if "differs from calculated" in low or "reported er" in low:
            return "er_divergence"
        if "comment-to-like" in low or "comment volume" in low:
            return "comment_ratio"
        if "non-organic" in low or "bot" in low:
            return "non_organic"
        return low

    seen_topics = {_flag_topic(f) for f in existing_flags}
    for pat in anomaly_data.get("suspicious_patterns") or ():
        topic = _flag_topic(pat)
        if pat not in existing_flags and topic not in seen_topics:
            existing_flags.append(pat)
            seen_topics.add(topic)

    if eng_health and eng_health.get("anomaly_flags"):
        for flag in eng_health["anomaly_flags"]:
            topic = _flag_topic(flag)
            if flag not in existing_flags and topic not in seen_topics:
                existing_flags.append(flag)
                seen_topics.add(topic)

    anomaly_risk_score = round(float(anomaly_data.get("anomaly_risk_score", 0.0)), 1)
    anomaly_status = anomaly_data.get("anomaly_status", "Normal Pattern")

    is_verified = bool(influencer.get("verified", False))
    fake_pct = float(influencer.get("fake_followers_pct", 0.0) or 0.0)
    price_is_estimated = bool(
        influencer.get("price_is_estimated")
        or influencer.get("estimated_collaboration_price") is None
    )

    if (
        confidence_score >= 80.0
        and not missing_core_fields
        and fake_pct < 10.0
        and anomaly_risk_score < 25.0
        and len(existing_flags) == 0
    ):
        risk_level = "Low Risk (High Evidence Completeness)"
    elif confidence_score >= 60.0 and fake_pct < 18.0 and anomaly_risk_score < 55.0:
        risk_level = "Moderate Attention (Partial Telemetry or Mild Statistical Variance)"
    else:
        risk_level = "High Caution (Metrics Warranting Manual Review)"

    return {
        "evidence_confidence_score": round(confidence_score, 1),
        "is_verified": is_verified,
        "data_freshness": influencer.get("data_freshness", "Audited 2026 Q4"),
        "missing_fields": missing_fields,
        "anomaly_flags": existing_flags,
        "anomaly_risk_score": anomaly_risk_score,
        "anomaly_status": anomaly_status,
        "anomaly_disclaimer": anomaly_data.get("disclaimer", ANOMALY_DISCLAIMER),
        "price_is_estimated": price_is_estimated,
        "risk_level": risk_level,
    }


def analyze_influencer_profile(
    influencer: Dict[str, Any],
    anomaly_report: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Full multidimensional analysis of an influencer profile.
    """
    eng_health = analyze_engagement_health(influencer)
    quality_score = calculate_influencer_quality_score(influencer, eng_health)
    anomaly_data = anomaly_report if anomaly_report is not None else detect_influencer_anomalies(influencer)
    
    tier = influencer.get("follower_tier", "micro")
    followers = int(influencer.get("followers", 0) or 0)
    
    # Micro-influencer discovery tagging
    is_micro_discovery = tier in ["nano", "micro"] and eng_health["engagement_score"] >= 70.0
    discovery_tags = []
    if tier == "nano":
        discovery_tags.append("Hyper-Local / High-Trust Nano Creator")
    elif tier == "micro":
        discovery_tags.append("High-ROI Micro Creator")
    elif tier == "macro":
        discovery_tags.append("Broad Category Authority")
    else:
        discovery_tags.append("Mass Reach Celebrity Tier")

    if is_micro_discovery:
        discovery_tags.append("High Conversion Potential")

    est_price, price_basis = estimate_collaboration_rate(influencer)
    price_is_estimated = bool(
        influencer.get("price_is_estimated")
        or influencer.get("estimated_collaboration_price") is None
    )
    trust_radar = build_trust_radar(influencer, eng_health=eng_health, anomaly_report=anomaly_data)
    audience_quality = analyze_audience_quality(
        influencer, eng_health=eng_health, anomaly_report=anomaly_data
    )

    completeness = influencer.get("data_completeness", "medium")

    return {
        "influencer_id": str(influencer.get("influencer_id")),
        "instagram_handle": influencer.get("instagram_handle"),
        "name": influencer.get("name"),
        "platform": influencer.get("platform", "Instagram"),
        "content_niche": influencer.get("content_niche"),
        "followers": followers,
        "follower_tier": tier,
        "influencer_quality_score": quality_score,
        "engagement_score": eng_health["engagement_score"],
        "engagement_status": eng_health["engagement_status"],
        "calculated_er": eng_health["calculated_er"],
        "tier_benchmark_er": eng_health["tier_benchmark_er"],
        "estimated_collaboration_price": est_price,
        "price_is_estimated": price_is_estimated,
        "price_basis": price_basis,
        "data_completeness": completeness,
        "evidence_confidence_score": influencer.get("evidence_confidence_score", 70.0),
        "discovery_tags": discovery_tags,
        "strengths": eng_health["strengths"],
        "limitations": eng_health["limitations"],
        "anomaly_flags": trust_radar["anomaly_flags"],
        "anomaly_analysis": anomaly_data,
        "trust_radar": trust_radar,
        "audience_quality_analysis": audience_quality,
    }
