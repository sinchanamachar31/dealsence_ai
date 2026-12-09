from typing import Dict, Any, List, Tuple
from ai_engine.preprocessing.influencer_preprocessing import canonicalize_niche
from ai_engine.preprocessing.product_preprocessing import preprocess_product_input


NICHE_TAXONOMY_MAP = {
    "Technology & Gadgets": ["Technology & Gadgets", "Gaming & Esports"],
    "Beauty & Skincare": ["Beauty & Skincare", "Fashion & Lifestyle"],
    "Fashion & Lifestyle": ["Fashion & Lifestyle", "Beauty & Skincare", "Travel & Adventure"],
    "Fitness & Health": ["Fitness & Health", "Food & Culinary"],
    "Food & Culinary": ["Food & Culinary", "Home & Interior"],
    "Gaming & Esports": ["Gaming & Esports", "Technology & Gadgets"],
    "Home & Interior": ["Home & Interior", "Food & Culinary", "Parenting & Family"],
    "Travel & Adventure": ["Travel & Adventure", "Fashion & Lifestyle"],
    "Finance & Investing": ["Finance & Investing", "Technology & Gadgets"],
    "Parenting & Family": ["Parenting & Family", "Home & Interior", "Food & Culinary"]
}


def recommend_tier_for_budget(budget: float) -> Tuple[str, str]:
    """Maps a positive INR campaign budget to the recommended creator tier and rationale."""
    if budget < 20_000:
        return "nano", "Budget (< ₹20,000) is optimal for high-engagement Nano influencers."
    if budget < 80_000:
        return "micro", "Budget (₹20,000 - ₹80,000) achieves best conversion ROI with Micro influencers."
    if budget < 350_000:
        return "macro", "Budget (₹80,000 - ₹3,50,000) allows category-wide brand authority with Macro creators."
    return "mega", "Enterprise budget (> ₹3,50,000) suited for mass reach Mega celebrity creators."


def analyze_product_requirements(raw_input: Dict[str, Any]) -> Dict[str, Any]:
    """
    Performs NLP intelligence extraction on product and campaign specifications.
    """
    preprocessed = preprocess_product_input(raw_input)
    
    category = preprocessed["product_category"]
    budget = preprocessed["marketing_budget"]
    objective = preprocessed["campaign_objective"]
    keywords = preprocessed["extracted_keywords"]
    target_interests = preprocessed["target_customer_interests"]

    # Recommended niches (primary + secondary)
    canonical_category = canonicalize_niche(category) or category
    primary_niche = canonical_category
    secondary_niches = NICHE_TAXONOMY_MAP.get(canonical_category, ["General Lifestyle"])

    # Determine recommended tier based on budget and objective
    recommended_tier, tier_reason = recommend_tier_for_budget(budget)

    # Campaign focus adjustments
    if objective in ["Sales & Conversions", "Direct Conversions"]:
        strategic_recommendation = f"For direct sales, prioritize Micro/Nano creators with verified high engagement (>3.5%) in {primary_niche}."
    elif objective in ["Brand Awareness", "Audience Reach"]:
        strategic_recommendation = f"For broad visibility, allocate budget across a mix of Micro and Macro creators in {primary_niche}."
    else:
        strategic_recommendation = f"Drive targeted category interest by focusing on authentic creator reviews in {primary_niche}."

    content_topics = [
        f"Product review and unboxing of {preprocessed['product_name']}",
        f"How to use {preprocessed['product_name']} for {category.lower()} enthusiasts",
        f"Comparison: Why {preprocessed['brand_name']} stands out in {category.lower()}",
        f"Exclusive discount code / deal showcase for audience followers"
    ]

    return {
        "product_name": preprocessed["product_name"],
        "brand_name": preprocessed["brand_name"],
        "product_category": category,
        "extracted_keywords": keywords,
        "primary_influencer_niche": primary_niche,
        "related_niches": secondary_niches,
        "target_audience_interests": target_interests,
        "target_demographics": {
            "age_group": preprocessed["target_customer_age"],
            "gender": preprocessed["target_customer_gender"],
            "location": preprocessed["target_location"]
        },
        "campaign_objective": objective,
        "marketing_budget": budget,
        "recommended_influencer_tier": recommended_tier,
        "tier_selection_rationale": tier_reason,
        "strategic_recommendation": strategic_recommendation,
        "suggested_content_topics": content_topics,
        "cleaned_search_text": preprocessed["cleaned_search_text"]
    }
