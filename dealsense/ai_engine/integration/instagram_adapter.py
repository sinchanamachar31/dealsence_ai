"""Compatibility mapping from database and synthetic creator features to AI records."""

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from backend.services.feature_adapter import (
    adapt_db_creator_features,
    explicit_boolean,
    nonnegative_number,
    stable_creator_id,
    string_items,
    valid_distribution,
)
from ai_engine.preprocessing.influencer_preprocessing import (
    canonicalize_niche,
    split_missing_fields,
)
from ai_engine.preprocessing.product_preprocessing import (
    GENERIC_PRODUCT_STOPWORDS,
)

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into",
    "is", "it", "my", "of", "on", "or", "our", "the", "to", "with", "your",
}) | GENERIC_PRODUCT_STOPWORDS

_VALID_TIERS = ("nano", "micro", "macro", "mega")


def _attr_or_key(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _safe_non_neg_int(value: Any) -> Optional[int]:
    number = nonnegative_number(value)
    return int(number) if number is not None and number.is_integer() else None


def _derive_follower_tier(followers: Optional[int], raw_tier: Any = None) -> str:
    if isinstance(raw_tier, str):
        norm = raw_tier.strip().lower()
        if norm in _VALID_TIERS:
            return norm
    if followers is None or followers <= 0:
        return "unknown"
    if followers < 10_000:
        return "nano"
    if followers < 100_000:
        return "micro"
    if followers < 1_000_000:
        return "macro"
    return "mega"


def _normalize_handle(raw_handle: Any, fallback_id: Any = None) -> str:
    handle = str(raw_handle or "").strip()
    if not handle:
        handle = f"ig_creator_{fallback_id}" if fallback_id is not None else "ig_creator"
    if not handle.startswith("@"):
        handle = f"@{handle}"
    return handle


def _tokenize_keywords(*texts: str, limit: int = 16) -> List[str]:
    seen = set()
    tokens: List[str] = []
    for text in texts:
        if not text:
            continue
        for tok in re.findall(r"[a-zA-Z0-9]+", text.lower()):
            if len(tok) < 3 or tok in _STOPWORDS or tok in seen:
                continue
            seen.add(tok)
            tokens.append(tok)
            if len(tokens) >= limit:
                return tokens
    return tokens


def _normalize_location(raw_location: Any) -> Tuple[Optional[str], Optional[Dict[str, float]]]:
    """Converts dict/list/str location fields into a canonical string and optional breakdown."""
    if raw_location is None:
        return None, None

    if isinstance(raw_location, Mapping):
        cleaned: Dict[str, float] = {}
        for k, v in raw_location.items():
            loc_name = str(k).strip()
            weight = nonnegative_number(v)
            if loc_name and weight is not None and weight > 0.0:
                cleaned[loc_name] = weight
        if not cleaned:
            keys = [str(k).strip() for k in raw_location.keys() if str(k).strip()]
            return (", ".join(keys) if keys else None), None
        ordered = sorted(cleaned.items(), key=lambda item: (-item[1], item[0]))
        loc_str = ", ".join(loc for loc, _ in ordered)
        return loc_str, {loc: round(val, 4) for loc, val in ordered}

    if isinstance(raw_location, (list, tuple, set)):
        parts = [str(p).strip() for p in raw_location if str(p).strip()]
        return (", ".join(parts) if parts else None), None

    loc_text = str(raw_location).strip()
    return (loc_text if loc_text else None), None


def _normalize_string_list(raw_items: Any) -> List[str]:
    return string_items(raw_items)


def _extract_posts(
    creator: Any,
    explicit_contents: Optional[Sequence[Any]] = None,
) -> List[Any]:
    if explicit_contents is not None:
        return list(explicit_contents)
    raw_contents = _attr_or_key(creator, "contents")
    if isinstance(raw_contents, (list, tuple)):
        return list(raw_contents)
    raw_posts = _attr_or_key(creator, "posts")
    if isinstance(raw_posts, (list, tuple)):
        return list(raw_posts)
    return []


def adapt_instagram_creator(
    creator: Any,
    contents: Optional[Sequence[Any]] = None,
    data_provenance: Optional[str] = None,
    engagement_rate_is_decimal: Optional[bool] = None,
) -> Optional[Dict[str, Any]]:
    """Expose database features under the existing Instagram AI record keys."""
    posts = _extract_posts(creator, contents)
    rate_unit = "percent" if engagement_rate_is_decimal is False else "fraction"
    typed = adapt_db_creator_features(creator, contents=posts, engagement_rate_unit=rate_unit)
    if typed is None:
        return None
    record = typed.to_ai_record()
    canonical_niche = canonicalize_niche(typed.niche) if typed.niche else ""
    post_history = [
        {key: nonnegative_number(_attr_or_key(post, key)) for key in ("likes", "comments_count", "views")}
        for post in posts
    ]
    record.update(
        external_creator_id=str(typed.creator_id),
        instagram_handle=_normalize_handle(typed.handle, fallback_id=typed.creator_id),
        name=typed.display_name,
        candidate_source="instagram_backend",
        data_source_type="SIMULATED",
        is_synthetic=False,
        canonical_niche=canonical_niche,
        follower_tier=_derive_follower_tier(typed.followers, _attr_or_key(creator, "follower_tier")),
        bio_keywords=_tokenize_keywords(typed.bio, limit=12),
        content_topics=_tokenize_keywords(typed.niche, canonical_niche, *typed.public_captions),
        recent_caption_sample=" ".join(typed.public_captions[:3]),
        audience_location_breakdown=typed.audience_location if isinstance(typed.audience_location, dict) else None,
        reported_engagement_rate=typed.engagement_rate_pct,
        engagement_metrics_source="reported_profile" if typed.engagement_rate_pct is not None else "unavailable",
        evidence_confidence_score=record["confidence_score"],
        data_completeness=record["completeness_tier"],
        missing_optional_telemetry=record["missing_optional_fields"],
        anomaly_flags=[],
        post_history=post_history,
        comment_count=typed.seeded_engagement["comments_count_total"],
        comment_count_source="seeded_sim_content" if record["average_comments"] is not None else "missing",
        comment_intent_summary={},
    )
    return record


def adapt_instagram_creators(
    creators: Sequence[Any],
    contents_by_creator_id: Optional[Mapping[Any, Sequence[Any]]] = None,
    data_provenance: Optional[str] = None,
    engagement_rate_is_decimal: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """Adapts a sequence of Instagram creator ORM objects or JSON dicts deterministically."""
    adapted: List[Dict[str, Any]] = []
    seen_handles = set()

    for creator in creators:
        creator_id = _attr_or_key(creator, "id")
        explicit_contents = (
            contents_by_creator_id.get(creator_id)
            if contents_by_creator_id is not None and creator_id is not None
            else None
        )
        record = adapt_instagram_creator(
            creator,
            contents=explicit_contents,
            data_provenance=data_provenance,
            engagement_rate_is_decimal=engagement_rate_is_decimal,
        )
        if record is None:
            continue
        handle_key = record["instagram_handle"].lower()
        id_key = str(record.get("influencer_id") or "").strip().lower()
        if handle_key in seen_handles or (id_key and f"id::{id_key}" in seen_handles):
            continue
        seen_handles.add(handle_key)
        if id_key:
            seen_handles.add(f"id::{id_key}")
        adapted.append(record)

    return adapted


def adapt_synthetic_influencer(
    record: Mapping[str, Any], *, catalog_fee_currency: Optional[str] = None,
) -> Dict[str, Any]:
    """Non-destructively normalizes a synthetic influencer record into the common creator schema."""
    raw_id = _attr_or_key(record, "influencer_id") or _attr_or_key(record, "id")
    raw_handle = _attr_or_key(record, "instagram_handle") or _attr_or_key(record, "handle")
    handle = _normalize_handle(raw_handle, fallback_id=raw_id)
    canonical_id = (
        str(raw_id).strip()
        if raw_id is not None and str(raw_id).strip()
        else f"syn_{handle.lstrip('@')}"
    )

    name = str(
        _attr_or_key(record, "name")
        or _attr_or_key(record, "display_name")
        or handle.lstrip("@")
    ).strip()
    platform = str(_attr_or_key(record, "platform") or "Instagram").strip() or "Instagram"
    niche = str(
        _attr_or_key(record, "content_niche") or _attr_or_key(record, "niche") or ""
    ).strip()
    canonical_niche = (
        canonicalize_niche(_attr_or_key(record, "canonical_niche") or niche)
        if (_attr_or_key(record, "canonical_niche") or niche)
        else ""
    )
    bio = str(_attr_or_key(record, "bio") or "").strip()

    raw_followers = _attr_or_key(record, "followers")
    if raw_followers is None:
        raw_followers = _attr_or_key(record, "follower_count")
    followers = _safe_non_neg_int(raw_followers)
    follower_tier = _derive_follower_tier(followers, _attr_or_key(record, "follower_tier"))

    avg_likes = _safe_non_neg_int(_attr_or_key(record, "average_likes"))
    avg_comments = _safe_non_neg_int(_attr_or_key(record, "average_comments"))
    avg_views = _safe_non_neg_int(_attr_or_key(record, "average_views"))
    engagement_rate = nonnegative_number(_attr_or_key(record, "engagement_rate"))
    reported_er = nonnegative_number(_attr_or_key(record, "reported_engagement_rate"))

    audience_age = valid_distribution(_attr_or_key(record, "audience_age"))
    audience_gender = valid_distribution(
        _attr_or_key(record, "audience_gender_distribution")
    )
    audience_location, audience_location_breakdown = _normalize_location(
        _attr_or_key(record, "audience_location")
    )
    collaborations = _normalize_string_list(
        _attr_or_key(record, "previous_brand_collaborations")
    )
    # Retain the curated lexical/semantic corpus. Evidence eligibility is
    # enforced separately by the feature metadata consumed by the matcher.
    audience_interests = string_items(_attr_or_key(record, "audience_interests"))
    bio_keywords = string_items(_attr_or_key(record, "bio_keywords"))
    content_topics = string_items(_attr_or_key(record, "content_topics"))

    content_text = str(_attr_or_key(record, "content_text") or "").strip()
    if not content_text:
        parts = [p for p in (niche, bio) if p]
        if audience_interests:
            parts.append(f"Audience interests: {', '.join(audience_interests)}.")
        if collaborations:
            parts.append(f"Brand collaborations: {', '.join(collaborations)}.")
        content_text = " ".join(parts).strip()

    estimated_price = nonnegative_number(_attr_or_key(record, "estimated_collaboration_price"))
    price_is_estimated = estimated_price is not None
    raw_fake_pct = nonnegative_number(_attr_or_key(record, "fake_followers_pct"))
    if raw_fake_pct is not None and raw_fake_pct > 100:
        raw_fake_pct = None

    missing_fields = [
        str(f).strip()
        for f in (_attr_or_key(record, "missing_fields") or [])
        if str(f).strip()
    ]
    available_values = {
        "followers": followers, "engagement_rate": engagement_rate,
        "average_likes": avg_likes, "average_comments": avg_comments, "average_views": avg_views,
        "audience_age": audience_age, "audience_gender_distribution": audience_gender,
        "audience_interests": audience_interests, "audience_location": audience_location,
        "fake_followers_pct": raw_fake_pct, "recommended_fee": estimated_price,
    }
    missing_fields = sorted(set(missing_fields) | {key for key, value in available_values.items()
                                                  if value is None or value == []})
    missing_core_fields, missing_optional_telemetry = split_missing_fields(missing_fields)

    raw_conf = nonnegative_number(_attr_or_key(record, "evidence_confidence_score"))
    evidence_confidence_score = round(raw_conf, 1) if raw_conf is not None and raw_conf <= 100 else None
    data_completeness = str(_attr_or_key(record, "data_completeness") or "unknown").strip() or "unknown"

    raw_post_history = _attr_or_key(record, "post_history")
    post_history = list(raw_post_history) if isinstance(raw_post_history, (list, tuple)) else []
    raw_post_count = _safe_non_neg_int(_attr_or_key(record, "post_count"))
    post_count = raw_post_count if raw_post_count is not None else len(post_history)
    raw_comment_count = _safe_non_neg_int(_attr_or_key(record, "comment_count"))

    data_source_type = "SYNTHETIC"
    data_source = "synthetic"
    data_freshness = str(_attr_or_key(record, "data_freshness") or "Unknown").strip() or "Unknown"

    normalized: Dict[str, Any] = {
        "influencer_id": canonical_id,
        "external_creator_id": None,
        "candidate_source": "synthetic_dataset",
        "data_source_type": data_source_type,
        "data_source": data_source,
        "is_synthetic": True,
        "is_demo_creator": False,
        "instagram_handle": handle,
        "name": name,
        "platform": platform,
        "content_niche": niche,
        "canonical_niche": canonical_niche,
        "bio": bio,
        "bio_keywords": bio_keywords,
        "content_topics": content_topics,
        "content_text": content_text,
        "recent_caption_sample": _attr_or_key(record, "recent_caption_sample"),
        "followers": followers,
        "follower_tier": follower_tier,
        "engagement_rate": engagement_rate,
        "reported_engagement_rate": reported_er,
        "average_likes": avg_likes,
        "average_comments": avg_comments,
        "average_views": avg_views,
        "audience_age": audience_age,
        "audience_gender_distribution": audience_gender,
        "audience_interests": audience_interests,
        "audience_location": audience_location,
        "audience_location_breakdown": audience_location_breakdown,
        "previous_brand_collaborations": collaborations,
        "estimated_collaboration_price": estimated_price,
        "price_is_estimated": price_is_estimated,
        "quoted_fee_status": "estimated" if price_is_estimated else "missing",
        "fee_currency": _attr_or_key(record, "fee_currency") or _attr_or_key(record, "currency") or catalog_fee_currency,
        "engagement_rate_unit": "percent",
        "feature_fields": {
            key: {"available": value is not None and value != [], "status": "seeded",
                  "source": "synthetic_dataset", "observed": False}
            for key, value in available_values.items()
        },
        "verified": None,
        "fake_followers_pct": raw_fake_pct,
        "evidence_confidence_score": evidence_confidence_score,
        "data_completeness": data_completeness,
        "missing_fields": missing_fields,
        "missing_core_fields": missing_core_fields,
        "missing_optional_telemetry": missing_optional_telemetry,
        "anomaly_flags": list(_attr_or_key(record, "anomaly_flags") or []),
        "data_freshness": data_freshness,
        "post_count": post_count,
        "post_history": post_history,
        "comment_count": raw_comment_count,
        "comment_count_source": "synthetic_dataset" if raw_comment_count is not None else "missing",
        "comment_intent_summary": {},
        "engagement_metrics_source": str(
            _attr_or_key(record, "engagement_metrics_source")
            or ("reported_profile" if engagement_rate is not None else "unavailable")
        ),
        "avatar_url": _attr_or_key(record, "avatar_url"),
    }
    if "influencer_performance_score" in record:
        normalized["influencer_performance_score"] = _attr_or_key(
            record, "influencer_performance_score"
        )
    return normalized


def adapt_synthetic_influencers(
    records: Sequence[Mapping[str, Any]], *, catalog_fee_currency: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Normalizes synthetic influencer dicts into DealSense AI's common schema without mutating inputs."""
    adapted: List[Dict[str, Any]] = []
    seen_handles = set()
    seen_ids = set()

    for rec in records:
        if not isinstance(rec, Mapping):
            continue
        norm = adapt_synthetic_influencer(rec, catalog_fee_currency=catalog_fee_currency)
        handle_key = str(norm.get("instagram_handle") or "").strip().lower()
        id_key = str(norm.get("influencer_id") or "").strip().lower()
        if (handle_key and handle_key in seen_handles) or (id_key and id_key in seen_ids):
            continue
        if handle_key:
            seen_handles.add(handle_key)
        if id_key:
            seen_ids.add(id_key)
        adapted.append(norm)

    return adapted


def build_combined_creator_pool(
    instagram_creators: Sequence[Any],
    synthetic_creators: Sequence[Mapping[str, Any]],
) -> Dict[str, Any]:
    """Combines Simulated Instagram and Synthetic creators into a deduplicated common-schema pool.

    Duplicate detection matches normalized `instagram_handle` or `influencer_id` only,
    preserving unrelated records (e.g. creators with identical display names). Simulated
    Instagram records take precedence on cross-source identity collisions.
    """
    raw_ig_list = list(instagram_creators or ())
    raw_syn_list = list(synthetic_creators or ())

    combined: List[Dict[str, Any]] = []
    seen_handles = set()
    seen_ids = set()
    ig_handles = set()
    ig_ids = set()

    intra_duplicates = 0
    cross_duplicates = 0
    ig_kept = 0
    syn_kept = 0

    for item in raw_ig_list:
        if isinstance(item, Mapping) and item.get("candidate_source") == "instagram_backend" and "is_synthetic" in item:
            rec = dict(item)
        else:
            rec = adapt_instagram_creator(item)
        if not rec or rec.get("is_active") is not True or rec.get("eligible") is not True:
            continue
        creator_id = stable_creator_id(rec.get("sim_creator_id"))
        if creator_id is None or rec.get("influencer_id") != f"ig_sim_{creator_id}":
            continue
        handle_key = str(rec.get("instagram_handle") or "").strip().lower()
        id_key = str(rec.get("influencer_id") or "").strip().lower()
        if (handle_key and handle_key in seen_handles) or (id_key and id_key in seen_ids):
            intra_duplicates += 1
            continue
        if handle_key:
            seen_handles.add(handle_key)
            ig_handles.add(handle_key)
        if id_key:
            seen_ids.add(id_key)
            ig_ids.add(id_key)
        combined.append(rec)
        ig_kept += 1

    for item in raw_syn_list:
        if not isinstance(item, Mapping):
            continue
        rec = adapt_synthetic_influencer(item)
        handle_key = str(rec.get("instagram_handle") or "").strip().lower()
        id_key = str(rec.get("influencer_id") or "").strip().lower()
        collides_ig = (handle_key and handle_key in ig_handles) or (id_key and id_key in ig_ids)
        collides_any = (handle_key and handle_key in seen_handles) or (id_key and id_key in seen_ids)
        if collides_ig:
            cross_duplicates += 1
            continue
        if collides_any:
            intra_duplicates += 1
            continue
        if handle_key:
            seen_handles.add(handle_key)
        if id_key:
            seen_ids.add(id_key)
        combined.append(rec)
        syn_kept += 1

    total_before_dedup = len(raw_ig_list) + len(raw_syn_list)
    duplicate_count = total_before_dedup - len(combined)

    return {
        "creators": combined,
        "total_before_dedup": total_before_dedup,
        "combined_count": len(combined),
        "raw_source_counts": {
            "simulated_instagram": len(raw_ig_list),
            "synthetic": len(raw_syn_list),
        },
        "source_counts": {
            "simulated_instagram": ig_kept,
            "synthetic": syn_kept,
        },
        "duplicate_count": duplicate_count,
        "cross_source_duplicate_count": cross_duplicates,
        "intra_source_duplicate_count": intra_duplicates,
    }
