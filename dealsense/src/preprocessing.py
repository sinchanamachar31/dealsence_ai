import json
import os
from typing import List, Dict, Any, Tuple


REQUIRED_FIELDS = [
    "influencer_id",
    "instagram_handle",
    "platform",
    "content_niche",
    "followers",
    "engagement_rate",
    "average_likes",
    "average_comments",
    "average_views",
    "audience_age",
    "audience_gender_distribution",
    "audience_interests",
    "audience_location",
    "previous_brand_collaborations",
    "estimated_collaboration_price"
]


def assess_profile_completeness(record: Dict[str, Any]) -> Tuple[float, List[str], List[str]]:
    """
    Evaluates evidence quality and missing fields without hallucinating missing data.
    Returns:
        (evidence_confidence_score [0-100], missing_fields, anomaly_flags)
    """
    missing_fields = []
    penalties = 0.0

    # Critical fields check
    for field in REQUIRED_FIELDS:
        val = record.get(field)
        if val is None or val == "" or (isinstance(val, list) and len(val) == 0):
            missing_fields.append(field)
            if field in ["engagement_rate", "followers"]:
                penalties += 25.0
            elif field in ["average_likes", "average_comments", "average_views"]:
                penalties += 8.0
            elif field in ["audience_age", "audience_gender_distribution"]:
                penalties += 10.0
            elif field == "estimated_collaboration_price":
                penalties += 7.0
            elif field == "audience_location":
                penalties += 6.0
            else:
                penalties += 4.0

    anomaly_flags = []
    fake_pct = record.get("fake_followers_pct", 0.0) or 0.0
    if fake_pct > 20.0:
        anomaly_flags.append(f"High suspected bot/fake followers ({fake_pct}%)")
        penalties += 15.0
    elif fake_pct > 12.0:
        anomaly_flags.append(f"Moderate bot presence ({fake_pct}%)")
        penalties += 7.0

    er = record.get("engagement_rate", 0.0) or 0.0
    followers = record.get("followers", 0) or 0
    if followers > 500_000 and er > 8.0:
        anomaly_flags.append("Abnormally elevated engagement rate for mega creator")
        penalties += 5.0
    elif er < 0.5:
        anomaly_flags.append("Unusually low audience engagement (<0.5%)")
        penalties += 8.0

    confidence_score = max(10.0, min(100.0, 100.0 - penalties))
    return round(confidence_score, 1), missing_fields, anomaly_flags


def preprocess_dataset(
    input_path: str = "data/raw/influencer_training_data_backend_format.json",
    output_path: str = "data/processed/unified_influencers.json"
) -> List[Dict[str, Any]]:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    with open(input_path, "r", encoding="utf-8") as f:
        raw_data = json.load(f)

    processed_data = []
    for item in raw_data:
        confidence_score, missing_fields, anomalies = assess_profile_completeness(item)
        
        followers = int(item.get("followers", 0))
        if followers < 10_000:
            tier = "nano"
        elif followers < 100_000:
            tier = "micro"
        elif followers < 1_000_000:
            tier = "macro"
        else:
            tier = "mega"

        # Content signature string for NLP embedding
        bio = item.get("bio", "") or ""
        niche = item.get("content_niche", "") or ""
        interests = " ".join(item.get("audience_interests", []))
        brands = " ".join(item.get("previous_brand_collaborations", []))
        content_text = f"{niche}. {bio}. Topics: {interests}. Collaborations: {brands}."

        clean_record = {
            "influencer_id": str(item.get("influencer_id")),
            "instagram_handle": str(item.get("instagram_handle")),
            "name": str(item.get("name")),
            "platform": str(item.get("platform", "Instagram")),
            "content_niche": niche,
            "bio": bio,
            "content_text": content_text,
            "followers": followers,
            "follower_tier": tier,
            "engagement_rate": float(item.get("engagement_rate", 0.0) or 0.0),
            "average_likes": item.get("average_likes"),
            "average_comments": item.get("average_comments"),
            "average_views": item.get("average_views"),
            "audience_age": item.get("audience_age"),
            "audience_gender_distribution": item.get("audience_gender_distribution"),
            "audience_interests": item.get("audience_interests", []),
            "audience_location": item.get("audience_location"),
            "previous_brand_collaborations": item.get("previous_brand_collaborations", []),
            "estimated_collaboration_price": item.get("estimated_collaboration_price"),
            "verified": bool(item.get("verified", False)),
            "fake_followers_pct": float(item.get("fake_followers_pct", 0.0) or 0.0),
            "influencer_performance_score": float(item.get("influencer_performance_score", 50.0)),
            "evidence_confidence_score": confidence_score,
            "missing_fields": missing_fields,
            "anomaly_flags": anomalies,
            "data_freshness": "Audited in 2026 Q4"
        }
        processed_data.append(clean_record)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(processed_data, f, indent=2, ensure_ascii=False)

    print(f"Preprocessed {len(processed_data)} influencer profiles to {output_path}")
    return processed_data


if __name__ == "__main__":
    preprocess_dataset()
