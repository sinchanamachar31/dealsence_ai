"""Typed database feature adapters for SQLite and PostgreSQL read-only projections.

Preserves stable creator/content IDs, archived creator exclusion, explicit
missing-vs-zero semantics, observed-vs-seeded provenance, freshness tracking,
and public ranking isolation from ``backend.services.monitoring``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from math import isfinite
from typing import Any, Dict, List, Optional, Sequence, Tuple

from dealsense.ai_engine.preprocessing.influencer_preprocessing import split_missing_fields


DEFAULT_FRESHNESS_STALE_DAYS = 30

CORE_TRACKED_FIELDS = (
    "followers",
    "engagement_rate",
    "average_likes",
    "average_comments",
    "audience_age",
    "audience_gender_distribution",
    "audience_location",
)

OPTIONAL_TRACKED_FIELDS = (
    "average_views",
    "recommended_fee",
    "audience_interests",
    "fake_followers_pct",
    "verified",
    "previous_brand_collaborations",
)


def _attr_or_key(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    try:
        if hasattr(obj, "_mapping"):
            return obj._mapping.get(name, default)
    except Exception:
        pass
    return getattr(obj, name, default)


def _has_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict, set)):
        return len(value) > 0
    return True


def _utc_naive_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _parse_datetime(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo is not None else value
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo is not None else parsed
        except ValueError:
            return None
    return None


def classify_freshness(
    timestamp: Any,
    *,
    now: Optional[datetime] = None,
    stale_days: int = DEFAULT_FRESHNESS_STALE_DAYS,
) -> Tuple[str, Optional[str]]:
    """Classify freshness status from a timestamp without guessing missing dates."""
    parsed = _parse_datetime(timestamp)
    if parsed is None:
        return "unknown", None
    reference = now or _utc_naive_now()
    if reference.tzinfo is not None:
        reference = reference.astimezone(timezone.utc).replace(tzinfo=None)
    age_days = (reference - parsed).days
    status = "stale" if age_days > stale_days else "fresh"
    return status, parsed.isoformat()


def nonnegative_number(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return number if isfinite(number) and number >= 0 else None


def stable_creator_id(value: Any) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    try:
        return int(value) if str(value).isascii() and str(value).isdecimal() and int(value) > 0 else None
    except ValueError:
        return None


def explicit_boolean(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return {"true": True, "false": False}.get(value.strip().casefold())
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    return None


def normalize_engagement_rate_pct(raw_rate: Any, *, unit: str) -> Optional[float]:
    rate = nonnegative_number(raw_rate)
    if rate is None:
        return None
    if unit == "fraction":
        return round(rate * 100, 4) if rate <= 1 else None
    if unit == "percent":
        return round(rate, 4) if rate <= 100 else None
    raise ValueError("Unrecognized engagement-rate unit")


def valid_distribution(value: Any) -> Optional[Dict[str, float]]:
    if not isinstance(value, dict) or not value:
        return None
    shares = {}
    for label, raw in value.items():
        if not isinstance(label, str) or not label.strip():
            return None
        key = label.strip()
        share = nonnegative_number(raw)
        if share is None or share > 100 or key in shares:
            return None
        shares[key] = share
    total = sum(shares.values())
    if not (0.98 <= total <= 1.02 or 98 <= total <= 102):
        return None
    return shares


def string_items(value: Any) -> List[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


@dataclass(frozen=True)
class FeatureField:
    """Single typed creator feature carrying unit, availability, and provenance."""

    name: str
    value: Any
    unit: str
    available: bool
    status: str  # observed | public_profile | seeded | estimated | missing
    source: str
    observed: bool
    freshness_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TypedCreatorFeatureRecord:
    """Typed cross-backend creator record for SQLite and PostgreSQL projections."""

    creator_id: int
    handle: str
    display_name: str
    niche: str
    platform: str
    is_active: bool
    eligible: bool
    is_demo_creator: bool
    bio: str
    avatar_url: Optional[str]
    followers: Optional[int]
    engagement_rate_pct: Optional[float]
    recommended_fee: Optional[float]
    estimated_fee: Optional[float]
    fee_currency: Optional[str]
    quoted_fee_status: str
    price_is_estimated: bool
    fake_followers_pct: Optional[float]
    verified: Optional[bool]
    audience_age: Optional[Dict[str, Any]]
    audience_gender_distribution: Optional[Dict[str, Any]]
    audience_location: Optional[Dict[str, Any]]
    audience_interests: Optional[List[str]]
    previous_brand_collaborations: Optional[List[Any]]
    seeded_engagement: Dict[str, Any]
    public_captions: List[str]
    latest_content_at: Optional[str]
    freshness_status: str
    data_source: str
    consent_status: str = "not_evaluated"
    feature_fields: Dict[str, FeatureField] = field(default_factory=dict)
    feature_availability: Dict[str, bool] = field(default_factory=dict)
    feature_sources: Dict[str, str] = field(default_factory=dict)
    completeness_metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["feature_fields"] = {
            k: v.to_dict() if isinstance(v, FeatureField) else v
            for k, v in self.feature_fields.items()
        }
        return payload

    def to_ai_record(self) -> Dict[str, Any]:
        """Convert into SmartMatchingEngine input without fabricated quotes or labels."""
        missing_fields = list(self.completeness_metadata.get("missing_fields", ()))
        missing_core, missing_optional = split_missing_fields(missing_fields)
        seeded = self.seeded_engagement
        return {
            "influencer_id": f"ig_sim_{self.creator_id}",
            "sim_creator_id": self.creator_id,
            "instagram_handle": self.handle,
            "display_name": self.display_name,
            "platform": self.platform,
            "content_niche": self.niche,
            "niche": self.niche,
            "bio": self.bio,
            "avatar_url": self.avatar_url,
            "followers": self.followers,
            "engagement_rate": self.engagement_rate_pct,
            "average_views": seeded.get("average_views"),
            "average_likes": seeded.get("average_likes"),
            "average_comments": seeded.get("average_comments"),
            "recommended_fee": self.recommended_fee,
            "estimated_collaboration_price": self.estimated_fee,
            "fee_currency": self.fee_currency,
            "eligible": self.eligible,
            "engagement_rate_unit": "percent",
            "quoted_fee_status": self.quoted_fee_status,
            "price_is_estimated": self.price_is_estimated,
            "fake_followers_pct": self.fake_followers_pct,
            "verified": self.verified,
            "audience_age": self.audience_age,
            "audience_gender_distribution": self.audience_gender_distribution,
            "audience_location": self.audience_location,
            "audience_interests": self.audience_interests,
            "previous_brand_collaborations": self.previous_brand_collaborations,
            "content_text": " ".join(self.public_captions),
            "post_count": seeded.get("post_count", 0),
            "reel_count": seeded.get("reel_count", 0),
            "photo_count": seeded.get("photo_count", 0),
            "latest_content_at": self.latest_content_at,
            "freshness_status": self.freshness_status,
            "data_freshness": (
                f"Content updated {self.latest_content_at[:10]}"
                if self.latest_content_at
                else "No content timestamp"
            ),
            "is_active": self.is_active,
            "is_demo_creator": self.is_demo_creator,
            "data_source": self.data_source,
            "source_platform": "simulated_instagram",
            "consent_status": self.consent_status,
            "missing_fields": missing_fields,
            "missing_core_fields": missing_core,
            "missing_optional_fields": missing_optional,
            "confidence_score": self.completeness_metadata.get("confidence_score"),
            "completeness_tier": self.completeness_metadata.get("completeness_tier"),
            "feature_availability": dict(self.feature_availability),
            "feature_sources": dict(self.feature_sources),
            "completeness_metadata": dict(self.completeness_metadata),
            "seeded_engagement": dict(seeded),
            "feature_fields": {
                name: item.to_dict() for name, item in self.feature_fields.items()
            },
        }


def _summarize_public_content(
    contents: Optional[Sequence[Any]],
    *,
    now: Optional[datetime] = None,
) -> Tuple[Dict[str, Any], List[str], Optional[str], str]:
    """Aggregate public post metrics and captions without touching SimComment.intent_label."""
    items = list(contents or ())
    if not items:
        return (
            {
                "post_count": 0,
                "reel_count": 0,
                "photo_count": 0,
                "views_total": None,
                "likes_total": None,
                "comments_count_total": None,
                "average_views": None,
                "average_likes": None,
                "average_comments": None,
                "engagement_origin": "missing",
            },
            [],
            None,
            "unknown",
        )

    views_values: List[int] = []
    likes_values: List[int] = []
    comment_count_values: List[int] = []
    captions: List[str] = []
    latest_dt: Optional[datetime] = None
    reel_count = 0
    photo_count = 0

    for content in items:
        media_type = str(_attr_or_key(content, "media_type") or "").strip().lower()
        if media_type == "reel":
            reel_count += 1
        elif media_type in {"post", "photo", "image"}:
            photo_count += 1

        caption = str(_attr_or_key(content, "caption") or "").strip()
        if caption:
            captions.append(caption)

        views = nonnegative_number(_attr_or_key(content, "views"))
        if views is not None and views.is_integer():
            views_values.append(int(views))
        likes = nonnegative_number(_attr_or_key(content, "likes"))
        if likes is not None and likes.is_integer():
            likes_values.append(int(likes))
        comments_n = nonnegative_number(_attr_or_key(content, "comments_count"))
        if comments_n is not None and comments_n.is_integer():
            comment_count_values.append(int(comments_n))

        posted_at = _parse_datetime(_attr_or_key(content, "posted_at"))
        if posted_at is not None and (latest_dt is None or posted_at > latest_dt):
            latest_dt = posted_at

    post_count = len(items)
    freshness_status, latest_iso = classify_freshness(latest_dt, now=now)
    avg_views = round(sum(views_values) / len(views_values), 1) if views_values else None
    avg_likes = round(sum(likes_values) / len(likes_values), 1) if likes_values else None
    avg_comments = (
        round(sum(comment_count_values) / len(comment_count_values), 1)
        if comment_count_values
        else None
    )

    seeded = {
        "post_count": post_count,
        "reel_count": reel_count,
        "photo_count": photo_count,
        "views_total": sum(views_values) if views_values else None,
        "likes_total": sum(likes_values) if likes_values else None,
        "comments_count_total": sum(comment_count_values) if comment_count_values else None,
        "average_views": avg_views,
        "average_likes": avg_likes,
        "average_comments": avg_comments,
        "engagement_origin": "seeded_sim_content",
    }
    return seeded, captions, latest_iso, freshness_status


def _field_entry(
    name: str,
    value: Any,
    unit: str,
    status_when_present: str,
    source_when_present: str,
    *,
    observed: bool,
    freshness_at: Optional[str] = None,
) -> FeatureField:
    available = _has_value(value) if isinstance(value, (str, list, dict, set, tuple)) else (value is not None)
    return FeatureField(
        name=name,
        value=value if available else None,
        unit=unit,
        available=available,
        status=status_when_present if available else "missing",
        source=source_when_present if available else "missing",
        observed=observed and available,
        freshness_at=freshness_at if available else None,
    )


def adapt_db_creator_features(
    creator: Any,
    *,
    contents: Optional[Sequence[Any]] = None,
    promotion_listing: Any = None,
    engagement_rate_unit: str = "fraction",
    include_archived: bool = False,
    now: Optional[datetime] = None,
) -> Optional[TypedCreatorFeatureRecord]:
    """Adapt a SQLite ORM or PostgreSQL projection row into a typed feature contract."""
    is_active = explicit_boolean(_attr_or_key(creator, "is_active")) is True
    if not is_active and not include_archived:
        return None
    raw_id = _attr_or_key(creator, "id", _attr_or_key(creator, "sim_creator_id"))
    creator_id = stable_creator_id(raw_id)
    if creator_id is None:
        return None
    handle = str(_attr_or_key(creator, "handle") or _attr_or_key(creator, "instagram_handle") or _attr_or_key(creator, "creator_handle") or "").strip().lstrip("@")
    display_name = str(
        _attr_or_key(creator, "display_name")
        or _attr_or_key(creator, "name") or _attr_or_key(creator, "creator_name")
        or handle
    ).strip()
    niche = str(_attr_or_key(creator, "niche") or _attr_or_key(creator, "content_niche") or "").strip()
    platform = str(_attr_or_key(creator, "platform") or "instagram").strip() or "instagram"
    bio = str(_attr_or_key(creator, "bio") or "").strip()
    avatar_url = _attr_or_key(creator, "avatar_url")
    is_demo_creator = explicit_boolean(_attr_or_key(creator, "is_demo_creator")) is True
    data_source = str(_attr_or_key(creator, "data_source") or "simulated_instagram")

    raw_followers = _attr_or_key(creator, "follower_count")
    if raw_followers is None:
        raw_followers = _attr_or_key(creator, "followers")
    follower_number = nonnegative_number(raw_followers)
    followers = int(follower_number) if follower_number is not None and follower_number.is_integer() else None
    engagement_rate_pct = normalize_engagement_rate_pct(
        _attr_or_key(creator, "engagement_rate"), unit=engagement_rate_unit
    )

    if contents is None:
        contents = _attr_or_key(creator, "contents")
    seeded_engagement, public_captions, latest_content_at, freshness_status = _summarize_public_content(
        contents, now=now
    )
    # Core listings contain model recommendations and use a zero default. The
    # current schema supplies neither an explicit quote nor a currency.
    estimated_fee = None
    fee_currency = None
    if (
        is_active
        and stable_creator_id(_attr_or_key(promotion_listing, "sim_creator_id")) == creator_id
        and explicit_boolean(_attr_or_key(promotion_listing, "available_for_promo")) is True
        and _attr_or_key(promotion_listing, "promotion_status") == "available"
        and _attr_or_key(promotion_listing, "currency") == "INR"
    ):
        estimate = nonnegative_number(_attr_or_key(promotion_listing, "recommended_fee"))
        if estimate:
            estimated_fee, fee_currency = estimate, "INR"
    quoted_fee_status = "estimated" if estimated_fee is not None else "missing"

    fake_followers_pct = nonnegative_number(_attr_or_key(creator, "fake_followers_pct"))
    if fake_followers_pct is not None and fake_followers_pct > 100:
        fake_followers_pct = None
    raw_age = _attr_or_key(creator, "audience_age")
    raw_gender = _attr_or_key(creator, "audience_gender_distribution")
    audience_age = valid_distribution(raw_age)
    audience_gender = valid_distribution(raw_gender)
    raw_location = _attr_or_key(creator, "audience_location")
    audience_location = raw_location.strip() if isinstance(raw_location, str) else valid_distribution(raw_location)
    audience_interests = string_items(_attr_or_key(creator, "audience_interests")) or None
    previous_brand_collaborations = string_items(_attr_or_key(creator, "previous_brand_collaborations")) or None

    fields: Dict[str, FeatureField] = {
        "followers": _field_entry(
            "followers", followers, "count", "public_profile", "sim_creators.follower_count",
            observed=False,
        ),
        "engagement_rate": _field_entry(
            "engagement_rate", engagement_rate_pct, "percent", "public_profile", "sim_creators.engagement_rate",
            observed=False,
        ),
        "average_likes": _field_entry(
            "average_likes", seeded_engagement.get("average_likes"), "count", "seeded", "sim_content.likes",
            observed=False, freshness_at=latest_content_at,
        ),
        "average_comments": _field_entry(
            "average_comments", seeded_engagement.get("average_comments"), "count", "seeded", "sim_content.comments_count",
            observed=False, freshness_at=latest_content_at,
        ),
        "average_views": _field_entry(
            "average_views", seeded_engagement.get("average_views"), "count", "seeded", "sim_content.views",
            observed=False, freshness_at=latest_content_at,
        ),
        "recommended_fee": _field_entry(
            "recommended_fee", None, "INR", "missing", "missing", observed=False,
        ),
        "estimated_collaboration_price": _field_entry(
            "estimated_collaboration_price", estimated_fee, "INR", "estimated",
            "creator_promotion_listings.recommended_fee", observed=False,
        ),
        "audience_age": _field_entry(
            "audience_age", audience_age if _has_value(audience_age) else None, "json_distribution",
            "public_profile", "sim_creators.audience_age", observed=False,
        ),
        "audience_gender_distribution": _field_entry(
            "audience_gender_distribution",
            audience_gender if _has_value(audience_gender) else None,
            "json_distribution",
            "public_profile",
            "sim_creators.audience_gender_distribution",
            observed=False,
        ),
        "audience_location": _field_entry(
            "audience_location",
            audience_location if _has_value(audience_location) else None,
            "json_distribution",
            "public_profile",
            "sim_creators.audience_location",
            observed=False,
        ),
        "audience_interests": _field_entry(
            "audience_interests",
            audience_interests,
            "list",
            "public_profile",
            "sim_creators.audience_interests",
            observed=False,
        ),
        "fake_followers_pct": _field_entry(
            "fake_followers_pct",
            fake_followers_pct,
            "percent",
            "public_profile",
            "audit.fake_followers_pct",
            observed=False,
        ),
        "verified": FeatureField(
            name="verified",
            value=None,
            unit="boolean",
            available=False,
            status="missing",
            source="missing",
            observed=False,
            freshness_at=None,
        ),
        "previous_brand_collaborations": _field_entry(
            "previous_brand_collaborations",
            previous_brand_collaborations,
            "list",
            "public_profile",
            "sim_creators.previous_brand_collaborations",
            observed=False,
        ),
    }

    availability = {name: item.available for name, item in fields.items()}
    sources = {name: item.source for name, item in fields.items()}
    missing_fields = [name for name, item in fields.items() if not item.available]
    missing_core, missing_optional = split_missing_fields(missing_fields)
    available_count = sum(1 for item in fields.values() if item.available)
    total_tracked = len(fields)
    completeness_ratio = round(available_count / total_tracked, 4) if total_tracked else 0.0
    confidence_score = round(
        max(20.0, min(100.0, 100.0 - (len(missing_core) * 9.0) - (len(missing_optional) * 2.5))),
        1,
    )
    completeness_tier = (
        "high" if not missing_core and confidence_score >= 80.0
        else ("medium" if len(missing_core) <= 3 and confidence_score >= 55.0 else "low")
    )

    distributions = {
        "audience_age": (raw_age, audience_age),
        "audience_gender_distribution": (raw_gender, audience_gender),
        "audience_location": (raw_location, audience_location if isinstance(audience_location, dict) else None),
    }
    completeness_metadata = {
        "distribution_coverage": {
            name: "complete" if parsed else "incomplete_or_invalid" if isinstance(raw, dict) and raw
            else "label_only" if name == "audience_location" and isinstance(raw, str) and raw.strip()
            else "missing" for name, (raw, parsed) in distributions.items()
        },
        "available_count": available_count,
        "total_tracked": total_tracked,
        "completeness_ratio": completeness_ratio,
        "confidence_score": confidence_score,
        "completeness_tier": completeness_tier,
        "missing_fields": missing_fields,
        "missing_core_fields": missing_core,
        "missing_optional_fields": missing_optional,
        "seeded_fields": [name for name, item in fields.items() if item.status == "seeded"],
        "observed_fields": [name for name, item in fields.items() if item.observed],
    }

    return TypedCreatorFeatureRecord(
        creator_id=creator_id,
        handle=handle,
        display_name=display_name,
        niche=niche,
        platform=platform,
        is_active=is_active,
        eligible=is_active,
        is_demo_creator=is_demo_creator,
        bio=bio,
        avatar_url=avatar_url,
        followers=followers,
        engagement_rate_pct=engagement_rate_pct,
        recommended_fee=None,
        estimated_fee=estimated_fee,
        fee_currency=fee_currency,
        quoted_fee_status=quoted_fee_status,
        price_is_estimated=estimated_fee is not None,
        fake_followers_pct=fake_followers_pct,
        verified=None,
        audience_age=audience_age if _has_value(audience_age) else None,
        audience_gender_distribution=audience_gender if _has_value(audience_gender) else None,
        audience_location=audience_location if _has_value(audience_location) else None,
        audience_interests=audience_interests,
        previous_brand_collaborations=previous_brand_collaborations,
        seeded_engagement=seeded_engagement,
        public_captions=public_captions,
        latest_content_at=latest_content_at,
        freshness_status=freshness_status,
        data_source=data_source,
        feature_fields=fields,
        feature_availability=availability,
        feature_sources=sources,
        completeness_metadata=completeness_metadata,
    )


def adapt_db_creators_features(
    creators: Sequence[Any],
    *,
    contents_by_creator: Optional[Dict[int, Sequence[Any]]] = None,
    listings_by_creator: Optional[Dict[int, Any]] = None,
    include_archived: bool = False,
    now: Optional[datetime] = None,
) -> List[TypedCreatorFeatureRecord]:
    """Adapt multiple creator rows in deterministic creator ID order."""
    adapted: List[TypedCreatorFeatureRecord] = []
    for creator in creators:
        raw_id = _attr_or_key(creator, "id")
        if raw_id is None:
            raw_id = _attr_or_key(creator, "sim_creator_id")
        creator_id = stable_creator_id(raw_id)
        if creator_id is None:
            continue
        record = adapt_db_creator_features(
            creator,
            contents=contents_by_creator.get(creator_id) if contents_by_creator else None,
            promotion_listing=listings_by_creator.get(creator_id) if listings_by_creator else None,
            include_archived=include_archived,
            now=now,
        )
        if record is not None:
            adapted.append(record)
    adapted.sort(key=lambda item: item.creator_id)
    return adapted
