"""Adapter normalizing teammate Instagram backend creator records for DealSense AI.

Converts SQLAlchemy ORM objects (`SimCreator`, `SimContent`, `SimComment`) or
serialized `/api/sim/creators` JSON payloads into the canonical DealSense AI
influencer dictionary expected by `SmartMatchingEngine`, `FraudDetector`,
`TrustRadar`, and `AudienceMatcher`.

Key guarantees:
- Non-destructive & deterministic: never invents missing demographics, fake
  follower percentages, or brand collaborations.
- Handles unit mismatches cleanly:
  * Decimal engagement rates (e.g. `0.052`) -> percentage (`5.2`).
  * Percentage-point demographics (e.g. `{"18-24": 35, ...}`) -> unit proportions
    summing to `1.0`.
  * Dict `audience_location` (`{"India": 80, "USA": 10}`) -> comma-separated
    location string (`"India, USA"`) + `audience_location_breakdown`.
- Never fabricates verified collaboration prices (`price_is_estimated = True`
  when price is unavailable).
"""

from collections import Counter
import math
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ai_engine.intelligence.engagement_analyzer import calculate_engagement_rate
from ai_engine.preprocessing.influencer_preprocessing import (
    canonicalize_niche,
    split_missing_fields,
)
from ai_engine.preprocessing.product_preprocessing import (
    GENERIC_PRODUCT_STOPWORDS,
    normalize_interest_tag,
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


def _safe_non_neg_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num < 0.0:
        return None
    return num


def _safe_non_neg_int(val: Any) -> Optional[int]:
    num = _safe_non_neg_float(val)
    if num is None:
        return None
    return int(round(num))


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


def _normalize_distribution(raw_dist: Any) -> Optional[Dict[str, float]]:
    """Normalizes age/gender distributions into `{bucket: unit_proportion}` or `None`."""
    if not isinstance(raw_dist, Mapping) or not raw_dist:
        return None

    cleaned: Dict[str, float] = {}
    for k, v in raw_dist.items():
        key_str = str(k).strip()
        val = _safe_non_neg_float(v)
        if key_str and val is not None:
            cleaned[key_str] = val

    if not cleaned:
        return None

    total = sum(cleaned.values())
    if total <= 0.0:
        return None

    # Convert percentage-point maps (e.g. 35/45/20 -> 0.35/0.45/0.20) to unit proportions.
    if total > 1.5 or any(v > 1.0 for v in cleaned.values()):
        return {k: round(v / total, 4) for k, v in cleaned.items()}
    return {k: round(v, 4) for k, v in cleaned.items()}


def _normalize_location(raw_location: Any) -> Tuple[Optional[str], Optional[Dict[str, float]]]:
    """Converts dict/list/str location fields into a canonical string and optional breakdown."""
    if raw_location is None:
        return None, None

    if isinstance(raw_location, Mapping):
        cleaned: Dict[str, float] = {}
        for k, v in raw_location.items():
            loc_name = str(k).strip()
            weight = _safe_non_neg_float(v)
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
    if not isinstance(raw_items, (list, tuple, set)):
        return []
    out: List[str] = []
    seen = set()
    for item in raw_items:
        text = str(item or "").strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            out.append(text)
    return out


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


def _summarize_posts(posts: Sequence[Any]) -> Dict[str, Any]:
    likes_vals: List[int] = []
    comments_vals: List[int] = []
    views_vals: List[int] = []
    captions: List[str] = []
    categories: List[str] = []
    intent_counts: Counter = Counter()
    post_history: List[Dict[str, Any]] = []
    comment_count_total = 0

    for post in posts:
        likes = _safe_non_neg_int(_attr_or_key(post, "likes"))
        comments_n = _safe_non_neg_int(_attr_or_key(post, "comments_count"))
        views = _safe_non_neg_int(_attr_or_key(post, "views"))

        if likes is not None:
            likes_vals.append(likes)
        if views is not None:
            views_vals.append(views)

        caption = str(_attr_or_key(post, "caption") or "").strip()
        if caption:
            captions.append(caption)

        category = str(_attr_or_key(post, "category") or "").strip()
        if category and category.lower() not in {c.lower() for c in categories}:
            categories.append(category)

        post_comments = _attr_or_key(post, "comments")
        if isinstance(post_comments, (list, tuple)):
            comment_count_total += len(post_comments)
            if comments_n is None:
                comments_n = len(post_comments)
            for comment in post_comments:
                label = str(_attr_or_key(comment, "intent_label") or "").strip()
                if label:
                    intent_counts[label] += 1

        if comments_n is not None:
            comments_vals.append(comments_n)

        if likes is not None or comments_n is not None or views is not None:
            post_history.append(
                {
                    "likes": likes,
                    "comments_count": comments_n,
                    "views": views,
                }
            )

    return {
        "post_count": len(posts),
        "comment_count": comment_count_total,
        "average_likes": int(round(sum(likes_vals) / len(likes_vals))) if likes_vals else None,
        "average_comments": (
            int(round(sum(comments_vals) / len(comments_vals))) if comments_vals else None
        ),
        "average_views": int(round(sum(views_vals) / len(views_vals))) if views_vals else None,
        "captions": captions,
        "categories": categories,
        "comment_intent_summary": dict(intent_counts),
        "post_history": post_history,
    }


def _normalize_engagement_rate(
    raw_er: Any,
    computed_er: Optional[float],
    engagement_rate_is_decimal: Optional[bool] = None,
) -> Optional[float]:
    er_val = _safe_non_neg_float(raw_er)
    if er_val is None:
        return computed_er

    if engagement_rate_is_decimal is True:
        return round(er_val * 100.0, 2)
    if engagement_rate_is_decimal is False:
        return round(er_val, 2)

    # Disambiguate decimal ratios (0.052) vs percentage values (5.2).
    if er_val <= 1.0:
        if computed_er is not None and computed_er > 0.0:
            scaled = er_val * 100.0
            return round(scaled if abs(scaled - computed_er) <= abs(er_val - computed_er) else er_val, 2)
        if er_val <= 0.30:
            return round(er_val * 100.0, 2)
    return round(er_val, 2)


def adapt_instagram_creator(
    creator: Any,
    contents: Optional[Sequence[Any]] = None,
    data_provenance: Optional[str] = None,
    engagement_rate_is_decimal: Optional[bool] = None,
) -> Dict[str, Any]:
    """Maps one `SimCreator` ORM object or JSON dict into DealSense AI's canonical creator schema."""
    raw_id = _attr_or_key(creator, "id")
    raw_handle = _attr_or_key(creator, "handle") or _attr_or_key(creator, "instagram_handle")
    handle = _normalize_handle(raw_handle, fallback_id=raw_id)
    ext_id = str(raw_id) if raw_id is not None else handle.lstrip("@")
    canonical_id = f"ig_sim_{ext_id}"

    name = str(
        _attr_or_key(creator, "display_name")
        or _attr_or_key(creator, "name")
        or handle.lstrip("@")
    ).strip()

    platform = str(_attr_or_key(creator, "platform") or "Instagram").strip() or "Instagram"
    niche = str(
        _attr_or_key(creator, "niche") or _attr_or_key(creator, "content_niche") or ""
    ).strip()
    bio = str(_attr_or_key(creator, "bio") or "").strip()

    followers = _safe_non_neg_int(
        _attr_or_key(creator, "follower_count")
        if _attr_or_key(creator, "follower_count") is not None
        else _attr_or_key(creator, "followers")
    )
    follower_tier = _derive_follower_tier(followers, _attr_or_key(creator, "follower_tier"))

    posts = _extract_posts(creator, contents)
    post_stats = _summarize_posts(posts)

    if not niche and post_stats["categories"]:
        niche = post_stats["categories"][0]

    avg_likes = (
        post_stats["average_likes"]
        if post_stats["average_likes"] is not None
        else _safe_non_neg_int(_attr_or_key(creator, "average_likes"))
    )
    avg_comments = (
        post_stats["average_comments"]
        if post_stats["average_comments"] is not None
        else _safe_non_neg_int(_attr_or_key(creator, "average_comments"))
    )
    avg_views = (
        post_stats["average_views"]
        if post_stats["average_views"] is not None
        else _safe_non_neg_int(_attr_or_key(creator, "average_views"))
    )

    computed_er = calculate_engagement_rate(avg_likes, avg_comments, followers or 0)
    raw_er = _attr_or_key(creator, "engagement_rate")
    reported_er = (
        _normalize_engagement_rate(
            raw_er,
            computed_er=computed_er,
            engagement_rate_is_decimal=engagement_rate_is_decimal,
        )
        if (raw_er is not None and _safe_non_neg_float(raw_er) is not None)
        else None
    )
    # Use ((average_likes + average_comments) / followers) * 100 as authoritative when available.
    engagement_rate = computed_er if computed_er is not None else reported_er

    er_source = "unavailable"
    if computed_er is not None:
        er_source = "calculated_from_posts" if post_stats["average_likes"] is not None else "calculated_from_metrics"
    elif reported_er is not None:
        er_source = "reported_profile"

    audience_age = _normalize_distribution(_attr_or_key(creator, "audience_age"))
    audience_gender = _normalize_distribution(
        _attr_or_key(creator, "audience_gender_distribution")
    )
    audience_location, audience_location_breakdown = _normalize_location(
        _attr_or_key(creator, "audience_location")
    )
    collaborations = _normalize_string_list(
        _attr_or_key(creator, "previous_brand_collaborations")
    )

    raw_interests = [
        normalize_interest_tag(item)
        for item in _normalize_string_list(_attr_or_key(creator, "audience_interests"))
    ]
    raw_interests = [item for item in raw_interests if item]
    normalized_categories = [
        norm for cat in post_stats["categories"]
        for norm in (normalize_interest_tag(cat),)
        if norm
    ]
    audience_interests = raw_interests or list(dict.fromkeys(normalized_categories))
    canonical_niche = canonicalize_niche(niche) if niche else ""

    bio_keywords = _tokenize_keywords(bio, limit=12)
    content_topics = _tokenize_keywords(
        niche,
        canonical_niche,
        " ".join(normalized_categories),
        " ".join(post_stats["captions"]),
        limit=16,
    )

    content_parts: List[str] = []
    if niche:
        if canonical_niche and canonical_niche.lower() != niche.lower():
            content_parts.append(f"{niche} ({canonical_niche})")
        else:
            content_parts.append(niche)
    if bio:
        content_parts.append(bio if bio.endswith(".") else f"{bio}.")
    if normalized_categories:
        content_parts.append(f"Categories: {', '.join(dict.fromkeys(normalized_categories))}.")
    if post_stats["captions"]:
        content_parts.append(" ".join(post_stats["captions"][:5]))
    if audience_interests and audience_interests != list(dict.fromkeys(normalized_categories)):
        content_parts.append(f"Audience interests: {', '.join(audience_interests)}.")
    if collaborations:
        content_parts.append(f"Brand collaborations: {', '.join(collaborations)}.")
    content_text = " ".join(part.strip() for part in content_parts if part and part.strip()).strip()

    recent_caption_sample = post_stats["captions"][0] if post_stats["captions"] else None

    raw_price = _safe_non_neg_float(_attr_or_key(creator, "estimated_collaboration_price"))
    estimated_price = int(round(raw_price)) if raw_price is not None and raw_price > 0 else None
    price_is_estimated = True if estimated_price is None else bool(_attr_or_key(creator, "price_is_estimated", False))

    raw_fake_pct = _safe_non_neg_float(_attr_or_key(creator, "fake_followers_pct"))

    missing_fields: List[str] = []
    if not niche:
        missing_fields.append("content_niche")
    if not bio and not post_stats["captions"]:
        missing_fields.append("bio_or_content")
    if followers is None or followers <= 0:
        missing_fields.append("followers")
    if engagement_rate is None:
        missing_fields.append("engagement_rate")
    if avg_likes is None:
        missing_fields.append("average_likes")
    if avg_comments is None:
        missing_fields.append("average_comments")
    if avg_views is None:
        missing_fields.append("average_views")
    if audience_age is None:
        missing_fields.append("audience_age")
    if audience_gender is None:
        missing_fields.append("audience_gender_distribution")
    if audience_location is None:
        missing_fields.append("audience_location")
    if not collaborations:
        missing_fields.append("previous_brand_collaborations")
    if raw_fake_pct is None:
        missing_fields.append("fake_followers_pct")
    if estimated_price is None:
        missing_fields.append("estimated_collaboration_price")

    missing_core_fields, missing_optional_telemetry = split_missing_fields(missing_fields)

    core_signals = [
        bool(niche),
        bool(bio or post_stats["captions"]),
        followers is not None and followers > 0,
        engagement_rate is not None,
        avg_likes is not None,
        avg_comments is not None,
        audience_age is not None,
        audience_gender is not None,
        audience_location is not None,
    ]
    core_present_ratio = sum(1 for present in core_signals if present) / len(core_signals)
    optional_signals = [
        avg_views is not None,
        bool(collaborations),
        raw_fake_pct is not None,
        estimated_price is not None,
    ]
    optional_present_ratio = sum(1 for present in optional_signals if present) / len(optional_signals)

    confidence_score = 35.0 + (core_present_ratio * 49.0) + (optional_present_ratio * 8.0)
    if post_stats["post_count"] > 0:
        confidence_score += min(3.0, post_stats["post_count"] * 1.0)
    evidence_confidence_score = round(min(95.0, confidence_score), 1)

    if core_present_ratio >= 0.85 and evidence_confidence_score >= 80.0:
        data_completeness = "high"
    elif core_present_ratio >= 0.45 and evidence_confidence_score >= 58.0:
        data_completeness = "medium"
    else:
        data_completeness = "low"

    is_demo = bool(_attr_or_key(creator, "is_demo_creator", False))
    provenance = (
        data_provenance
        or _attr_or_key(creator, "data_source_type")
        or ("SIMULATED" if _attr_or_key(creator, "is_demo_creator") is not None else "EXTERNAL_API")
    )
    explicit_data_source = _attr_or_key(creator, "data_source")
    data_source = (
        str(explicit_data_source).strip()
        if explicit_data_source
        else ("simulated_instagram" if str(provenance).upper() == "SIMULATED" else "observed_instagram")
    )

    return {
        "influencer_id": canonical_id,
        "external_creator_id": ext_id,
        "candidate_source": "instagram_backend",
        "data_source_type": str(provenance),
        "data_source": data_source,
        "is_synthetic": False,
        "is_demo_creator": is_demo,
        "instagram_handle": handle,
        "name": name,
        "platform": platform,
        "content_niche": niche,
        "canonical_niche": canonical_niche,
        "bio": bio,
        "bio_keywords": bio_keywords,
        "content_topics": content_topics,
        "content_text": content_text,
        "recent_caption_sample": recent_caption_sample,
        "followers": followers if followers is not None else 0,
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
        "verified": bool(_attr_or_key(creator, "verified", False)),
        "fake_followers_pct": raw_fake_pct,
        "evidence_confidence_score": evidence_confidence_score,
        "data_completeness": data_completeness,
        "missing_fields": missing_fields,
        "missing_core_fields": missing_core_fields,
        "missing_optional_telemetry": missing_optional_telemetry,
        "anomaly_flags": [],
        "data_freshness": "Instagram Backend (Simulated)" if str(provenance).upper() == "SIMULATED" else "Instagram Backend",
        "post_count": post_stats["post_count"],
        "post_history": post_stats["post_history"],
        "comment_count": post_stats["comment_count"],
        "comment_intent_summary": post_stats["comment_intent_summary"],
        "engagement_metrics_source": er_source,
        "avatar_url": _attr_or_key(creator, "avatar_url"),
    }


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
        handle_key = record["instagram_handle"].lower()
        id_key = str(record.get("influencer_id") or "").strip().lower()
        if handle_key in seen_handles or (id_key and f"id::{id_key}" in seen_handles):
            continue
        seen_handles.add(handle_key)
        if id_key:
            seen_handles.add(f"id::{id_key}")
        adapted.append(record)

    return adapted


def adapt_synthetic_influencer(record: Mapping[str, Any]) -> Dict[str, Any]:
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
    engagement_rate = _safe_non_neg_float(_attr_or_key(record, "engagement_rate"))
    reported_er = _safe_non_neg_float(_attr_or_key(record, "reported_engagement_rate"))

    audience_age = _normalize_distribution(_attr_or_key(record, "audience_age"))
    audience_gender = _normalize_distribution(
        _attr_or_key(record, "audience_gender_distribution")
    )
    audience_location, audience_location_breakdown = _normalize_location(
        _attr_or_key(record, "audience_location")
    )
    collaborations = _normalize_string_list(
        _attr_or_key(record, "previous_brand_collaborations")
    )
    audience_interests = [
        norm
        for item in _normalize_string_list(_attr_or_key(record, "audience_interests"))
        for norm in (normalize_interest_tag(item),)
        if norm
    ]
    bio_keywords = _normalize_string_list(_attr_or_key(record, "bio_keywords")) or _tokenize_keywords(
        bio, limit=12
    )
    content_topics = _normalize_string_list(_attr_or_key(record, "content_topics")) or _tokenize_keywords(
        niche,
        canonical_niche,
        " ".join(audience_interests),
        bio,
        limit=16,
    )

    content_text = str(_attr_or_key(record, "content_text") or "").strip()
    if not content_text:
        parts = [p for p in (niche, bio) if p]
        if audience_interests:
            parts.append(f"Audience interests: {', '.join(audience_interests)}.")
        if collaborations:
            parts.append(f"Brand collaborations: {', '.join(collaborations)}.")
        content_text = " ".join(parts).strip()

    raw_price = _safe_non_neg_float(_attr_or_key(record, "estimated_collaboration_price"))
    estimated_price = int(round(raw_price)) if raw_price is not None and raw_price > 0 else None
    price_is_estimated = (
        True
        if estimated_price is None
        else bool(_attr_or_key(record, "price_is_estimated", False))
    )
    raw_fake_pct = _safe_non_neg_float(_attr_or_key(record, "fake_followers_pct"))

    missing_fields = [
        str(f).strip()
        for f in (_attr_or_key(record, "missing_fields") or [])
        if str(f).strip()
    ]
    missing_core_fields, missing_optional_telemetry = split_missing_fields(missing_fields)

    raw_conf = _safe_non_neg_float(_attr_or_key(record, "evidence_confidence_score"))
    evidence_confidence_score = round(raw_conf, 1) if raw_conf is not None else 70.0
    data_completeness = str(_attr_or_key(record, "data_completeness") or "medium").strip() or "medium"

    raw_post_history = _attr_or_key(record, "post_history")
    post_history = list(raw_post_history) if isinstance(raw_post_history, (list, tuple)) else []
    raw_post_count = _safe_non_neg_int(_attr_or_key(record, "post_count"))
    post_count = raw_post_count if raw_post_count is not None else len(post_history)
    raw_comment_count = _safe_non_neg_int(_attr_or_key(record, "comment_count"))
    comment_count = raw_comment_count if raw_comment_count is not None else 0
    raw_intent_summary = _attr_or_key(record, "comment_intent_summary")
    comment_intent_summary = dict(raw_intent_summary) if isinstance(raw_intent_summary, Mapping) else {}

    data_source_type = str(_attr_or_key(record, "data_source_type") or "SYNTHETIC").strip() or "SYNTHETIC"
    data_source = str(_attr_or_key(record, "data_source") or "synthetic").strip() or "synthetic"
    data_freshness = str(_attr_or_key(record, "data_freshness") or "Audited 2026 Q4").strip() or "Audited 2026 Q4"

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
        "followers": followers if followers is not None else 0,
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
        "verified": bool(_attr_or_key(record, "verified", False)),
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
        "comment_count": comment_count,
        "comment_intent_summary": comment_intent_summary,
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
    records: Sequence[Mapping[str, Any]],
) -> List[Dict[str, Any]]:
    """Normalizes synthetic influencer dicts into DealSense AI's common schema without mutating inputs."""
    adapted: List[Dict[str, Any]] = []
    seen_handles = set()
    seen_ids = set()

    for rec in records:
        if not isinstance(rec, Mapping):
            continue
        norm = adapt_synthetic_influencer(rec)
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
