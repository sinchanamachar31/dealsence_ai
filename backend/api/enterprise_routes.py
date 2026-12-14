
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.sim_db import get_sim_db
from backend.database.core_db import get_core_db
from backend.models.sim_models import SimActivityLog, SimCreator
from backend.models.core_models import (
    CreatorPromotionListing,
    DealPromotion,
    Enterprise,
)
from backend.api.internal_bridge import sync_creator_promotion_listing


router = APIRouter(
    prefix="/api/enterprise",
    tags=["Enterprise & Promotions"],
)


# ---------------------------------------------------------
# REQUEST MODELS
# ---------------------------------------------------------

class EnterpriseCreate(BaseModel):
    company_name: str = Field(min_length=1, max_length=120)
    industry: str = Field(min_length=1, max_length=80)
    target_categories: str = Field(
        default="Healthy Food & Nutrition,Clean Skincare & Beauty,Home Fitness & Strength"
    )
    monthly_budget: float = Field(default=50000.0, ge=0)
    contact_email: Optional[str] = None


class PromotionCreate(BaseModel):
    enterprise_id: int
    title: str = Field(min_length=1, max_length=180)
    product_name: str = Field(min_length=1, max_length=180)
    category: str = Field(min_length=1, max_length=80)
    compensation_model: str = Field(default="hybrid")
    flat_fee: float = Field(default=2500.0, ge=0)
    commission_pct: float = Field(default=12.0, ge=0, le=100)
    min_demand_score: float = Field(default=0.0, ge=0, le=100)
    status: str = Field(default="active")


class AssignPromotionRequest(BaseModel):
    enterprise_id: int
    promotion_id: Optional[int] = None
    agreed_fee: Optional[float] = Field(default=None, ge=0)
    promotion_status: str = Field(default="assigned")


# ---------------------------------------------------------
# HELPER FUNCTIONS
# ---------------------------------------------------------

def _clean_required(value: str, field_name: str) -> str:
    cleaned = value.strip()

    if not cleaned:
        raise HTTPException(
            status_code=422,
            detail=f"{field_name} cannot be empty.",
        )

    return cleaned


def _ensure_starter_enterprise(core_db: Session) -> Enterprise:
    existing = (
        core_db.query(Enterprise)
        .order_by(Enterprise.id.asc())
        .first()
    )

    if existing:
        return existing

    starter = Enterprise(
        company_name="DealSense Partner Brands",
        industry="Consumer & Lifestyle",
        target_categories=(
            "Healthy Food & Nutrition,"
            "Clean Skincare & Beauty,"
            "Home Fitness & Strength,"
            "Tech & Student Productivity,"
            "Sustainable Home & Decor"
        ),
        monthly_budget=150000.0,
        contact_email="partnerships@dealsense.demo",
    )

    try:
        core_db.add(starter)
        core_db.commit()
        core_db.refresh(starter)
        return starter
    except Exception:
        core_db.rollback()
        raise


def _ensure_listings_populated(
    sim_db: Session,
    core_db: Session,
) -> None:
    """Create listings only for creators that do not have one yet."""

    creators = (
        sim_db.query(SimCreator)
        .filter(SimCreator.is_active.is_(True))
        .order_by(SimCreator.id.asc())
        .all()
    )

    if not creators:
        return

    existing_ids = {
        row[0]
        for row in (
            core_db.query(CreatorPromotionListing.sim_creator_id)
            .all()
        )
    }

    try:
        for creator in creators:
            if creator.id in existing_ids:
                continue

            sync_creator_promotion_listing(
                sim_db,
                core_db,
                creator.id,
            )

        sim_db.commit()
        core_db.commit()

    except Exception:
        sim_db.rollback()
        core_db.rollback()
        raise


def _listing_payload(item: CreatorPromotionListing) -> dict:
    return {
        "id": item.id,
        "sim_creator_id": item.sim_creator_id,
        "creator_handle": item.creator_handle,
        "creator_name": item.creator_name,
        "niche": item.niche,
        "followers": item.followers,
        "engagement_rate": item.engagement_rate,
        "total_comments_tracked": item.total_comments_tracked,
        "high_intent_comments": item.high_intent_comments,
        "audience_demand_score": item.audience_demand_score,
        "promotion_fit_score": item.promotion_fit_score,
        "recommended_fee": item.recommended_fee,
        "available_for_promo": item.available_for_promo,
        "promotion_status": item.promotion_status,
        "enterprise_id": item.enterprise_id,
        "promotion_id": item.promotion_id,
        "updated_at": (
            item.updated_at.isoformat()
            if item.updated_at
            else None
        ),
    }


# ---------------------------------------------------------
# ENTERPRISE ENDPOINTS
# ---------------------------------------------------------

@router.get("/enterprises")
def list_enterprises(
    core_db: Session = Depends(get_core_db),
):
    _ensure_starter_enterprise(core_db)

    enterprises = (
        core_db.query(Enterprise)
        .order_by(Enterprise.id.asc())
        .all()
    )

    return [
        {
            "id": enterprise.id,
            "company_name": enterprise.company_name,
            "industry": enterprise.industry,
            "target_categories": enterprise.target_categories,
            "monthly_budget": enterprise.monthly_budget,
            "contact_email": enterprise.contact_email,
            "created_at": (
                enterprise.created_at.isoformat()
                if enterprise.created_at
                else None
            ),
        }
        for enterprise in enterprises
    ]


@router.post("/enterprises")
def create_enterprise(
    payload: EnterpriseCreate,
    core_db: Session = Depends(get_core_db),
):
    enterprise = Enterprise(
        company_name=_clean_required(
            payload.company_name,
            "Company name",
        ),
        industry=_clean_required(
            payload.industry,
            "Industry",
        ),
        target_categories=payload.target_categories.strip(),
        monthly_budget=payload.monthly_budget,
        contact_email=(
            payload.contact_email.strip()
            if payload.contact_email
            else None
        ),
    )

    try:
        core_db.add(enterprise)
        core_db.commit()
        core_db.refresh(enterprise)

        return {
            "id": enterprise.id,
            "company_name": enterprise.company_name,
            "industry": enterprise.industry,
            "target_categories": enterprise.target_categories,
            "monthly_budget": enterprise.monthly_budget,
            "contact_email": enterprise.contact_email,
        }

    except Exception:
        core_db.rollback()
        raise


# ---------------------------------------------------------
# PROMOTION ENDPOINTS
# ---------------------------------------------------------

@router.get("/promotions")
def list_promotions(
    enterprise_id: Optional[int] = Query(default=None),
    category: Optional[str] = Query(default=None),
    core_db: Session = Depends(get_core_db),
):
    _ensure_starter_enterprise(core_db)

    query = core_db.query(DealPromotion)

    if enterprise_id is not None:
        query = query.filter(
            DealPromotion.enterprise_id == enterprise_id
        )

    if category and category.strip():
        query = query.filter(
            DealPromotion.category.ilike(
                f"%{category.strip()}%"
            )
        )

    promotions = (
        query.order_by(DealPromotion.id.desc())
        .all()
    )

    return [
        {
            "id": promotion.id,
            "enterprise_id": promotion.enterprise_id,
            "title": promotion.title,
            "product_name": promotion.product_name,
            "category": promotion.category,
            "compensation_model": promotion.compensation_model,
            "flat_fee": promotion.flat_fee,
            "commission_pct": promotion.commission_pct,
            "min_demand_score": promotion.min_demand_score,
            "status": promotion.status,
            "created_at": (
                promotion.created_at.isoformat()
                if promotion.created_at
                else None
            ),
        }
        for promotion in promotions
    ]


@router.post("/promotions")
def create_promotion(
    payload: PromotionCreate,
    core_db: Session = Depends(get_core_db),
):
    enterprise = (
        core_db.query(Enterprise)
        .filter(Enterprise.id == payload.enterprise_id)
        .first()
    )

    if not enterprise:
        raise HTTPException(
            status_code=404,
            detail="Enterprise not found.",
        )

    promotion = DealPromotion(
        enterprise_id=payload.enterprise_id,
        title=_clean_required(payload.title, "Title"),
        product_name=_clean_required(
            payload.product_name,
            "Product name",
        ),
        category=_clean_required(
            payload.category,
            "Category",
        ),
        compensation_model=payload.compensation_model.strip(),
        flat_fee=payload.flat_fee,
        commission_pct=payload.commission_pct,
        min_demand_score=payload.min_demand_score,
        status=payload.status.strip(),
    )

    try:
        core_db.add(promotion)
        core_db.commit()
        core_db.refresh(promotion)

        return {
            "id": promotion.id,
            "enterprise_id": promotion.enterprise_id,
            "title": promotion.title,
            "product_name": promotion.product_name,
            "category": promotion.category,
            "compensation_model": promotion.compensation_model,
            "flat_fee": promotion.flat_fee,
            "commission_pct": promotion.commission_pct,
            "min_demand_score": promotion.min_demand_score,
            "status": promotion.status,
        }

    except Exception:
        core_db.rollback()
        raise


# ---------------------------------------------------------
# CREATOR LISTING ENDPOINT
# ---------------------------------------------------------

@router.get("/creators")
def list_enterprise_creators(
    niche: Optional[str] = Query(default=None),
    min_demand_score: float = Query(default=0.0, ge=0),
    available_only: bool = Query(default=False),
    promotion_status: Optional[str] = Query(default=None),
    sort_by: str = Query(default="promotion_fit_score"),
    limit: int = Query(default=50, ge=1, le=200),
    sim_db: Session = Depends(get_sim_db),
    core_db: Session = Depends(get_core_db),
):
    _ensure_listings_populated(sim_db, core_db)

    active_ids = [cid for cid, in sim_db.query(SimCreator.id).filter(SimCreator.is_active.is_(True))]
    query = core_db.query(CreatorPromotionListing).filter(
        CreatorPromotionListing.sim_creator_id.in_(active_ids),
        CreatorPromotionListing.audience_demand_score
        >= min_demand_score
    )

    if niche and niche.strip():
        query = query.filter(
            CreatorPromotionListing.niche.ilike(
                f"%{niche.strip()}%"
            )
        )

    if available_only:
        query = query.filter(
            CreatorPromotionListing.available_for_promo.is_(True)
        )

    if promotion_status and promotion_status.strip():
        query = query.filter(
            CreatorPromotionListing.promotion_status
            == promotion_status.strip()
        )

    sort_columns = {
        "promotion_fit_score": (
            CreatorPromotionListing.promotion_fit_score
        ),
        "audience_demand_score": (
            CreatorPromotionListing.audience_demand_score
        ),
        "follower_count": CreatorPromotionListing.followers,
        "engagement_rate": CreatorPromotionListing.engagement_rate,
    }

    sort_column = sort_columns.get(
        sort_by,
        CreatorPromotionListing.promotion_fit_score,
    )

    items = (
        query.order_by(
            sort_column.desc(),
            CreatorPromotionListing.id.asc(),
        )
        .limit(limit)
        .all()
    )

    return [
        _listing_payload(item)
        for item in items
    ]


# ---------------------------------------------------------
# ASSIGN PROMOTION TO CREATOR
# ---------------------------------------------------------

@router.post("/creators/{sim_creator_id}/assign-promotion")
def assign_creator_promotion(
    sim_creator_id: int,
    payload: AssignPromotionRequest,
    sim_db: Session = Depends(get_sim_db),
    core_db: Session = Depends(get_core_db),
):
    # Confirm that the creator exists.
    creator = (
        sim_db.query(SimCreator)
        .filter(SimCreator.id == sim_creator_id, SimCreator.is_active.is_(True))
        .first()
    )

    if not creator:
        raise HTTPException(
            status_code=404,
            detail="Creator not found.",
        )

    # Confirm that the enterprise exists.
    enterprise = (
        core_db.query(Enterprise)
        .filter(Enterprise.id == payload.enterprise_id)
        .first()
    )

    if not enterprise:
        raise HTTPException(
            status_code=404,
            detail="Enterprise not found.",
        )

    # If a promotion ID is supplied, verify ownership.
    if payload.promotion_id is not None:
        promotion = (
            core_db.query(DealPromotion)
            .filter(
                DealPromotion.id == payload.promotion_id,
                DealPromotion.enterprise_id == payload.enterprise_id,
            )
            .first()
        )

        if not promotion:
            raise HTTPException(
                status_code=404,
                detail="Promotion not found for this enterprise.",
            )

    # Find the creator's promotion listing.
    listing = (
        core_db.query(CreatorPromotionListing)
        .filter(
            CreatorPromotionListing.sim_creator_id == sim_creator_id
        )
        .first()
    )

    if not listing:
        # Create the listing if it does not exist.
        listing = sync_creator_promotion_listing(
            sim_db,
            core_db,
            sim_creator_id,
        )

    if not listing:
        raise HTTPException(
            status_code=404,
            detail="Creator promotion listing could not be created.",
        )

    status_value = _clean_required(
        payload.promotion_status,
        "Promotion status",
    )

    listing.enterprise_id = payload.enterprise_id
    listing.promotion_id = payload.promotion_id
    listing.promotion_status = status_value
    listing.available_for_promo = status_value.lower() == "available"

    if payload.agreed_fee is not None:
        listing.recommended_fee = payload.agreed_fee

    listing.updated_at = datetime.utcnow()

    activity = SimActivityLog(
        creator_id=sim_creator_id,
        event_type="promotion_assigned",
        description=(
            f"{enterprise.company_name} assigned promotion to "
            f"{listing.creator_handle} ({listing.promotion_status})"
        ),
    )

    try:
        sim_db.add(activity)

        # Separate database sessions: these commits are not atomic.
        core_db.commit()
        sim_db.commit()

        core_db.refresh(listing)

        return {
            "message": "Creator promotion updated.",
            "listing": _listing_payload(listing),
        }

    except Exception:
        core_db.rollback()
        sim_db.rollback()
        raise
