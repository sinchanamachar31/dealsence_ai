import json
import os
from typing import List, Dict, Any, Optional
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ai_engine.recommendation.audience_matcher import (
    match_demographics_and_interests,
    match_budget_roi,
    match_location
)
from ai_engine.intelligence.engagement_analyzer import analyze_engagement_health
from ai_engine.intelligence.influencer_analyzer import build_trust_radar
from ai_engine.recommendation.explainability import generate_recommendation_explanation


class SmartMatchingEngine:
    def __init__(
        self,
        dataset_path: str = "ai_engine/datasets/processed/unified_influencers.json",
        nlp_model_path: str = "ai_engine/artifacts/nlp_vectorizer.joblib"
    ):
        self.dataset_path = dataset_path
        self.nlp_model_path = nlp_model_path
        self.influencers: List[Dict[str, Any]] = []
        self.vectorizer: Optional[TfidfVectorizer] = None
        self.corpus_matrix = None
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
            stop_words="english"
        )
        self.corpus_matrix = self.vectorizer.fit_transform(corpus)

    def compute_niche_similarities(self, product_profile: Dict[str, Any]) -> Dict[str, float]:
        if not self.vectorizer or self.corpus_matrix is None:
            self._fit_nlp_vectorizer()

        query_text = product_profile.get("cleaned_search_text", "")
        if not query_text:
            interests = " ".join(product_profile.get("target_customer_interests") or [])
            query_text = (
                f"{product_profile.get('product_category', '')} "
                f"{product_profile.get('product_name', '')} "
                f"{product_profile.get('brand_name', '')} "
                f"{product_profile.get('product_description', '')} "
                f"{interests}"
            ).strip()

        query_vec = self.vectorizer.transform([query_text])
        sims = cosine_similarity(query_vec, self.corpus_matrix)[0]

        target_cat = (product_profile.get("product_category") or "").strip().lower()

        scores = {}
        for idx, rec in enumerate(self.influencers):
            inf_id = rec["influencer_id"]
            raw_sim = float(sims[idx])  # 0.0 to 1.0
            inf_niche = (rec.get("content_niche") or "").strip().lower()

            base_sim_score = raw_sim * 80.0
            niche_bonus = 0.0
            if target_cat and (target_cat in inf_niche or inf_niche in target_cat):
                niche_bonus = 20.0
            elif any(w in inf_niche for w in target_cat.split() if len(w) > 3):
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
        min_confidence: Optional[float] = None
    ) -> List[Dict[str, Any]]:
        self._validate_product_profile(product_profile, preferred_tier=preferred_tier)

        if not self.influencers:
            self.load_dataset()

        # Configurable weights (Default: 30/25/20/15/10)
        w_dict = {
            "niche_weight": 0.30,
            "audience_weight": 0.25,
            "engagement_weight": 0.20,
            "budget_weight": 0.15,
            "location_weight": 0.10
        }
        if weights:
            w_dict.update(weights)

        total_w = sum(w_dict.values())
        if total_w > 0:
            w_dict = {k: v / total_w for k, v in w_dict.items()}

        niche_scores = self.compute_niche_similarities(product_profile)
        candidates = []
        seen_handles = set()

        for inf in self.influencers:
            handle = inf["instagram_handle"]
            if handle in seen_handles:
                continue

            tier = inf.get("follower_tier", "micro")
            if preferred_tier and preferred_tier.lower() not in ["any", "all", ""] and tier != preferred_tier.lower():
                continue

            conf_score = float(inf.get("evidence_confidence_score", 70.0))
            if min_confidence is not None and conf_score < min_confidence:
                continue

            # 1. Niche Score (30%)
            niche_score = niche_scores.get(inf["influencer_id"], 40.0)

            # 2. Audience Score (25%)
            aud_score, aud_strengths, aud_limits = match_demographics_and_interests(product_profile, inf)

            # 3. Engagement Score (20%)
            eng_analysis = analyze_engagement_health(inf)
            eng_score = eng_analysis["engagement_score"]

            # 4. Budget Score (15%)
            bud_score, est_cost, est_basis, bud_strengths, bud_limits = match_budget_roi(
                product_profile, inf, strict_budget=strict_budget
            )
            if strict_budget and bud_score == 0.0:
                continue  # Disqualify exceeding budget under strict budget constraint

            # 5. Location Score (10%)
            loc_score, loc_strengths, loc_limits = match_location(product_profile, inf)

            # Previous brand collaboration bonus
            collab_bonus = 0.0
            past_brands = inf.get("previous_brand_collaborations", []) or []
            brand_name = (product_profile.get("brand_name") or "").lower()
            if any(b.lower() in brand_name or brand_name in b.lower() for b in past_brands if brand_name):
                collab_bonus += 5.0

            # Track price verification and profile completeness to prevent missing-data inflation
            price_is_estimated = bool(
                inf.get("price_is_estimated")
                or (inf.get("estimated_collaboration_price") is None)
            )
            missing_fields = inf.get("missing_fields") or []
            conf_gap = max(0.0, 85.0 - conf_score) * 0.15
            missing_count_pen = len(missing_fields) * 1.0
            confidence_penalty = round(min(12.0, conf_gap + missing_count_pen), 2)

            # Composite weighted match score
            raw_score = (
                (niche_score * w_dict["niche_weight"]) +
                (aud_score * w_dict["audience_weight"]) +
                (eng_score * w_dict["engagement_weight"]) +
                (bud_score * w_dict["budget_weight"]) +
                (loc_score * w_dict["location_weight"])
            ) + collab_bonus - confidence_penalty

            # Incomplete or unverified profiles cannot receive near-perfect scores
            max_score_cap = 88.0 if missing_fields else (93.0 if price_is_estimated else 99.0)
            match_score = round(min(max_score_cap, max(15.0, raw_score)), 1)

            all_strengths = aud_strengths + eng_analysis["strengths"] + bud_strengths + loc_strengths
            all_limits = aud_limits + eng_analysis["limitations"] + bud_limits + loc_limits
            if confidence_penalty > 0:
                all_limits.append(
                    f"Data completeness/confidence adjustment (-{confidence_penalty:.1f} pts)"
                )

            # Recommendation reason statement
            primary_reason = f"Strong {inf['content_niche']} niche alignment and {eng_analysis['engagement_status'].lower()}"
            if match_score >= 85.0:
                reason = f"Top match: {primary_reason} with strong audience demographic fit."
            elif match_score >= 70.0:
                reason = f"High fit: {primary_reason} offering balanced campaign ROI."
            else:
                reason = f"Viable candidate: {primary_reason} within target category."

            evaluation_details = {
                "influencer_id": inf["influencer_id"],
                "instagram_handle": handle,
                "name": inf.get("name"),
                "profile_link": f"https://www.instagram.com/{handle.replace('@', '')}/",
                "content_niche": inf.get("content_niche"),
                "followers": inf.get("followers"),
                "follower_tier": tier,
                "engagement_rate": inf.get("engagement_rate"),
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
                "data_completeness": inf.get("data_completeness", "medium"),
                "evidence_confidence_score": conf_score,
                "confidence_penalty": confidence_penalty,
                "collab_bonus": collab_bonus,
                "strengths": all_strengths[:4],
                "possible_limitations": all_limits[:3],
                "all_strengths": all_strengths,
                "all_limitations": all_limits,
                "w_dict": w_dict,
                "raw_inf": inf
            }
            candidates.append(evaluation_details)
            seen_handles.add(handle)

        # Sort descending by match_score
        candidates.sort(key=lambda x: x["match_score"], reverse=True)

        top_candidates = candidates[:top_k]

        # Attach explainability Match Autopsy
        results = []
        for rank, cand in enumerate(top_candidates, start=1):
            autopsy = generate_recommendation_explanation(
                creator=cand["raw_inf"],
                niche_score=cand["niche_score"],
                audience_score=cand["audience_score"],
                engagement_score=cand["engagement_score"],
                budget_score=cand["budget_score"],
                location_score=cand["location_score"],
                weights=cand["w_dict"],
                all_strengths=cand["all_strengths"],
                all_limitations=cand["all_limitations"],
                rank=rank,
                confidence_penalty=cand["confidence_penalty"],
                price_is_estimated=cand["price_is_estimated"],
                collab_bonus=cand["collab_bonus"]
            )

            raw_inf = cand["raw_inf"]
            results.append({
                "influencer_id": cand["influencer_id"],
                "instagram_handle": cand["instagram_handle"],
                "name": cand["name"],
                "profile_link": cand["profile_link"],
                "content_niche": cand["content_niche"],
                "followers": cand["followers"],
                "follower_tier": cand["follower_tier"],
                "engagement_rate": cand["engagement_rate"],
                "audience_information": {
                    "age_distribution": raw_inf.get("audience_age"),
                    "gender_distribution": raw_inf.get("audience_gender_distribution"),
                    "top_interests": raw_inf.get("audience_interests", []),
                    "location": raw_inf.get("audience_location"),
                },
                "match_score": cand["match_score"],
                "niche_score": cand["niche_score"],
                "audience_score": cand["audience_score"],
                "engagement_score": cand["engagement_score"],
                "budget_score": cand["budget_score"],
                "location_score": cand["location_score"],
                "estimated_collaboration_cost": cand["estimated_collaboration_cost"],
                "price_is_estimated": cand["price_is_estimated"],
                "cost_estimation_basis": cand["cost_estimation_basis"],
                "reason": cand["reason"],
                "data_completeness": cand["data_completeness"],
                "evidence_confidence_score": cand["evidence_confidence_score"],
                "strengths": cand["strengths"],
                "possible_limitations": cand["possible_limitations"],
                "match_autopsy": autopsy,
                "trust_radar": build_trust_radar(raw_inf),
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

        required_str_fields = [
            "product_name",
            "product_category",
            "product_description",
        ]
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

        valid_tiers = {"any", "all", "", "nano", "micro", "macro", "mega"}
        for tier_val in (
            profile.get("preferred_tier"),
            profile.get("preferred_influencer_type"),
            preferred_tier,
        ):
            if tier_val is not None:
                if str(tier_val).strip().lower() not in valid_tiers:
                    raise ValueError("'preferred_tier' must be one of: any, nano, micro, macro, mega.")
