import json
import os
from typing import Any, Dict, List, Optional, Tuple
from sklearn.feature_extraction.text import TfidfVectorizer

from ai_engine.recommendation.audience_matcher import (
    match_demographics_and_interests,
    match_budget_roi,
    match_location,
    prepare_product_matching_context,
    prepare_influencer_matching_context,
)
from ai_engine.intelligence.engagement_analyzer import analyze_engagement_health
from ai_engine.intelligence.influencer_analyzer import build_trust_radar
from ai_engine.recommendation.explainability import generate_recommendation_explanation

_DEFAULT_WEIGHTS = {
    "niche_weight": 0.30,
    "audience_weight": 0.25,
    "engagement_weight": 0.20,
    "budget_weight": 0.15,
    "location_weight": 0.10,
}
_VALID_TIERS = frozenset({"any", "all", "", "nano", "micro", "macro", "mega"})


class SmartMatchingEngine:
    def __init__(
        self,
        dataset_path: str = "ai_engine/datasets/processed/unified_influencers.json",
        nlp_model_path: str = "ai_engine/artifacts/nlp_vectorizer.joblib",
    ):
        self.dataset_path = dataset_path
        self.nlp_model_path = nlp_model_path
        self.influencers: List[Dict[str, Any]] = []
        self.vectorizer: Optional[TfidfVectorizer] = None
        self.corpus_matrix = None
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
        corpus = [rec.get("content_text", "") for rec in self.influencers]
        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=5000,
            sublinear_tf=True,
            stop_words="english",
        )
        self.corpus_matrix = self.vectorizer.fit_transform(corpus)
        self._build_influencer_cache()

    def _build_influencer_cache(self) -> None:
        """Precomputes read-only per-influencer contexts, engagement health, and Trust Radar."""
        cached: List[Tuple[Any, ...]] = []
        seen_handles = set()
        for idx, inf in enumerate(self.influencers):
            handle = inf["instagram_handle"]
            if handle in seen_handles:
                continue
            seen_handles.add(handle)

            tier = inf.get("follower_tier", "micro")
            conf_score = float(inf.get("evidence_confidence_score", 70.0))
            inf_niche_lower = (inf.get("content_niche") or "").strip().lower()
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
            max_score_cap = 88.0 if missing_fields else (93.0 if price_is_estimated else 99.0)

            aud_info = {
                "age_distribution": inf.get("audience_age"),
                "gender_distribution": inf.get("audience_gender_distribution"),
                "top_interests": inf.get("audience_interests", []),
                "location": inf.get("audience_location"),
            }
            trust_radar = build_trust_radar(inf)

            cached.append((
                idx,
                inf,
                handle,
                tier,
                conf_score,
                inf_niche_lower,
                inf_ctx,
                eng_analysis,
                past_brands,
                price_is_estimated,
                confidence_penalty,
                max_score_cap,
                f"https://www.instagram.com/{handle.replace('@', '')}/",
                inf.get("data_completeness", "medium"),
                aud_info,
                trust_radar,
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
        if not self.vectorizer or self.corpus_matrix is None:
            self._fit_nlp_vectorizer()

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

        query_vec = self.vectorizer.transform([query_text])
        # Vectors from TfidfVectorizer(norm='l2') are unit-length, so matrix product equals cosine similarity
        return (self.corpus_matrix @ query_vec.T).toarray().ravel()

    def compute_niche_similarities(self, product_profile: Dict[str, Any]) -> Dict[str, float]:
        self._ensure_cache()
        sims = self._compute_raw_sims(product_profile)

        target_cat = (product_profile.get("product_category") or "").strip().lower()
        target_words = [w for w in target_cat.split() if len(w) > 3]

        scores = {}
        for idx, rec in enumerate(self.influencers):
            inf_id = rec["influencer_id"]
            raw_sim = float(sims[idx])
            inf_niche = (rec.get("content_niche") or "").strip().lower()

            base_sim_score = raw_sim * 80.0
            niche_bonus = 0.0
            if target_cat and (target_cat in inf_niche or inf_niche in target_cat):
                niche_bonus = 20.0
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
    ) -> List[Dict[str, Any]]:
        self._validate_product_profile(product_profile, preferred_tier=preferred_tier)

        if not self.influencers:
            self.load_dataset()
        self._ensure_cache()

        w_dict = dict(_DEFAULT_WEIGHTS)
        if weights:
            w_dict.update(weights)

        total_w = sum(w_dict.values())
        if total_w > 0:
            w_dict = {k: v / total_w for k, v in w_dict.items()}

        w_niche = w_dict["niche_weight"]
        w_aud = w_dict["audience_weight"]
        w_eng = w_dict["engagement_weight"]
        w_bud = w_dict["budget_weight"]
        w_loc = w_dict["location_weight"]

        sims = self._compute_raw_sims(product_profile)
        target_cat = (product_profile.get("product_category") or "").strip().lower()
        target_words = [w for w in target_cat.split() if len(w) > 3]
        brand_name = (product_profile.get("brand_name") or "").lower()
        prod_ctx = prepare_product_matching_context(product_profile)

        pref_tier_norm = preferred_tier.lower() if preferred_tier else ""
        filter_by_tier = pref_tier_norm not in {"any", "all", ""}

        # Pass 1: score numerically across all candidates (no wasted string formatting for non-top-k)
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
                max_score_cap,
                _profile_link,
                _data_completeness,
                _aud_info,
                _trust_radar,
            ) = entry

            if filter_by_tier and tier != pref_tier_norm:
                continue

            if min_confidence is not None and conf_score < min_confidence:
                continue

            # 1. Niche Score (30%)
            base_sim_score = float(sims[idx]) * 80.0
            niche_bonus = 0.0
            if target_cat and (target_cat in inf_niche_lower or inf_niche_lower in target_cat):
                niche_bonus = 20.0
            elif target_words and any(w in inf_niche_lower for w in target_words):
                niche_bonus = 10.0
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

            raw_score = (
                (niche_score * w_niche)
                + (aud_score * w_aud)
                + (eng_score * w_eng)
                + (bud_score * w_bud)
                + (loc_score * w_loc)
            ) + collab_bonus - confidence_penalty

            match_score = round(min(max_score_cap, max(15.0, raw_score)), 1)
            scored_tuples.append((
                match_score,
                niche_score,
                aud_score,
                eng_score,
                bud_score,
                loc_score,
                est_cost,
                est_basis,
                collab_bonus,
                entry,
            ))

        scored_tuples.sort(key=lambda x: x[0], reverse=True)
        top_items = scored_tuples[:top_k]

        # Pass 2: build full explanations, Match Autopsy, and Trust Radar only for Top-K winners
        results = []
        for rank, (
            match_score,
            niche_score,
            aud_score,
            eng_score,
            bud_score,
            loc_score,
            est_cost,
            est_basis,
            collab_bonus,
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
                _max_score_cap,
                profile_link,
                data_completeness,
                aud_info,
                trust_radar,
            ) = entry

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
            all_limits = aud_limits + eng_analysis["limitations"] + bud_limits + loc_limits
            if confidence_penalty > 0:
                all_limits.append(
                    f"Data completeness/confidence adjustment (-{confidence_penalty:.1f} pts)"
                )

            primary_reason = f"Strong {inf['content_niche']} niche alignment and {eng_analysis['engagement_status'].lower()}"
            if match_score >= 85.0:
                reason = f"Top match: {primary_reason} with strong audience demographic fit."
            elif match_score >= 70.0:
                reason = f"High fit: {primary_reason} offering balanced campaign ROI."
            else:
                reason = f"Viable candidate: {primary_reason} within target category."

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
                "audience_score": aud_score,
                "engagement_score": eng_score,
                "budget_score": bud_score,
                "location_score": loc_score,
                "estimated_collaboration_cost": est_cost,
                "price_is_estimated": price_is_estimated,
                "cost_estimation_basis": est_basis,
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
        preferred_tier: Optional[str] = None,
    ) -> None:
        """Validate required fields of a product profile.

        Accepts either 'budget' or 'marketing_budget' as the numeric budget.
        Validates both 'preferred_tier' and 'preferred_influencer_type' when provided.
        Treats 'product_id' as optional.
        """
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
