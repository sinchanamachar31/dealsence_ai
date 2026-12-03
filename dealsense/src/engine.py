import json
import os
from typing import List, Dict, Any, Optional

from src.nlp_matcher import NLPMatcher
from src.engagement import analyze_engagement_quality
from src.audience import (
    compute_audience_compatibility,
    compute_budget_compatibility,
    compute_location_compatibility
)
from src.autopsy import generate_match_autopsy
from src.trust_radar import evaluate_trust_radar
from src.schemas import (
    ProductInput,
    RecommendationWeights,
    InfluencerRecommendation,
    AudienceInfo,
    MatchAutopsy,
    TrustRadar
)


class RecommendationEngine:
    def __init__(
        self,
        dataset_path: str = "data/processed/unified_influencers.json",
        nlp_model_path: str = "models/artifacts/nlp_vectorizer.joblib"
    ):
        self.dataset_path = dataset_path
        self.nlp_model_path = nlp_model_path
        self.influencers: List[Dict[str, Any]] = []
        self.nlp_matcher = NLPMatcher(model_path=nlp_model_path)
        self.load_data()

    def load_data(self) -> None:
        if os.path.exists(self.dataset_path):
            with open(self.dataset_path, "r", encoding="utf-8") as f:
                self.influencers = json.load(f)
            print(f"Loaded {len(self.influencers)} influencers into RecommendationEngine")
            self.nlp_matcher.fit(self.influencers)
        else:
            print(f"Warning: {self.dataset_path} not found. Engine awaiting dataset initialization.")

    def reload(self) -> None:
        self.load_data()

    def recommend(
        self,
        product: ProductInput,
        weights: Optional[RecommendationWeights] = None,
        top_k: int = 10,
        filter_budget: bool = False,
        min_confidence: Optional[float] = None
    ) -> List[InfluencerRecommendation]:
        if not self.influencers:
            self.load_data()
            if not self.influencers:
                return []

        w_dict = {
            "niche_weight": weights.niche_weight if weights else 0.30,
            "audience_weight": weights.audience_weight if weights else 0.25,
            "engagement_weight": weights.engagement_weight if weights else 0.20,
            "budget_weight": weights.budget_weight if weights else 0.15,
            "location_weight": weights.location_weight if weights else 0.10
        }

        # Normalize weights so they sum to 1.0
        total_w = sum(w_dict.values())
        if total_w > 0:
            w_dict = {k: v / total_w for k, v in w_dict.items()}

        prod_dict = product.model_dump()
        preferred_tier = (product.preferred_influencer_type or "any").lower().strip()

        # Step 1: Precompute NLP content and niche similarity
        niche_scores = self.nlp_matcher.compute_similarity(prod_dict, self.influencers)

        candidate_evaluations = []

        for inf in self.influencers:
            inf_id = inf["influencer_id"]
            tier = inf.get("follower_tier", "micro")

            # Follower tier filtering if specified
            if preferred_tier not in ["any", "all", ""] and tier != preferred_tier:
                continue

            # Minimum evidence confidence filtering if specified
            conf_score = inf.get("evidence_confidence_score", 70.0)
            if min_confidence is not None and conf_score < min_confidence:
                continue

            # 1. Niche Score (30%)
            niche_score = niche_scores.get(inf_id, 40.0)

            # 2. Audience Score (25%)
            aud_score, aud_strengths, aud_limitations = compute_audience_compatibility(prod_dict, inf)

            # 3. Engagement Score (20%)
            eng_score, eng_status, eng_strengths, eng_limitations = analyze_engagement_quality(inf)

            # 4. Budget Score (15%)
            bud_score, est_price, est_basis, bud_strengths, bud_limitations = compute_budget_compatibility(prod_dict, inf)

            # Hard budget filter if requested
            if filter_budget and product.marketing_budget and est_price:
                if est_price > (product.marketing_budget * 1.25):
                    continue

            # 5. Location Score (10%)
            loc_score, loc_strengths, loc_limitations = compute_location_compatibility(prod_dict, inf)

            # 6. Historical Brand Collaboration Pattern Bonus
            collab_bonus = 0.0
            past_brands = inf.get("previous_brand_collaborations", [])
            brand_overlap = []
            for b in past_brands:
                if b.lower() in product.brand_name.lower() or product.brand_name.lower() in b.lower():
                    collab_bonus += 5.0
                    brand_overlap.append(b)
            if past_brands:
                collab_note = f"Proven track record with {len(past_brands)} brand campaigns ({', '.join(past_brands[:2])})"
            else:
                collab_note = "No recorded prior commercial brand campaigns"

            # Composite Weighted Match Percentage
            raw_match = (
                (niche_score * w_dict["niche_weight"]) +
                (aud_score * w_dict["audience_weight"]) +
                (eng_score * w_dict["engagement_weight"]) +
                (bud_score * w_dict["budget_weight"]) +
                (loc_score * w_dict["location_weight"])
            ) + collab_bonus

            match_percentage = round(min(99.0, max(15.0, raw_match)), 2)

            all_strengths = aud_strengths + eng_strengths + bud_strengths + loc_strengths
            if brand_overlap:
                all_strengths.append(f"Direct campaign experience with brand ecosystem ({', '.join(brand_overlap)})")
            elif past_brands:
                all_strengths.append(collab_note)

            all_limitations = aud_limitations + eng_limitations + bud_limitations + loc_limitations

            # Match Autopsy
            autopsy_data = generate_match_autopsy(
                niche_score=niche_score,
                audience_score=aud_score,
                engagement_score=eng_score,
                budget_score=bud_score,
                location_score=loc_score,
                weights=w_dict,
                all_strengths=all_strengths,
                all_limitations=all_limitations
            )

            # Trust Radar
            radar_data = evaluate_trust_radar(inf)

            # Dynamic synthesis for "Why this influencer is recommended"
            top_reason = f"Ranked #{len(candidate_evaluations)+1} due to {autopsy_data['primary_drivers'][0]} with {eng_status.lower()}."
            if match_percentage >= 85.0:
                why_rec = f"Top-tier recommendation: {top_reason} Matches '{product.product_category}' product demands."
            elif match_percentage >= 70.0:
                why_rec = f"Strong candidate: {top_reason} Good potential return on marketing budget."
            else:
                why_rec = f"Viable alternative: {top_reason} Provides targeted category reach."

            # Profile link formatting
            handle_clean = inf["instagram_handle"].replace("@", "").strip()
            profile_link = f"https://www.instagram.com/{handle_clean}/"

            audience_info = AudienceInfo(
                age_distribution=inf.get("audience_age"),
                gender_distribution=inf.get("audience_gender_distribution"),
                top_interests=inf.get("audience_interests", []),
                location=inf.get("audience_location")
            )

            rec_obj = InfluencerRecommendation(
                influencer_id=inf_id,
                instagram_handle=inf["instagram_handle"],
                name=inf["name"],
                profile_link=profile_link,
                followers=inf["followers"],
                follower_tier=tier,
                engagement_rate=inf["engagement_rate"],
                content_niche=inf["content_niche"],
                audience_information=audience_info,
                match_percentage=match_percentage,
                estimated_collaboration_cost=est_price,
                cost_estimation_basis=est_basis,
                why_recommended=why_rec,
                strengths=all_strengths[:4],
                possible_limitations=all_limitations[:3],
                match_autopsy=MatchAutopsy(**autopsy_data),
                trust_radar=TrustRadar(**radar_data)
            )

            candidate_evaluations.append(rec_obj)

        # Sort strictly from best to lowest match
        candidate_evaluations.sort(key=lambda x: x.match_percentage, reverse=True)

        return candidate_evaluations[:top_k]
