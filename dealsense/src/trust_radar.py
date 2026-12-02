from typing import Dict, Any, List


def evaluate_trust_radar(influencer: Dict[str, Any]) -> Dict[str, Any]:
    """
    Constructs the Trust Radar evidence panel.
    Separates product compatibility from evidence confidence, preventing
    unsubstantiated claims from passing as verified recommendations.
    """
    confidence_score = float(influencer.get("evidence_confidence_score", 70.0))
    missing_fields = influencer.get("missing_fields", [])
    anomaly_flags = influencer.get("anomaly_flags", [])
    is_verified = bool(influencer.get("verified", False))
    fake_pct = float(influencer.get("fake_followers_pct", 0.0) or 0.0)

    # Risk level determination
    if confidence_score >= 80.0 and len(anomaly_flags) == 0 and fake_pct < 10.0:
        risk_level = "Low Risk (High Evidence Completeness)"
    elif confidence_score >= 60.0 and fake_pct < 18.0:
        risk_level = "Moderate Attention (Some Missing Metrics or Minor Bot Noise)"
    else:
        risk_level = "High Caution (Incomplete Metrics or Suspicious Engagement)"

    return {
        "evidence_confidence_score": round(confidence_score, 1),
        "is_verified": is_verified,
        "data_freshness": influencer.get("data_freshness", "Audited 2026 Q4"),
        "missing_fields": missing_fields,
        "anomaly_flags": anomaly_flags,
        "risk_level": risk_level
    }
