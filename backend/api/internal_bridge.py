
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database.core_db import get_core_db
from backend.database.sim_db import get_sim_db
from backend.models.core_models import (
    AudienceCommentSignal,
    CreatorPromotionListing,
    DemandSnapshot,
)
from backend.models.sim_models import SimComment, SimContent, SimCreator
from backend.services.demand_scoring import (
    compute_creator_demand_metrics,
    score_comment_text,
)


router = APIRouter(prefix="/api/internal", tags=["Internal"])


def _normalize_category(content: SimContent, creators: dict) -> str:
    """Return a usable category for a content item."""
    creator = creators.get(content.creator_id)

    category = (
        content.category
        or (creator.niche if creator else None)
        or "general"
    )

    category = str(category).strip()
    return category or "general"


def _upsert_creator_snapshot(core_db: Session, metrics: dict) -> None:
    creator = metrics["creator"]

    snapshot = (
        core_db.query(DemandSnapshot)
        .filter(
            DemandSnapshot.scope_type == "creator",
            DemandSnapshot.scope_key == str(creator.id),
        )
        .first()
    )

    if snapshot is None:
        snapshot = DemandSnapshot(
            scope_type="creator",
            scope_key=str(creator.id),
            category=metrics["niche"],
        )
        core_db.add(snapshot)

    snapshot.category = metrics["niche"]
    snapshot.total_comments = metrics["total_comments"]
    snapshot.high_intent_comments = metrics["high_intent_comments"]
    snapshot.demand_score = metrics["demand_score"]
    snapshot.engagement_rate = metrics["engagement_rate"]
    snapshot.updated_at = datetime.utcnow()


def sync_creator_promotion_listing(
    sim_db: Session,
    core_db: Session,
    creator_id: int,
) -> CreatorPromotionListing | None:
    """Create or update a creator's promotion listing using demand metrics."""

    metrics = compute_creator_demand_metrics(sim_db, creator_id)

    if not metrics:
        return None

    creator = metrics["creator"]

    listing = (
        core_db.query(CreatorPromotionListing)
        .filter(
            CreatorPromotionListing.sim_creator_id == creator_id
        )
        .first()
    )

    if listing is None:
        listing = CreatorPromotionListing(
            sim_creator_id=creator_id,
            promotion_status="available",
            available_for_promo=True,
        )
        core_db.add(listing)

    engagement_rate = max(float(metrics["engagement_rate"] or 0), 0.0)
    demand_score = float(metrics["demand_score"] or 0)
    followers = int(metrics["followers"] or 0)

    listing.creator_handle = creator.handle
    listing.creator_name = creator.display_name
    listing.niche = metrics["niche"]
    listing.followers = followers
    listing.engagement_rate = engagement_rate
    listing.total_comments_tracked = metrics["total_comments"]
    listing.high_intent_comments = metrics["high_intent_comments"]
    listing.audience_demand_score = demand_score

    listing.promotion_fit_score = round(
        min(
            100.0,
            demand_score * 0.8 + min(engagement_rate * 100, 20),
        ),
        2,
    )

    listing.recommended_fee = round(
        max(
            250.0,
            min(50000.0, followers * engagement_rate * 0.5),
        ),
        2,
    )

    listing.updated_at = datetime.utcnow()

    return listing


@router.post("/comments/sync")
def sync_comments(
    sim_db: Session = Depends(get_sim_db),
    core_db: Session = Depends(get_core_db),
):
    """
    Synchronize simulation comments into audience signals,
    then update creator and category demand snapshots.
    """

    try:
        comment_rows = (
            sim_db.query(SimComment, SimContent)
            .join(
                SimContent,
                SimComment.content_id == SimContent.id,
            )
            .order_by(SimComment.id.asc())
            .all()
        )

        if not comment_rows:
            return {
                "synced_comments": 0,
                "creator_snapshots_updated": 0,
                "category_snapshots_updated": 0,
            }

        comment_ids = [
            comment.id for comment, _ in comment_rows
        ]

        existing_signals = (
            core_db.query(AudienceCommentSignal)
            .filter(
                AudienceCommentSignal.sim_comment_id.in_(comment_ids)
            )
            .all()
        )

        signal_by_comment_id = {
            signal.sim_comment_id: signal
            for signal in existing_signals
        }

        creators = {
            creator.id: creator
            for creator in sim_db.query(SimCreator).all()
        }

        creator_ids = set()
        categories = set()

        for comment, content in comment_rows:
            intent_label, demand_points, is_high_intent = (
                score_comment_text(comment.text)
            )

            comment.intent_label = intent_label

            category = _normalize_category(content, creators)
            categories.add(category)

            signal = signal_by_comment_id.get(comment.id)

            if signal is None:
                signal = AudienceCommentSignal(
                    sim_comment_id=comment.id
                )
                core_db.add(signal)
                signal_by_comment_id[comment.id] = signal

            signal.sim_post_id = content.id
            signal.sim_creator_id = content.creator_id
            signal.category = category
            signal.author_handle = comment.author_handle
            signal.comment_text = comment.text
            signal.intent_label = intent_label
            signal.demand_points = demand_points
            signal.is_high_intent = is_high_intent

            if content.creator_id is not None:
                creator_ids.add(content.creator_id)

        # Update creator-level demand snapshots.
        creator_snapshots_updated = 0

        for creator_id in creator_ids:
            metrics = compute_creator_demand_metrics(
                sim_db,
                creator_id,
            )

            if metrics:
                _upsert_creator_snapshot(core_db, metrics)
                creator_snapshots_updated += 1

        # Make newly added and updated signals available to queries.
        core_db.flush()

        # Update category-level demand snapshots.
        category_snapshots_updated = 0

        for category in categories:
            signals = (
                core_db.query(AudienceCommentSignal)
                .filter(
                    AudienceCommentSignal.category == category
                )
                .all()
            )

            total_comments = len(signals)

            high_intent_comments = sum(
                1 for signal in signals if signal.is_high_intent
            )

            total_demand_points = sum(
                float(signal.demand_points or 0)
                for signal in signals
            )

            snapshot = (
                core_db.query(DemandSnapshot)
                .filter(
                    DemandSnapshot.scope_type == "category",
                    DemandSnapshot.scope_key == category.lower(),
                )
                .first()
            )

            if snapshot is None:
                snapshot = DemandSnapshot(
                    scope_type="category",
                    scope_key=category.lower(),
                    category=category,
                )
                core_db.add(snapshot)

            snapshot.category = category
            snapshot.total_comments = total_comments
            snapshot.high_intent_comments = high_intent_comments

            snapshot.demand_score = round(
                min(
                    100.0,
                    total_demand_points * 2.5
                    + high_intent_comments * 5.0,
                ),
                2,
            )

            snapshot.updated_at = datetime.utcnow()

            category_snapshots_updated += 1

        # These are separate databases, so they cannot share
        # one normal SQLAlchemy transaction.
        sim_db.commit()
        core_db.commit()

        return {
            "synced_comments": len(comment_rows),
            "creator_snapshots_updated": creator_snapshots_updated,
            "category_snapshots_updated": category_snapshots_updated,
        }

    except Exception:
        sim_db.rollback()
        core_db.rollback()
        raise


@router.post("/creators/recompute-scores")
def recompute_creator_scores(
    sim_db: Session = Depends(get_sim_db),
    core_db: Session = Depends(get_core_db),
):
    """Recalculate promotion scores and listings for all creators."""

    try:
        creators = (
            sim_db.query(SimCreator)
            .order_by(SimCreator.id.asc())
            .all()
        )

        updated = 0

        for creator in creators:
            listing = sync_creator_promotion_listing(
                sim_db,
                core_db,
                creator.id,
            )

            if listing is not None:
                updated += 1

        sim_db.commit()
        core_db.commit()

        return {"creators_updated": updated}

    except Exception:
        sim_db.rollback()
        core_db.rollback()
        raise
