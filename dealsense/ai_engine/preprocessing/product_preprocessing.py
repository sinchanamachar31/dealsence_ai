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
    "Technology & Gadgets": ["smartwatch", "smartphone", "laptop", "gadget", "bluetooth", "earbuds", "ai", "tech", "audio", "display", "keyboard", "desk", "lamp"],
    "Beauty & Skincare": ["serum", "serums", "skincare", "glow", "sunscreen", "moisturizer", "moisturizers", "cleanser", "cleansers", "hydration", "hydrating", "barrier", "facial", "niacinamide", "ceramide", "toner", "makeup", "cosmetics", "face", "skin", "radiance"],
    "Fashion & Lifestyle": ["streetwear", "apparel", "clothing", "dress", "ootd", "style", "accessories", "ethnic", "shoes", "fashion"],
    "Fitness & Health": ["workout", "workouts", "fitness", "protein", "supplement", "gym", "wellness", "health", "exercise", "weight", "yoga", "strength", "mobility"],
    "Food & Culinary": ["recipe", "recipes", "food", "organic", "snack", "culinary", "kitchen", "spices", "tea", "coffee", "baking", "nutrition", "millet", "meal"],
    "Gaming & Esports": ["gaming", "esports", "keyboard", "mouse", "gpu", "headset", "console", "streamer", "pc", "rgb"],
    "Home & Interior": ["decor", "furniture", "interior", "lighting", "room", "home", "aesthetic", "bedding", "cushion", "planter", "sustainable", "eco"],
    "Travel & Adventure": ["travel", "backpack", "trip", "adventure", "luggage", "vacation", "tour", "explore", "hiking", "camera"],
    "Finance & Investing": ["finance", "investing", "stocks", "mutual funds", "crypto", "credit", "money", "budget", "tax", "banking"],
    "Parenting & Family": ["baby", "kids", "toddler", "parenting", "toys", "maternity", "infant", "diaper", "family", "learning"]
}

GENERIC_PRODUCT_STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "that", "this", "these", "those", "have",
    "has", "had", "were", "was", "are", "been", "being", "some", "more", "most",
    "very", "also", "only", "just", "into", "onto", "over", "under", "such",
    "than", "then", "them", "they", "their", "there", "here", "when", "where",
    "which", "while", "who", "whom", "whose", "will", "would", "could", "should",
    "about", "above", "after", "before", "between", "through", "during", "without",
    "within", "using", "used", "use", "uses", "you", "your", "yours", "our",
    "ours", "its", "her", "his", "she", "him", "not", "but", "can", "all", "any",
    "each", "every", "other", "another", "both", "few", "many", "much", "own",
    "same", "way",
    "best", "great", "good", "better", "high", "quality", "designed", "design",
    "features", "feature", "offering", "offers", "offer", "sleek", "perfect",
    "suitable", "ideal", "looking", "need", "needs", "want", "made", "make",
    "makes", "new", "top", "product", "products", "item", "items", "brand",
    "brands", "women", "woman", "men", "man", "people", "users", "user",
    "customers", "customer", "buyers", "anyone", "everyone", "daily", "everyday",
    "day", "days", "line", "range", "pack", "packs", "set", "kit",
})


def normalize_interest_tag(tag: Any) -> str:
    """Normalizes underscore/hyphenated interest or category tags into clean spaced text."""
    return re.sub(r"[\s_-]+", " ", str(tag or "").strip()).strip()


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
    freq: Dict[str, int] = {}
    for w in words:
        if w not in GENERIC_PRODUCT_STOPWORDS:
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
    raw_interests = [
        norm for item in (raw_input.get("target_customer_interests", []) or [])
        for norm in (normalize_interest_tag(item),)
        if norm and norm.lower() not in GENERIC_PRODUCT_STOPWORDS
    ]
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
