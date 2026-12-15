"""Bridge service connecting Instagram simulation creators to DealSense AI."""

import math
import sys
import threading
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from backend.core.config import PROJECT_ROOT
from backend.models.sim_models import SimContent, SimCreator, SimUsername
from backend.services.username_registry import normalize_username, registry_exists, resolve_creator

DEALSENSE_ROOT = PROJECT_ROOT / "dealsense"

_ENGINE_LOCK = threading.Lock()
_MATCHING_ENGINE: Any = None
_CAMPAIGN_PREDICTOR: Any = None
_CAMPAIGN_OPTIMIZER: Any = None
_PERFORMANCE_MODEL: Any = None


def _ensure_dealsense_on_path() -> None:
    dealsense_str = str(DEALSENSE_ROOT)
    if dealsense_str not in sys.path:
        sys.path.insert(0, dealsense_str)


def is_engine_initialized() -> bool:
    """Return True if the SmartMatchingEngine singleton has already been loaded."""
    return _MATCHING_ENGINE is not None


def preload_ai_engine(
    preload_instagram_cache: bool = True,
    sim_db: Optional[Session] = None,
) -> Dict[str, Any]:
    """Safely initializes AI singletons and warms external creator caches for low first-request latency."""
    engine = get_matching_engine()
    get_campaign_predictor()
    get_performance_model()

    external_candidates: List[Dict[str, Any]] = []
    if preload_instagram_cache:
        from backend.database.sim_db import SessionLocal

        owns_db = sim_db is None
        db = SessionLocal() if owns_db else sim_db
        try:
            creators = load_instagram_creators(db)
            if creators:
                external_candidates = adapt_creators_for_ai(creators)
        except Exception:
            external_candidates = []
        finally:
            if owns_db:
                db.close()

    warmup = engine.warm_external_cache(external_candidates=external_candidates or None)
    return {
        "engine_initialized": True,
        **warmup,
    }


def get_matching_engine() -> Any:
    """Return a lazily initialized, thread-safe SmartMatchingEngine singleton."""
    global _MATCHING_ENGINE
    if _MATCHING_ENGINE is not None:
        return _MATCHING_ENGINE

    with _ENGINE_LOCK:
        if _MATCHING_ENGINE is not None:
            return _MATCHING_ENGINE

        _ensure_dealsense_on_path()
        from ai_engine.recommendation.matching_engine import SmartMatchingEngine

        dataset_path = DEALSENSE_ROOT / "ai_engine" / "datasets" / "processed" / "unified_influencers.json"
        nlp_model_path = DEALSENSE_ROOT / "ai_engine" / "artifacts" / "nlp_vectorizer.joblib"
        semantic_model_dir = DEALSENSE_ROOT / "ai_engine" / "artifacts" / "models" / "all-MiniLM-L6-v2"

        _MATCHING_ENGINE = SmartMatchingEngine(
            dataset_path=str(dataset_path),
            nlp_model_path=str(nlp_model_path),
            semantic_model_path=str(semantic_model_dir) if semantic_model_dir.exists() else None,
            defer_synthetic_embeddings=True,
        )
        return _MATCHING_ENGINE


def get_campaign_predictor() -> Any:
    """Return a lazily initialized CampaignPerformancePredictor singleton."""
    global _CAMPAIGN_PREDICTOR
    if _CAMPAIGN_PREDICTOR is not None:
        return _CAMPAIGN_PREDICTOR

    with _ENGINE_LOCK:
        if _CAMPAIGN_PREDICTOR is not None:
            return _CAMPAIGN_PREDICTOR
        _ensure_dealsense_on_path()
        from ai_engine.prediction.campaign_predictor import CampaignPerformancePredictor

        _CAMPAIGN_PREDICTOR = CampaignPerformancePredictor()
        return _CAMPAIGN_PREDICTOR


def get_campaign_optimizer() -> Any:
    """Return a lazily initialized CampaignOptimizer wired to the shared engine."""
    global _CAMPAIGN_OPTIMIZER
    if _CAMPAIGN_OPTIMIZER is not None:
        return _CAMPAIGN_OPTIMIZER

    engine = get_matching_engine()
    predictor = get_campaign_predictor()
    with _ENGINE_LOCK:
        if _CAMPAIGN_OPTIMIZER is not None:
            return _CAMPAIGN_OPTIMIZER
        _ensure_dealsense_on_path()
        from ai_engine.recommendation.campaign_optimizer import CampaignOptimizer

        _CAMPAIGN_OPTIMIZER = CampaignOptimizer(
            matching_engine=engine,
            performance_predictor=predictor,
        )
        return _CAMPAIGN_OPTIMIZER


class _DisabledLegacyPerformanceModel:
    """Explicit placeholder keeping the legacy Joblib predictor disabled."""

    disabled = True
    available = False
    status = "disabled_legacy_joblib_predictor"
    source = "disabled_legacy_joblib_predictor"

    def predict_score(self, _influencer_data: Any) -> None:
        """Abstain cleanly instead of loading legacy serialized Joblib artifacts."""
        return None


def get_performance_model() -> Any:
    """Return a disabled placeholder for the legacy Joblib performance predictor."""
    global _PERFORMANCE_MODEL
    if _PERFORMANCE_MODEL is not None:
        return _PERFORMANCE_MODEL

    with _ENGINE_LOCK:
        if _PERFORMANCE_MODEL is not None:
            return _PERFORMANCE_MODEL
        _PERFORMANCE_MODEL = _DisabledLegacyPerformanceModel()
        return _PERFORMANCE_MODEL


def load_instagram_creators(
    sim_db: Session,
    niche: Optional[str] = None,
    is_demo: Optional[bool] = None,
    search: Optional[str] = None,
    limit: Optional[int] = None,
) -> List[SimCreator]:
    """Load SimCreator records with eager-loaded public contents (never unguarded comments)."""
    query = sim_db.query(SimCreator).filter(SimCreator.is_active.is_(True)).options(
        selectinload(SimCreator.contents)
    )
    if is_demo is not None:
        query = query.filter(SimCreator.is_demo_creator == is_demo)
    if niche and niche.strip():
        query = query.filter(SimCreator.niche.ilike(f"%{niche.strip()}%"))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                SimCreator.handle.ilike(pattern),
                SimCreator.display_name.ilike(pattern),
                SimCreator.niche.ilike(pattern),
            )
        )
    query = query.order_by(
        SimCreator.is_demo_creator.desc().nulls_last(),
        SimCreator.follower_count.desc().nulls_last(),
        SimCreator.id.asc(),
    )
    if limit is not None:
        query = query.limit(limit)
    return query.all()


def resolve_instagram_creator(
    sim_db: Session,
    handle_or_id: str,
) -> Optional[SimCreator]:
    """Find an active creator by stable ID, canonical handle or historical alias."""
    return resolve_creator(
        sim_db, handle_or_id, options=(selectinload(SimCreator.contents),)
    )


def adapt_creators_for_ai(creators: Sequence[SimCreator]) -> List[Dict[str, Any]]:
    """Convert SimCreator ORM objects into canonical DealSense AI creator dicts."""
    _ensure_dealsense_on_path()
    from ai_engine.integration.instagram_adapter import adapt_instagram_creators

    return adapt_instagram_creators(creators)


def adapt_creator_for_ai(creator: SimCreator) -> Dict[str, Any]:
    """Convert a single SimCreator ORM object into DealSense AI's canonical creator dict."""
    _ensure_dealsense_on_path()
    from ai_engine.integration.instagram_adapter import adapt_instagram_creator

    return adapt_instagram_creator(creator)


def adapt_synthetic_creators_for_ai(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalize synthetic dataset records into the common DealSense AI creator schema."""
    _ensure_dealsense_on_path()
    from ai_engine.integration.instagram_adapter import adapt_synthetic_influencers

    return adapt_synthetic_influencers(records)


def _visible_synthetic_creators(sim_db: Session, records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Keep synthetic fixtures separate while excluding known inactive aliases and mapped IDs."""
    inactive = sim_db.query(SimCreator.id, SimCreator.handle, SimCreator.previous_handle).filter(
        SimCreator.is_active.is_(False)
    ).all()
    handles = {key for _, handle, alias in inactive for value in (handle, alias)
               if (key := normalize_username(value))}
    if inactive and registry_exists(sim_db):
        handles.update(key for key, in sim_db.query(SimUsername.username_key).filter(
            SimUsername.creator_id.in_([creator_id for creator_id, _, _ in inactive])
        ))
    ids = {f"ig_sim_{creator_id}" for creator_id, _, _ in inactive}
    external_ids = {str(creator_id) for creator_id, _, _ in inactive}
    return [
        creator for creator in records
        if normalize_username(creator.get("instagram_handle") or creator.get("handle")) not in handles
        and str(creator.get("influencer_id") or creator.get("id") or "").strip().lower() not in ids
        and str(creator.get("external_creator_id") or "").strip() not in external_ids
    ]


def _visible_candidate_ids(
    requested: Optional[Sequence[str]], source: str, all_synthetic: Sequence[Dict[str, Any]],
    visible_synthetic: Sequence[Dict[str, Any]], instagram: Sequence[Dict[str, Any]],
) -> Optional[Sequence[str]]:
    if source == "instagram_backend" or len(all_synthetic) == len(visible_synthetic):
        return requested
    allowed = {
        str(creator[key]) for creator in (*visible_synthetic, *instagram)
        for key in ("influencer_id", "external_creator_id") if creator.get(key) is not None
    }
    return sorted(allowed if requested is None else allowed.intersection(requested))


def _resolve_candidate_for_ai(
    sim_db: Session,
    identifier: str,
    candidate_source: str = "combined",
) -> Optional[Dict[str, Any]]:
    source_norm = str(candidate_source or "combined").strip().lower()
    if source_norm in {"instagram_backend", "combined"}:
        creator = resolve_instagram_creator(sim_db, identifier)
        if creator is not None:
            return adapt_creator_for_ai(creator)

    if source_norm in {"synthetic_dataset", "combined"}:
        engine = get_matching_engine()
        ident = (identifier or "").strip()
        ident_handle = ident if ident.startswith("@") else f"@{ident}"
        for inf in _visible_synthetic_creators(sim_db, engine.influencers):
            if inf.get("influencer_id") == ident or (
                str(inf.get("instagram_handle") or "").lower() == ident_handle.lower()
            ):
                _ensure_dealsense_on_path()
                from ai_engine.integration.instagram_adapter import adapt_synthetic_influencer

                return adapt_synthetic_influencer(inf)
    return None


_IG_DETECTOR_CACHE: Dict[str, Any] = {}
_IG_DETECTOR_LOCK = threading.Lock()


def build_instagram_cohort_detector(
    sim_db: Session,
    preloaded_adapted: Optional[Sequence[Dict[str, Any]]] = None,
) -> Any:
    """Fits (with fingerprint-keyed caching) an InfluencerAnomalyDetector on Instagram creators."""
    _ensure_dealsense_on_path()
    import hashlib
    import json
    from ai_engine.intelligence.fraud_detector import InfluencerAnomalyDetector

    cohort = (
        list(preloaded_adapted)
        if preloaded_adapted is not None
        else adapt_creators_for_ai(load_instagram_creators(sim_db))
    )
    if not cohort:
        return InfluencerAnomalyDetector().fit(cohort)

    fp_payload = json.dumps(
        [
            (
                c.get("influencer_id"),
                c.get("followers"),
                c.get("follower_tier"),
                c.get("average_likes"),
                c.get("average_comments"),
                c.get("average_views"),
                c.get("engagement_rate"),
                c.get("reported_engagement_rate"),
                c.get("fake_followers_pct"),
            )
            for c in cohort
        ],
        sort_keys=True,
        default=str,
    )
    cache_key = hashlib.sha256(fp_payload.encode("utf-8")).hexdigest()
    with _IG_DETECTOR_LOCK:
        cached = _IG_DETECTOR_CACHE.get(cache_key)
        if cached is not None:
            return cached

    detector = InfluencerAnomalyDetector().fit(cohort)
    with _IG_DETECTOR_LOCK:
        if len(_IG_DETECTOR_CACHE) >= 4:
            _IG_DETECTOR_CACHE.pop(next(iter(_IG_DETECTOR_CACHE)))
        _IG_DETECTOR_CACHE[cache_key] = detector
    return detector


def analyze_instagram_creator_with_ai(
    sim_db: Session,
    handle_or_id: str,
    weights: Optional[Dict[str, float]] = None,
    candidate_source: str = "combined",
) -> Optional[Dict[str, Any]]:
    """Run DealSense AI influencer intelligence, audience quality, and performance prediction."""
    source_norm = str(candidate_source or "combined").strip().lower()
    if source_norm not in {"instagram_backend", "synthetic_dataset", "combined"}:
        raise ValueError(
            "'candidate_source' must be one of: instagram_backend, synthetic_dataset, combined."
        )

    adapted = _resolve_candidate_for_ai(sim_db, handle_or_id, candidate_source=source_norm)
    if adapted is None:
        return None

    _ensure_dealsense_on_path()
    from ai_engine.intelligence.audience_quality_analyzer import analyze_audience_quality
    from ai_engine.intelligence.influencer_analyzer import analyze_influencer_profile

    if adapted.get("candidate_source") == "instagram_backend":
        cohort_detector = build_instagram_cohort_detector(sim_db)
        anomaly_report = cohort_detector.analyze(adapted)
    else:
        engine = get_matching_engine()
        anomaly_report = engine.anomaly_detector.analyze(adapted)

    profile_analysis = analyze_influencer_profile(adapted, anomaly_report=anomaly_report)
    perf_model = get_performance_model()
    predicted_perf = perf_model.predict_score(adapted)
    profile_analysis["predicted_performance_score"] = predicted_perf
    profile_analysis["performance_model_status"] = getattr(perf_model, "status", "active")
    audience_quality = analyze_audience_quality(
        adapted,
        anomaly_report=anomaly_report,
        weights=weights,
        observed_only=True,
    )

    return {
        "creator": adapted,
        "profile_analysis": profile_analysis,
        "audience_quality": audience_quality,
        "predicted_performance_score": predicted_perf,
        "performance_model_status": getattr(perf_model, "status", "active"),
    }


def list_unified_creators(
    sim_db: Session,
    candidate_source: str = "combined",
    niche: Optional[str] = None,
    is_demo: Optional[bool] = None,
    search: Optional[str] = None,
    page: Optional[int] = None,
    page_size: Optional[int] = None,
    limit: Optional[int] = None,
    offset: int = 0,
) -> Dict[str, Any]:
    """Return normalized creators from Instagram, Synthetic, or deduplicated Combined pool."""
    _ensure_dealsense_on_path()
    from ai_engine.integration.instagram_adapter import build_combined_creator_pool
    from ai_engine.preprocessing.influencer_preprocessing import canonicalize_niche

    source_norm = str(candidate_source or "combined").strip().lower()
    if source_norm not in {"instagram_backend", "synthetic_dataset", "combined"}:
        raise ValueError(
            "'candidate_source' must be one of: instagram_backend, synthetic_dataset, combined."
        )

    ig_adapted: List[Dict[str, Any]] = []
    if source_norm in {"instagram_backend", "combined"}:
        ig_rows = load_instagram_creators(sim_db=sim_db, is_demo=is_demo)
        ig_adapted = adapt_creators_for_ai(ig_rows)

    syn_raw: List[Dict[str, Any]] = []
    if source_norm in {"synthetic_dataset", "combined"}:
        engine = get_matching_engine()
        if not engine.influencers:
            engine.load_dataset()
        syn_raw = _visible_synthetic_creators(sim_db, engine.influencers)

    if source_norm == "instagram_backend":
        pool = ig_adapted
        pool_meta = {
            "total_before_dedup": len(ig_adapted),
            "combined_count": len(ig_adapted),
            "raw_source_counts": {"simulated_instagram": len(ig_adapted), "synthetic": 0},
            "source_counts": {"simulated_instagram": len(ig_adapted), "synthetic": 0},
            "duplicate_count": 0,
            "cross_source_duplicate_count": 0,
            "intra_source_duplicate_count": 0,
        }
    elif source_norm == "synthetic_dataset":
        syn_adapted = adapt_synthetic_creators_for_ai(syn_raw)
        pool = syn_adapted
        dup = max(0, len(syn_raw) - len(syn_adapted))
        pool_meta = {
            "total_before_dedup": len(syn_raw),
            "combined_count": len(syn_adapted),
            "raw_source_counts": {"simulated_instagram": 0, "synthetic": len(syn_raw)},
            "source_counts": {"simulated_instagram": 0, "synthetic": len(syn_adapted)},
            "duplicate_count": dup,
            "cross_source_duplicate_count": 0,
            "intra_source_duplicate_count": dup,
        }
    else:
        bundle = build_combined_creator_pool(ig_adapted, syn_raw)
        pool = bundle["creators"]
        pool_meta = {k: v for k, v in bundle.items() if k != "creators"}

    available_niches = sorted(
        {
            (
                canonicalize_niche(c.get("canonical_niche") or c.get("content_niche") or "")
                or str(c.get("content_niche") or "").strip()
            )
            for c in pool
            if (c.get("canonical_niche") or c.get("content_niche"))
        }
    )

    raw_niche_q = str(niche or "").strip().lower()
    canon_niche_q = canonicalize_niche(niche).lower() if raw_niche_q else ""
    search_q = str(search or "").strip().lower()

    filtered: List[Dict[str, Any]] = []
    for c in pool:
        if raw_niche_q:
            raw_c = str(c.get("content_niche") or "").lower()
            canon_c = canonicalize_niche(c.get("canonical_niche") or raw_c).lower()
            if not (
                raw_niche_q in raw_c
                or (canon_niche_q and canon_c == canon_niche_q)
                or raw_niche_q in canon_c
            ):
                continue
        if search_q:
            haystack = " ".join(
                str(part)
                for part in (
                    c.get("instagram_handle") or "",
                    c.get("name") or "",
                    c.get("content_niche") or "",
                    c.get("canonical_niche") or "",
                    c.get("bio") or "",
                    c.get("influencer_id") or "",
                    c.get("external_creator_id") or "",
                )
                if part
            ).lower()
            if search_q not in haystack:
                continue
        filtered.append(c)

    filtered_ig = sum(1 for c in filtered if c.get("candidate_source") == "instagram_backend")
    filtered_syn = len(filtered) - filtered_ig
    total_filtered = len(filtered)

    if page is not None or page_size is not None:
        eff_page = max(1, int(page or 1))
        eff_page_size = max(1, int(page_size or limit or 20))
        eff_offset = (eff_page - 1) * eff_page_size
        paged = filtered[eff_offset : eff_offset + eff_page_size]
        total_pages = (total_filtered + eff_page_size - 1) // eff_page_size if total_filtered > 0 else 0
    else:
        eff_offset = max(0, int(offset or 0))
        paged = filtered[eff_offset : eff_offset + limit] if limit is not None else filtered[eff_offset:]
        eff_page = 1
        eff_page_size = len(paged) if paged else (limit or total_filtered)
        total_pages = 1 if total_filtered > 0 else 0

    return {
        "candidate_source": source_norm,
        "count": len(paged),
        "total_count": total_filtered,
        "page": eff_page,
        "page_size": eff_page_size,
        "total_pages": total_pages,
        "available_niches": available_niches,
        "filtered_source_counts": {
            "simulated_instagram": filtered_ig,
            "synthetic": filtered_syn,
        },
        **pool_meta,
        "creators": paged,
    }


def prepare_enriched_product(raw_product: Dict[str, Any]) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Enrich a product payload using DealSense AI's Product NLP analyzer."""
    _ensure_dealsense_on_path()
    from ai_engine.intelligence.product_analyzer import analyze_product_requirements

    prod_dict = dict(raw_product)
    if prod_dict.get("marketing_budget") is None and prod_dict.get("budget") is not None:
        prod_dict["marketing_budget"] = prod_dict["budget"]
    if prod_dict.get("target_customer_age") is None and prod_dict.get("target_audience_age") is not None:
        prod_dict["target_customer_age"] = prod_dict["target_audience_age"]
    if prod_dict.get("target_customer_gender") is None and prod_dict.get("target_audience_gender") is not None:
        prod_dict["target_customer_gender"] = prod_dict["target_audience_gender"]

    nlp_input = {k: v for k, v in prod_dict.items() if v is not None}
    nlp_analysis = analyze_product_requirements(nlp_input)

    has_explicit_budget = prod_dict.get("marketing_budget") is not None
    prod_dict["tier_guidance_enabled"] = has_explicit_budget
    if not str(prod_dict.get("product_category") or "").strip():
        prod_dict["product_category"] = nlp_analysis["product_category"]
    if not prod_dict.get("cleaned_search_text"):
        prod_dict["cleaned_search_text"] = nlp_analysis["cleaned_search_text"]
    prod_dict.setdefault("primary_influencer_niche", nlp_analysis["primary_influencer_niche"])
    prod_dict.setdefault("extracted_keywords", nlp_analysis["extracted_keywords"])
    prod_dict.setdefault("related_niches", nlp_analysis["related_niches"])
    prod_dict["campaign_objective"] = nlp_analysis["campaign_objective"]
    prod_dict["target_demographics"] = nlp_analysis["target_demographics"]
    prod_dict["nlp_target_audience_interests"] = nlp_analysis["target_audience_interests"]
    if has_explicit_budget:
        prod_dict.setdefault("recommended_influencer_tier", nlp_analysis["recommended_influencer_tier"])

    return prod_dict, nlp_analysis


def _build_product_nlp_summary(
    prod_dict: Dict[str, Any],
    nlp_analysis: Dict[str, Any],
    engine: Any,
    active_matching_mode: str,
) -> Dict[str, Any]:
    return {
        "primary_influencer_niche": nlp_analysis["primary_influencer_niche"],
        "related_niches": nlp_analysis["related_niches"],
        "extracted_keywords": nlp_analysis["extracted_keywords"],
        "campaign_objective": nlp_analysis["campaign_objective"],
        "target_demographics": nlp_analysis["target_demographics"],
        "recommended_influencer_tier": (
            nlp_analysis["recommended_influencer_tier"]
            if prod_dict.get("recommended_influencer_tier")
            else None
        ),
        "semantic_matching_available": engine.semantic_matcher.available,
        "semantic_model_status": engine.semantic_matcher.status,
        "active_matching_mode": active_matching_mode,
    }


def _compute_pool_dedup_stats(
    source_norm: str,
    external_candidates: Sequence[Dict[str, Any]],
    synthetic: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    if source_norm == "instagram_backend":
        ig_n = len(external_candidates)
        return {
            "total_before_dedup": ig_n,
            "combined_count": ig_n,
            "duplicate_count": 0,
            "cross_source_duplicate_count": 0,
            "source_counts": {"simulated_instagram": ig_n, "synthetic": 0},
        }
    if source_norm == "synthetic_dataset":
        syn_n = len(synthetic)
        return {
            "total_before_dedup": syn_n,
            "combined_count": syn_n,
            "duplicate_count": 0,
            "cross_source_duplicate_count": 0,
            "source_counts": {"simulated_instagram": 0, "synthetic": syn_n},
        }

    ext_handles = {
        str(c.get("instagram_handle") or "").strip().lower()
        for c in external_candidates
        if c.get("instagram_handle")
    }
    ext_ids = {
        str(c.get("influencer_id") or "").strip().lower()
        for c in external_candidates
        if c.get("influencer_id")
    }
    base_non_dup = 0
    cross_dups = 0
    for inf in synthetic:
        h = str(inf.get("instagram_handle") or "").strip().lower()
        cid = str(inf.get("influencer_id") or "").strip().lower()
        if (h and h in ext_handles) or (cid and cid in ext_ids):
            cross_dups += 1
        else:
            base_non_dup += 1
    ig_n = len(external_candidates)
    combined_n = ig_n + base_non_dup
    return {
        "total_before_dedup": ig_n + len(synthetic),
        "combined_count": combined_n,
        "duplicate_count": cross_dups,
        "cross_source_duplicate_count": cross_dups,
        "source_counts": {"simulated_instagram": ig_n, "synthetic": base_non_dup},
    }


def analyze_product_with_ai(raw_product: Dict[str, Any]) -> Dict[str, Any]:
    """Run DealSense AI Product NLP analysis on a product payload."""
    _ensure_dealsense_on_path()
    from ai_engine.intelligence.product_analyzer import analyze_product_requirements

    nlp_input = {k: v for k, v in raw_product.items() if v is not None}
    return analyze_product_requirements(nlp_input)


def recommend_instagram_creators(
    sim_db: Session,
    product_data: Dict[str, Any],
    candidate_source: str = "combined",
    top_k: Optional[int] = None,
    strict_budget: bool = False,
    preferred_influencer_type: Optional[str] = "any",
    min_confidence: Optional[float] = None,
    candidate_ids: Optional[Sequence[str]] = None,
    matching_mode: Optional[str] = "hybrid",
    weights: Optional[Dict[str, float]] = None,
    semantic_weights: Optional[Dict[str, float]] = None,
    demo_only: Optional[bool] = None,
    niche: Optional[str] = None,
    limit: Optional[int] = None,
    page: Optional[int] = None,
    page_size: Optional[int] = None,
    search: Optional[str] = None,
) -> Dict[str, Any]:
    """Run end-to-end creator normalization and DealSense AI recommendation across sources."""
    engine = get_matching_engine()
    prod_dict, nlp_analysis = prepare_enriched_product(product_data)

    source_norm = str(candidate_source or "combined").strip().lower()
    external_candidates: List[Dict[str, Any]] = []
    cohort_detector = None
    if source_norm in {"instagram_backend", "combined"}:
        creators = load_instagram_creators(
            sim_db=sim_db,
            is_demo=demo_only,
            limit=limit,
        )
        external_candidates = adapt_creators_for_ai(creators)
        is_filtered = any(v is not None for v in (demo_only, limit))
        if is_filtered:
            cohort_detector = build_instagram_cohort_detector(sim_db)

    if page is None and page_size is None:
        effective_page = 1
        effective_page_size = int(top_k) if top_k is not None else 20
    else:
        effective_page = max(1, int(page or 1))
        effective_page_size = max(1, int(page_size or (top_k if top_k is not None else 20)))

    visible_synthetic = (
        _visible_synthetic_creators(sim_db, engine.influencers)
        if source_norm != "instagram_backend" else []
    )
    rec_bundle = engine.recommend_paginated(
        product_profile=prod_dict,
        weights=weights,
        page=effective_page,
        page_size=effective_page_size,
        strict_budget=strict_budget,
        preferred_tier=preferred_influencer_type or prod_dict.get("preferred_influencer_type"),
        min_confidence=min_confidence,
        candidate_ids=_visible_candidate_ids(candidate_ids, source_norm, engine.influencers,
                                             visible_synthetic, external_candidates),
        matching_mode=matching_mode,
        semantic_weights=semantic_weights,
        external_candidates=external_candidates if source_norm in {"instagram_backend", "combined"} else None,
        candidate_source=source_norm,
        external_anomaly_detector=cohort_detector,
        niche=niche,
        search=search,
    )

    recommendations = rec_bundle["results"]
    dedup_stats = _compute_pool_dedup_stats(source_norm, external_candidates, visible_synthetic)
    active_mode = (
        recommendations[0]["matching_mode"]
        if recommendations
        else (rec_bundle.get("active_mode") or matching_mode or "hybrid")
    )

    return {
        "product": prod_dict.get("product_name"),
        "brand": prod_dict.get("brand_name"),
        "category": prod_dict.get("product_category"),
        "candidate_source": source_norm,
        "instagram_candidates_evaluated": dedup_stats["source_counts"]["simulated_instagram"],
        "synthetic_candidates_evaluated": dedup_stats["source_counts"]["synthetic"],
        "total_candidates_evaluated": dedup_stats["combined_count"],
        "total_eligible": rec_bundle["total_eligible"],
        "page": rec_bundle["page"],
        "page_size": rec_bundle["page_size"],
        "total_pages": rec_bundle["total_pages"],
        "recommendations_count": len(recommendations),
        "pool_summary": {
            **dedup_stats,
            "eligible_source_counts": rec_bundle["eligible_source_counts"],
        },
        "available_niches": rec_bundle["available_niches"],
        "recommendations": recommendations,
        "product_nlp_summary": _build_product_nlp_summary(
            prod_dict, nlp_analysis, engine, active_mode
        ),
    }


def compare_instagram_creators(
    sim_db: Session,
    creator_a: str,
    creator_b: str,
    product_data: Dict[str, Any],
    candidate_source: str = "combined",
    weights: Optional[Dict[str, float]] = None,
    matching_mode: Optional[str] = "hybrid",
    semantic_weights: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Compare two creators head-to-head for a campaign using DealSense AI."""
    _ensure_dealsense_on_path()
    from ai_engine.recommendation.explainability import compare_two_influencers
    from ai_engine.recommendation.matching_engine import _VALID_CANDIDATE_SOURCES

    source_norm = str(candidate_source or "combined").strip().lower()
    if source_norm not in _VALID_CANDIDATE_SOURCES:
        raise ValueError(
            "'candidate_source' must be one of: synthetic_dataset, instagram_backend, combined."
        )

    inf_a = _resolve_candidate_for_ai(sim_db, creator_a, candidate_source=source_norm)
    inf_b = _resolve_candidate_for_ai(sim_db, creator_b, candidate_source=source_norm)
    if inf_a is None or inf_b is None:
        missing = []
        if inf_a is None:
            missing.append(creator_a)
        if inf_b is None:
            missing.append(creator_b)
        raise LookupError(f"Creator(s) not found: {', '.join(missing)}")

    if inf_a["influencer_id"] == inf_b["influencer_id"]:
        raise ValueError("Provide two distinct creators to compare.")

    engine = get_matching_engine()
    prod_dict, _ = prepare_enriched_product(product_data)
    ext_pair = [
        c for c in (inf_a, inf_b) if c.get("candidate_source") == "instagram_backend"
    ]
    cohort_detector = build_instagram_cohort_detector(sim_db) if ext_pair else None

    recs_pair = engine.recommend(
        product_profile=prod_dict,
        weights=weights,
        top_k=2,
        matching_mode=matching_mode,
        semantic_weights=semantic_weights,
        candidate_ids={inf_a["influencer_id"], inf_b["influencer_id"]},
        external_candidates=ext_pair if source_norm in {"instagram_backend", "combined"} else None,
        candidate_source=source_norm,
        external_anomaly_detector=cohort_detector,
    )
    eval_a = next((r for r in recs_pair if r["influencer_id"] == inf_a["influencer_id"]), None)
    eval_b = next((r for r in recs_pair if r["influencer_id"] == inf_b["influencer_id"]), None)
    if eval_a is None or eval_b is None:
        raise RuntimeError("Failed to evaluate both creators for comparison.")

    comparison = compare_two_influencers(inf_a, eval_a, inf_b, eval_b)
    for key, src_inf in (("influencer_a", inf_a), ("influencer_b", inf_b)):
        if isinstance(comparison.get(key), dict):
            comparison[key]["influencer_id"] = src_inf.get("influencer_id")
            comparison[key]["candidate_source"] = src_inf.get("candidate_source")
            comparison[key]["data_source_type"] = src_inf.get("data_source_type")
            comparison[key]["data_source"] = src_inf.get("data_source")
            comparison[key]["is_synthetic"] = bool(src_inf.get("is_synthetic"))
    comparison["product_evaluated"] = prod_dict.get("product_name")
    comparison["candidate_source"] = source_norm
    return comparison


def optimize_instagram_campaign(
    sim_db: Session,
    product_data: Dict[str, Any],
    marketing_budget: Optional[float] = None,
    campaign_objective: Optional[str] = "balanced_campaign",
    preferred_influencer_count: int = 3,
    min_influencers: Optional[int] = None,
    max_influencers: Optional[int] = None,
    preferred_tiers: Optional[Sequence[str]] = None,
    tier_diversity: bool = True,
    diversity_weight: float = 0.20,
    exclude_high_risk: bool = False,
    min_confidence: Optional[float] = None,
    matching_mode: Optional[str] = "hybrid",
    semantic_weights: Optional[Dict[str, float]] = None,
    include_alternatives: bool = True,
    candidate_pool_ids: Optional[Sequence[str]] = None,
    candidate_source: str = "combined",
    demo_only: Optional[bool] = None,
    niche: Optional[str] = None,
    limit: Optional[int] = None,
) -> Dict[str, Any]:
    """Optimize a multi-influencer campaign using Instagram backend and/or synthetic creators."""
    engine = get_matching_engine()
    optimizer = get_campaign_optimizer()
    prod_dict, nlp_analysis = prepare_enriched_product(product_data)

    source_norm = str(candidate_source or "instagram_backend").strip().lower()
    external_candidates: List[Dict[str, Any]] = []
    if source_norm in {"instagram_backend", "combined"}:
        creators = load_instagram_creators(
            sim_db=sim_db,
            niche=niche,
            is_demo=demo_only,
            limit=limit,
        )
        external_candidates = adapt_creators_for_ai(creators)

    budget = marketing_budget if marketing_budget is not None else prod_dict.get("marketing_budget")
    visible_synthetic = (
        _visible_synthetic_creators(sim_db, engine.influencers)
        if source_norm != "instagram_backend" else []
    )
    plan = optimizer.optimize_campaign(
        product_profile=prod_dict,
        marketing_budget=budget,
        campaign_objective=campaign_objective,
        preferred_influencer_count=preferred_influencer_count,
        min_influencers=min_influencers,
        max_influencers=max_influencers,
        preferred_tiers=preferred_tiers,
        tier_diversity=tier_diversity,
        diversity_weight=diversity_weight,
        exclude_high_risk=exclude_high_risk,
        min_confidence=min_confidence,
        matching_mode=matching_mode,
        semantic_weights=semantic_weights,
        include_alternatives=include_alternatives,
        candidate_pool_ids=_visible_candidate_ids(candidate_pool_ids, source_norm, engine.influencers,
                                                   visible_synthetic, external_candidates),
        external_candidates=external_candidates if source_norm in {"instagram_backend", "combined"} else None,
        candidate_source=source_norm,
    )
    plan["instagram_candidates_evaluated"] = len(external_candidates)
    plan["product_nlp_summary"] = _build_product_nlp_summary(
        prod_dict, nlp_analysis, engine, matching_mode or "hybrid"
    )
    return plan


def predict_instagram_campaign(
    sim_db: Session,
    handle_or_id: Optional[str] = None,
    influencer_profile: Optional[Dict[str, Any]] = None,
    campaign_budget: Optional[float] = None,
    candidate_source: str = "combined",
) -> Dict[str, Any]:
    """Predict heuristic campaign reach/engagement/clicks and performance score for a creator."""
    if campaign_budget is not None:
        if isinstance(campaign_budget, bool) or not math.isfinite(float(campaign_budget)) or float(campaign_budget) < 0.0:
            raise ValueError("'campaign_budget' must be finite and non-negative.")

    target_inf: Optional[Dict[str, Any]] = None
    if handle_or_id and handle_or_id.strip():
        target_inf = _resolve_candidate_for_ai(
            sim_db, handle_or_id.strip(), candidate_source=candidate_source
        )
        if target_inf is None:
            raise LookupError(f"Creator '{handle_or_id}' not found.")
    elif influencer_profile is not None:
        if "follower_count" in influencer_profile or "handle" in influencer_profile:
            _ensure_dealsense_on_path()
            from ai_engine.integration.instagram_adapter import adapt_instagram_creator

            target_inf = adapt_instagram_creator(influencer_profile)
        else:
            target_inf = dict(influencer_profile)
    else:
        raise ValueError("Provide 'handle_or_id' (or 'influencer_id'/'instagram_handle') or 'influencer_profile'.")

    prediction = get_campaign_predictor().predict_campaign_performance(
        influencer=target_inf,
        campaign_budget=campaign_budget,
    )
    prediction["candidate_source"] = target_inf.get("candidate_source", "custom")
    perf_model = get_performance_model()
    prediction["predicted_performance_score"] = perf_model.predict_score(target_inf)
    prediction["performance_model_status"] = getattr(perf_model, "status", "active")
    return prediction


def analyze_influencer_performance_with_ai(
    sim_db: Session,
    handle_or_id: Optional[str] = None,
    influencer_profile: Optional[Dict[str, Any]] = None,
    product_data: Optional[Dict[str, Any]] = None,
    weights: Optional[Dict[str, Any]] = None,
    roi_assumptions: Optional[Dict[str, Any]] = None,
    campaign_cost: Optional[float] = None,
    candidate_source: str = "combined",
    matching_mode: Optional[str] = "hybrid",
) -> Dict[str, Any]:
    """Run the 8-metric Performance Intelligence module across Instagram and/or synthetic creators."""
    _ensure_dealsense_on_path()
    from ai_engine.integration.instagram_adapter import adapt_instagram_creator
    from ai_engine.intelligence.performance_intelligence import (
        analyze_influencer_performance_intelligence,
    )

    source_norm = str(candidate_source or "combined").strip().lower()
    if source_norm not in {"instagram_backend", "synthetic_dataset", "combined"}:
        raise ValueError(
            "'candidate_source' must be one of: instagram_backend, synthetic_dataset, combined."
        )

    target_inf: Optional[Dict[str, Any]] = None
    if handle_or_id and handle_or_id.strip():
        target_inf = _resolve_candidate_for_ai(
            sim_db, handle_or_id.strip(), candidate_source=source_norm
        )
        if target_inf is None:
            raise LookupError(f"Creator '{handle_or_id}' not found.")
    elif influencer_profile is not None:
        if "follower_count" in influencer_profile or "handle" in influencer_profile:
            target_inf = adapt_instagram_creator(influencer_profile)
        else:
            target_inf = dict(influencer_profile)
    else:
        raise ValueError(
            "Provide 'handle_or_id' (or 'influencer_id'/'instagram_handle') or 'influencer_profile'."
        )

    engine = get_matching_engine()
    if not engine.influencers:
        engine.load_dataset()

    ig_cohort: List[Dict[str, Any]] = []
    if source_norm in {"instagram_backend", "combined"}:
        ig_cohort = adapt_creators_for_ai(load_instagram_creators(sim_db))

    visible_synthetic = (
        _visible_synthetic_creators(sim_db, engine.influencers)
        if source_norm != "instagram_backend" else []
    )
    if source_norm == "instagram_backend":
        cohort_pool = ig_cohort
    elif source_norm == "synthetic_dataset":
        cohort_pool = visible_synthetic
    else:
        cohort_pool = visible_synthetic + ig_cohort

    is_ig_creator = target_inf.get("candidate_source") == "instagram_backend"
    if is_ig_creator and ig_cohort:
        cohort_detector = build_instagram_cohort_detector(sim_db, preloaded_adapted=ig_cohort)
        anomaly_report = cohort_detector.analyze(target_inf)
    else:
        anomaly_report = engine.anomaly_detector.analyze(target_inf)

    enriched_product: Optional[Dict[str, Any]] = None
    if product_data and any(v not in (None, "", [], {}) for v in product_data.values()):
        enriched_product, _ = prepare_enriched_product(product_data)

    return analyze_influencer_performance_intelligence(
        target_inf,
        product=enriched_product,
        matching_engine=engine,
        cohort_influencers=cohort_pool,
        anomaly_report=anomaly_report,
        weights=weights,
        roi_assumptions=roi_assumptions,
        campaign_cost=campaign_cost,
        matching_mode=matching_mode,
    )


def evaluate_performance_intelligence_pool(
    sim_db: Session,
    product_data: Optional[Dict[str, Any]] = None,
    weights: Optional[Dict[str, Any]] = None,
    roi_assumptions: Optional[Dict[str, Any]] = None,
    campaign_cost: Optional[float] = None,
    candidate_source: str = "combined",
    matching_mode: Optional[str] = "hybrid",
    top_n: int = 10,
    niche: Optional[str] = None,
    demo_only: Optional[bool] = None,
    limit: Optional[int] = None,
) -> Dict[str, Any]:
    """Evaluate and rank creators by Performance Intelligence across Instagram/synthetic/combined pools."""
    _ensure_dealsense_on_path()
    from ai_engine.intelligence.performance_intelligence import (
        analyze_influencer_performance_intelligence,
        build_cohort_er_index,
        _build_enriched_product_context,
    )
    from ai_engine.preprocessing.influencer_preprocessing import canonicalize_niche
    from ai_engine.recommendation.audience_matcher import prepare_product_matching_context

    source_norm = str(candidate_source or "combined").strip().lower()
    if source_norm not in {"instagram_backend", "synthetic_dataset", "combined"}:
        raise ValueError(
            "'candidate_source' must be one of: instagram_backend, synthetic_dataset, combined."
        )
    if top_n <= 0:
        raise ValueError("'top_n' must be a positive integer.")

    engine = get_matching_engine()
    if not engine.influencers:
        engine.load_dataset()

    raw_niche_q = str(niche or "").strip().lower()
    niche_filter = canonicalize_niche(niche).lower() if raw_niche_q else ""

    def _matches_niche(inf_dict: Dict[str, Any]) -> bool:
        if not raw_niche_q:
            return True
        raw_c_niche = str(inf_dict.get("content_niche") or "").lower()
        canon_c_niche = canonicalize_niche(
            inf_dict.get("canonical_niche") or inf_dict.get("content_niche") or ""
        ).lower()
        return (
            canon_c_niche == niche_filter
            or raw_niche_q in raw_c_niche
            or raw_niche_q in canon_c_niche
        )

    ig_cohort: List[Dict[str, Any]] = []
    ig_candidates: List[Dict[str, Any]] = []
    if source_norm in {"instagram_backend", "combined"}:
        all_ig_rows = load_instagram_creators(sim_db=sim_db)
        ig_cohort = adapt_creators_for_ai(all_ig_rows)
        if demo_only is not None:
            allowed_demo_ids = {
                f"ig_sim_{row.id}"
                for row in all_ig_rows
                if bool(row.is_demo_creator) is bool(demo_only)
            }
            ig_filtered = [
                c
                for c in ig_cohort
                if c.get("influencer_id") in allowed_demo_ids and _matches_niche(c)
            ]
        else:
            ig_filtered = [c for c in ig_cohort if _matches_niche(c)]
        ig_candidates = ig_filtered[:limit] if limit is not None else ig_filtered

    enriched_product: Optional[Dict[str, Any]] = None
    if product_data and any(v not in (None, "", [], {}) for v in product_data.values()):
        enriched_product, _ = prepare_enriched_product(product_data)

    visible_synthetic = (
        _visible_synthetic_creators(sim_db, engine.influencers)
        if source_norm != "instagram_backend" else []
    )
    if source_norm == "instagram_backend":
        candidates = ig_candidates
        cohort_pool = ig_cohort
    elif source_norm == "synthetic_dataset":
        candidates = [inf for inf in visible_synthetic if _matches_niche(inf)]
        if limit is not None:
            candidates = candidates[:limit]
        cohort_pool = visible_synthetic
    else:
        syn_filtered = [inf for inf in visible_synthetic if _matches_niche(inf)]
        ig_handles = {str(c.get("instagram_handle") or "").lower() for c in ig_candidates}
        dedup_syn = [
            inf
            for inf in syn_filtered
            if str(inf.get("instagram_handle") or "").lower() not in ig_handles
        ]
        candidates = list(ig_candidates) + dedup_syn
        cohort_pool = visible_synthetic + ig_cohort

    ig_detector = (
        build_instagram_cohort_detector(sim_db, preloaded_adapted=ig_cohort)
        if ig_cohort
        else None
    )

    # Precompute cohort ER index, anomaly reports, product context, and content relevance in batch
    cohort_er_index = build_cohort_er_index(cohort_pool)
    pre_enriched = _build_enriched_product_context(enriched_product) if enriched_product is not None else None
    pre_prod_ctx = prepare_product_matching_context(pre_enriched) if pre_enriched is not None else None

    ig_to_score: List[Dict[str, Any]] = []
    syn_uncached: List[Dict[str, Any]] = []
    anomaly_by_id: Dict[str, Dict[str, Any]] = {}
    for creator in candidates:
        cid = str(creator.get("influencer_id") or "")
        if creator.get("candidate_source") == "instagram_backend" and ig_detector is not None:
            ig_to_score.append(creator)
        else:
            cached_rep = engine.get_cached_anomaly_report(creator)
            if cached_rep is not None:
                anomaly_by_id[cid] = cached_rep
            else:
                syn_uncached.append(creator)

    if ig_to_score and ig_detector is not None:
        for creator, rep in zip(ig_to_score, ig_detector.analyze_batch(ig_to_score)):
            anomaly_by_id[str(creator.get("influencer_id") or "")] = rep
    if syn_uncached:
        for creator, rep in zip(syn_uncached, engine.anomaly_detector.analyze_batch(syn_uncached)):
            anomaly_by_id[str(creator.get("influencer_id") or "")] = rep

    content_rel_map: Dict[str, Dict[str, Any]] = {}
    if pre_enriched is not None and candidates:
        candidate_ids = {str(c.get("influencer_id") or "") for c in candidates}
        content_rel_map = engine.compute_content_relevance_batch(
            product_profile=pre_enriched,
            candidate_ids=candidate_ids,
            matching_mode=matching_mode,
            external_candidates=ig_candidates if source_norm in {"instagram_backend", "combined"} else None,
            candidate_source=source_norm,
            external_anomaly_detector=ig_detector,
        )

    evaluations: List[Dict[str, Any]] = []
    for creator in candidates:
        cid = str(creator.get("influencer_id") or "")
        evaluations.append(
            analyze_influencer_performance_intelligence(
                creator,
                product=pre_enriched,
                matching_engine=engine,
                cohort_influencers=cohort_pool,
                anomaly_report=anomaly_by_id.get(cid),
                weights=weights,
                roi_assumptions=roi_assumptions,
                campaign_cost=campaign_cost,
                matching_mode=matching_mode,
                _pre_enriched_product=pre_enriched,
                _pre_prod_ctx=pre_prod_ctx,
                _cohort_er_index=cohort_er_index,
                _content_relevance_override=content_rel_map.get(cid),
            )
        )

    evaluations.sort(
        key=lambda item: (
            -float(item["overall_performance_score"]),
            -float(item["metrics"]["confidence_and_data_quality"]["confidence_score"]),
            str(item.get("influencer_id") or ""),
        )
    )
    ranked = evaluations[: min(top_n, len(evaluations))]
    for idx, entry in enumerate(ranked, start=1):
        entry["rank"] = idx

    return {
        "candidate_source": source_norm,
        "total_candidates_evaluated": len(evaluations),
        "returned_count": len(ranked),
        "synthetic_candidates_count": sum(
            1 for e in evaluations if e.get("candidate_source") == "synthetic_dataset"
        ),
        "instagram_candidates_count": sum(
            1 for e in evaluations if e.get("candidate_source") == "instagram_backend"
        ),
        "results": ranked,
    }
