from collections import OrderedDict
import hashlib
import json
import os
import re
import threading
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from ai_engine.recommendation.audience_matcher import (
    evaluate_observed_audience_fit,
    evaluate_budget_fit,
    match_budget_roi,
    prepare_product_matching_context,
    prepare_influencer_matching_context,
)
from ai_engine.integration.instagram_adapter import adapt_synthetic_influencers
from ai_engine.intelligence.audience_quality_analyzer import analyze_audience_quality
from backend.services.feature_adapter import nonnegative_number, stable_creator_id
from ai_engine.intelligence.engagement_analyzer import analyze_engagement_health
from ai_engine.intelligence.fraud_detector import InfluencerAnomalyDetector
from ai_engine.intelligence.influencer_analyzer import build_trust_radar
from ai_engine.intelligence.product_analyzer import (
    NICHE_TAXONOMY_MAP,
    recommend_tier_for_budget,
)
from ai_engine.preprocessing.influencer_preprocessing import (
    canonicalize_niche,
    split_missing_fields,
)
from ai_engine.preprocessing.product_preprocessing import GENERIC_PRODUCT_STOPWORDS
from ai_engine.intelligence.semantic_encoder import (
    DEFAULT_EMBEDDING_CACHE_PATH,
    DEFAULT_SEMANTIC_WEIGHTS,
    SemanticMatcher,
    validate_semantic_weights,
)
from ai_engine.path_utils import resolve_dealsense_path
from ai_engine.recommendation.explainability import generate_recommendation_explanation

_DEFAULT_WEIGHTS = {
    "niche_weight": 0.38,
    "audience_weight": 0.27,
    "engagement_weight": 0.17,
    "budget_weight": 0.11,
    "location_weight": 0.07,
}
_VALID_TIERS = frozenset({"any", "all", "", "nano", "micro", "macro", "mega"})
_TIER_ORDER = {"nano": 0, "micro": 1, "macro": 2, "mega": 3}
_VALID_MATCHING_MODES = frozenset({"hybrid", "tfidf", "sentence"})
_VALID_CANDIDATE_SOURCES = frozenset({"synthetic_dataset", "instagram_backend", "combined"})
_RELATED_NICHES_LOWER = {
    cat.lower(): frozenset(n.lower() for n in related if n.lower() != cat.lower())
    for cat, related in NICHE_TAXONOMY_MAP.items()
}


def _evaluate_tier_compatibility(
    creator_tier: Any,
    recommended_tier: Optional[str],
    filter_by_tier: bool,
    preferred_tier: str,
    campaign_goal: str = "",
) -> Tuple[float, str, str]:
    """Computes bounded tier guidance bonus, status label, and explanation safely."""
    norm_creator = str(creator_tier or "").strip().lower()
    if filter_by_tier:
        return (
            0.0,
            "seller_restricted_match",
            f"Matches seller-specified {preferred_tier} creator tier requirement",
        )
    if not recommended_tier or recommended_tier not in _TIER_ORDER:
        return (
            0.0,
            "unconstrained",
            "No budget-based tier preference applied",
        )
    if not norm_creator or norm_creator not in _TIER_ORDER:
        return (
            0.0,
            "unknown_creator_tier",
            "Creator follower tier missing or unrecognized; evaluated safely without exclusion",
        )

    dist = abs(_TIER_ORDER[norm_creator] - _TIER_ORDER[recommended_tier])
    if dist == 0:
        return (
            3.0,
            "exact_tier_match",
            f"Matches Product NLP recommended tier ({recommended_tier}) for campaign budget",
        )
    if dist == 1:
        if campaign_goal in {"Brand Awareness", "Audience Reach"} and _TIER_ORDER[norm_creator] > _TIER_ORDER[recommended_tier]:
            return (
                1.5,
                "adjacent_awareness_tier",
                f"One tier above recommended {recommended_tier} ({norm_creator}); well-suited for {campaign_goal}",
            )
        return (
            1.0,
            "adjacent_tier",
            f"Adjacent tier ({norm_creator}) to Product NLP recommendation ({recommended_tier})",
        )
    return (
        0.0,
        "different_tier_retained",
        f"Outside Product NLP recommended {recommended_tier} tier ({norm_creator}), retained for overall match",
    )


_EXACT_NICHE_BONUS = 35.0
_RELATED_NICHE_BONUS = 15.0
_KEYWORD_NICHE_BONUS = 10.0
_WORD_TOKEN_RE = re.compile(r"[^\W_]+")


def _extract_keyword_tokens(items: Iterable[Any]) -> frozenset:
    tokens = []
    for item in items or ():
        for tok in _WORD_TOKEN_RE.findall(str(item).lower()):
            if len(tok) > 2 and tok not in GENERIC_PRODUCT_STOPWORDS:
                tokens.append(tok)
    return frozenset(tokens)


def _resolve_target_niche_context(product_profile: Dict[str, Any]) -> Tuple[str, str, List[str], frozenset]:
    """Resolves raw niche, canonical niche, meaningful target tokens, and related canonical niches."""
    target_cat = (
        product_profile.get("primary_influencer_niche")
        or product_profile.get("product_category")
        or ""
    ).strip().lower()
    target_canon = canonicalize_niche(target_cat).lower() if target_cat else ""
    target_words = list(
        dict.fromkeys(
            w
            for w in _WORD_TOKEN_RE.findall(f"{target_cat} {target_canon}".strip())
            if len(w) > 3 and w not in GENERIC_PRODUCT_STOPWORDS
        )
    )
    base_related = _RELATED_NICHES_LOWER.get(target_cat, frozenset()) | _RELATED_NICHES_LOWER.get(
        target_canon, frozenset()
    )
    extra_related = frozenset(
        norm_rel
        for r in (product_profile.get("related_niches") or ())
        for norm_raw in (str(r).strip().lower(), canonicalize_niche(str(r)).lower())
        for norm_rel in (norm_raw,)
        if norm_rel and norm_rel not in {target_cat, target_canon}
    )
    return target_cat, target_canon, target_words, base_related | extra_related


def _compute_niche_score(
    combined_similarity: float,
    target_cat: str,
    target_canon: str,
    target_words: Sequence[str],
    related_set: frozenset,
    inf_niche_lower: str,
    inf_canon_lower: str,
    sem_ok: bool = True,
    kw_tokens: frozenset = frozenset(),
    topic_guidance_tokens: frozenset = frozenset(),
) -> Tuple[float, bool]:
    """Computes bounded [5.0, 100.0] niche score using canonical family normalization and similarity."""
    base_sim_score = combined_similarity * 80.0
    niche_bonus = 0.0
    is_exact_niche = False
    if target_cat and (
        (inf_niche_lower and (target_cat in inf_niche_lower or inf_niche_lower in target_cat))
        or (target_canon and inf_canon_lower and target_canon == inf_canon_lower)
    ):
        niche_bonus = _EXACT_NICHE_BONUS
        is_exact_niche = True
    elif (inf_niche_lower and inf_niche_lower in related_set) or (
        inf_canon_lower and inf_canon_lower in related_set
    ):
        niche_bonus = _RELATED_NICHE_BONUS
    elif target_words and any(
        w in inf_niche_lower or (inf_canon_lower and w in inf_canon_lower)
        for w in target_words
    ):
        niche_bonus = _KEYWORD_NICHE_BONUS

    if (
        not sem_ok
        and kw_tokens
        and topic_guidance_tokens
        and niche_bonus < 12.0
        and base_sim_score < 24.0
    ):
        topic_hits = len(kw_tokens & topic_guidance_tokens)
        if topic_hits > 0:
            niche_bonus = min(12.0, niche_bonus + min(6.0, float(topic_hits) * 3.0))

    niche_score = round(min(100.0, max(5.0, base_sim_score + niche_bonus)), 1)
    return niche_score, is_exact_niche


def _trust_risk_reason(inf: Dict[str, Any], trust_radar: Dict[str, Any]) -> str:
    reasons = []
    try:
        confidence = float(trust_radar.get("evidence_confidence_score"))
    except (TypeError, ValueError):
        confidence = None
    core_missing = (
        list(inf["missing_core_fields"])
        if "missing_core_fields" in inf
        else split_missing_fields(trust_radar.get("missing_fields"))[0]
    )
    if core_missing or (confidence is not None and confidence < 60.0):
        reasons.append("incomplete profile metrics")

    try:
        fake_pct = float(inf.get("fake_followers_pct"))
    except (TypeError, ValueError):
        fake_pct = None
    if (
        trust_radar.get("anomaly_status") != "Normal Pattern"
        or (fake_pct is not None and fake_pct >= 18.0)
    ):
        reasons.append("statistical engagement signals warranting review")

    return " and ".join(reasons) or "Trust Radar review signals"


def _build_dynamic_reason(
    inf: Dict[str, Any],
    match_score: float,
    niche_score: float,
    aud_score: float,
    eng_score: float,
    bud_score: float,
    loc_score: float,
    weights: Dict[str, float],
    trust_risk_penalty: float,
    price_is_estimated: bool,
    is_exact_niche: bool = False,
    anomaly_status: str = "Normal Pattern",
    trust_risk_reason: Optional[str] = None,
    budget_status: Optional[str] = None,
) -> str:
    """Builds a truthful summary sentence grounded in the actual component scores."""
    weighted_drivers = [
        ("niche relevance", niche_score * weights["niche_weight"], niche_score),
        ("audience fit", aud_score * weights["audience_weight"], aud_score),
        ("engagement quality", eng_score * weights["engagement_weight"], eng_score),
        ("budget fit", bud_score * weights["budget_weight"], bud_score),
        ("location match", loc_score * weights["location_weight"], loc_score),
    ]
    weighted_drivers.sort(key=lambda item: item[1], reverse=True)
    top_names = [name for name, _w_pts, raw_sc in weighted_drivers[:2] if raw_sc >= 55.0]
    if not top_names:
        driver_phrase = f"available {weighted_drivers[0][0]}"
    else:
        driver_phrase = " and ".join(top_names)

    niche_label = inf.get("content_niche") or "General"
    caveats = []
    if trust_risk_penalty > 0:
        if trust_risk_reason:
            risk_reason = trust_risk_reason
        elif anomaly_status != "Normal Pattern":
            risk_reason = "statistical engagement signals warranting review"
        else:
            risk_reason = "incomplete profile metrics"
        caveats.append(f"{risk_reason} triggered Trust Radar caution")
    if niche_score < 50.0:
        if is_exact_niche:
            caveats.append(f"low {niche_label} keyword/description overlap")
        else:
            caveats.append(f"limited {niche_label} overlap")
    if budget_status == "over":
        caveats.append("cost above campaign budget")
    if eng_score < 55.0:
        caveats.append("subdued engagement rate")

    final_caveats = list(caveats[:2])
    if price_is_estimated:
        final_caveats.append("unverified estimated price")

    if match_score >= 85.0:
        tier_label = "Top match"
    elif match_score >= 70.0:
        tier_label = "Strong fit"
    elif match_score >= 50.0:
        tier_label = "Moderate fit"
    else:
        tier_label = "Low fit"

    if final_caveats:
        return f"{tier_label} ({niche_label}): driven by {driver_phrase}; note {', '.join(final_caveats)}."
    return f"{tier_label} ({niche_label}): strong {driver_phrase}."


class SmartMatchingEngine:
    def __init__(
        self,
        dataset_path: Optional[str] = None,
        nlp_model_path: Optional[str] = None,
        semantic_model_path: Optional[str] = None,
        embedding_cache_path: Optional[str] = DEFAULT_EMBEDDING_CACHE_PATH,
        semantic_weights: Optional[Dict[str, float]] = None,
        enable_semantic: bool = True,
        matching_mode: str = "hybrid",
        defer_synthetic_embeddings: bool = False,
    ):
        self.dataset_path = resolve_dealsense_path(
            dataset_path,
            default_relative="ai_engine/datasets/processed/unified_influencers.json",
            env_var="DEALSENSE_DATASET_PATH",
        )
        self.nlp_model_path = resolve_dealsense_path(
            nlp_model_path,
            default_relative="ai_engine/artifacts/nlp_vectorizer.joblib",
            env_var="DEALSENSE_NLP_MODEL_PATH",
        )
        self.semantic_model_path = semantic_model_path
        self.embedding_cache_path = (
            resolve_dealsense_path(embedding_cache_path)
            if embedding_cache_path is not None
            else None
        )
        self.default_semantic_weights = validate_semantic_weights(semantic_weights)
        self.enable_semantic = enable_semantic
        self.defer_synthetic_embeddings = defer_synthetic_embeddings
        mode_norm = str(matching_mode or "hybrid").strip().lower()
        if mode_norm not in _VALID_MATCHING_MODES:
            raise ValueError("'matching_mode' must be one of: hybrid, tfidf, sentence.")
        self.default_matching_mode = mode_norm

        self.influencers: List[Dict[str, Any]] = []
        self.vectorizer: Optional[TfidfVectorizer] = None
        self.corpus_matrix = None
        self.semantic_matcher: SemanticMatcher = SemanticMatcher(
            model_name_or_path=self.semantic_model_path,
            embedding_cache_path=self.embedding_cache_path,
        )
        self.anomaly_detector: InfluencerAnomalyDetector = InfluencerAnomalyDetector()
        self._anomaly_reports_by_id: Dict[str, Dict[str, Any]] = {}
        self._cached_records: List[Tuple[Any, ...]] = []
        self._cached_list_id: Optional[int] = None
        self._cached_list_len: int = -1
        self._synthetic_corpus_lock = threading.Lock()
        self._synthetic_corpus_matcher: Optional[SemanticMatcher] = None
        self._ext_cache_lock = threading.Lock()
        self._ext_pool_cache: "OrderedDict[str, Tuple[List[Tuple[Any, ...]], Any]]" = OrderedDict()
        self.load_dataset()

    def load_dataset(self) -> None:
        if os.path.exists(self.dataset_path):
            with open(self.dataset_path, "r", encoding="utf-8") as f:
                # The bundled unified corpus and its evaluation rubric use INR.
                currency = "INR" if os.path.basename(self.dataset_path) == "unified_influencers.json" else None
                self.influencers = adapt_synthetic_influencers(json.load(f), catalog_fee_currency=currency)
            self._fit_nlp_vectorizer()
        else:
            print(f"Warning: Dataset {self.dataset_path} not found.")

    def warm_external_cache(
        self,
        external_candidates: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Pre-loads semantic weights and optionally warms ad-hoc caches for external creators."""
        semantic_loaded = False
        if self.enable_semantic:
            semantic_loaded = bool(self.semantic_matcher._ensure_model_loaded())

        warmed_external = 0
        if external_candidates:
            ext_records, _ = self._prepare_external_entries(external_candidates=external_candidates)
            warmed_external = len(ext_records)
            if semantic_loaded and ext_records:
                probe_product = {
                    "product_name": "Warmup Probe",
                    "product_category": "Beauty & Skincare",
                    "product_description": "Skincare routine warmup query.",
                }
                self.semantic_matcher.compute_ad_hoc_similarities(probe_product, ext_records)

        return {
            "dataset_influencers": len(self.influencers),
            "semantic_loaded": semantic_loaded,
            "warmed_external_candidates": warmed_external,
        }

    def _fit_nlp_vectorizer(self) -> None:
        corpus = [str(rec.get("content_text") or "") for rec in self.influencers]
        if corpus and any(doc.strip() for doc in corpus):
            self.vectorizer = TfidfVectorizer(
                ngram_range=(1, 2),
                max_features=5000,
                sublinear_tf=True,
                stop_words="english",
            )
            try:
                self.corpus_matrix = self.vectorizer.fit_transform(corpus)
            except ValueError:
                # Handle corpora whose documents contain only stopwords cleanly
                self.vectorizer = None
                self.corpus_matrix = None
        else:
            self.vectorizer = None
            self.corpus_matrix = None

        matcher = SemanticMatcher(
            model_name_or_path=self.semantic_model_path,
            embedding_cache_path=self.embedding_cache_path,
        )
        with self._synthetic_corpus_lock:
            self.semantic_matcher = matcher
            self._synthetic_corpus_matcher = None
            if self.enable_semantic and self.influencers:
                if self.defer_synthetic_embeddings:
                    # Preserve model readiness while preparing synthetic vectors only when used.
                    matcher._ensure_model_loaded()
                else:
                    matcher.fit_corpus(self.influencers, persist_cache=True)
        self._build_influencer_cache()

    def _get_synthetic_corpus_matcher(self) -> SemanticMatcher:
        if not self.defer_synthetic_embeddings:
            return self.semantic_matcher
        with self._synthetic_corpus_lock:
            if self._synthetic_corpus_matcher is None:
                # Keep partial corpus initialization away from concurrent external requests.
                matcher = SemanticMatcher(
                    model_name_or_path=self.semantic_model_path,
                    embedding_cache_path=self.embedding_cache_path,
                )
                matcher.fit_corpus(self.influencers, persist_cache=True)
                self._synthetic_corpus_matcher = matcher
            return self._synthetic_corpus_matcher

    def _prepare_candidate_entry(
        self,
        idx: int,
        inf: Dict[str, Any],
        anomaly_report: Dict[str, Any],
    ) -> Tuple[Any, ...]:
        """Builds a scoring tuple for one creator without mutating shared engine state."""
        handle = inf.get("instagram_handle") or "@unknown"
        tier = inf.get("follower_tier")
        tier_norm = str(tier).strip().lower() if tier is not None else "unknown"
        evidence_confidence = nonnegative_number(inf.get("evidence_confidence_score"))
        conf_score = evidence_confidence if evidence_confidence is not None else 0.0
        inf_niche_lower = (inf.get("content_niche") or "").strip().lower()
        raw_kw_source = list(inf.get("content_topics") or ()) + list(inf.get("bio_keywords") or ())
        topic_tokens = _extract_keyword_tokens(raw_kw_source)
        content_tokens = _extract_keyword_tokens([inf.get("content_text") or ""])
        creator_kw_all = _extract_keyword_tokens(
            raw_kw_source + [inf.get("bio") or "", inf.get("content_niche") or ""]
        )
        inf_ctx = prepare_influencer_matching_context(inf)
        eng_analysis = analyze_engagement_health(inf)
        past_brands = tuple(b.lower() for b in (inf.get("previous_brand_collaborations") or ()) if b)

        price_is_estimated = inf.get("quoted_fee_status") != "quoted" and inf_ctx["cost"] is not None
        missing_fields = inf.get("missing_fields") or ()
        missing_core_fields = (
            list(inf["missing_core_fields"])
            if "missing_core_fields" in inf
            else split_missing_fields(list(missing_fields))[0]
        )
        conf_gap = max(0.0, 80.0 - conf_score) * 0.15
        missing_count_pen = len(missing_core_fields) * 1.5
        confidence_penalty = round(min(12.0, conf_gap + missing_count_pen), 2)

        aud_info = {
            "age_distribution": inf.get("audience_age"),
            "gender_distribution": inf.get("audience_gender_distribution"),
            "top_interests": inf.get("audience_interests", []),
            "location": (
                ", ".join(inf["audience_location"]) if isinstance(inf.get("audience_location"), dict)
                else inf.get("audience_location")
            ),
            "location_distribution": inf.get("audience_location_breakdown"),
        }
        trust_radar = build_trust_radar(
            inf, eng_health=eng_analysis, anomaly_report=anomaly_report
        )

        if trust_radar["risk_level"].startswith("High Caution"):
            trust_risk_penalty = 4.0
            trust_cap = 84.0
        elif anomaly_report["anomaly_status"] == "High Review Priority":
            trust_risk_penalty = 2.5
            trust_cap = 88.0
        else:
            trust_risk_penalty = 0.0
            trust_cap = 99.0

        base_cap = 88.0 if missing_core_fields else (93.0 if price_is_estimated else 99.0)
        max_score_cap = min(base_cap, trust_cap)

        return (
            idx,
            inf,
            handle,
            tier_norm if tier_norm else "unknown",
            conf_score,
            inf_niche_lower,
            inf_ctx,
            eng_analysis,
            past_brands,
            price_is_estimated,
            confidence_penalty,
            trust_risk_penalty,
            max_score_cap,
            f"https://www.instagram.com/{handle.replace('@', '')}/",
            inf.get("data_completeness", "medium"),
            aud_info,
            trust_radar,
            topic_tokens.difference(content_tokens),
            creator_kw_all,
        )

    def _build_influencer_cache(self) -> None:
        """Precomputes read-only per-influencer contexts, engagement health, anomaly detector, and Trust Radar."""
        self.anomaly_detector = InfluencerAnomalyDetector().fit(self.influencers)
        anomaly_reports = self.anomaly_detector.analyze_batch(self.influencers)
        self._anomaly_reports_by_id = {
            str(inf.get("influencer_id") or ""): anomaly_report
            for inf, anomaly_report in zip(self.influencers, anomaly_reports)
            if inf.get("influencer_id")
        }
        cached: List[Tuple[Any, ...]] = []
        seen_handles = set()
        for idx, (inf, anomaly_report) in enumerate(zip(self.influencers, anomaly_reports)):
            handle = inf["instagram_handle"]
            if handle in seen_handles:
                continue
            seen_handles.add(handle)
            cached.append(self._prepare_candidate_entry(idx, inf, anomaly_report))

        self._cached_records = cached
        self._cached_list_id = id(self.influencers)
        self._cached_list_len = len(self.influencers)

    def get_cached_anomaly_report(self, influencer: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Return cached dataset anomaly report when creator belongs to the loaded corpus."""
        if not self.influencers:
            return None
        self._ensure_cache()
        inf_id = str(influencer.get("influencer_id") or "")
        if not inf_id:
            return None
        return self._anomaly_reports_by_id.get(inf_id)

    def _ensure_cache(self) -> None:
        if (
            self._cached_list_id != id(self.influencers)
            or self._cached_list_len != len(self.influencers)
        ):
            self._fit_nlp_vectorizer()

    def _build_product_tfidf_query(self, product_profile: Dict[str, Any]) -> str:
        query_text = product_profile.get("cleaned_search_text", "")
        if not query_text:
            interests = " ".join(product_profile.get("target_customer_interests") or ())
            query_text = (
                f"{product_profile.get('product_category', '')} "
                f"{product_profile.get('product_name', '')} "
                f"{product_profile.get('brand_name', '')} "
                f"{product_profile.get('product_description', '')} "
                f"{interests}"
            ).strip()

        existing_tokens = set(_extract_keyword_tokens([query_text]))
        extra_kw = [
            word
            for word in _extract_keyword_tokens(
                list(product_profile.get("extracted_keywords") or ())
                + list(product_profile.get("keywords") or ())
            )
            if word not in existing_tokens
        ]
        if extra_kw:
            # Append only distinct keyword terms not already present in query_text to prevent double-weighting
            query_text = f"{query_text} {' '.join(sorted(extra_kw))}".strip()
        return query_text

    def _compute_raw_sims(self, product_profile: Dict[str, Any]):
        if self._cached_list_id != id(self.influencers) or self._cached_list_len != len(self.influencers):
            self._fit_nlp_vectorizer()

        if not self.vectorizer or self.corpus_matrix is None:
            return np.zeros(len(self.influencers), dtype=float)

        query_text = self._build_product_tfidf_query(product_profile)
        query_vec = self.vectorizer.transform([query_text])
        raw = (self.corpus_matrix @ query_vec.T).toarray().ravel()
        return np.clip(np.nan_to_num(raw, nan=0.0, posinf=1.0, neginf=0.0), 0.0, 1.0)

    def _combine_similarity_components(
        self,
        tfidf_sims: np.ndarray,
        sem_sims: np.ndarray,
        valid_mask: Optional[np.ndarray],
        mode: str,
        sem_w: Dict[str, float],
        sem_ok: bool,
    ) -> Tuple[np.ndarray, str]:
        if mode == "tfidf" or not sem_ok:
            active_mode = "tfidf_fallback" if (mode != "tfidf" and not sem_ok) else "tfidf"
            combined = tfidf_sims
        elif mode == "sentence":
            active_mode = "sentence"
            if valid_mask is not None and len(valid_mask) == len(sem_sims):
                # Missing creator description safely gets 0 semantic credit instead of crashing
                combined = np.where(valid_mask, sem_sims, np.float32(0.0))
            else:
                combined = sem_sims
        else:
            active_mode = "hybrid"
            w_sem = sem_w["sentence_weight"]
            w_tf = sem_w["tfidf_weight"]
            raw_hybrid = (w_sem * sem_sims) + (w_tf * tfidf_sims)
            if valid_mask is not None and len(valid_mask) == len(sem_sims):
                # Creator missing text falls back to TF-IDF share only without semantic bonus
                combined = np.where(valid_mask, raw_hybrid, w_tf * tfidf_sims)
            else:
                combined = raw_hybrid
        return np.clip(combined, 0.0, 1.0), active_mode

    def _compute_similarity_components(
        self,
        product_profile: Dict[str, Any],
        matching_mode: Optional[str] = None,
        semantic_weights: Optional[Dict[str, float]] = None,
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, str, Dict[str, float], bool]:
        """Computes `(combined_sims, tfidf_sims, sem_sims, active_mode, weights, sem_used)`."""
        mode = str(matching_mode or self.default_matching_mode).strip().lower()
        if mode not in _VALID_MATCHING_MODES:
            raise ValueError("'matching_mode' must be one of: hybrid, tfidf, sentence.")
        sem_w = validate_semantic_weights(
            semantic_weights if semantic_weights is not None else self.default_semantic_weights
        )

        tfidf_sims = self._compute_raw_sims(product_profile)
        sem_sims = np.zeros_like(tfidf_sims, dtype=np.float32)
        sem_ok = False
        matcher = self.semantic_matcher
        if mode != "tfidf" and self.enable_semantic and self.influencers:
            matcher = self._get_synthetic_corpus_matcher()
            sem_raw, sem_ok = matcher.compute_similarities(product_profile)
            if sem_ok and len(sem_raw) == len(tfidf_sims):
                sem_sims = sem_raw
            else:
                sem_ok = False

        combined, active_mode = self._combine_similarity_components(
            tfidf_sims=tfidf_sims,
            sem_sims=sem_sims,
            valid_mask=matcher.valid_mask,
            mode=mode,
            sem_w=sem_w,
            sem_ok=sem_ok,
        )
        return combined, tfidf_sims, sem_sims, active_mode, sem_w, sem_ok

    def _prepare_external_entries(
        self,
        external_candidates: Optional[Sequence[Dict[str, Any]]],
        start_offset: int = 0,
        external_anomaly_detector: Optional[InfluencerAnomalyDetector] = None,
    ) -> Tuple[List[Dict[str, Any]], List[Tuple[Any, ...]]]:
        """Deduplicates external creator dicts and builds cohort-calibrated scoring entries."""
        ext_records: List[Dict[str, Any]] = []
        seen_handles = set()
        for raw_rec in (external_candidates or ()):
            if not isinstance(raw_rec, dict):
                continue
            if raw_rec.get("candidate_source") == "instagram_backend":
                creator_id = stable_creator_id(raw_rec.get("sim_creator_id"))
                if (creator_id is None or raw_rec.get("influencer_id") != f"ig_sim_{creator_id}"
                        or raw_rec.get("is_active") is not True or raw_rec.get("eligible") is not True):
                    continue
            raw_handle = str(raw_rec.get("instagram_handle") or "").strip()
            handle_key = (
                raw_handle.lower()
                if raw_handle
                else f"__ext_{raw_rec.get('influencer_id') or len(ext_records)}"
            )
            if handle_key in seen_handles:
                continue
            seen_handles.add(handle_key)
            ext_records.append(raw_rec)

        if not ext_records:
            return [], []

        det_tag = (
            f"ext_det_{id(external_anomaly_detector)}"
            if external_anomaly_detector is not None
            else "cohort_auto"
        )
        fingerprint_payload = json.dumps(
            {
                "det": det_tag,
                "records": [
                    {
                        k: rec.get(k)
                        for k in (
                            "influencer_id",
                            "instagram_handle",
                            "content_niche",
                            "canonical_niche",
                            "content_text",
                            "bio",
                            "content_topics",
                            "bio_keywords",
                            "followers",
                            "follower_tier",
                            "average_likes",
                            "average_comments",
                            "average_views",
                            "engagement_rate",
                            "reported_engagement_rate",
                            "fake_followers_pct",
                            "estimated_collaboration_price",
                            "recommended_fee",
                            "fee_currency",
                            "quoted_fee_status",
                            "feature_fields",
                            "freshness_status",
                            "latest_content_at",
                            "audience_location_breakdown",
                            "is_active",
                            "eligible",
                            "sim_creator_id",
                            "price_is_estimated",
                            "audience_age",
                            "audience_gender_distribution",
                            "audience_interests",
                            "audience_location",
                            "previous_brand_collaborations",
                            "evidence_confidence_score",
                            "data_completeness",
                            "missing_fields",
                            "missing_core_fields",
                            "verified",
                        )
                    }
                    for rec in ext_records
                ],
            },
            sort_keys=True,
            default=str,
        )
        cache_key = hashlib.sha256(fingerprint_payload.encode("utf-8")).hexdigest()
        with self._ext_cache_lock:
            cached_bundle = self._ext_pool_cache.get(cache_key)
            if cached_bundle is not None:
                self._ext_pool_cache.move_to_end(cache_key)
                base_entries, _ = cached_bundle
                reindexed = [(start_offset + pos, *entry[1:]) for pos, entry in enumerate(base_entries)]
                return ext_records, reindexed

        if external_anomaly_detector is not None:
            cohort_detector = external_anomaly_detector
        else:
            # Evaluate external/Instagram creators on their own peer cohort rather than synthetic medians.
            cohort_detector = InfluencerAnomalyDetector().fit(ext_records)
        ext_anomaly_reports = cohort_detector.analyze_batch(ext_records)

        base_entries = [
            self._prepare_candidate_entry(pos, rec, rep)
            for pos, (rec, rep) in enumerate(zip(ext_records, ext_anomaly_reports))
        ]
        ext_matrix = None
        if self.vectorizer is not None:
            ext_corpus = [str(rec.get("content_text") or "") for rec in ext_records]
            if any(doc.strip() for doc in ext_corpus):
                ext_matrix = self.vectorizer.transform(ext_corpus)

        with self._ext_cache_lock:
            self._ext_pool_cache[cache_key] = (base_entries, ext_matrix)
            if len(self._ext_pool_cache) > 4:
                self._ext_pool_cache.popitem(last=False)

        reindexed = [(start_offset + pos, *entry[1:]) for pos, entry in enumerate(base_entries)]
        return ext_records, reindexed

    def _build_recommendation_pool(
        self,
        product_profile: Dict[str, Any],
        candidate_source: str,
        external_candidates: Optional[Sequence[Dict[str, Any]]],
        matching_mode: Optional[str],
        semantic_weights: Optional[Dict[str, float]],
        external_anomaly_detector: Optional[InfluencerAnomalyDetector] = None,
    ) -> Tuple[List[Tuple[Any, ...]], np.ndarray, np.ndarray, np.ndarray, str, bool]:
        """Builds the request-scoped candidate pool and similarity arrays without mutating self."""
        source_norm = str(candidate_source or "synthetic_dataset").strip().lower()
        if source_norm not in _VALID_CANDIDATE_SOURCES:
            raise ValueError(
                "'candidate_source' must be one of: synthetic_dataset, instagram_backend, combined."
            )

        mode = str(matching_mode or self.default_matching_mode).strip().lower()
        if mode not in _VALID_MATCHING_MODES:
            raise ValueError("'matching_mode' must be one of: hybrid, tfidf, sentence.")
        sem_w = validate_semantic_weights(
            semantic_weights if semantic_weights is not None else self.default_semantic_weights
        )

        if source_norm == "synthetic_dataset":
            sims, tf_sims, sem_sims, active_mode, _, sem_ok = self._compute_similarity_components(
                product_profile, matching_mode=mode, semantic_weights=sem_w
            )
            return self._cached_records, sims, tf_sims, sem_sims, active_mode, sem_ok

        base_offset = len(self.influencers) if source_norm == "combined" else 0
        ext_records, ext_entries = self._prepare_external_entries(
            external_candidates=external_candidates,
            start_offset=base_offset,
            external_anomaly_detector=external_anomaly_detector,
        )

        if not ext_records:
            if source_norm == "instagram_backend":
                fallback_mode = (
                    "tfidf"
                    if mode == "tfidf"
                    else (mode if (self.enable_semantic and self.semantic_matcher.available) else "tfidf_fallback")
                )
                return (
                    [],
                    np.zeros(0, dtype=float),
                    np.zeros(0, dtype=float),
                    np.zeros(0, dtype=np.float32),
                    fallback_mode,
                    False,
                )
            sims, tf_sims, sem_sims, active_mode, _, sem_ok = self._compute_similarity_components(
                product_profile, matching_mode=mode, semantic_weights=sem_w
            )
            return self._cached_records, sims, tf_sims, sem_sims, active_mode, sem_ok

        query_text = self._build_product_tfidf_query(product_profile)
        ext_corpus = [str(rec.get("content_text") or "") for rec in ext_records]
        if query_text and self.vectorizer is not None:
            q_vec = self.vectorizer.transform([query_text])
            cached_matrix = None
            with self._ext_cache_lock:
                for base_entries, mat in reversed(self._ext_pool_cache.values()):
                    if len(base_entries) == len(ext_records) and mat is not None:
                        if all(base_entries[i][1].get("content_text") == ext_records[i].get("content_text") for i in range(len(ext_records))):
                            cached_matrix = mat
                            break
            ext_matrix = cached_matrix if cached_matrix is not None else self.vectorizer.transform(ext_corpus)
            raw_tf = (ext_matrix @ q_vec.T).toarray().ravel()
            ext_tf = np.clip(np.nan_to_num(raw_tf, nan=0.0, posinf=1.0, neginf=0.0), 0.0, 1.0)
        elif query_text and any(doc.strip() for doc in ext_corpus):
            local_vec = TfidfVectorizer(
                ngram_range=(1, 2),
                max_features=5000,
                sublinear_tf=True,
                stop_words="english",
            )
            try:
                ext_matrix = local_vec.fit_transform(ext_corpus)
                q_vec = local_vec.transform([query_text])
                raw_tf = (ext_matrix @ q_vec.T).toarray().ravel()
                ext_tf = np.clip(np.nan_to_num(raw_tf, nan=0.0, posinf=1.0, neginf=0.0), 0.0, 1.0)
            except ValueError:
                ext_tf = np.zeros(len(ext_records), dtype=float)
        else:
            ext_tf = np.zeros(len(ext_records), dtype=float)

        if mode != "tfidf" and self.enable_semantic:
            ext_sem, ext_valid_mask, ext_sem_ok = self.semantic_matcher.compute_ad_hoc_similarities(
                product_profile, ext_records
            )
        else:
            ext_sem = np.zeros(len(ext_records), dtype=np.float32)
            ext_valid_mask = np.zeros(len(ext_records), dtype=bool)
            ext_sem_ok = False

        ext_combined, ext_active_mode = self._combine_similarity_components(
            tfidf_sims=ext_tf,
            sem_sims=ext_sem,
            valid_mask=ext_valid_mask,
            mode=mode,
            sem_w=sem_w,
            sem_ok=ext_sem_ok,
        )

        if source_norm == "instagram_backend" or not self._cached_records:
            return ext_entries, ext_combined, ext_tf, ext_sem, ext_active_mode, ext_sem_ok

        base_sims, base_tf, base_sem, base_active_mode, _, base_sem_ok = self._compute_similarity_components(
            product_profile, matching_mode=mode, semantic_weights=sem_w
        )
        ext_handles_lower = {entry[2].lower() for entry in ext_entries if entry[2]}
        ext_ids_lower = {
            str(entry[1].get("influencer_id") or "").strip().lower()
            for entry in ext_entries
            if entry[1].get("influencer_id")
        }
        kept_base_entries: List[Tuple[Any, ...]] = []
        kept_base_indices: List[int] = []
        for entry in self._cached_records:
            base_id = str(entry[1].get("influencer_id") or "").strip().lower()
            if entry[2].lower() not in ext_handles_lower and (not base_id or base_id not in ext_ids_lower):
                kept_base_entries.append(entry)
                kept_base_indices.append(entry[0])

        keep_mask = np.asarray(kept_base_indices, dtype=np.intp)
        filtered_base_sims = base_sims[keep_mask]
        filtered_base_tf = base_tf[keep_mask]
        filtered_base_sem = base_sem[keep_mask]

        # Reindex entry[0] sequentially so every entry maps 1:1 to concatenated similarity arrays.
        pool_entries = [
            (pos, *entry[1:])
            for pos, entry in enumerate([*kept_base_entries, *ext_entries])
        ]
        return (
            pool_entries,
            np.concatenate([filtered_base_sims, ext_combined]),
            np.concatenate([filtered_base_tf, ext_tf]),
            np.concatenate([filtered_base_sem, ext_sem]),
            base_active_mode if base_sem_ok else ext_active_mode,
            base_sem_ok or ext_sem_ok,
        )

    def compute_niche_similarities(
        self,
        product_profile: Dict[str, Any],
        matching_mode: Optional[str] = None,
        semantic_weights: Optional[Dict[str, float]] = None,
    ) -> Dict[str, float]:
        self._ensure_cache()
        sims, _, _, _, _, _ = self._compute_similarity_components(
            product_profile, matching_mode=matching_mode, semantic_weights=semantic_weights
        )

        target_cat, target_canon, target_words, related_set = _resolve_target_niche_context(
            product_profile
        )

        scores = {}
        for idx, rec in enumerate(self.influencers):
            inf_id = rec["influencer_id"]
            raw_sim = float(sims[idx])
            inf_niche = (rec.get("content_niche") or "").strip().lower()
            inf_canon = canonicalize_niche(rec.get("canonical_niche") or inf_niche).lower()
            scores[inf_id], _ = _compute_niche_score(
                combined_similarity=raw_sim,
                target_cat=target_cat,
                target_canon=target_canon,
                target_words=target_words,
                related_set=related_set,
                inf_niche_lower=inf_niche,
                inf_canon_lower=inf_canon,
            )

        return scores

    def recommend(
        self,
        product_profile: Dict[str, Any],
        weights: Optional[Dict[str, float]] = None,
        top_k: int = 10,
        strict_budget: bool = False,
        preferred_tier: Optional[str] = "any",
        min_confidence: Optional[float] = None,
        candidate_ids: Optional[Iterable[str]] = None,
        matching_mode: Optional[str] = None,
        semantic_weights: Optional[Dict[str, float]] = None,
        external_candidates: Optional[Sequence[Dict[str, Any]]] = None,
        candidate_source: str = "synthetic_dataset",
        external_anomaly_detector: Optional[InfluencerAnomalyDetector] = None,
    ) -> List[Dict[str, Any]]:
        """Score, rank, and explain top-K creator recommendations."""
        bundle = self._recommend_with_metadata(
            product_profile=product_profile,
            weights=weights,
            offset=0,
            limit=top_k,
            strict_budget=strict_budget,
            preferred_tier=preferred_tier,
            min_confidence=min_confidence,
            candidate_ids=candidate_ids,
            matching_mode=matching_mode,
            semantic_weights=semantic_weights,
            external_candidates=external_candidates,
            candidate_source=candidate_source,
            external_anomaly_detector=external_anomaly_detector,
        )
        return bundle["results"]

    def recommend_paginated(
        self,
        product_profile: Dict[str, Any],
        weights: Optional[Dict[str, float]] = None,
        page: int = 1,
        page_size: int = 20,
        strict_budget: bool = False,
        preferred_tier: Optional[str] = "any",
        min_confidence: Optional[float] = None,
        candidate_ids: Optional[Iterable[str]] = None,
        matching_mode: Optional[str] = None,
        semantic_weights: Optional[Dict[str, float]] = None,
        external_candidates: Optional[Sequence[Dict[str, Any]]] = None,
        candidate_source: str = "combined",
        external_anomaly_detector: Optional[InfluencerAnomalyDetector] = None,
        niche: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Score all eligible creators across sources and return a paginated slice with pool metadata."""
        safe_page = max(1, int(page or 1))
        safe_page_size = max(1, int(page_size or 20))
        offset = (safe_page - 1) * safe_page_size
        bundle = self._recommend_with_metadata(
            product_profile=product_profile,
            weights=weights,
            offset=offset,
            limit=safe_page_size,
            strict_budget=strict_budget,
            preferred_tier=preferred_tier,
            min_confidence=min_confidence,
            candidate_ids=candidate_ids,
            matching_mode=matching_mode,
            semantic_weights=semantic_weights,
            external_candidates=external_candidates,
            candidate_source=candidate_source,
            external_anomaly_detector=external_anomaly_detector,
            niche=niche,
            search=search,
        )
        bundle["page"] = safe_page
        bundle["page_size"] = safe_page_size
        total_eligible = bundle["total_eligible"]
        bundle["total_pages"] = (
            (total_eligible + safe_page_size - 1) // safe_page_size
            if total_eligible > 0
            else 0
        )
        return bundle

    def _recommend_with_metadata(
        self,
        product_profile: Dict[str, Any],
        weights: Optional[Dict[str, float]] = None,
        offset: int = 0,
        limit: Optional[int] = 10,
        strict_budget: bool = False,
        preferred_tier: Optional[str] = "any",
        min_confidence: Optional[float] = None,
        candidate_ids: Optional[Iterable[str]] = None,
        matching_mode: Optional[str] = None,
        semantic_weights: Optional[Dict[str, float]] = None,
        external_candidates: Optional[Sequence[Dict[str, Any]]] = None,
        candidate_source: str = "synthetic_dataset",
        external_anomaly_detector: Optional[InfluencerAnomalyDetector] = None,
        niche: Optional[str] = None,
        search: Optional[str] = None,
    ) -> Dict[str, Any]:
        self._validate_product_profile(
            product_profile, weights=weights, preferred_tier=preferred_tier
        )

        if not self.influencers:
            self.load_dataset()
        self._ensure_cache()

        w_dict = dict(_DEFAULT_WEIGHTS)
        if weights:
            w_dict.update({k: float(v) for k, v in weights.items()})

        total_w = sum(w_dict.values())
        if total_w > 0:
            w_dict = {k: v / total_w for k, v in w_dict.items()}

        w_niche = w_dict["niche_weight"]
        w_aud = w_dict["audience_weight"]
        w_eng = w_dict["engagement_weight"]
        w_bud = w_dict["budget_weight"]
        w_loc = w_dict["location_weight"]

        pool_entries, sims, tfidf_sims, sem_sims, active_mode, sem_ok = self._build_recommendation_pool(
            product_profile=product_profile,
            candidate_source=candidate_source,
            external_candidates=external_candidates,
            matching_mode=matching_mode,
            semantic_weights=semantic_weights,
            external_anomaly_detector=external_anomaly_detector,
        )

        pool_ig_count = sum(
            1 for entry in pool_entries if entry[1].get("candidate_source") == "instagram_backend"
        )
        pool_syn_count = len(pool_entries) - pool_ig_count
        niche_set = set()
        for entry in pool_entries:
            inf = entry[1]
            canon = canonicalize_niche(inf.get("canonical_niche") or inf.get("content_niche") or "")
            label = canon or str(inf.get("content_niche") or "").strip()
            if label:
                niche_set.add(label)
        available_niches = sorted(niche_set)

        if not pool_entries:
            return {
                "results": [],
                "total_eligible": 0,
                "total_pool_count": 0,
                "pool_source_counts": {"simulated_instagram": 0, "synthetic": 0},
                "eligible_source_counts": {"simulated_instagram": 0, "synthetic": 0},
                "available_niches": [],
                "active_mode": active_mode,
            }
        target_cat, target_canon, target_words, related_set = _resolve_target_niche_context(
            product_profile
        )
        kw_tokens = _extract_keyword_tokens(
            list(product_profile.get("extracted_keywords") or ())
            + list(product_profile.get("keywords") or ())
        )
        brand_name = (product_profile.get("brand_name") or "").lower()
        prod_ctx = prepare_product_matching_context(product_profile)

        pref_tier_norm = preferred_tier.lower() if preferred_tier else ""
        filter_by_tier = pref_tier_norm not in {"any", "all", ""}
        allowed_ids = frozenset(candidate_ids) if candidate_ids is not None else None
        raw_niche_filter = str(niche or "").strip().lower()
        canon_niche_filter = canonicalize_niche(niche).lower() if raw_niche_filter else ""
        search_q = str(search or "").strip().lower()
        campaign_goal = str(
            product_profile.get("campaign_objective")
            or product_profile.get("campaign_goal")
            or ""
        ).strip()

        # Recommended tier guidance ONLY when caller did not fix preferred_tier and actual budget evidence exists
        rec_tier: Optional[str] = None
        if not filter_by_tier and prod_ctx["budget"] is not None:
            if product_profile.get("tier_guidance_enabled", True):
                raw_rec_tier = str(product_profile.get("recommended_influencer_tier") or "").strip().lower()
                if raw_rec_tier in _TIER_ORDER:
                    rec_tier = raw_rec_tier
                else:
                    rec_tier, _ = recommend_tier_for_budget(float(prod_ctx["budget"]))

        # Pass 1: score numerically across candidates (defer string explanations to selected page)
        scored_tuples = []

        for entry in pool_entries:
            (
                idx,
                inf,
                _handle,
                tier,
                conf_score,
                inf_niche_lower,
                inf_ctx,
                eng_analysis,
                past_brands_lower,
                _price_is_estimated,
                confidence_penalty,
                trust_risk_penalty,
                max_score_cap,
                _profile_link,
                _data_completeness,
                _aud_info,
                _trust_radar,
                topic_guidance_tokens,
                _creator_kw_all,
            ) = entry

            ext_cid = inf.get("external_creator_id")
            if allowed_ids is not None and (
                inf["influencer_id"] not in allowed_ids
                and (ext_cid is None or ext_cid not in allowed_ids)
            ):
                continue

            if filter_by_tier and tier != pref_tier_norm:
                continue

            if min_confidence is not None and conf_score < min_confidence:
                continue

            inf_canon_lower = canonicalize_niche(inf.get("canonical_niche") or inf_niche_lower).lower()
            if raw_niche_filter and not (
                raw_niche_filter in inf_niche_lower
                or (canon_niche_filter and inf_canon_lower == canon_niche_filter)
                or raw_niche_filter in inf_canon_lower
            ):
                continue

            if search_q:
                haystack = " ".join(
                    str(part)
                    for part in (
                        inf.get("instagram_handle") or "",
                        inf.get("name") or "",
                        inf.get("content_niche") or "",
                        inf_canon_lower,
                        inf.get("bio") or "",
                        inf.get("influencer_id") or "",
                        ext_cid if ext_cid is not None else "",
                    )
                    if part
                ).lower()
                if search_q not in haystack:
                    continue

            # 1. Hybrid Niche + Semantic Similarity Score (30%) with canonical niche normalization
            combined_similarity = float(sims[idx])
            tfidf_similarity = float(tfidf_sims[idx])
            sem_similarity = float(sem_sims[idx]) if sem_ok else None
            niche_score, is_exact_niche = _compute_niche_score(
                combined_similarity=combined_similarity,
                target_cat=target_cat,
                target_canon=target_canon,
                target_words=target_words,
                related_set=related_set,
                inf_niche_lower=inf_niche_lower,
                inf_canon_lower=inf_canon_lower,
                sem_ok=sem_ok,
                kw_tokens=kw_tokens,
                topic_guidance_tokens=topic_guidance_tokens,
            )

            eng_score = eng_analysis["engagement_score"]
            # Preserve the category and engagement components at their configured
            # weights while leaving the unavailable targeting component neutral.
            discovery_score = 50.0
            _, audience_fit = evaluate_observed_audience_fit(
                product_profile, inf, baseline_score=discovery_score, prod_ctx=prod_ctx, inf_ctx=inf_ctx,
            )
            aud_score = audience_fit["demographics_and_interests_score"]
            if aud_score is None:
                aud_score = discovery_score
            loc_score = audience_fit["location_score"]
            if loc_score is None:
                loc_score = 50.0

            budget_fit = evaluate_budget_fit(product_profile, inf, prod_ctx=prod_ctx)
            if strict_budget and not budget_fit["strict_eligible"]:
                continue
            bud_score = budget_fit["score"] if budget_fit["score"] is not None else 50.0
            est_cost = budget_fit["fee"] if budget_fit["fee_currency"] == budget_fit["budget_currency"] else None
            est_basis = budget_fit["basis"]

            collab_bonus = 0.0
            if brand_name and past_brands_lower:
                if any(b in brand_name or brand_name in b for b in past_brands_lower):
                    collab_bonus = 5.0

            tier_guidance_bonus, tier_compat_status, tier_compatibility_note = _evaluate_tier_compatibility(
                creator_tier=tier,
                recommended_tier=rec_tier,
                filter_by_tier=filter_by_tier,
                preferred_tier=pref_tier_norm,
                campaign_goal=campaign_goal,
            )

            raw_score = (
                (niche_score * w_niche)
                + (aud_score * w_aud)
                + (eng_score * w_eng)
                + (bud_score * w_bud)
                + (loc_score * w_loc)
            ) + collab_bonus + tier_guidance_bonus - confidence_penalty - trust_risk_penalty

            match_score = round(min(max_score_cap, max(15.0, raw_score)), 1)
            scored_tuples.append((
                match_score,
                niche_score,
                tfidf_similarity,
                sem_similarity,
                aud_score,
                eng_score,
                bud_score,
                loc_score,
                est_cost,
                est_basis,
                collab_bonus,
                tier_guidance_bonus,
                tier_compat_status,
                tier_compatibility_note,
                is_exact_niche,
                raw_score,
                max_score_cap,
                entry,
                audience_fit,
                budget_fit,
            ))

        scored_tuples.sort(key=lambda x: x[0], reverse=True)
        total_eligible = len(scored_tuples)
        eligible_ig_count = sum(
            1 for tup in scored_tuples if tup[17][1].get("candidate_source") == "instagram_backend"
        )
        eligible_syn_count = total_eligible - eligible_ig_count

        safe_offset = max(0, int(offset or 0))
        if limit is None:
            top_items = scored_tuples[safe_offset:]
        else:
            top_items = scored_tuples[safe_offset : safe_offset + max(0, int(limit))]

        # Pass 2: generate explanations, Match Autopsy, and Trust Radar only for the selected page/top-K
        results = []
        for rank, (
            match_score,
            niche_score,
            tfidf_similarity,
            sem_similarity,
            aud_score,
            eng_score,
            bud_score,
            loc_score,
            est_cost,
            est_basis,
            collab_bonus,
            tier_guidance_bonus,
            tier_compat_status,
            tier_compatibility_note,
            is_exact_niche,
            raw_score,
            score_cap,
            entry,
            audience_fit,
            budget_fit,
        ) in enumerate(top_items, start=safe_offset + 1):
            (
                _idx,
                inf,
                handle,
                tier,
                conf_score,
                _inf_niche_lower,
                inf_ctx,
                eng_analysis,
                _past_brands_lower,
                price_is_estimated,
                confidence_penalty,
                trust_risk_penalty,
                _cached_score_cap,
                profile_link,
                data_completeness,
                aud_info,
                trust_radar,
                _topic_guidance_tokens,
                creator_kw_all,
            ) = entry
            risk_reason = _trust_risk_reason(inf, trust_radar)

            aud_strengths = []
            if audience_fit["used_fields"]:
                aud_strengths.append("Observed audience evidence: " + ", ".join(audience_fit["used_fields"]))
            aud_limits = ["Audience discovery uses category and engagement signals"] if not audience_fit["used_fields"] else []
            aud_limits.extend(f"No observed audience evidence for {key}" for key in audience_fit["missing_fields"])
            _, _, _, bud_strengths, bud_limits = match_budget_roi(
                product_profile, inf, strict_budget=strict_budget, prod_ctx=prod_ctx, inf_ctx=inf_ctx,
            )
            loc_strengths, loc_limits = [], []

            all_strengths = aud_strengths + eng_analysis["strengths"] + bud_strengths + loc_strengths
            if tier_guidance_bonus > 0:
                all_strengths.append(tier_compatibility_note)
            all_limits = aud_limits + eng_analysis["limitations"] + bud_limits + loc_limits
            if tier_compat_status == "unknown_creator_tier":
                all_limits.append(tier_compatibility_note)
            if confidence_penalty > 0:
                all_limits.append(
                    f"Data completeness/confidence adjustment (-{confidence_penalty:.1f} pts)"
                )
            if trust_risk_penalty > 0:
                all_limits.append(
                    f"{risk_reason} triggered Trust Radar caution (-{trust_risk_penalty:.1f} pts)"
                )

            reason = _build_dynamic_reason(
                inf=inf,
                match_score=match_score,
                niche_score=niche_score,
                aud_score=aud_score,
                eng_score=eng_score,
                bud_score=bud_score,
                loc_score=loc_score,
                weights=w_dict,
                trust_risk_penalty=trust_risk_penalty,
                price_is_estimated=price_is_estimated,
                is_exact_niche=is_exact_niche,
                anomaly_status=trust_radar.get("anomaly_status", "Normal Pattern"),
                trust_risk_reason=risk_reason,
                budget_status=budget_fit["status"],
            )

            autopsy = generate_recommendation_explanation(
                creator=inf,
                niche_score=niche_score,
                audience_score=aud_score,
                engagement_score=eng_score,
                budget_score=bud_score,
                location_score=loc_score,
                weights=w_dict,
                all_strengths=all_strengths,
                all_limitations=all_limits,
                rank=rank,
                confidence_penalty=confidence_penalty,
                price_is_estimated=price_is_estimated,
                collab_bonus=collab_bonus,
                trust_risk_penalty=trust_risk_penalty,
                tier_guidance_bonus=tier_guidance_bonus,
                trust_risk_reason=risk_reason,
                raw_match_score=raw_score,
                score_cap=score_cap,
                semantic_similarity=sem_similarity,
                tfidf_similarity=tfidf_similarity,
                matching_mode=active_mode,
                tier_compatibility_note=tier_compatibility_note,
                campaign_goal=campaign_goal,
                matched_product_keywords=sorted(kw_tokens & creator_kw_all),
                audience_fit=audience_fit,
                budget_fit=budget_fit,
            )

            cand_src = inf.get("candidate_source", "synthetic_dataset")
            src_type = inf.get("data_source_type") or (
                "SYNTHETIC" if cand_src == "synthetic_dataset" else "SIMULATED"
            )
            is_synth = cand_src == "synthetic_dataset" or str(src_type).upper() == "SYNTHETIC"
            results.append({
                "rank": rank,
                "influencer_id": inf["influencer_id"],
                "external_creator_id": inf.get("external_creator_id"),
                "candidate_source": cand_src,
                "data_source_type": src_type,
                "data_source": inf.get("data_source") or ("synthetic" if is_synth else "simulated_instagram"),
                "is_synthetic": is_synth,
                "data_freshness": inf.get("data_freshness") or "Unknown",
                "instagram_handle": handle,
                "name": inf.get("name"),
                "profile_link": profile_link,
                "content_niche": inf.get("content_niche"),
                "canonical_niche": canonicalize_niche(inf.get("canonical_niche") or inf.get("content_niche") or ""),
                "followers": inf.get("followers"),
                "follower_tier": tier,
                "engagement_rate": inf.get("engagement_rate"),
                "average_views": inf.get("average_views"),
                "audience_information": aud_info,
                "audience_fit": audience_fit,
                "audience_quality": analyze_audience_quality(inf, observed_only=True),
                "budget_fit": budget_fit,
                "match_score": match_score,
                "niche_score": niche_score,
                "tfidf_similarity": round(tfidf_similarity, 4),
                "semantic_similarity": (round(sem_similarity, 4) if sem_similarity is not None else None),
                "matching_mode": active_mode,
                "audience_score": aud_score,
                "engagement_score": eng_score,
                "budget_score": bud_score,
                "location_score": loc_score,
                "estimated_collaboration_cost": est_cost,
                "price_is_estimated": budget_fit["price_is_estimated"],
                "cost_estimation_basis": est_basis,
                "tier_compatibility": {
                    "recommended_tier": rec_tier,
                    "creator_tier": tier,
                    "status": tier_compat_status,
                    "bonus": tier_guidance_bonus,
                    "explanation": tier_compatibility_note,
                },
                "reason": reason,
                "data_completeness": data_completeness,
                "evidence_confidence_score": conf_score,
                "strengths": all_strengths[:4],
                "possible_limitations": all_limits[:3],
                "match_autopsy": autopsy,
                "trust_radar": trust_radar,
            })

        return {
            "results": results,
            "total_eligible": total_eligible,
            "total_pool_count": len(pool_entries),
            "pool_source_counts": {
                "simulated_instagram": pool_ig_count,
                "synthetic": pool_syn_count,
            },
            "eligible_source_counts": {
                "simulated_instagram": eligible_ig_count,
                "synthetic": eligible_syn_count,
            },
            "available_niches": available_niches,
            "active_mode": active_mode,
        }

    def compute_content_relevance_batch(
        self,
        product_profile: Dict[str, Any],
        candidate_ids: Optional[Iterable[str]] = None,
        matching_mode: Optional[str] = None,
        semantic_weights: Optional[Dict[str, float]] = None,
        external_candidates: Optional[Sequence[Dict[str, Any]]] = None,
        candidate_source: str = "synthetic_dataset",
        external_anomaly_detector: Optional[InfluencerAnomalyDetector] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """Computes exact Content Relevance metrics for all candidates in a single vectorized pass."""
        self._validate_product_profile(product_profile)

        if not self.influencers:
            self.load_dataset()
        self._ensure_cache()

        pool_entries, sims, tfidf_sims, sem_sims, active_mode, sem_ok = self._build_recommendation_pool(
            product_profile=product_profile,
            candidate_source=candidate_source,
            external_candidates=external_candidates,
            matching_mode=matching_mode,
            semantic_weights=semantic_weights,
            external_anomaly_detector=external_anomaly_detector,
        )
        if not pool_entries:
            return {}

        target_cat, target_canon, target_words, related_set = _resolve_target_niche_context(
            product_profile
        )
        kw_tokens = _extract_keyword_tokens(
            list(product_profile.get("extracted_keywords") or ())
            + list(product_profile.get("keywords") or ())
        )
        raw_primary_niche = str(product_profile.get("primary_influencer_niche") or "")
        prod_primary_niche = canonicalize_niche(raw_primary_niche) if raw_primary_niche else ""
        allowed_ids = frozenset(str(c) for c in candidate_ids) if candidate_ids is not None else None

        output: Dict[str, Dict[str, Any]] = {}
        for entry in pool_entries:
            idx = entry[0]
            inf = entry[1]
            inf_id = str(inf.get("influencer_id") or "")
            ext_cid = inf.get("external_creator_id")
            if allowed_ids is not None and (
                inf_id not in allowed_ids
                and (ext_cid is None or str(ext_cid) not in allowed_ids)
            ):
                continue

            inf_niche_lower = entry[5]
            topic_guidance_tokens = entry[17]
            creator_kw_all = entry[18]

            combined_similarity = float(sims[idx])
            tfidf_similarity = float(tfidf_sims[idx])
            sem_similarity = float(sem_sims[idx]) if sem_ok else None
            inf_canon = canonicalize_niche(inf.get("canonical_niche") or inf_niche_lower)
            niche_score, _ = _compute_niche_score(
                combined_similarity=combined_similarity,
                target_cat=target_cat,
                target_canon=target_canon,
                target_words=target_words,
                related_set=related_set,
                inf_niche_lower=inf_niche_lower,
                inf_canon_lower=inf_canon.lower(),
                sem_ok=sem_ok,
                kw_tokens=kw_tokens,
                topic_guidance_tokens=topic_guidance_tokens,
            )

            output[inf_id] = {
                "score": round(float(niche_score), 2),
                "status": "available",
                "matching_mode": active_mode,
                "semantic_similarity": (round(sem_similarity, 4) if sem_similarity is not None else None),
                "tfidf_similarity": round(tfidf_similarity, 4),
                "canonical_niche": inf_canon,
                "product_primary_niche": prod_primary_niche,
                "exact_niche_match": (
                    inf_canon.lower() == prod_primary_niche.lower() and bool(prod_primary_niche)
                ),
                "matched_keywords": sorted(kw_tokens & creator_kw_all),
                "provenance": "calculated",
                "note": "Computed via SmartMatchingEngine (semantic + TF-IDF + canonical niche).",
            }
        return output

    def _validate_product_profile(
        self,
        profile: Dict[str, Any],
        weights: Optional[Dict[str, float]] = None,
        preferred_tier: Optional[str] = None,
    ) -> None:
        """Validate required fields, weights, budget, and follower tier of a product profile."""
        if not isinstance(profile, dict):
            raise ValueError("Product profile must be a dictionary.")

        required_str_fields = (
            "product_name",
            "product_category",
            "product_description",
        )
        for field in required_str_fields:
            val = profile.get(field)
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"Product profile must contain a non-empty string field '{field}'.")

        budget_field = "budget" if "budget" in profile else ("marketing_budget" if "marketing_budget" in profile else None)
        if budget_field and profile[budget_field] is not None:
            if nonnegative_number(profile[budget_field]) is None:
                raise ValueError(f"'{budget_field}' must be finite and non-negative.")

        for tier_val in (
            profile.get("preferred_tier"),
            profile.get("preferred_influencer_type"),
            preferred_tier,
        ):
            if tier_val is not None:
                if str(tier_val).strip().lower() not in _VALID_TIERS:
                    raise ValueError("'preferred_tier' must be one of: any, nano, micro, macro, mega.")

        if weights is not None:
            if not isinstance(weights, dict):
                raise ValueError("'weights' must be a dictionary of non-negative numbers.")
            merged = dict(_DEFAULT_WEIGHTS)
            for k, v in weights.items():
                if k not in _DEFAULT_WEIGHTS:
                    raise ValueError(f"Unknown weight key '{k}'.")
                if isinstance(v, bool):
                    raise ValueError(f"Weight '{k}' must be numeric.")
                try:
                    wv = float(v)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Weight '{k}' must be numeric.") from exc
                if not np.isfinite(wv) or wv < 0:
                    raise ValueError(f"Weight '{k}' must be non-negative.")
                merged[k] = wv
            if sum(merged.values()) <= 0:
                raise ValueError("Sum of weights must be greater than zero.")
