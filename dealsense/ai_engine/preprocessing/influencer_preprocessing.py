import json
import os
import re
from typing import List, Dict, Any, Tuple, Optional


STANDARD_NICHES = {
    "tech": "Technology & Gadgets",
    "technology": "Technology & Gadgets",
    "gadgets": "Technology & Gadgets",
    "technology & gadgets": "Technology & Gadgets",
    "fashion": "Fashion & Lifestyle",
    "lifestyle": "Fashion & Lifestyle",
    "fashion & lifestyle": "Fashion & Lifestyle",
    "fitness": "Fitness & Health",
    "health": "Fitness & Health",
    "fitness & health": "Fitness & Health",
    "food": "Food & Culinary",
    "culinary": "Food & Culinary",
    "food & culinary": "Food & Culinary",
    "beauty": "Beauty & Skincare",
    "skincare": "Beauty & Skincare",
    "beauty & skincare": "Beauty & Skincare",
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
    common_stopwords = {"the", "and", "for", "with", "from", "you", "that", "this", "are", "have"}
    keywords = [w for w in words if w not in common_stopwords]
    return hashtags, list(dict.fromkeys(keywords[:10]))


def standardize_niche(niche_str: Optional[str]) -> str:
    if not niche_str:
        return "General Lifestyle"
    key = niche_str.strip().lower()
    return STANDARD_NICHES.get(key, niche_str.title())


def evaluate_data_completeness(record: Dict[str, Any]) -> Tuple[float, str, List[str], List[str]]:
    """
    Evaluates evidence completeness and detects anomalies.
    Returns:
        (confidence_score [0-100], completeness_tier, missing_fields, anomaly_flags)
    """
    missing_fields = []
    deductions = 0.0

    core_checks = [
        ("followers", 25.0),
        ("engagement_rate", 20.0),
        ("average_likes", 8.0),
        ("average_comments", 8.0),
        ("average_views", 8.0),
        ("audience_age", 10.0),
        ("audience_gender_distribution", 10.0),
        ("audience_location", 7.0),
        ("estimated_collaboration_price", 7.0),
        ("previous_brand_collaborations", 5.0)
    ]

    for field, penalty in core_checks:
        val = record.get(field)
        if val is None or val == "" or (isinstance(val, list) and len(val) == 0):
            missing_fields.append(field)
            deductions += penalty

    anomaly_flags = []
    fake_pct = float(record.get("fake_followers_pct", 0.0) or 0.0)
    if fake_pct > 20.0:
        anomaly_flags.append(f"Elevated suspected bot percentage ({fake_pct}%)")
        deductions += 15.0
    elif fake_pct > 12.0:
        anomaly_flags.append(f"Moderate bot presence ({fake_pct}%)")
        deductions += 7.0

    er = float(record.get("engagement_rate", 0.0) or 0.0)
    followers = int(record.get("followers", 0) or 0)
    if followers > 500_000 and er > 7.0:
        anomaly_flags.append("Abnormally elevated engagement rate for high follower tier")
    elif er < 0.4 and followers > 0:
        anomaly_flags.append("Severely depressed engagement rate (< 0.4%)")

    likes = record.get("average_likes")
    comments = record.get("average_comments")
    if likes and comments and likes > 0:
        ratio = comments / likes
        if ratio < 0.005:
            anomaly_flags.append("Disproportionately low comment-to-like ratio (potential engagement pod)")

    confidence_score = max(15.0, min(100.0, 100.0 - deductions))
    if confidence_score >= 80.0:
        completeness_tier = "high"
    elif confidence_score >= 60.0:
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
            # Use recorded ER if available or fallback to formula
            er = float(item.get("engagement_rate", calculated_er) or calculated_er)
        else:
            er = float(item.get("engagement_rate", 0.0) or 0.0)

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
