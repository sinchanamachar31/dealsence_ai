"""Influencer Performance Intelligence Module for DealSense AI.

Computes 8 transparent, governed performance metrics and an overall weighted
performance score (with dynamic weight renormalization when components are
unavailable) by reusing existing DealSense AI components:
- Engagement analysis (`engagement_analyzer`)
- Audience quality & demographics (`audience_quality_analyzer`, `audience_matcher`)
- Semantic + TF-IDF + canonical niche matching (`matching_engine`)
- Reach benchmarks (`CampaignPerformancePredictor`)
- Pricing & Trust Radar context (`influencer_analyzer`, `fraud_detector`)

Governance guarantees:
- Authoritative ER = ((average_likes + average_comments) / followers) * 100
- Consistency requires >= 2 posts with post-level interaction metrics (CV);
  single-snapshot profiles return None rather than fabricated variance.
- Missing metrics are excluded and remaining weights renormalized rather than
  treating unknowns as 0, 100, or fraud evidence.
- Estimated Campaign ROI is strictly scenario-based (never actual ROI) and
  never enters the Overall Performance Score.
"""

from __future__ import annotations

import json
import math
import statistics
import threading
from bisect import bisect_right
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from ai_engine.intelligence.audience_quality_analyzer import analyze_audience_quality
from ai_engine.intelligence.engagement_analyzer import (
    TIER_BENCHMARKS,
    analyze_engagement_health,
    calculate_engagement_rate,
)
from ai_engine.intelligence.fraud_detector import (
    _safe_non_negative_float,
    detect_influencer_anomalies,
)
from ai_engine.intelligence.influencer_analyzer import estimate_collaboration_rate
from ai_engine.intelligence.product_analyzer import analyze_product_requirements
from ai_engine.prediction.campaign_predictor import CampaignPerformancePredictor
from ai_engine.preprocessing.influencer_preprocessing import (
    canonicalize_niche,
    evaluate_data_completeness,
    split_missing_fields,
)
from ai_engine.recommendation.audience_matcher import (
    match_demographics_and_interests,
    match_location,
    prepare_product_matching_context,
)

DEFAULT_PERFORMANCE_WEIGHTS: Dict[str, float] = {
    "historical_engagement": 0.20,
    "audience_quality": 0.20,
    "content_relevance": 0.25,
    "consistency": 0.15,
    "estimated_reach": 0.10,
    "data_quality": 0.10,
}

FORBIDDEN_SCORE_WEIGHT_KEYS = frozenset(
    {"estimated_roi", "roi", "estimated_campaign_roi", "expected_interactions"}
)

DEFAULT_BENCHMARK_CTR = round(sum(CampaignPerformancePredictor.BENCHMARK_CTR) / 2.0, 4)

DEFAULT_ROI_ASSUMPTIONS: Dict[str, Any] = {
    "ctr": DEFAULT_BENCHMARK_CTR,
    "conversion_rate": 0.02,
    "average_order_value": None,
    "profit_margin": 0.30,
}

ROI_DISCLAIMER = (
    "Estimated Campaign ROI is strictly a scenario-based financial sensitivity calculation "
    "from configurable assumptions (CTR, conversion rate, average order value, margin) and cost — "
    "NOT a supervised prediction of actual campaign ROI."
)

PERFORMANCE_INTELLIGENCE_DISCLAIMER = (
    "Performance intelligence indicators distinguish observed metrics, calculated statistics, "
    "benchmark estimates, and simulated records. Missing data lowers confidence cleanly without "
    "implying fraud or fabricating accuracy claims."
)


def _safe_non_neg_number(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num < 0.0:
        return None
    return num


def validate_performance_weights(weights: Optional[Dict[str, Any]]) -> Dict[str, float]:
    """Validates and normalizes configurable weights for Overall Performance Score."""
    if weights is None:
        return dict(DEFAULT_PERFORMANCE_WEIGHTS)
    if not isinstance(weights, dict):
        raise ValueError("'weights' must be a dictionary of non-negative numeric values.")

    merged = dict(DEFAULT_PERFORMANCE_WEIGHTS)
    for key, val in weights.items():
        if key in FORBIDDEN_SCORE_WEIGHT_KEYS:
            raise ValueError(
                f"'{key}' cannot be included as a component weight in Overall Performance Score."
            )
        if key not in DEFAULT_PERFORMANCE_WEIGHTS:
            raise ValueError(f"Unknown performance score weight key '{key}'.")
        if isinstance(val, bool):
            raise ValueError(f"Weight '{key}' must be numeric.")
        try:
            num = float(val)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Weight '{key}' must be numeric.") from exc
        if not math.isfinite(num) or num < 0.0:
            raise ValueError(f"Weight '{key}' must be finite and non-negative.")
        merged[key] = num

    total = sum(merged.values())
    if total <= 0.0:
        raise ValueError("Sum of performance intelligence weights must be greater than zero.")
    return {k: v / total for k, v in merged.items()}


def validate_roi_assumptions(assumptions: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Validates configurable scenario ROI assumptions."""
    merged = dict(DEFAULT_ROI_ASSUMPTIONS)
    if assumptions is None:
        return merged
    if not isinstance(assumptions, dict):
        raise ValueError("'roi_assumptions' must be a dictionary.")

    known_keys = set(DEFAULT_ROI_ASSUMPTIONS.keys())
    for key in assumptions:
        if key not in known_keys:
            raise ValueError(f"Unknown ROI assumption key '{key}'.")

    for rate_key, allow_zero in (
        ("ctr", False),
        ("conversion_rate", True),
        ("profit_margin", False),
    ):
        if rate_key in assumptions and assumptions[rate_key] is not None:
            raw = assumptions[rate_key]
            if isinstance(raw, bool):
                raise ValueError(f"ROI assumption '{rate_key}' must be numeric.")
            try:
                num = float(raw)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"ROI assumption '{rate_key}' must be numeric.") from exc
            if not math.isfinite(num) or num > 1.0 or (num < 0.0 if allow_zero else num <= 0.0):
                bound = "[0, 1]" if allow_zero else "(0, 1]"
                raise ValueError(f"ROI assumption '{rate_key}' must be in {bound}.")
            merged[rate_key] = num

    if "average_order_value" in assumptions:
        raw_aov = assumptions["average_order_value"]
        if raw_aov is None:
            merged["average_order_value"] = None
        else:
            if isinstance(raw_aov, bool):
                raise ValueError("ROI assumption 'average_order_value' must be numeric.")
            try:
                aov = float(raw_aov)
            except (TypeError, ValueError) as exc:
                raise ValueError("ROI assumption 'average_order_value' must be numeric.") from exc
            if not math.isfinite(aov) or aov < 0.0:
                raise ValueError("ROI assumption 'average_order_value' must be non-negative.")
            merged["average_order_value"] = aov

    return merged


def _build_enriched_product_context(product: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Normalizes and enriches product criteria using existing product NLP analyzer."""
    if product is None:
        return None
    if not isinstance(product, dict):
        raise ValueError("'product' must be a dictionary when provided.")
    if not any(v not in (None, "", [], {}) for v in product.values()):
        return None

    cleaned = dict(product)
    if cleaned.get("marketing_budget") is None and cleaned.get("budget") is not None:
        cleaned["marketing_budget"] = cleaned["budget"]
    if cleaned.get("target_customer_age") is None and cleaned.get("target_audience_age") is not None:
        cleaned["target_customer_age"] = cleaned["target_audience_age"]
    if cleaned.get("target_customer_gender") is None and cleaned.get("target_audience_gender") is not None:
        cleaned["target_customer_gender"] = cleaned["target_audience_gender"]
    raw_budget = cleaned.get("marketing_budget")
    if raw_budget is not None:
        if isinstance(raw_budget, bool):
            raise ValueError("'marketing_budget' must be a positive number.")
        try:
            bval = float(raw_budget)
        except (TypeError, ValueError) as exc:
            raise ValueError("'marketing_budget' must be a positive number.") from exc
        if not math.isfinite(bval) or bval <= 0.0:
            raise ValueError("'marketing_budget' must be a positive number.")

    cat = str(cleaned.get("product_category") or "").strip()
    name = str(cleaned.get("product_name") or "").strip()
    desc = str(cleaned.get("product_description") or "").strip()
    if not (cat or name or desc):
        return None

    # Fill minimal defaults cleanly only when another product text field is provided
    cleaned.setdefault("product_name", name or cat or "Campaign Product")
    cleaned.setdefault("product_category", cat or name or "General")
    cleaned.setdefault("product_description", desc or f"{cleaned['product_name']} {cleaned['product_category']}")
    cleaned["product_name"] = cleaned["product_name"] or cat or "Campaign Product"
    cleaned["product_category"] = cleaned["product_category"] or name or "General"
    cleaned["product_description"] = (
        cleaned["product_description"] or f"{cleaned['product_name']} {cleaned['product_category']}"
    )

    nlp = analyze_product_requirements(cleaned)
    has_explicit_budget = raw_budget is not None
    cleaned["tier_guidance_enabled"] = has_explicit_budget
    if not cleaned.get("cleaned_search_text"):
        cleaned["cleaned_search_text"] = nlp["cleaned_search_text"]
    cleaned.setdefault("primary_influencer_niche", nlp["primary_influencer_niche"])
    cleaned.setdefault("extracted_keywords", nlp["extracted_keywords"])
    cleaned.setdefault("related_niches", nlp["related_niches"])
    cleaned["campaign_objective"] = nlp["campaign_objective"]
    cleaned["target_demographics"] = nlp["target_demographics"]
    cleaned["nlp_target_audience_interests"] = nlp["target_audience_interests"]
    if has_explicit_budget:
        cleaned.setdefault("recommended_influencer_tier", nlp["recommended_influencer_tier"])
    return cleaned


def _authoritative_creator_er(influencer: Dict[str, Any]) -> Tuple[Optional[float], Optional[float], Optional[float], str]:
    """Returns `(effective_er, calculated_er, reported_er, er_source)` consistently."""
    followers = int(influencer.get("followers") or 0)
    likes = _safe_non_neg_number(influencer.get("average_likes"))
    comments = _safe_non_neg_number(influencer.get("average_comments"))
    calculated_er = (
        calculate_engagement_rate(int(round(likes)), int(round(comments)), followers)
        if likes is not None and comments is not None and followers > 0
        else None
    )

    raw_reported = influencer.get("reported_engagement_rate")
    reported_er = _safe_non_neg_number(
        raw_reported if raw_reported is not None else influencer.get("engagement_rate")
    )
    if calculated_er is not None:
        return calculated_er, calculated_er, reported_er, "calculated_from_likes_comments"
    if reported_er is not None:
        return round(reported_er, 2), None, round(reported_er, 2), "reported_profile_rate"
    return None, None, None, "unavailable"


class CohortERIndex:
    """Immutable sorted index of peer engagement rates for fast O(log N) percentile lookups."""

    def __init__(
        self,
        by_niche_tier: Dict[Tuple[str, str], Tuple[Tuple[float, ...], float]],
        by_tier: Dict[str, Tuple[Tuple[float, ...], float]],
        all_bucket: Optional[Tuple[Tuple[float, ...], float]],
    ) -> None:
        self.by_niche_tier = by_niche_tier
        self.by_tier = by_tier
        self.all_bucket = all_bucket


def build_cohort_er_index(
    cohort_influencers: Optional[Sequence[Dict[str, Any]]],
) -> Optional[CohortERIndex]:
    """Precomputes sorted peer ER buckets matching `_compute_cohort_er_context` exactly."""
    if not cohort_influencers:
        return None

    niche_tier_raw: Dict[Tuple[str, str], List[float]] = {}
    tier_raw: Dict[str, List[float]] = {}
    all_raw: List[float] = []

    for peer in cohort_influencers:
        if not isinstance(peer, dict):
            continue
        peer_er, _, _, _ = _authoritative_creator_er(peer)
        if peer_er is None:
            continue
        all_raw.append(peer_er)
        peer_tier = str(peer.get("follower_tier") or "").strip().lower()
        peer_niche = canonicalize_niche(
            peer.get("canonical_niche") or peer.get("content_niche") or ""
        ).lower()
        if peer_tier:
            tier_raw.setdefault(peer_tier, []).append(peer_er)
            if peer_niche:
                niche_tier_raw.setdefault((peer_niche, peer_tier), []).append(peer_er)

    if not all_raw:
        return CohortERIndex({}, {}, None)

    def _freeze(vals: List[float]) -> Tuple[Tuple[float, ...], float]:
        s = tuple(sorted(vals))
        med = round(float(statistics.median(s)), 2)
        return s, med

    return CohortERIndex(
        by_niche_tier={k: _freeze(v) for k, v in niche_tier_raw.items()},
        by_tier={k: _freeze(v) for k, v in tier_raw.items()},
        all_bucket=_freeze(all_raw),
    )


def _compute_cohort_er_context(
    influencer: Dict[str, Any],
    effective_er: float,
    cohort_influencers: Optional[Sequence[Dict[str, Any]]],
    cohort_er_index: Optional[CohortERIndex] = None,
) -> Tuple[Optional[float], Optional[float], int, str]:
    """Computes cohort percentile and median ER within matching niche+tier peers."""
    target_tier = str(influencer.get("follower_tier") or "").strip().lower()
    target_niche = canonicalize_niche(
        influencer.get("canonical_niche") or influencer.get("content_niche") or ""
    ).lower()

    if cohort_er_index is not None:
        if cohort_er_index.all_bucket is None:
            return None, None, 0, "tier_industry_benchmark_only"

        nt_bucket = (
            cohort_er_index.by_niche_tier.get((target_niche, target_tier))
            if target_tier and target_niche
            else None
        )
        t_bucket = cohort_er_index.by_tier.get(target_tier) if target_tier else None

        if nt_bucket is not None and len(nt_bucket[0]) >= 5:
            sorted_peers, median_er = nt_bucket
            scope = "niche_and_follower_tier"
        elif t_bucket is not None and len(t_bucket[0]) >= 5:
            sorted_peers, median_er = t_bucket
            scope = "follower_tier_cohort"
        else:
            sorted_peers, median_er = cohort_er_index.all_bucket
            scope = "full_cohort_fallback"

        below_or_equal = bisect_right(sorted_peers, effective_er)
        percentile = round((below_or_equal / len(sorted_peers)) * 100.0, 2)
        return percentile, median_er, len(sorted_peers), scope

    if not cohort_influencers:
        return None, None, 0, "tier_industry_benchmark_only"

    same_niche_tier: List[float] = []
    same_tier: List[float] = []
    all_ers: List[float] = []

    for peer in cohort_influencers:
        if not isinstance(peer, dict):
            continue
        peer_er, _, _, _ = _authoritative_creator_er(peer)
        if peer_er is None:
            continue
        all_ers.append(peer_er)
        peer_tier = str(peer.get("follower_tier") or "").strip().lower()
        peer_niche = canonicalize_niche(
            peer.get("canonical_niche") or peer.get("content_niche") or ""
        ).lower()
        if target_tier and peer_tier == target_tier:
            same_tier.append(peer_er)
            if target_niche and peer_niche == target_niche:
                same_niche_tier.append(peer_er)

    if len(same_niche_tier) >= 5:
        peers = same_niche_tier
        scope = "niche_and_follower_tier"
    elif len(same_tier) >= 5:
        peers = same_tier
        scope = "follower_tier_cohort"
    elif all_ers:
        peers = all_ers
        scope = "full_cohort_fallback"
    else:
        return None, None, 0, "tier_industry_benchmark_only"

    below_or_equal = sum(1 for val in peers if val <= effective_er)
    percentile = round((below_or_equal / len(peers)) * 100.0, 2)
    median_er = round(float(statistics.median(peers)), 2)
    return percentile, median_er, len(peers), scope


def _compute_historical_engagement_metric(
    influencer: Dict[str, Any],
    eng_health: Dict[str, Any],
    cohort_influencers: Optional[Sequence[Dict[str, Any]]],
    data_source_type: str,
    cohort_er_index: Optional[CohortERIndex] = None,
) -> Dict[str, Any]:
    effective_er, calculated_er, reported_er, er_source = _authoritative_creator_er(influencer)
    tier = str(influencer.get("follower_tier") or "micro").strip().lower() or "micro"
    benchmark_er = TIER_BENCHMARKS.get(tier, 3.0)

    if effective_er is None:
        return {
            "score": None,
            "status": "insufficient_data",
            "effective_engagement_rate": None,
            "calculated_engagement_rate": None,
            "reported_engagement_rate": reported_er,
            "tier_benchmark_er": benchmark_er,
            "cohort_percentile": None,
            "cohort_median_er": None,
            "cohort_peer_count": 0,
            "cohort_scope": "unavailable",
            "engagement_status": "Unavailable",
            "formula": "ER = ((average_likes + average_comments) / followers) * 100",
            "provenance": "unavailable",
            "source_type": data_source_type,
            "notes": [
                "Authoritative engagement rate unavailable because followers, average likes, or average comments are missing."
            ],
        }

    percentile, median_er, peer_count, scope = _compute_cohort_er_context(
        influencer, effective_er, cohort_influencers, cohort_er_index=cohort_er_index
    )
    health_score = float(eng_health["engagement_score"])
    if percentile is not None and peer_count >= 3:
        combined = (0.55 * health_score) + (0.45 * percentile)
    else:
        combined = health_score

    score = round(max(0.0, min(100.0, combined)), 2)
    provenance = "calculated" if er_source == "calculated_from_likes_comments" else "estimated"
    dst_lower = data_source_type.lower()
    if dst_lower == "synthetic" and provenance == "calculated":
        provenance_detail = "calculated_from_synthetic_metrics"
    elif dst_lower == "instagram_simulated" and provenance == "calculated":
        provenance_detail = "calculated_from_simulated_posts"
    else:
        provenance_detail = provenance

    return {
        "score": score,
        "status": "available",
        "effective_engagement_rate": effective_er,
        "calculated_engagement_rate": calculated_er,
        "reported_engagement_rate": reported_er,
        "engagement_health_score": health_score,
        "tier_benchmark_er": benchmark_er,
        "cohort_percentile": percentile,
        "cohort_median_er": median_er,
        "cohort_peer_count": peer_count,
        "cohort_scope": scope,
        "engagement_status": eng_health.get("engagement_status"),
        "formula": eng_health.get("formula_documentation"),
        "provenance": provenance,
        "provenance_detail": provenance_detail,
        "strengths": list(eng_health.get("strengths") or ()),
        "notes": list(eng_health.get("limitations") or ()),
    }


def _compute_audience_quality_metric(
    influencer: Dict[str, Any],
    eng_health: Dict[str, Any],
    anomaly_report: Optional[Dict[str, Any]],
    enriched_product: Optional[Dict[str, Any]],
    prod_ctx: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    aq = analyze_audience_quality(influencer, eng_health=eng_health, anomaly_report=anomaly_report)
    base_score = float(aq["scores"]["overall_audience_quality"])

    demo_fit_score: Optional[float] = None
    loc_fit_score: Optional[float] = None
    fit_strengths: List[str] = []
    fit_limits: List[str] = []

    if enriched_product is not None:
        demo_fit_score, d_str, d_lim = match_demographics_and_interests(
            enriched_product, influencer, prod_ctx=prod_ctx, include_explanations=True
        )
        loc_fit_score, l_str, l_lim = match_location(
            enriched_product, influencer, prod_ctx=prod_ctx, include_explanations=True
        )
        target_alignment = round((0.70 * demo_fit_score) + (0.30 * loc_fit_score), 2)
        score = round(max(0.0, min(100.0, (0.60 * base_score) + (0.40 * target_alignment))), 2)
        fit_strengths.extend(d_str + l_str)
        fit_limits.extend(d_lim + l_lim)
    else:
        target_alignment = None
        score = round(max(0.0, min(100.0, base_score)), 2)

    return {
        "score": score,
        "status": "available",
        "quality_band": aq.get("quality_band"),
        "authenticity_and_completeness_score": base_score,
        "target_audience_alignment_score": target_alignment,
        "demographic_fit_score": round(float(demo_fit_score), 2) if demo_fit_score is not None else None,
        "location_fit_score": round(float(loc_fit_score), 2) if loc_fit_score is not None else None,
        "sub_scores": dict(aq.get("scores") or {}),
        "observed_signals_count": aq.get("observed_signals_count"),
        "unknown_signals_count": aq.get("unknown_signals_count"),
        "unknown_signals": list(aq.get("unknown_signals") or ()),
        "signal_breakdown": aq.get("signal_breakdown"),
        "missing_data_treated_as_fraud": False,
        "provenance": "calculated",
        "strengths": list((aq.get("explanations") or {}).get("strengths") or ()) + fit_strengths,
        "notes": list((aq.get("explanations") or {}).get("unknown_notes") or ()) + fit_limits,
    }


def _compute_content_relevance_metric(
    influencer: Dict[str, Any],
    enriched_product: Optional[Dict[str, Any]],
    matching_engine: Optional[Any],
    candidate_source: str,
    external_cohort: Optional[Sequence[Dict[str, Any]]] = None,
    matching_mode: Optional[str] = None,
) -> Dict[str, Any]:
    if enriched_product is None:
        return {
            "score": None,
            "status": "product_context_not_provided",
            "matching_mode": None,
            "semantic_similarity": None,
            "tfidf_similarity": None,
            "canonical_niche": canonicalize_niche(
                influencer.get("canonical_niche") or influencer.get("content_niche") or ""
            ),
            "product_primary_niche": None,
            "matched_keywords": [],
            "provenance": "unavailable",
            "note": "Provide product details to compute semantic, TF-IDF, and niche relevance.",
        }

    inf_id = str(influencer.get("influencer_id") or "__inline_creator__")
    if not influencer.get("influencer_id"):
        inf_payload = {**influencer, "influencer_id": inf_id}
    else:
        inf_payload = influencer

    target_niche = canonicalize_niche(enriched_product.get("primary_influencer_niche") or "")
    creator_niche = canonicalize_niche(
        inf_payload.get("canonical_niche") or inf_payload.get("content_niche") or ""
    )

    if matching_engine is not None:
        is_synthetic = candidate_source == "synthetic_dataset" and any(
            str(item.get("influencer_id") or "") == inf_id
            for item in (matching_engine.influencers or ())
        )
        rec_source = "synthetic_dataset" if is_synthetic else "instagram_backend"
        ext_list: Optional[List[Dict[str, Any]]] = None if is_synthetic else [inf_payload]

        recs = matching_engine.recommend(
            enriched_product,
            top_k=1,
            candidate_ids={inf_id},
            matching_mode=matching_mode,
            external_candidates=ext_list,
            candidate_source=rec_source,
        )
        if recs:
            rec = recs[0]
            autopsy = rec.get("match_autopsy") or {}
            matched_kw = list(autopsy.get("matched_product_keywords") or ())
            return {
                "score": round(float(rec["niche_score"]), 2),
                "status": "available",
                "matching_mode": rec.get("matching_mode"),
                "semantic_similarity": rec.get("semantic_similarity"),
                "tfidf_similarity": rec.get("tfidf_similarity"),
                "canonical_niche": creator_niche,
                "product_primary_niche": target_niche,
                "exact_niche_match": creator_niche.lower() == target_niche.lower() and bool(target_niche),
                "matched_keywords": matched_kw,
                "provenance": "calculated",
                "note": "Computed via SmartMatchingEngine (semantic + TF-IDF + canonical niche).",
            }

    # Lightweight deterministic fallback when no SmartMatchingEngine is injected
    related = {
        canonicalize_niche(str(r)).lower()
        for r in (enriched_product.get("related_niches") or ())
        if str(r).strip()
    }
    prod_kw = {str(k).lower() for k in (enriched_product.get("extracted_keywords") or ()) if k}
    creator_text = " ".join(
        str(inf_payload.get(f) or "")
        for f in ("content_niche", "canonical_niche", "bio", "bio_keywords", "content_topics", "content_text")
    ).lower()
    matched = sorted(kw for kw in prod_kw if kw in creator_text)
    kw_overlap = (len(matched) / max(1, len(prod_kw))) if prod_kw else 0.0

    if creator_niche and target_niche and creator_niche.lower() == target_niche.lower():
        base_niche = 78.0
    elif creator_niche and creator_niche.lower() in related:
        base_niche = 62.0
    else:
        base_niche = 20.0
    fallback_score = round(min(100.0, base_niche + kw_overlap * 22.0), 2)
    return {
        "score": fallback_score,
        "status": "available_fallback",
        "matching_mode": "lexical_niche_fallback",
        "semantic_similarity": None,
        "tfidf_similarity": None,
        "canonical_niche": creator_niche,
        "product_primary_niche": target_niche,
        "exact_niche_match": creator_niche.lower() == target_niche.lower() and bool(target_niche),
        "matched_keywords": matched,
        "provenance": "calculated",
        "note": "Computed using canonical niche + extracted keyword overlap fallback.",
    }


_SYNTHETIC_POST_HISTORY_PATH = (
    Path(__file__).resolve().parents[1]
    / "datasets"
    / "synthetic"
    / "synthetic_post_history_v1.json"
)
_SYNTHETIC_POST_HISTORY_LOCK = threading.Lock()
_SYNTHETIC_POST_HISTORY_CACHE: Optional[Dict[str, List[Dict[str, Any]]]] = None


def _load_synthetic_post_history_index() -> Dict[str, List[Dict[str, Any]]]:
    """Lazily load and index synthetic historical posts by creator_id (read-only)."""
    global _SYNTHETIC_POST_HISTORY_CACHE
    if _SYNTHETIC_POST_HISTORY_CACHE is not None:
        return _SYNTHETIC_POST_HISTORY_CACHE

    with _SYNTHETIC_POST_HISTORY_LOCK:
        if _SYNTHETIC_POST_HISTORY_CACHE is not None:
            return _SYNTHETIC_POST_HISTORY_CACHE

        index: Dict[str, List[Dict[str, Any]]] = {}
        if _SYNTHETIC_POST_HISTORY_PATH.exists():
            try:
                raw = json.loads(_SYNTHETIC_POST_HISTORY_PATH.read_text(encoding="utf-8"))
                posts = raw.get("posts") if isinstance(raw, dict) else raw
                if isinstance(posts, list):
                    for post in posts:
                        if not isinstance(post, dict):
                            continue
                        if str(post.get("data_source") or "").strip().lower() != "synthetic":
                            continue
                        cid = str(post.get("creator_id") or "").strip()
                        if cid:
                            index.setdefault(cid, []).append(post)
                    for cid in index:
                        index[cid].sort(key=lambda item: str(item.get("post_date") or ""))
            except Exception:
                index = {}

        _SYNTHETIC_POST_HISTORY_CACHE = index
        return _SYNTHETIC_POST_HISTORY_CACHE


def _compute_consistency_metric(
    influencer: Dict[str, Any],
    candidate_source: str = "custom",
    data_source_type: str = "custom",
) -> Dict[str, Any]:
    has_explicit_history = (
        ("post_history" in influencer and influencer.get("post_history") is not None)
        or ("posts" in influencer and influencer.get("posts") is not None)
    )
    raw_posts = influencer.get("post_history")
    if raw_posts is None:
        raw_posts = influencer.get("posts")

    explicit_source_tag = str(influencer.get("data_source") or "").strip().lower()
    dst_upper = str(data_source_type or "").strip().upper()
    is_strictly_synthetic = (
        (candidate_source == "synthetic_dataset" or dst_upper == "SYNTHETIC")
        and candidate_source != "instagram_backend"
        and explicit_source_tag not in {"simulated_instagram", "observed", "real"}
        and dst_upper not in {"SIMULATED", "REAL", "EXTERNAL_API"}
    )

    if has_explicit_history:
        if candidate_source == "instagram_backend" or explicit_source_tag == "simulated_instagram":
            post_history_source = "simulated_instagram_posts"
            history_data_source = explicit_source_tag or "simulated_instagram"
        elif is_strictly_synthetic:
            post_history_source = "caller_provided_synthetic"
            history_data_source = "synthetic"
        else:
            post_history_source = "caller_provided"
            history_data_source = explicit_source_tag or data_source_type.lower()
    elif is_strictly_synthetic:
        inf_id = str(influencer.get("influencer_id") or "").strip()
        syn_posts = _load_synthetic_post_history_index().get(inf_id) if inf_id else None
        if syn_posts:
            raw_posts = syn_posts
            post_history_source = "synthetic_post_history_v1"
            history_data_source = "synthetic"
        else:
            post_history_source = "unavailable"
            history_data_source = "synthetic"
    else:
        post_history_source = "unavailable"
        history_data_source = explicit_source_tag or "unavailable"

    followers = int(influencer.get("followers") or 0)

    post_interactions: List[float] = []
    post_ers: List[float] = []

    if isinstance(raw_posts, (list, tuple)):
        for post in raw_posts:
            if not isinstance(post, dict):
                continue
            likes = _safe_non_neg_number(post.get("likes"))
            raw_comments = post.get("comments_count")
            if raw_comments is None and isinstance(post.get("comments"), (int, float)):
                raw_comments = post.get("comments")
            elif raw_comments is None and isinstance(post.get("comments"), (list, tuple)):
                raw_comments = len(post.get("comments"))
            comments = _safe_non_neg_number(raw_comments)

            if likes is None and comments is None:
                continue
            total = float(likes or 0.0) + float(comments or 0.0)
            post_interactions.append(total)
            if followers > 0:
                post_ers.append((total / followers) * 100.0)

    count = len(post_interactions)
    if count < 2:
        return {
            "score": None,
            "status": "insufficient_post_history",
            "post_count_evaluated": count,
            "post_history_source": post_history_source if count > 0 else "unavailable",
            "data_source": history_data_source if count > 0 else "unavailable",
            "coefficient_of_variation": None,
            "mean_post_interactions": round(post_interactions[0], 2) if count == 1 else None,
            "min_post_interactions": int(round(post_interactions[0])) if count == 1 else None,
            "max_post_interactions": int(round(post_interactions[0])) if count == 1 else None,
            "provenance": "unavailable",
            "explanation": (
                "At least 2 posts with interaction metrics are required to compute engagement "
                "consistency (Coefficient of Variation); profile-level averages alone cannot measure post-to-post variance."
            ),
        }

    mean_val = statistics.mean(post_interactions)
    std_val = statistics.pstdev(post_interactions)

    if mean_val <= 0.0:
        return {
            "score": 25.0,
            "status": "zero_interaction_posts",
            "post_count_evaluated": count,
            "post_history_source": post_history_source,
            "data_source": history_data_source,
            "coefficient_of_variation": None,
            "mean_post_interactions": 0.0,
            "std_post_interactions": 0.0,
            "min_post_interactions": 0,
            "max_post_interactions": 0,
            "mean_post_er_pct": 0.0 if post_ers else None,
            "provenance": "calculated",
            "explanation": "Evaluated posts recorded zero likes and comments.",
        }

    cv = round(std_val / mean_val, 4)
    score = round(max(10.0, min(100.0, 100.0 * math.exp(-0.9 * cv))), 2)
    if cv <= 0.25:
        band = "high_consistency"
    elif cv <= 0.60:
        band = "moderate_variance"
    else:
        band = "high_variance"

    return {
        "score": score,
        "status": band,
        "post_count_evaluated": count,
        "post_history_source": post_history_source,
        "data_source": history_data_source,
        "coefficient_of_variation": cv,
        "mean_post_interactions": round(mean_val, 2),
        "std_post_interactions": round(std_val, 2),
        "min_post_interactions": int(round(min(post_interactions))),
        "max_post_interactions": int(round(max(post_interactions))),
        "mean_post_er_pct": round(statistics.mean(post_ers), 3) if post_ers else None,
        "small_sample_warning": count < 4,
        "provenance": "calculated",
        "explanation": (
            f"Computed from {count} post(s) using Coefficient of Variation (CV = std/mean = {cv:.3f}). "
            + ("Small sample (< 4 posts); interpret with moderate confidence." if count < 4 else "")
        ).strip(),
    }


def _compute_estimated_reach_metric(
    influencer: Dict[str, Any],
    data_source_type: str,
) -> Dict[str, Any]:
    followers = int(influencer.get("followers") or 0)
    tier = str(influencer.get("follower_tier") or "micro").strip().lower() or "micro"
    r_min, r_max = CampaignPerformancePredictor.TIER_REACH_RATIOS.get(tier, (0.12, 0.22))
    avg_views = _safe_non_neg_number(influencer.get("average_views"))

    if avg_views is not None and avg_views > 0.0:
        midpoint = int(round(avg_views))
        min_reach = int(round(avg_views * 0.85))
        max_reach = int(round(avg_views * 1.15))
        method = "observed_historical_views"
        provenance = (
            "simulated"
            if data_source_type.lower() in {"synthetic", "instagram_simulated"}
            else "observed"
        )

        # Score blends observed reach scale with view efficiency relative to tier expectation
        expected_tier_mid = max(1.0, followers * ((r_min + r_max) / 2.0)) if followers > 0 else midpoint
        efficiency = midpoint / expected_tier_mid
        eff_score = min(100.0, max(20.0, 50.0 + (efficiency - 1.0) * 32.0))
        scale_score = min(100.0, max(20.0, (math.log10(max(10.0, float(midpoint))) / 6.0) * 100.0))
        reach_score = round(max(15.0, min(100.0, (0.55 * eff_score) + (0.45 * scale_score))), 2)
        basis = f"Observed historical average_views ({midpoint:,}) across creator content"
    elif followers > 0:
        min_reach = int(round(followers * r_min))
        max_reach = int(round(followers * r_max))
        midpoint = int(round((min_reach + max_reach) / 2.0))
        method = "tier_benchmark_fallback"
        provenance = "estimated"
        scale_score = min(85.0, max(15.0, (math.log10(max(10.0, float(midpoint))) / 6.0) * 85.0))
        # Missing views cannot match verified view scores cleanly capped at 75
        reach_score = round(min(75.0, max(15.0, scale_score)), 2)
        basis = (
            f"Average views unavailable; fallback to {tier} follower-tier reach ratio "
            f"({round(r_min * 100)}%-{round(r_max * 100)}%)"
        )
    else:
        return {
            "score": None,
            "status": "insufficient_data",
            "estimated_reach_midpoint": None,
            "estimated_reach_range": None,
            "reach_method": "unavailable",
            "followers_equated_to_reach": False,
            "provenance": "unavailable",
            "basis": "Both average_views and follower count are missing or zero.",
        }

    return {
        "score": reach_score,
        "status": "available",
        "estimated_reach_midpoint": midpoint,
        "estimated_reach_range": {"min": min_reach, "max": max_reach},
        "reach_method": method,
        "observed_average_views": int(round(avg_views)) if avg_views is not None else None,
        "followers_count": followers if followers > 0 else None,
        "followers_equated_to_reach": False,
        "provenance": provenance,
        "basis": basis,
    }


def _compute_expected_interactions_metric(
    influencer: Dict[str, Any],
    reach_info: Dict[str, Any],
    eng_info: Dict[str, Any],
) -> Dict[str, Any]:
    followers = int(influencer.get("followers") or 0)
    obs_likes = _safe_non_neg_number(influencer.get("average_likes"))
    obs_comments = _safe_non_neg_number(influencer.get("average_comments"))
    eff_er = eng_info.get("effective_engagement_rate")
    reach_mid = reach_info.get("estimated_reach_midpoint")

    if eff_er is None or followers <= 0 or reach_mid is None:
        return {
            "status": "insufficient_data",
            "prediction_type": "estimated_expected_interactions",
            "is_observed_history": False,
            "expected_total_interactions": None,
            "expected_total_range": None,
            "expected_likes": None,
            "expected_comments": None,
            "observed_average_likes": int(round(obs_likes)) if obs_likes is not None else None,
            "observed_average_comments": int(round(obs_comments)) if obs_comments is not None else None,
            "provenance": "unavailable",
            "note": "Requires valid follower count, engagement rate, and estimated reach.",
        }

    tier = str(influencer.get("follower_tier") or "micro").strip().lower() or "micro"
    r_min, r_max = CampaignPerformancePredictor.TIER_REACH_RATIOS.get(tier, (0.12, 0.22))
    tier_mid_reach = max(1.0, followers * ((r_min + r_max) / 2.0))

    if reach_info.get("reach_method") == "observed_historical_views":
        reach_adjustment = max(0.50, min(1.50, float(reach_mid) / tier_mid_reach))
    else:
        reach_adjustment = 1.0

    baseline_total = followers * (float(eff_er) / 100.0)
    predicted_total = max(0, int(round(baseline_total * reach_adjustment)))

    if obs_likes is not None and obs_comments is not None and (obs_likes + obs_comments) > 0:
        like_share = float(obs_likes) / float(obs_likes + obs_comments)
        split_source = "observed_like_comment_ratio"
    else:
        like_share = 0.95
        split_source = "industry_benchmark_split"

    expected_likes = int(round(predicted_total * like_share))
    expected_comments = max(0, predicted_total - expected_likes)

    return {
        "status": "estimated",
        "prediction_type": "estimated_expected_interactions",
        "is_observed_history": False,
        "expected_total_interactions": predicted_total,
        "expected_total_range": {
            "min": int(round(predicted_total * 0.85)),
            "max": int(round(predicted_total * 1.25)),
        },
        "expected_likes": expected_likes,
        "expected_comments": expected_comments,
        "split_source": split_source,
        "observed_average_likes": int(round(obs_likes)) if obs_likes is not None else None,
        "observed_average_comments": int(round(obs_comments)) if obs_comments is not None else None,
        "assumptions": {
            "effective_engagement_rate_pct": eff_er,
            "reach_adjustment_factor": round(reach_adjustment, 3),
            "reach_method": reach_info.get("reach_method"),
        },
        "provenance": "estimated",
        "note": (
            "Predicted campaign interactions distinguish forward-looking estimates from observed historical post averages."
        ),
    }


def _compute_estimated_campaign_roi(
    influencer: Dict[str, Any],
    reach_info: Dict[str, Any],
    roi_assumptions: Dict[str, Any],
    campaign_cost: Optional[float],
) -> Dict[str, Any]:
    explicit_cost: Optional[float] = None
    cost_source = "unavailable"
    if campaign_cost is not None:
        if isinstance(campaign_cost, bool):
            raise ValueError("'campaign_cost' must be numeric.")
        c_val = float(campaign_cost)
        if not math.isfinite(c_val) or c_val < 0.0:
            raise ValueError("'campaign_cost' must be finite and non-negative.")
        explicit_cost = c_val
        cost_source = "caller_provided" if c_val > 0 else "caller_provided_zero"
    else:
        profile_price = _safe_non_neg_number(influencer.get("estimated_collaboration_price"))
        if profile_price is not None and profile_price > 0:
            explicit_cost = profile_price
            cost_source = (
                "creator_estimated_rate"
                if influencer.get("price_is_estimated")
                else "creator_rate_card"
            )
        else:
            raw_rate, _rate_basis = estimate_collaboration_rate(influencer)
            est_rate = _safe_non_neg_number(raw_rate)
            if est_rate is not None and est_rate > 0:
                explicit_cost = est_rate
                cost_source = "tier_rate_heuristic"

    aov = roi_assumptions.get("average_order_value")
    ctr = float(roi_assumptions["ctr"])
    cvr = float(roi_assumptions["conversion_rate"])
    margin = float(roi_assumptions["profit_margin"])
    reach_mid = reach_info.get("estimated_reach_midpoint")

    missing_inputs: List[str] = []
    if explicit_cost is None or explicit_cost <= 0.0:
        missing_inputs.append("campaign_cost (> 0)")
    if aov is None or float(aov) <= 0.0:
        missing_inputs.append("average_order_value (> 0)")
    if reach_mid is None or float(reach_mid) <= 0.0:
        missing_inputs.append("estimated_reach (> 0)")

    base_assumptions = {
        "ctr": ctr,
        "conversion_rate": cvr,
        "average_order_value": aov,
        "profit_margin": margin,
        "campaign_cost": round(explicit_cost, 2) if explicit_cost is not None else None,
        "cost_source": cost_source,
    }

    if missing_inputs:
        return {
            "status": "insufficient_data",
            "roi_type": "scenario_based_roi",
            "is_actual_roi": False,
            "included_in_overall_score": False,
            "missing_inputs": missing_inputs,
            "assumptions": base_assumptions,
            "estimated_clicks": None,
            "estimated_orders": None,
            "estimated_revenue": None,
            "estimated_gross_profit": None,
            "estimated_net_profit": None,
            "estimated_roi_pct": None,
            "estimated_roas": None,
            "provenance": "unavailable",
            "disclaimer": ROI_DISCLAIMER,
        }

    est_clicks = float(reach_mid) * ctr
    est_orders = est_clicks * cvr
    est_revenue = est_orders * float(aov)
    est_gross_profit = est_revenue * margin
    net_profit = est_gross_profit - float(explicit_cost)
    roi_pct = (net_profit / float(explicit_cost)) * 100.0
    roas = est_revenue / float(explicit_cost)

    return {
        "status": "scenario_estimated",
        "roi_type": "scenario_based_roi",
        "is_actual_roi": False,
        "included_in_overall_score": False,
        "missing_inputs": [],
        "assumptions": base_assumptions,
        "estimated_clicks": round(est_clicks, 1),
        "estimated_orders": round(est_orders, 2),
        "estimated_revenue": round(est_revenue, 2),
        "estimated_gross_profit": round(est_gross_profit, 2),
        "estimated_net_profit": round(net_profit, 2),
        "estimated_roi_pct": round(roi_pct, 2),
        "estimated_roas": round(roas, 2),
        "provenance": "scenario_estimated",
        "disclaimer": ROI_DISCLAIMER,
    }


def _compute_confidence_and_data_quality(
    influencer: Dict[str, Any],
    data_source_type: str,
    candidate_source: str,
    component_scores: Dict[str, Optional[float]],
    consistency_info: Dict[str, Any],
    reach_info: Dict[str, Any],
) -> Dict[str, Any]:
    missing_fields = list(influencer.get("missing_fields") or ())
    if not missing_fields and "data_completeness" not in influencer:
        _conf_est, completeness_status, inferred_missing, _anom = evaluate_data_completeness(influencer)
        missing_fields = inferred_missing
    else:
        completeness_status = str(influencer.get("data_completeness") or "complete")

    core_missing, optional_missing = split_missing_fields(missing_fields)
    core_ratio = max(0.0, 1.0 - (len(core_missing) / 6.0))
    opt_ratio = max(0.0, 1.0 - (len(optional_missing) / 6.0))

    post_count = int(
        consistency_info.get("post_count_evaluated")
        or influencer.get("post_count")
        or 0
    )
    if post_count >= 4:
        post_pts = 15.0
    elif post_count >= 2:
        post_pts = 10.0
    elif post_count == 1:
        post_pts = 4.0
    else:
        post_pts = 0.0

    views_pts = 10.0 if reach_info.get("reach_method") == "observed_historical_views" else 0.0
    demo_ok = (
        isinstance(influencer.get("audience_age"), dict) and bool(influencer.get("audience_age"))
    ) or (
        isinstance(influencer.get("audience_gender_distribution"), dict)
        and bool(influencer.get("audience_gender_distribution"))
    )
    demo_pts = 10.0 if demo_ok else 0.0

    data_quality_score = round(
        max(
            15.0,
            min(100.0, (core_ratio * 45.0) + (opt_ratio * 20.0) + post_pts + views_pts + demo_pts),
        ),
        2,
    )

    score_candidates = {**component_scores, "data_quality": data_quality_score}
    active_count = sum(1 for v in score_candidates.values() if v is not None)
    coverage_ratio = active_count / len(DEFAULT_PERFORMANCE_WEIGHTS)

    confidence_score = round(
        max(15.0, min(100.0, (0.65 * data_quality_score) + (0.35 * (coverage_ratio * 100.0)))),
        2,
    )
    if confidence_score >= 78.0:
        confidence_level = "high"
    elif confidence_score >= 55.0:
        confidence_level = "medium"
    else:
        confidence_level = "low"

    likes_obs = _safe_non_neg_number(influencer.get("average_likes"))
    comments_obs = _safe_non_neg_number(influencer.get("average_comments"))
    price_val = _safe_non_neg_number(influencer.get("estimated_collaboration_price"))

    metric_provenance = {
        "engagement_rate": (
            "calculated"
            if (likes_obs is not None and comments_obs is not None and int(influencer.get("followers") or 0) > 0)
            else ("estimated" if influencer.get("engagement_rate") is not None else "unavailable")
        ),
        "estimated_reach": reach_info.get("provenance", "unavailable"),
        "consistency": consistency_info.get("provenance", "unavailable"),
        "expected_interactions": "estimated" if reach_info.get("estimated_reach_midpoint") else "unavailable",
        "collaboration_price": (
            "estimated"
            if influencer.get("price_is_estimated")
            else ("observed" if price_val is not None else "unavailable")
        ),
        "audience_demographics": (
            "simulated"
            if (demo_ok and data_source_type.lower() in {"synthetic", "simulated", "instagram_simulated"})
            else ("observed" if demo_ok else "unavailable")
        ),
    }

    return {
        "data_quality_score": data_quality_score,
        "confidence_score": confidence_score,
        "confidence_level": confidence_level,
        "active_component_count": active_count,
        "total_component_count": len(DEFAULT_PERFORMANCE_WEIGHTS),
        "data_source_type": data_source_type,
        "data_source": (
            influencer.get("data_source")
            or ("synthetic" if data_source_type.upper() == "SYNTHETIC" else data_source_type.lower())
        ),
        "candidate_source": candidate_source,
        "data_freshness": influencer.get("data_freshness") or "unknown",
        "profile_completeness": completeness_status,
        "missing_core_fields": core_missing,
        "missing_optional_telemetry": optional_missing,
        "post_count": int(influencer.get("post_count") or post_count),
        "post_history_evaluated": int(consistency_info.get("post_count_evaluated") or 0),
        "post_history_source": consistency_info.get("post_history_source", "unavailable"),
        "metric_provenance": metric_provenance,
        "confidence_independent_from_fraud_risk": True,
    }


def analyze_influencer_performance_intelligence(
    influencer: Dict[str, Any],
    *,
    product: Optional[Dict[str, Any]] = None,
    matching_engine: Optional[Any] = None,
    cohort_influencers: Optional[Sequence[Dict[str, Any]]] = None,
    anomaly_report: Optional[Dict[str, Any]] = None,
    weights: Optional[Dict[str, Any]] = None,
    roi_assumptions: Optional[Dict[str, Any]] = None,
    campaign_cost: Optional[float] = None,
    matching_mode: Optional[str] = None,
    _pre_enriched_product: Optional[Dict[str, Any]] = None,
    _pre_prod_ctx: Optional[Dict[str, Any]] = None,
    _cohort_er_index: Optional[CohortERIndex] = None,
    _content_relevance_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Computes the 8-metric Performance Intelligence profile + overall renormalized score."""
    if not isinstance(influencer, dict):
        raise ValueError("'influencer' must be a dictionary.")

    norm_weights = validate_performance_weights(weights)
    norm_roi = validate_roi_assumptions(roi_assumptions)
    enriched_product = (
        _pre_enriched_product
        if _pre_enriched_product is not None
        else _build_enriched_product_context(product)
    )

    raw_dst = str(influencer.get("data_source_type") or "").strip()
    default_source = "synthetic_dataset" if raw_dst.upper() == "SYNTHETIC" else "custom"
    candidate_source = str(influencer.get("candidate_source") or default_source)
    data_source_type = raw_dst or ("synthetic" if candidate_source == "synthetic_dataset" else "custom")

    effective_cohort: Optional[Sequence[Dict[str, Any]]] = cohort_influencers
    if effective_cohort is None and matching_engine is not None:
        effective_cohort = getattr(matching_engine, "influencers", None)

    resolved_anomaly = anomaly_report
    if resolved_anomaly is None and matching_engine is not None:
        getter = getattr(matching_engine, "get_cached_anomaly_report", None)
        if callable(getter):
            resolved_anomaly = getter(influencer)
    if resolved_anomaly is None:
        detector = getattr(matching_engine, "anomaly_detector", None) if matching_engine else None
        if detector is not None:
            resolved_anomaly = detector.analyze(influencer)
        else:
            resolved_anomaly = detect_influencer_anomalies(influencer)

    eng_health = analyze_engagement_health(influencer)
    hist_eng = _compute_historical_engagement_metric(
        influencer,
        eng_health,
        effective_cohort,
        data_source_type,
        cohort_er_index=_cohort_er_index,
    )
    aud_quality = _compute_audience_quality_metric(
        influencer,
        eng_health,
        resolved_anomaly,
        enriched_product,
        prod_ctx=_pre_prod_ctx,
    )
    if _content_relevance_override is not None:
        content_rel = dict(_content_relevance_override)
    else:
        content_rel = _compute_content_relevance_metric(
            influencer,
            enriched_product,
            matching_engine=matching_engine,
            candidate_source=candidate_source,
            external_cohort=cohort_influencers,
            matching_mode=matching_mode,
        )
    consistency = _compute_consistency_metric(
        influencer,
        candidate_source=candidate_source,
        data_source_type=data_source_type,
    )
    est_reach = _compute_estimated_reach_metric(influencer, data_source_type)
    exp_interactions = _compute_expected_interactions_metric(influencer, est_reach, hist_eng)
    est_roi = _compute_estimated_campaign_roi(
        influencer, est_reach, norm_roi, campaign_cost
    )

    raw_component_scores: Dict[str, Optional[float]] = {
        "historical_engagement": hist_eng["score"],
        "audience_quality": aud_quality["score"],
        "content_relevance": content_rel["score"],
        "consistency": consistency["score"],
        "estimated_reach": est_reach["score"],
    }
    confidence_dq = _compute_confidence_and_data_quality(
        influencer=influencer,
        data_source_type=data_source_type,
        candidate_source=candidate_source,
        component_scores=raw_component_scores,
        consistency_info=consistency,
        reach_info=est_reach,
    )
    raw_component_scores["data_quality"] = confidence_dq["data_quality_score"]

    # Exclude unavailable (None) components & renormalize weights cleanly
    active_keys = [k for k in DEFAULT_PERFORMANCE_WEIGHTS if raw_component_scores.get(k) is not None]
    excluded_components: Dict[str, str] = {}
    for k in DEFAULT_PERFORMANCE_WEIGHTS:
        if raw_component_scores.get(k) is None:
            if k == "content_relevance":
                excluded_components[k] = str(content_rel.get("status") or "unavailable")
            elif k == "consistency":
                excluded_components[k] = str(consistency.get("status") or "unavailable")
            elif k == "historical_engagement":
                excluded_components[k] = str(hist_eng.get("status") or "unavailable")
            elif k == "estimated_reach":
                excluded_components[k] = str(est_reach.get("status") or "unavailable")
            else:
                excluded_components[k] = "unavailable"

    active_weight_sum = sum(norm_weights[k] for k in active_keys)
    effective_weights: Dict[str, float] = {}
    weighted_contributions: Dict[str, float] = {}

    if active_keys and active_weight_sum > 0.0:
        for k in active_keys:
            w_eff = norm_weights[k] / active_weight_sum
            effective_weights[k] = round(w_eff, 4)
            weighted_contributions[k] = round(float(raw_component_scores[k]) * w_eff, 2)
        overall_score = round(sum(weighted_contributions.values()), 2)
    else:
        overall_score = 0.0

    if overall_score >= 80.0:
        perf_band = "Strong Performance Potential"
    elif overall_score >= 65.0:
        perf_band = "Solid Performance Fit"
    elif overall_score >= 48.0:
        perf_band = "Moderate / Selective Performance"
    else:
        perf_band = "Low / Incomplete Performance Evidence"

    # Build concise explainable summary
    highlights: List[str] = []
    caveats: List[str] = []
    if hist_eng["score"] is not None:
        highlights.append(
            f"Historical engagement score {hist_eng['score']}/100 "
            f"(authoritative ER {hist_eng['effective_engagement_rate']}% vs {hist_eng['tier_benchmark_er']}% tier benchmark)."
        )
    if content_rel["score"] is not None:
        highlights.append(
            f"Content relevance score {content_rel['score']}/100 ({content_rel.get('matching_mode')})."
        )
    if consistency["score"] is not None:
        highlights.append(
            f"Post-level consistency {consistency['score']}/100 across {consistency['post_count_evaluated']} posts (CV={consistency['coefficient_of_variation']})."
        )
    else:
        caveats.append(
            f"Consistency excluded ({consistency['status']}): {consistency['post_count_evaluated']} evaluated post(s)."
        )
    if content_rel["score"] is None:
        caveats.append("Content relevance excluded (no product context supplied); weights renormalized cleanly.")
    if est_reach.get("reach_method") == "tier_benchmark_fallback":
        caveats.append("Estimated reach uses follower-tier benchmark because historical average_views are unavailable.")
    if est_roi["status"] == "insufficient_data":
        caveats.append(
            f"Scenario ROI unavailable (missing: {', '.join(est_roi['missing_inputs'])})."
        )

    return {
        "influencer_id": str(influencer.get("influencer_id") or ""),
        "external_creator_id": influencer.get("external_creator_id"),
        "instagram_handle": influencer.get("instagram_handle"),
        "name": influencer.get("name"),
        "content_niche": influencer.get("content_niche"),
        "canonical_niche": canonicalize_niche(
            influencer.get("canonical_niche") or influencer.get("content_niche") or ""
        ),
        "follower_tier": influencer.get("follower_tier"),
        "followers": int(influencer.get("followers") or 0),
        "candidate_source": candidate_source,
        "data_source_type": data_source_type,
        "data_source": confidence_dq["data_source"],
        "overall_performance_score": overall_score,
        "performance_band": perf_band,
        "component_scores": {
            "historical_engagement_score": hist_eng["score"],
            "audience_quality_score": aud_quality["score"],
            "content_relevance_score": content_rel["score"],
            "consistency_score": consistency["score"],
            "estimated_reach_score": est_reach["score"],
            "data_quality_score": confidence_dq["data_quality_score"],
        },
        "weights_configured": {k: round(v, 4) for k, v in norm_weights.items()},
        "weights_used": effective_weights,
        "weighted_contributions": weighted_contributions,
        "excluded_components": excluded_components,
        "roi_and_interactions_excluded_from_score": True,
        "metrics": {
            "historical_engagement": hist_eng,
            "audience_quality": aud_quality,
            "content_relevance": content_rel,
            "consistency": consistency,
            "estimated_reach": est_reach,
            "expected_interactions": exp_interactions,
            "estimated_campaign_roi": est_roi,
            "confidence_and_data_quality": confidence_dq,
        },
        "trust_radar_context": {
            "anomaly_status": resolved_anomaly.get("anomaly_status", "Normal Pattern"),
            "anomaly_risk_score": resolved_anomaly.get("anomaly_risk_score", 0.0),
            "trust_radar_notes": list(resolved_anomaly.get("flags") or ()),
        },
        "summary": {
            "highlights": highlights,
            "caveats": caveats,
        },
        "disclaimer": PERFORMANCE_INTELLIGENCE_DISCLAIMER,
    }
