
import re
from datetime import datetime
from typing import Dict, Tuple

from sqlalchemy.orm import Session

from backend.models.sim_models import SimCreator, SimContent, SimComment
from backend.models.core_models import AudienceCommentSignal, DemandSnapshot


# ---------------------------------------------------------
# COMMENT INTENT CLASSIFICATION
# ---------------------------------------------------------

PURCHASE_PATTERNS = [
    r"\bbuy\b",
    r"\bpurchase\b",
    r"\border\b",
    r"\bneed this\b",
    r"\bwant this\b",
    r"\bready to buy\b",
    r"\bwhere can i get\b",
]

PRICE_LINK_PATTERNS = [
    r"\bprice\b",
    r"\bcost\b",
    r"\bhow much\b",
    r"\blink\b",
    r"\bwhere to (get|buy|find)\b",
    r"\bdiscount\b",
    r"\bcoupon\b",
    r"\bpromo code\b",
    r"\bshipping\b",
    r"\bdelivery\b",
]

AVAILABILITY_PATTERNS = [
    r"\bstock\b",
    r"\brestock\b",
    r"\bavailable\b",
    r"\bin stock\b",
]

REQUEST_PATTERNS = [
    r"\bcan you\b",
    r"\bcould you\b",
    r"\bplease (make|review|try|share|drop)\b",
    r"\bnext (video|reel|post)\b",
    r"\bshade\b",
    r"\bskin\b",
    r"\bsensitive\b",
    r"\bsize\b",
    r"\bvariant\b",
    r"\brecommend\b",
    r"\bsuggest\b",
]

COMPILED_PURCHASE = [re.compile(p, re.IGNORECASE) for p in PURCHASE_PATTERNS]
COMPILED_PRICE_LINK = [re.compile(p, re.IGNORECASE) for p in PRICE_LINK_PATTERNS]
COMPILED_AVAILABILITY = [re.compile(p, re.IGNORECASE) for p in AVAILABILITY_PATTERNS]
COMPILED_REQUEST = [re.compile(p, re.IGNORECASE) for p in REQUEST_PATTERNS]


def _matches_any(patterns, text: str) -> bool:
    return any(pattern.search(text) for pattern in patterns)


def score_comment_text(comment_text: str) -> Tuple[str, float, bool]:
    """
    Classify a comment.

    Returns:
        (intent_label, demand_points, is_high_intent)

    Higher points indicate stronger purchase-related interest.
    """
    text = (comment_text or "").strip().lower()

    if not text:
        return "general", 0.5, False

    # Strongest intent: user directly expresses buying interest.
    if _matches_any(COMPILED_PURCHASE, text):
        return "purchase_intent", 4.0, True

    # Pricing, links and availability indicate commercial interest.
    if (
        _matches_any(COMPILED_PRICE_LINK, text)
        or _matches_any(COMPILED_AVAILABILITY, text)
    ):
        return "pricing_or_link", 3.0, True

    # Requests indicate product or content interest.
    if _matches_any(COMPILED_REQUEST, text):
        return "product_request", 2.0, False

    if "?" in text:
        return "question", 1.5, False

    return "general", 1.0, False


# ---------------------------------------------------------
# CREATOR DEMAND AND ENGAGEMENT METRICS
# ---------------------------------------------------------

def compute_creator_demand_metrics(
    sim_db: Session,
    creator_id: int,
) -> Dict:
    """
    Calculate creator engagement and audience demand metrics
    using simulation posts and comments.

    This function does not commit the database session.
    """
    creator = (
        sim_db.query(SimCreator)
        .filter(SimCreator.id == creator_id)
        .first()
    )

    if not creator:
        return {}

    posts = (
        sim_db.query(SimContent)
        .filter(SimContent.creator_id == creator_id)
        .all()
    )

    post_ids = [post.id for post in posts]

    comments = (
        sim_db.query(SimComment)
        .filter(SimComment.content_id.in_(post_ids))
        .all()
        if post_ids
        else []
    )

    total_comments = len(comments)
    high_intent_count = 0
    weighted_demand_sum = 0.0

    # Count comments per post without repeatedly scanning
    # the entire comments list.
    comments_per_post = {}

    for comment in comments:
        intent, points, is_high_intent = score_comment_text(
            comment.text
        )

        comment.intent_label = intent

        if is_high_intent:
            high_intent_count += 1

        weighted_demand_sum += points

        comments_per_post[comment.content_id] = (
            comments_per_post.get(comment.content_id, 0) + 1
        )

    for post in posts:
        post.comments_count = comments_per_post.get(post.id, 0)

    total_views = sum(max(post.views or 0, 0) for post in posts)
    total_likes = sum(max(post.likes or 0, 0) for post in posts)

    followers = max(creator.follower_count or 0, 0)

    denominator = max(total_views, followers, 1)

    engagement_rate = round(
        (total_likes + total_comments * 2.0) / denominator,
        4,
    )

    creator.engagement_rate = engagement_rate

    # Demand score normalized to 0-100.
    raw_demand = (
        weighted_demand_sum * 3.5
        + high_intent_count * 6.0
    )

    demand_score = round(min(100.0, raw_demand), 2)

    return {
        "creator": creator,
        "niche": creator.niche or "general",
        "followers": followers,
        "engagement_rate": engagement_rate,
        "total_comments": total_comments,
        "high_intent_comments": high_intent_count,
        "demand_score": demand_score,
    }


# ---------------------------------------------------------
# DATABASE SNAPSHOT HELPERS
# ---------------------------------------------------------

def _normalize_category(content: SimContent) -> str:
    """Get a consistent category from the post or creator niche."""
    category = (
        content.category
        or (content.creator.niche if content.creator else None)
        or "general"
    )

    return category.strip() or "general"


def _get_or_create_snapshot(
    core_db: Session,
    scope_type: str,
    scope_key: str,
    category: str,
) -> DemandSnapshot:
    """Find an existing demand snapshot or create a new one."""
    snapshot = (
        core_db.query(DemandSnapshot)
        .filter(
            DemandSnapshot.scope_type == scope_type,
            DemandSnapshot.scope_key == scope_key,
        )
        .first()
    )

    if snapshot is None:
        snapshot = DemandSnapshot(
            scope_type=scope_type,
            scope_key=scope_key,
            category=category,
            total_comments=0,
            high_intent_comments=0,
            demand_score=0.0,
            engagement_rate=0.0,
        )

        core_db.add(snapshot)
        core_db.flush()

    return snapshot


# ---------------------------------------------------------
# COMMENT SIGNAL RECORDING AND DEMAND ROLLUP
# ---------------------------------------------------------

def record_comment_signal_and_rollup(
    sim_db: Session,
    core_db: Session,
    comment: SimComment,
    content: SimContent,
) -> Dict:
    """
    Score a simulation comment, save its audience signal,
    and update creator and category demand snapshots.

    Note:
    Simulation and core databases use separate transactions.
    Their commits cannot be made atomically by this function.
    """
    if comment is None or content is None:
        raise ValueError("Comment and content are required.")

    if comment.content_id != content.id:
        raise ValueError("Comment does not belong to the supplied content.")

    try:
        intent_label, demand_points, is_high_intent = (
            score_comment_text(comment.text)
        )

        comment.intent_label = intent_label

        # Ensure the comment has a database ID before
        # storing its corresponding core database signal.
        sim_db.flush()

        if comment.id is None:
            raise ValueError("Comment must be persisted before recording its signal.")

        category = _normalize_category(content)
        category_key = category.lower()
        creator_id = content.creator_id

        # Find existing signal to avoid creating duplicate
        # records when the same comment is processed again.
        signal = (
            core_db.query(AudienceCommentSignal)
            .filter(
                AudienceCommentSignal.sim_comment_id == comment.id
            )
            .first()
        )

        if signal is None:
            signal = AudienceCommentSignal(
                sim_comment_id=comment.id,
                sim_post_id=content.id,
                sim_creator_id=creator_id,
            )
            core_db.add(signal)

        signal.sim_post_id = content.id
        signal.sim_creator_id = creator_id
        signal.category = category
        signal.author_handle = comment.author_handle
        signal.comment_text = comment.text or ""
        signal.intent_label = intent_label
        signal.demand_points = demand_points
        signal.is_high_intent = is_high_intent

        # Calculate creator metrics from the simulation database.
        metrics = compute_creator_demand_metrics(
            sim_db,
            creator_id,
        )

        if not metrics:
            raise ValueError(
                f"Creator {creator_id} was not found."
            )

        # Persist simulation-side intent labels and metrics.
        sim_db.commit()

        # Update creator demand snapshot.
        creator_snapshot = _get_or_create_snapshot(
            core_db=core_db,
            scope_type="creator",
            scope_key=str(creator_id),
            category=category,
        )

        creator_snapshot.category = category
        creator_snapshot.total_comments = metrics["total_comments"]
        creator_snapshot.high_intent_comments = metrics["high_intent_comments"]
        creator_snapshot.demand_score = metrics["demand_score"]
        creator_snapshot.engagement_rate = metrics["engagement_rate"]
        creator_snapshot.updated_at = datetime.utcnow()

        # Aggregate all audience signals in this category.
        category_signals = (
            core_db.query(AudienceCommentSignal)
            .filter(
                AudienceCommentSignal.category == category
            )
            .all()
        )

        category_total = len(category_signals)

        category_high_intent = sum(
            1
            for item in category_signals
            if item.is_high_intent
        )

        category_points = sum(
            item.demand_points or 0.0
            for item in category_signals
        )

        category_score = round(
            min(
                100.0,
                category_points * 2.5
                + category_high_intent * 5.0,
            ),
            2,
        )

        category_snapshot = _get_or_create_snapshot(
            core_db=core_db,
            scope_type="category",
            scope_key=category_key,
            category=category,
        )

        category_snapshot.category = category
        category_snapshot.total_comments = category_total
        category_snapshot.high_intent_comments = category_high_intent
        category_snapshot.demand_score = category_score
        category_snapshot.updated_at = datetime.utcnow()

        # Commit core database updates.
        core_db.commit()

    except Exception:
        sim_db.rollback()
        core_db.rollback()
        raise

    return {
        "comment_id": comment.id,
        "intent_label": intent_label,
        "demand_points": demand_points,
        "is_high_intent": is_high_intent,
        "creator_metrics": {
            "creator_id": creator_id,
            "total_comments": metrics["total_comments"],
            "high_intent_comments": metrics["high_intent_comments"],
            "demand_score": metrics["demand_score"],
            "engagement_rate": metrics["engagement_rate"],
        },
        "category_snapshot": {
            "category": category,
            "total_comments": category_total,
            "high_intent_comments": category_high_intent,
            "demand_score": category_score,
        },
    }
