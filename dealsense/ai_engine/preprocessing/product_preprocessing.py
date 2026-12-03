import re
from typing import Dict, Any, List, Optional


CAMPAIGN_OBJECTIVES = {
    "awareness": "Brand Awareness",
    "brand awareness": "Brand Awareness",
    "reach": "Audience Reach",
    "traffic": "Website Traffic",
    "conversion": "Direct Conversions",
    "sales": "Sales & Conversions",
    "engagement": "Community Engagement",
    "launch": "Product Launch"
}

CATEGORY_KEYWORDS = {
    "Technology & Gadgets": ["smartwatch", "smartphone", "laptop", "gadget", "bluetooth", "earbuds", "ai", "tech", "audio", "display"],
    "Beauty & Skincare": ["serum", "skincare", "glow", "sunscreen", "moisturizer", "makeup", "cosmetics", "face", "skin", "radiance"],
    "Fashion & Lifestyle": ["streetwear", "apparel", "clothing", "dress", "ootd", "style", "accessories", "ethnic", "shoes", "fashion"],
    "Fitness & Health": ["workout", "fitness", "protein", "supplement", "gym", "wellness", "health", "exercise", "weight", "yoga"],
    "Food & Culinary": ["recipe", "food", "organic", "snack", "culinary", "kitchen", "spices", "tea", "coffee", "baking"],
    "Gaming & Esports": ["gaming", "esports", "keyboard", "mouse", "gpu", "headset", "console", "streamer", "pc", "rgb"],
    "Home & Interior": ["decor", "furniture", "interior", "lighting", "room", "home", "aesthetic", "bedding", "cushion", "planter"],
    "Travel & Adventure": ["travel", "backpack", "trip", "adventure", "luggage", "vacation", "tour", "explore", "hiking", "camera"],
    "Finance & Investing": ["finance", "investing", "stocks", "mutual funds", "crypto", "credit", "money", "budget", "tax", "banking"],
    "Parenting & Family": ["baby", "kids", "toddler", "parenting", "toys", "maternity", "infant", "diaper", "family", "learning"]
}


def clean_text(text: Optional[str]) -> str:
    if not text:
        return ""
    text = str(text).lower()
    text = re.sub(r"[^a-zA-Z0-9\s]", " ", text)
    tokens = [t.strip() for t in text.split() if len(t.strip()) > 2]
    return " ".join(tokens)


def extract_product_keywords(text: str, top_k: int = 8) -> List[str]:
    cleaned = clean_text(text)
    words = cleaned.split()
    stopwords = {
        "with", "from", "that", "this", "have", "were", "been", "some", "more", "very",
        "best", "great", "designed", "features", "offering", "sleek", "perfect", "suitable"
    }
    freq: Dict[str, int] = {}
    for w in words:
        if w not in stopwords:
            freq[w] = freq.get(w, 0) + 1
    sorted_words = sorted(freq.items(), key=lambda x: x[1], reverse=True)
    return [w[0] for w in sorted_words[:top_k]]


def infer_niche_from_text(text: str) -> str:
    cleaned = clean_text(text)
    words = set(cleaned.split())
    best_category = "General Lifestyle"
    best_match_count = 0

    for category, kws in CATEGORY_KEYWORDS.items():
        matches = len(words & set(kws))
        if matches > best_match_count:
            best_match_count = matches
            best_category = category

    return best_category


def preprocess_product_input(raw_input: Dict[str, Any]) -> Dict[str, Any]:
    name = str(raw_input.get("product_name", "")).strip()
    brand = str(raw_input.get("brand_name", "")).strip()
    raw_desc = str(raw_input.get("product_description", "")).strip()
    raw_category = str(raw_input.get("product_category", "")).strip()
    
    combined_desc = f"{name} {raw_category} {raw_desc}"
    inferred_category = raw_category if raw_category else infer_niche_from_text(combined_desc)
    
    keywords = extract_product_keywords(combined_desc, top_k=10)
    raw_interests = raw_input.get("target_customer_interests", []) or []
    target_interests = list(dict.fromkeys(raw_interests + keywords[:5]))

    # Budget validation
    raw_budget = raw_input.get("marketing_budget")
    try:
        budget = float(raw_budget) if raw_budget is not None else 50000.0
    except (ValueError, TypeError):
        budget = 50000.0

    # Campaign objective (supports both campaign_objective and campaign_goal keys, including canonical values)
    raw_obj_str = str(
        raw_input.get("campaign_objective")
        or raw_input.get("campaign_goal")
        or "Brand Awareness"
    ).strip()
    canonical_map = {v.lower(): v for v in CAMPAIGN_OBJECTIVES.values()}
    raw_obj_low = raw_obj_str.lower()
    objective = (
        CAMPAIGN_OBJECTIVES.get(raw_obj_low)
        or canonical_map.get(raw_obj_low)
        or (raw_obj_str if raw_obj_str else "Brand Awareness")
    )

    # Target demographics
    age_group = str(raw_input.get("target_customer_age", "18-34")).strip()
    gender = str(raw_input.get("target_customer_gender", "all")).strip().lower()
    location = str(raw_input.get("target_location", "India")).strip()
    pref_tier = str(raw_input.get("preferred_influencer_type", "any")).strip().lower()

    return {
        "product_name": name,
        "brand_name": brand,
        "product_category": inferred_category,
        "product_description": raw_desc,
        "extracted_keywords": keywords,
        "target_customer_interests": target_interests,
        "target_customer_age": age_group,
        "target_customer_gender": gender,
        "target_location": location,
        "marketing_budget": budget,
        "campaign_objective": objective,
        "preferred_influencer_type": pref_tier,
        "cleaned_search_text": clean_text(f"{inferred_category} {name} {brand} {raw_desc} {' '.join(target_interests)}")
    }
