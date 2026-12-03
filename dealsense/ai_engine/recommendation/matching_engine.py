import json
import os
from typing import Any, Dict, Iterable, List, Optional, Tuple
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from ai_engine.recommendation.audience_matcher import (
    match_demographics_and_interests,
    match_budget_roi,
    match_location,
    prepare_product_matching_context,
    prepare_influencer_matching_context,
)
from ai_engine.intelligence.engagement_analyzer import analyze_engagement_health
from ai_engine.intelligence.fraud_detector import InfluencerAnomalyDetector
from ai_engine.intelligence.influencer_analyzer import build_trust_radar
from ai_engine.intelligence.product_analyzer import (
    NICHE_TAXONOMY_MAP,
    recommend_tier_for_budget,
)
from ai_engine.intelligence.semantic_encoder import (
    DEFAULT_EMBEDDING_CACHE_PATH,
    DEFAULT_SEMANTIC_WEIGHTS,
    SemanticMatcher,
    validate_semantic_weights,
)
from ai_engine.recommendation.explainability import generate_recommendation_explanation

_DEFAULT_WEIGHTS = {
    "niche_weight": 0.30,
    "audience_weight": 0.25,
    "engagement_weight": 0.20,
    "budget_weight": 0.15,
    "location_weight": 0.10,
}
_VALID_TIERS = frozenset({"any", "all", "", "nano", "micro", "macro", "mega"})
_TIER_ORDER = {"nano": 0, "micro": 1, "macro": 2, "mega": 3}
_VALID_MATCHING_MODES = frozenset({"hybrid", "tfidf", "sentence"})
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


def _extract_keyword_tokens(items: Iterable[Any]) -> frozenset:
    tokens = []
    for item in items or ():
        for word in str(item).split():
            cleaned = word.strip(".,!?;:\"'()[]{}").lower()
            if len(cleaned) > 2:
                tokens.append(cleaned)
    return frozenset(tokens)


def _trust_risk_reason(inf: Dict[str, Any], trust_radar: Dict[str, Any]) -> str:
    reasons = []
    try:
        confidence = float(trust_radar.get("evidence_confidence_score"))
    except (TypeError, ValueError):
        confidence = None
    if trust_radar.get("missing_fields") or (confidence is not None and confidence < 60.0):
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
) -> str:
    """Builds a truthful summary sentence grounded in the actual component scores."""
    weighted_drivers = [
        ("niche relevance", niche_score * weights["niche_weight"], niche_score),
        ("audience fit", aud_score * weights["audience_weight"], aud_score),
        ("engagement quality", eng_score * weights["engagement_weight"], eng_score),
        ("budget ROI", bud_score * weights["budget_weight"], bud_score),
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
    if bud_score < 55.0:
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
        dataset_path: str = "ai_engine/datasets/processed/unified_influencers.json",
        nlp_model_path: str = "ai_engine/artifacts/nlp_vectorizer.joblib",
        semantic_model_path: Optional[str] = None,
        embedding_cache_path: Optional[str] = DEFAULT_EMBEDDING_CACHE_PATH,
        semantic_weights: Optional[Dict[str, float]] = None,
        enable_semantic: bool = True,
        matching_mode: str = "hybrid",
    ):
        self.dataset_path = dataset_path
        self.nlp_model_path = nlp_model_path
        self.semantic_model_path = semantic_model_path
        self.embedding_cache_path = embedding_cache_path
        self.default_semantic_weights = validate_semantic_weights(semantic_weights)
        self.enable_semantic = enable_semantic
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
        self._cached_records: List[Tuple[Any, ...]] = []
        self._cached_list_id: Optional[int] = None
        self._cached_list_len: int = -1
        self.load_dataset()

    def load_dataset(self) -> None:
        if os.path.exists(self.dataset_path):
            with open(self.dataset_path, "r", encoding="utf-8") as f:
                self.influencers = json.load(f)
            self._fit_nlp_vectorizer()
        else:
            print(f"Warning: Dataset {self.dataset_path} not found.")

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

        self.semantic_matcher = SemanticMatcher(
            model_name_or_path=self.semantic_model_path,
            embedding_cache_path=self.embedding_cache_path,
        )
        if self.enable_semantic and self.influencers:
            self.semantic_matcher.fit_corpus(self.influencers, persist_cache=True)
        self._build_influencer_cache()

    def _build_influencer_cache(self) -> None:
        """Precomputes read-only per-influencer contexts, engagement health, anomaly detector, and Trust Radar."""
        self.anomaly_detector = InfluencerAnomalyDetector().fit(self.influencers)
        anomaly_reports = self.anomaly_detector.analyze_batch(self.influencers)
        cached: List[Tuple[Any, ...]] = []
        seen_handles = set()
        for idx, (inf, anomaly_report) in enumerate(zip(self.influencers, anomaly_reports)):
            handle = inf["instagram_handle"]
            if handle in seen_handles:
                continue
            seen_handles.add(handle)

            tier = inf.get("follower_tier")
            tier_norm = str(tier).strip().lower() if tier is not None else "unknown"
            conf_score = float(inf.get("evidence_confidence_score", 70.0))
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

            price_is_estimated = bool(
                inf.get("price_is_estimated")
                or (inf.get("estimated_collaboration_price") is None)
            )
            missing_fields = inf.get("missing_fields") or ()
            conf_gap = max(0.0, 85.0 - conf_score) * 0.15
            missing_count_pen = len(missing_fields) * 1.0
            confidence_penalty = round(min(12.0, conf_gap + missing_count_pen), 2)

            aud_info = {
                "age_distribution": inf.get("audience_age"),
                "gender_distribution": inf.get("audience_gender_distribution"),
                "top_interests": inf.get("audience_interests", []),
                "location": inf.get("audience_location"),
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

            base_cap = 88.0 if missing_fields else (93.0 if price_is_estimated else 99.0)
            max_score_cap = min(base_cap, trust_cap)

            cached.append((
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
            ))

        self._cached_records = cached
        self._cached_list_id = id(self.influencers)
        self._cached_list_len = len(self.influencers)

    def _ensure_cache(self) -> None:
        if (
            self._cached_list_id != id(self.influencers)
            or self._cached_list_len != len(self.influencers)
        ):
            self._fit_nlp_vectorizer()

    def _compute_raw_sims(self, product_profile: Dict[str, Any]):
        if self._cached_list_id != id(self.influencers) or self._cached_list_len != len(self.influencers):
            self._fit_nlp_vectorizer()

        if not self.vectorizer or self.corpus_matrix is None:
            return np.zeros(len(self.influencers), dtype=float)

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

        query_vec = self.vectorizer.transform([query_text])
        raw = (self.corpus_matrix @ query_vec.T).toarray().ravel()
        return np.clip(np.nan_to_num(raw, nan=0.0, posinf=1.0, neginf=0.0), 0.0, 1.0)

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
        if mode != "tfidf" and self.semantic_matcher.available:
            sem_raw, sem_ok = self.semantic_matcher.compute_similarities(product_profile)
            if sem_ok and len(sem_raw) == len(tfidf_sims):
                sem_sims = sem_raw
            else:
                sem_ok = False

        if mode == "tfidf" or not sem_ok:
            active_mode = "tfidf_fallback" if (mode != "tfidf" and not sem_ok) else "tfidf"
            combined = tfidf_sims
        elif mode == "sentence":
            active_mode = "sentence"
            valid_mask = self.semantic_matcher.valid_mask
            if valid_mask is not None and len(valid_mask) == len(sem_sims):
                # Missing creator description safely gets 0 semantic credit instead of crashing
                combined = np.where(valid_mask, sem_sims, np.float32(0.0))
            else:
                combined = sem_sims
        else:
            active_mode = "hybrid"
            w_sem = sem_w["sentence_weight"]
            w_tf = sem_w["tfidf_weight"]
            valid_mask = self.semantic_matcher.valid_mask
            raw_hybrid = (w_sem * sem_sims) + (w_tf * tfidf_sims)
            if valid_mask is not None and len(valid_mask) == len(sem_sims):
                # Creator missing text falls back to TF-IDF share only without semantic bonus
                combined = np.where(valid_mask, raw_hybrid, w_tf * tfidf_sims)
            else:
                combined = raw_hybrid

        return np.clip(combined, 0.0, 1.0), tfidf_sims, sem_sims, active_mode, sem_w, sem_ok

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

        target_cat = (
            product_profile.get("primary_influencer_niche")
            or product_profile.get("product_category")
            or ""
        ).strip().lower()
        target_words = [w for w in target_cat.split() if len(w) > 3]
        related_set = _RELATED_NICHES_LOWER.get(target_cat, frozenset())

        scores = {}
        for idx, rec in enumerate(self.influencers):
            inf_id = rec["influencer_id"]
            raw_sim = float(sims[idx])
            inf_niche = (rec.get("content_niche") or "").strip().lower()

            base_sim_score = raw_sim * 80.0
            niche_bonus = 0.0
            if target_cat and (target_cat in inf_niche or inf_niche in target_cat):
                niche_bonus = 20.0
            elif inf_niche in related_set:
                niche_bonus = 12.0
            elif target_words and any(w in inf_niche for w in target_words):
                niche_bonus = 10.0

            final_score = min(100.0, max(5.0, base_sim_score + niche_bonus))
            scores[inf_id] = round(final_score, 1)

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
    ) -> List[Dict[str, Any]]:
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

        sims, tfidf_sims, sem_sims, active_mode, _sem_w, sem_ok = self._compute_similarity_components(
            product_profile, matching_mode=matching_mode, semantic_weights=semantic_weights
        )
        target_cat = (
            product_profile.get("primary_influencer_niche")
            or product_profile.get("product_category")
            or ""
        ).strip().lower()
        target_words = [w for w in target_cat.split() if len(w) > 3]
        base_related = _RELATED_NICHES_LOWER.get(target_cat, frozenset())
        extra_related = frozenset(
            str(r).strip().lower()
            for r in (product_profile.get("related_niches") or ())
            if str(r).strip() and str(r).strip().lower() != target_cat
        )
        related_set = base_related | extra_related
        kw_tokens = _extract_keyword_tokens(
            list(product_profile.get("extracted_keywords") or ())
            + list(product_profile.get("keywords") or ())
        )
        brand_name = (product_profile.get("brand_name") or "").lower()
        prod_ctx = prepare_product_matching_context(product_profile)

        pref_tier_norm = preferred_tier.lower() if preferred_tier else ""
        filter_by_tier = pref_tier_norm not in {"any", "all", ""}
        allowed_ids = frozenset(candidate_ids) if candidate_ids is not None else None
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

        # Pass 1: score numerically across candidates (defer string explanations to Top-K)
        scored_tuples = []

        for entry in self._cached_records:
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

            if allowed_ids is not None and inf["influencer_id"] not in allowed_ids:
                continue

            if filter_by_tier and tier != pref_tier_norm:
                continue

            if min_confidence is not None and conf_score < min_confidence:
                continue

            # 1. Hybrid Niche + Semantic Similarity Score (30%) without double-counting taxonomy/keywords
            combined_similarity = float(sims[idx])
            tfidf_similarity = float(tfidf_sims[idx])
            sem_similarity = float(sem_sims[idx]) if sem_ok else None
            base_sim_score = combined_similarity * 80.0
            niche_bonus = 0.0
            is_exact_niche = False
            if target_cat and (target_cat in inf_niche_lower or inf_niche_lower in target_cat):
                niche_bonus = 20.0
                is_exact_niche = True
            elif inf_niche_lower in related_set:
                niche_bonus = 12.0
            elif target_words and any(w in inf_niche_lower for w in target_words):
                niche_bonus = 10.0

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

            # 2. Audience Score (25%)
            aud_score, _, _ = match_demographics_and_interests(
                product_profile, inf, prod_ctx=prod_ctx, inf_ctx=inf_ctx, include_explanations=False
            )

            # 3. Engagement Score (20%)
            eng_score = eng_analysis["engagement_score"]

            # 4. Budget Score (15%)
            bud_score, est_cost, est_basis, _, _ = match_budget_roi(
                product_profile, inf, strict_budget=strict_budget, prod_ctx=prod_ctx, inf_ctx=inf_ctx, include_explanations=False
            )
            if strict_budget and bud_score == 0.0:
                continue

            # 5. Location Score (10%)
            loc_score, _, _ = match_location(
                product_profile, inf, prod_ctx=prod_ctx, inf_ctx=inf_ctx, include_explanations=False
            )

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
            ))

        scored_tuples.sort(key=lambda x: x[0], reverse=True)
        top_items = scored_tuples[:top_k]

        # Pass 2: generate explanations, Match Autopsy, and Trust Radar only for Top-K winners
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
        ) in enumerate(top_items, start=1):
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

            _, aud_strengths, aud_limits = match_demographics_and_interests(
                product_profile, inf, prod_ctx=prod_ctx, inf_ctx=inf_ctx, include_explanations=True
            )
            _, _, _, bud_strengths, bud_limits = match_budget_roi(
                product_profile, inf, strict_budget=strict_budget, prod_ctx=prod_ctx, inf_ctx=inf_ctx, include_explanations=True
            )
            _, loc_strengths, loc_limits = match_location(
                product_profile, inf, prod_ctx=prod_ctx, inf_ctx=inf_ctx, include_explanations=True
            )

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
            )

            results.append({
                "influencer_id": inf["influencer_id"],
                "instagram_handle": handle,
                "name": inf.get("name"),
                "profile_link": profile_link,
                "content_niche": inf.get("content_niche"),
                "followers": inf.get("followers"),
                "follower_tier": tier,
                "engagement_rate": inf.get("engagement_rate"),
                "audience_information": aud_info,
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
                "price_is_estimated": price_is_estimated,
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

        return results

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
            try:
                budget_val = float(profile[budget_field])
                if budget_val <= 0:
                    raise ValueError()
            except Exception:
                raise ValueError(f"'{budget_field}' must be a positive number.")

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
                if wv < 0:
                    raise ValueError(f"Weight '{k}' must be non-negative.")
                merged[k] = wv
            if sum(merged.values()) <= 0:
                raise ValueError("Sum of weights must be greater than zero.")
