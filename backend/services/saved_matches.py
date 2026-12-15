"""Snapshot the existing ranker outputs. No inference on history reads."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from backend.services import instagram_ai_bridge as bridge


def encode(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, default=lambda x: x.item())


def digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()


@lru_cache(maxsize=2)
def artifact_hash(vectorizer, model):
    h = hashlib.sha256()
    paths = [Path(vectorizer)]
    if model:
        paths.extend(sorted(p for p in Path(model).rglob("*") if p.is_file()))
    for path in paths:
        with path.open("rb") as f:
            h.update(path.name.encode())
            h.update(hashlib.file_digest(f, "sha256").digest())
    return h.hexdigest()


def context_for(b):
    audience = b["target_audience"] or {}
    # Existing v1 briefs can lack descriptions. Only reuse their own saved text.
    description = b["product_description"] or (b["product_name"]+" "+b["category"])
    keywords = b["product_keywords"] or []
    fields = dict(product_name=b["product_name"], product_category=b["category"],
                  product_description=description, keywords=keywords,
                  campaign_goal=b["campaign_objective"], campaign_objective=b["campaign_objective"],
                  marketing_budget=b["campaign_budget"], target_location=", ".join(b["target_locations"] or []) or None,
                  target_customer_age=audience.get("age"), target_customer_gender=audience.get("gender"),
                  target_customer_interests=audience.get("interests") or [],
                  preferred_niches=b["preferred_creator_niches"])
    return {k:v for k,v in fields.items() if v is not None}


def compute(db, brief, source, filters):
    engine = bridge.get_matching_engine()
    from ai_engine.recommendation.matching_engine import _DEFAULT_WEIGHTS
    from ai_engine.intelligence.audience_quality_analyzer import analyze_audience_quality
    product, nlp = bridge.prepare_enriched_product(context_for(brief))
    local = [] if source == "synthetic_dataset" else bridge.adapt_creators_for_ai(
        bridge.load_instagram_creators(db, counters_only=True))
    synthetic = [] if source == "instagram_backend" else bridge._visible_synthetic_creators(db, engine.influencers)
    ids = bridge._visible_candidate_ids(None,source,engine.influencers,synthetic,local)
    bundle = engine.recommend_paginated(product_profile=product, candidate_source=source, candidate_ids=ids,
        external_candidates=local or None, matching_mode="hybrid", page=1, page_size=filters["limit"],
        strict_budget=filters["strict_budget"])
    weights = {k:v/sum(_DEFAULT_WEIGHTS.values()) for k,v in _DEFAULT_WEIGHTS.items()}
    mode = bundle["active_mode"]
    blend = engine.default_semantic_weights if mode=="hybrid" else dict(sentence_weight=0,tfidf_weight=1)
    pool = bundle["pool_source_counts"]
    sources = [s for s,n in zip(("instagram_backend","synthetic_dataset"),
                                (pool["simulated_instagram"],pool["synthetic"])) if n]
    actual = "combined" if len(sources)==2 else next(iter(sources),"empty")
    model = engine.semantic_model_path if mode=="hybrid" else None
    version = hashlib.sha256((bridge.DEALSENSE_ROOT/"ai_engine/recommendation/matching_engine.py").read_bytes()).hexdigest()
    artifact = artifact_hash(str(engine.nlp_model_path),model)
    inputs = {(src,str(c["influencer_id"])):c for src,rows in
              (("instagram_backend",local),("synthetic_dataset",synthetic)) for c in rows}
    metadata = dict(actual_mode=mode, actual_source=actual, ranking_weights=encode(weights),
        semantic_weights=encode(blend), engine_version=version, artifact_sha256=artifact,
        model_name="all-MiniLM-L6-v2 + TF-IDF" if mode=="hybrid" else "TF-IDF",
        candidate_count=bundle["total_pool_count"],eligible_count=bundle["total_eligible"],
        result_count=len(bundle["results"]),nlp_context=encode(dict(
            extracted_keywords=nlp["extracted_keywords"],primary_niche=nlp["primary_influencer_niche"],
            related_niches=nlp["related_niches"],objective=nlp["campaign_objective"],
            demographics=nlp["target_demographics"],query=engine._build_product_tfidf_query(product),
            source_counts=pool,description_fallback=not bool(brief["product_description"]))))
    metadata["input_sha256"] = digest([brief,product,source,filters,weights,blend,artifact,version,
                                      digest(list(inputs.values()))])
    snapshots = []
    for row in bundle["results"]:
        src = row["candidate_source"]
        creator = inputs[src,str(row["influencer_id"])]
        cid = int(row["external_creator_id"]) if src=="instagram_backend" else None
        radar = dict(row["trust_radar"])
        quality = analyze_audience_quality(creator,anomaly_report=radar)
        radar.update(scores=quality["scores"],checks=quality["signal_breakdown"]["consistency_checks"],
                     unknown=quality["unknown_signals"])
        snapshots.append(dict(rank=row["rank"],candidate_source=src,
            external_id=str(row["external_creator_id"] if cid else row["influencer_id"]),sim_creator_id=cid,
            display=encode({k:row.get(k) for k in ("name","instagram_handle","content_niche","followers",
                          "engagement_rate","reason","price_is_estimated","influencer_id")}),
            match_score=row["match_score"],ranking_weights=metadata["ranking_weights"],
            components=encode({k:row[k+"_score"] for k in ("niche","audience","engagement","budget","location")}),
            semantic_similarity=row["semantic_similarity"],tfidf_similarity=row["tfidf_similarity"],
            match_autopsy=encode(row["match_autopsy"]),trust_radar=encode(radar),
            confidence=row["evidence_confidence_score"],estimated_fee=row["estimated_collaboration_cost"],
            pricing_source=row["cost_estimation_basis"]))
    return metadata,snapshots
