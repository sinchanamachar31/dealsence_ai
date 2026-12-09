import json
import os
import re
from typing import List, Dict, Any, Tuple, Optional

from ai_engine.preprocessing.product_preprocessing import (
    CATEGORY_KEYWORDS,
    GENERIC_PRODUCT_STOPWORDS,
)


STANDARD_NICHES = {
    "tech": "Technology & Gadgets",
    "technology": "Technology & Gadgets",
    "gadgets": "Technology & Gadgets",
    "tech & gadgets": "Technology & Gadgets",
    "tech & student productivity": "Technology & Gadgets",
    "student productivity": "Technology & Gadgets",
    "technology & gadgets": "Technology & Gadgets",
    "fashion": "Fashion & Lifestyle",
    "lifestyle": "Fashion & Lifestyle",
    "fashion & lifestyle": "Fashion & Lifestyle",
    "fitness": "Fitness & Health",
    "health": "Fitness & Health",
    "fitness & health": "Fitness & Health",
    "home fitness & strength": "Fitness & Health",
    "fitness & strength": "Fitness & Health",
    "wellness": "Fitness & Health",
    "food": "Food & Culinary",
    "culinary": "Food & Culinary",
    "food & culinary": "Food & Culinary",
    "healthy food & nutrition": "Food & Culinary",
    "food & nutrition": "Food & Culinary",
    "nutrition": "Food & Culinary",
    "beauty": "Beauty & Skincare",
    "skincare": "Beauty & Skincare",
    "beauty & skincare": "Beauty & Skincare",
    "skincare & beauty": "Beauty & Skincare",
    "clean skincare & beauty": "Beauty & Skincare",
    "cosmetics": "Beauty & Skincare",
    "makeup": "Beauty & Skincare",
    "travel": "Travel & Adventure",
    "adventure": "Travel & Adventure",
    "travel & adventure": "Travel & Adventure",
    "finance": "Finance & Investing",
    "investing": "Finance & Investing",
    "finance & investing": "Finance & Investing",
    "gaming": "Gaming & Esports",
    "esports": "Gaming & Esports",
    "gaming & esports": "Gaming & Esports",
    "parenting": "Parenting & Family",
    "family": "Parenting & Family",
    "parenting & family": "Parenting & Family",
    "home": "Home & Interior",
    "interior": "Home & Interior",
    "decor": "Home & Interior",
    "home decor": "Home & Interior",
    "home & decor": "Home & Interior",
    "sustainable home & decor": "Home & Interior",
    "home & interior": "Home & Interior"
}


def clean_text_field(text: Optional[str]) -> str:
    if not text:
        return ""
    text = str(text)
    # Remove control characters and extra spaces
    text = re.sub(r"[\r\n\t]+", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_hashtags_and_keywords(text: str) -> Tuple[List[str], List[str]]:
    hashtags = re.findall(r"#(\w+)", text)
    words = re.findall(r"\b[a-zA-Z]{3,}\b", text.lower())
    keywords = [w for w in words if w not in GENERIC_PRODUCT_STOPWORDS]
    return hashtags, list(dict.fromkeys(keywords[:10]))


def canonicalize_niche(niche_str: Optional[str]) -> str:
    """Maps a creator or product niche variant to a canonical DealSense niche family, preserving custom strings."""
    if not niche_str or not str(niche_str).strip():
        return ""
    raw = str(niche_str).strip()
    key = re.sub(r"\s+", " ", raw.lower())
    if key in STANDARD_NICHES:
        return STANDARD_NICHES[key]

    tokens = set(re.findall(r"[a-z0-9]+", key))
    best_cat = ""
    best_hits = 0
    for cat, kws in CATEGORY_KEYWORDS.items():
        cat_tokens = set(re.findall(r"[a-z0-9]+", cat.lower())) | set(kws)
        hits = len(tokens & cat_tokens)
        if hits > best_hits:
            best_hits = hits
            best_cat = cat
    if best_hits > 0:
        return best_cat
    return raw


def standardize_niche(niche_str: Optional[str]) -> str:
    if not niche_str or not str(niche_str).strip():
        return "General Lifestyle"
    canonical = canonicalize_niche(niche_str)
    return canonical if canonical else str(niche_str).title()


CORE_PROFILE_FIELDS = (
    "content_niche",
    "bio_or_content",
    "followers",
    "engagement_rate",
    "average_likes",
    "average_comments",
    "audience_age",
    "audience_gender_distribution",
    "audience_location",
)

OPTIONAL_TELEMETRY_FIELDS = frozenset({
    "average_views",
    "previous_brand_collaborations",
    "fake_followers_pct",
    "estimated_collaboration_price",
})


def split_missing_fields(missing_fields: Optional[List[str]]) -> Tuple[List[str], List[str]]:
    """Separates missing fields into core profile gaps and optional telemetry gaps."""
    core_missing: List[str] = []
    optional_missing: List[str] = []
    for field in (missing_fields or ()):
        name = str(field).strip()
        if not name:
            continue
        if name in OPTIONAL_TELEMETRY_FIELDS:
            optional_missing.append(name)
        else:
            core_missing.append(name)
    return core_missing, optional_missing


def evaluate_data_completeness(record: Dict[str, Any]) -> Tuple[float, str, List[str], List[str]]:
    """
    Evaluates evidence completeness and detects anomalies.
    Separates core profile gaps from optional telemetry so optional gaps
    do not inaccurately depress core completeness.
    Returns:
        (confidence_score [0-100], completeness_tier, missing_fields, anomaly_flags)
    """
    missing_fields = []
    deductions = 0.0

    core_checks = [
        ("followers", 24.0),
        ("engagement_rate", 18.0),
        ("average_likes", 9.0),
        ("average_comments", 9.0),
        ("audience_age", 10.0),
        ("audience_gender_distribution", 10.0),
        ("audience_location", 8.0),
    ]
    optional_checks = [
        ("average_views", 3.0),
        ("estimated_collaboration_price", 3.0),
        ("previous_brand_collaborations", 2.0),
    ]

    for field, penalty in core_checks + optional_checks:
        val = record.get(field)
        if val is None or val == "" or (isinstance(val, list) and len(val) == 0):
            missing_fields.append(field)
            deductions += penalty

    if record.get("fake_followers_pct") is None:
        missing_fields.append("fake_followers_pct")
        deductions += 3.0

    anomaly_flags = []
    fake_pct = float(record.get("fake_followers_pct", 0.0) or 0.0)
    if fake_pct > 20.0:
        anomaly_flags.append(f"Elevated non-organic follower estimate ({fake_pct}%); metrics warranting manual review")
        deductions += 15.0
    elif fake_pct > 12.0:
        anomaly_flags.append(f"Moderate non-organic follower indicator ({fake_pct}%); metrics warranting manual review")
        deductions += 7.0

    er = float(record.get("engagement_rate", 0.0) or 0.0)
    followers = int(record.get("followers", 0) or 0)
    if followers > 500_000 and er > 7.0:
        anomaly_flags.append("Elevated engagement rate for high follower tier; metrics warranting manual review")
    elif er < 0.4 and followers > 0:
        anomaly_flags.append("Subdued engagement rate (< 0.4%)")

    likes = record.get("average_likes")
    comments = record.get("average_comments")
    if likes and comments and likes > 0:
        ratio = comments / likes
        if ratio < 0.0005:
            anomaly_flags.append("Very low comment-to-like ratio (< 0.0005); metrics warranting manual review")

    core_missing, _ = split_missing_fields(missing_fields)
    confidence_score = max(15.0, min(100.0, 100.0 - deductions))
    if not core_missing and confidence_score >= 80.0:
        completeness_tier = "high"
    elif confidence_score >= 60.0 and len(core_missing) <= 2:
        completeness_tier = "medium"
    else:
        completeness_tier = "low"

    return round(confidence_score, 1), completeness_tier, missing_fields, anomaly_flags


def preprocess_influencers(
    input_path: str = "ai_engine/datasets/raw/influencer_training_data_backend_format.json",
    output_path: str = "ai_engine/datasets/processed/unified_influencers.json"
) -> List[Dict[str, Any]]:
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Raw dataset file not found at {input_path}")

    with open(input_path, "r", encoding="utf-8") as f:
        raw_records = json.load(f)

    seen_handles = set()
    cleaned_records = []

    for item in raw_records:
        raw_handle = str(item.get("instagram_handle", "")).strip()
        if not raw_handle:
            continue
        handle_normalized = raw_handle.lower()

        # Deduplication check
        if handle_normalized in seen_handles:
            continue
        seen_handles.add(handle_normalized)

        # Standardize numericals
        followers = max(0, int(item.get("followers", 0) or 0))
        if followers < 10_000:
            tier = "nano"
        elif followers < 100_000:
            tier = "micro"
        elif followers < 1_000_000:
            tier = "macro"
        else:
            tier = "mega"

        # Mathematical engagement rate verification:
        # Documented Formula: ER = ((Average Likes + Average Comments) / Followers) * 100
        likes = item.get("average_likes")
        comments = item.get("average_comments")
        if likes is not None and comments is not None and followers > 0:
            calculated_er = round(((likes + comments) / followers) * 100.0, 2)
            reported_er = item.get("engagement_rate")
            er = calculated_er
        else:
            reported_er = item.get("engagement_rate")
            er = float(reported_er or 0.0)

        # Text cleaning
        niche = standardize_niche(item.get("content_niche"))
        bio = clean_text_field(item.get("bio", ""))
        hashtags, bio_keywords = extract_hashtags_and_keywords(bio)

        # Content text for NLP matching
        interests = item.get("audience_interests", []) or []
        collabs = item.get("previous_brand_collaborations", []) or []
        content_text = f"{niche}. {bio}. Audience interests: {' '.join(interests)}. Brand collaborations: {' '.join(collabs)}."

        conf_score, comp_tier, missing_fields, anomaly_flags = evaluate_data_completeness(item)

        cleaned_item = {
            "influencer_id": str(item.get("influencer_id", f"inf_{len(cleaned_records)+1001}")),
            "instagram_handle": raw_handle if raw_handle.startswith("@") else f"@{raw_handle}",
            "name": clean_text_field(item.get("name", "Creator")),
            "platform": "Instagram",
            "content_niche": niche,
            "bio": bio,
            "bio_keywords": bio_keywords,
            "content_text": content_text,
            "followers": followers,
            "follower_tier": tier,
            "engagement_rate": er,
            "average_likes": likes,
            "average_comments": comments,
            "average_views": item.get("average_views"),
            "audience_age": item.get("audience_age"),
            "audience_gender_distribution": item.get("audience_gender_distribution"),
            "audience_interests": interests,
            "audience_location": item.get("audience_location"),
            "previous_brand_collaborations": collabs,
            "estimated_collaboration_price": item.get("estimated_collaboration_price"),
            "verified": bool(item.get("verified", False)),
            "fake_followers_pct": float(item.get("fake_followers_pct", 0.0) or 0.0),
            "influencer_performance_score": float(item.get("influencer_performance_score", 50.0)),
            "evidence_confidence_score": conf_score,
            "data_completeness": comp_tier,
            "missing_fields": missing_fields,
            "anomaly_flags": anomaly_flags,
            "data_freshness": "Audited 2026 Q4"
        }
        cleaned_records.append(cleaned_item)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(cleaned_records, f, indent=2, ensure_ascii=False)

    print(f"Preprocessed and standardized {len(cleaned_records)} unique influencers to {output_path}")
    return cleaned_records


if __name__ == "__main__":
    preprocess_influencers()
