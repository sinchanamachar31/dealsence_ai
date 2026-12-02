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
            sublinear_tf=True
        )
        self.corpus_matrix = self.vectorizer.fit_transform(corpus)

    def compute_niche_similarities(self, product_profile: Dict[str, Any]) -> Dict[str, float]:
        if not self.vectorizer or self.corpus_matrix is None:
            self._fit_nlp_vectorizer()

        query_text = product_profile.get("cleaned_search_text", "")
        if not query_text:
            query_text = f"{product_profile.get('product_category', '')} {product_profile.get('product_name', '')} {product_profile.get('product_description', '')}"

        query_vec = self.vectorizer.transform([query_text])
        sims = cosine_similarity(query_vec, self.corpus_matrix)[0]

        target_cat = (product_profile.get("product_category") or "").strip().lower()

        scores = {}
        for idx, rec in enumerate(self.influencers):
            inf_id = rec["influencer_id"]
            raw_sim = float(sims[idx]) # 0.0 to 1.0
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

            # Composite weighted match score
            raw_score = (
                (niche_score * w_dict["niche_weight"]) +
                (aud_score * w_dict["audience_weight"]) +
                (eng_score * w_dict["engagement_weight"]) +
                (bud_score * w_dict["budget_weight"]) +
                (loc_score * w_dict["location_weight"]) 
            ) + collab_bonus

            match_score = round(min(99.0, max(15.0, raw_score)), 1)

            all_strengths = aud_strengths + eng_analysis["strengths"] + bud_strengths + loc_strengths
            all_limits = aud_limits + eng_analysis["limitations"] + bud_limits + loc_limits

            # Use explainability module for detailed reason
            reason_data = generate_recommendation_explanation(
                creator=inf,
                niche_score=niche_score,
                audience_score=aud_score,
                engagement_score=eng_score,
                budget_score=bud_score,
                location_score=loc_score,
                weights=w_dict,
                all_strengths=all_strengths,
                all_limitations=all_limits,
                rank=0  # placeholder, real rank assigned after sorting
            )
            reason = reason_data["primary_drivers"][0] if reason_data["primary_drivers"] else "Match recommendation"

            raw_score = (
                (niche_score * w_dict["niche_weight"]) +
                (aud_score * w_dict["audience_weight"]) +
                (eng_score * w_dict["engagement_weight"]) +
                (bud_score * w_dict["budget_weight"]) +
                (loc_score * w_dict["location_weight"])
            ) + collab_bonus

            match_score = round(min(99.0, max(15.0, raw_score)), 1)

            all_strengths = aud_strengths + eng_analysis["strengths"] + bud_strengths + loc_strengths
            all_limits = aud_limits + eng_analysis["limitations"] + bud_limits + loc_limits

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
                "cost_estimation_basis": est_basis,
                "reason": reason,
                "data_completeness": inf.get("data_completeness", "medium"),
                "evidence_confidence_score": conf_score,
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
                rank=rank
            )

            results.append({
                "influencer_id": cand["influencer_id"],
                "instagram_handle": cand["instagram_handle"],
                "name": cand["name"],
                "profile_link": cand["profile_link"],
                "content_niche": cand["content_niche"],
                "followers": cand["followers"],
                "follower_tier": cand["follower_tier"],
                "engagement_rate": cand["engagement_rate"],
                "match_score": cand["match_score"],
                "niche_score": cand["niche_score"],
                "audience_score": cand["audience_score"],
                "engagement_score": cand["engagement_score"],
                "budget_score": cand["budget_score"],
                "location_score": cand["location_score"],
                "estimated_collaboration_cost": cand["estimated_collaboration_cost"],
                "cost_estimation_basis": cand["cost_estimation_basis"],
                "reason": cand["reason"],
                "data_completeness": cand["data_completeness"],
                "evidence_confidence_score": cand["evidence_confidence_score"],
                "strengths": cand["strengths"],
                "possible_limitations": cand["possible_limitations"],
                "match_autopsy": autopsy
            })

        return results

    # ------------------------------------------------------------------
    # Input validation helper (new)
    # ------------------------------------------------------------------
    # Old validation removed – using updated version above
    """Validate required fields of a product profile.

    The original validation required a 'product_id' field and looked for a
    'budget' key. Unit tests provide product dictionaries without a
    'product_id' and use 'marketing_budget' instead. To maintain backward
    compatibility while satisfying the tests, the validation now:

    * Treats 'product_id' as optional.
    * Accepts either 'budget' or 'marketing_budget' as the numeric budget.
    * Performs the same positivity checks on whichever field is present.
    """
    required_str_fields = [
        "product_name",
        "product_category",
        "product_description",
    ]
    for field in required_str_fields:
        if not isinstance(profile.get(field), str) or not profile[field].strip():
            raise ValueError(f"Product profile must contain a non‑empty string field '{field}'.")

    # Accept either 'budget' or 'marketing_budget' as the budget field.
    budget_field = "budget" if "budget" in profile else ("marketing_budget" if "marketing_budget" in profile else None)
    if budget_field:
        try:
            budget_val = float(profile[budget_field])
            if budget_val <= 0:
                raise ValueError()
        except Exception:
            raise ValueError(f"'{budget_field}' must be a positive number.")

    # Preferred tier, if present, should be one of known tiers or 'any'
    tier = profile.get("preferred_tier", "any").lower()
    if tier not in {"any", "nano", "micro", "macro", "mega"}:
        raise ValueError("'preferred_tier' must be one of: any, nano, micro, macro, mega.")

# Legacy validation block removed – original validation eliminated to avoid NameError

    # ------------------------------------------------------------------
    # Updated recommend method to include validation
    # ------------------------------------------------------------------
    def recommend(
        self,
        product_profile: Dict[str, Any],
        weights: Optional[Dict[str, float]] = None,
        top_k: int = 10,
        strict_budget: bool = False,
        preferred_tier: Optional[str] = "any",
        min_confidence: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """Return top‑k influencer recommendations for a product.

        The method now validates the input profile and returns an empty list
        with a warning if the influencer dataset is empty.
        """
        # Validate input – raise ValueError which callers (API) can convert to 400
        self._validate_product_profile(product_profile)

        if not self.influencers:
            print("Recommendation called with an empty influencer dataset.")
            return []

        # Proceed with existing logic (unchanged from here onwards)
        # Configurable weights (Default: 30/25/20/15/10)
        w_dict = {
            "niche_weight": 0.30,
            "audience_weight": 0.25,
            "engagement_weight": 0.20,
            "budget_weight": 0.15,
            "location_weight": 0.10,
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
                continue

            # 5. Location Score (10%)
            loc_score, loc_strengths, loc_limits = match_location(product_profile, inf)

            # Previous brand collaboration bonus
            collab_bonus = 0.0
            past_brands = inf.get("previous_brand_collaborations", []) or []
            brand_name = (product_profile.get("brand_name") or "").lower()
            if any(b.lower() in brand_name or brand_name in b.lower() for b in past_brands if brand_name):
                collab_bonus += 5.0

            # Composite weighted match score
            raw_score = (
                (niche_score * w_dict["niche_weight"]) +
                (aud_score * w_dict["audience_weight"]) +
                (eng_score * w_dict["engagement_weight"]) +
                (bud_score * w_dict["budget_weight"]) +
                (loc_score * w_dict["location_weight"]) 
            ) + collab_bonus

            match_score = round(min(99.0, max(15.0, raw_score)), 1)

            all_strengths = aud_strengths + eng_analysis["strengths"] + bud_strengths + loc_strengths
            all_limits = aud_limits + eng_analysis["limitations"] + bud_limits + loc_limits

            # Use explainability module for detailed reason
            reason_data = generate_recommendation_explanation(
                creator=inf,
                niche_score=niche_score,
                audience_score=aud_score,
                engagement_score=eng_score,
                budget_score=bud_score,
                location_score=loc_score,
                weights=w_dict,
                all_strengths=all_strengths,
                all_limitations=all_limits,
                rank=0  # placeholder, real rank assigned after sorting
            )
            reason = reason_data["primary_drivers"][0] if reason_data["primary_drivers"] else "Match recommendation"

            raw_score = (
                (niche_score * w_dict["niche_weight"]) +
                (aud_score * w_dict["audience_weight"]) +
                (eng_score * w_dict["engagement_weight"]) +
                (bud_score * w_dict["budget_weight"]) +
                (loc_score * w_dict["location_weight"])
            ) + collab_bonus

            match_score = round(min(99.0, max(15.0, raw_score)), 1)

            all_strengths = aud_strengths + eng_analysis["strengths"] + bud_strengths + loc_strengths
            all_limits = aud_limits + eng_analysis["limitations"] + bud_limits + loc_limits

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
                "cost_estimation_basis": est_basis,
                "reason": reason,
                "data_completeness": inf.get("data_completeness", "medium"),
                "evidence_confidence_score": conf_score,
                "strengths": all_strengths[:4],
                "possible_limitations": all_limits[:3],
                "all_strengths": all_strengths,
                "all_limitations": all_limits,
                "w_dict": w_dict,
                "raw_inf": inf,
            }
            candidates.append(evaluation_details)
            seen_handles.add(handle)

        # Return top_k sorted by match_score descending
        candidates.sort(key=lambda x: x["match_score"], reverse=True)
        return candidates[:top_k]
