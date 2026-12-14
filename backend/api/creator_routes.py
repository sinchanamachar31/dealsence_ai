from datetime import datetime, timezone
from typing import Literal, Protocol, cast

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database.core_db import get_core_db
from backend.database.sim_db import get_sim_db
from backend.models.core_models import CreatorPromotionListing
from backend.models.sim_models import SimActivityLog, SimCreator


router = APIRouter(prefix="/api/creator", tags=["Creator"])


class MutablePromotionListing(Protocol):
    promotion_status: str
    available_for_promo: bool
    updated_at: datetime


class PromotionResponse(BaseModel):
    response: Literal["accept", "decline"]


@router.post("/{sim_creator_id}/respond")
def respond_to_promotion(
    sim_creator_id: int,
    payload: PromotionResponse,
    sim_db: Session = Depends(get_sim_db),
    core_db: Session = Depends(get_core_db),
):
    creator = (
        sim_db.query(SimCreator)
        .filter(SimCreator.id == sim_creator_id, SimCreator.is_active.is_(True))
        .first()
    )
    if creator is None:
        raise HTTPException(status_code=404, detail="Creator not found")

    listing = (
        core_db.query(CreatorPromotionListing)
        .filter(CreatorPromotionListing.sim_creator_id == sim_creator_id)
        .first()
    )
    if listing is None or listing.promotion_id is None or listing.enterprise_id is None:
        raise HTTPException(status_code=404, detail="Promotion offer not found")

    target_status = "accepted" if payload.response == "accept" else "declined"
    current_status = (listing.promotion_status or "").lower()
    if current_status in {"accepted", "declined"}:
        if current_status != target_status:
            raise HTTPException(
                status_code=409,
                detail=f"This offer has already been {current_status}",
            )
        return {
            "sim_creator_id": sim_creator_id,
            "promotion_id": listing.promotion_id,
            "promotion_status": current_status,
            "available_for_promo": listing.available_for_promo,
        }
    if current_status not in {"assigned", "pending", "invited"}:
        raise HTTPException(status_code=409, detail="This offer is not awaiting a response")

    mutable_listing = cast(MutablePromotionListing, listing)
    mutable_listing.promotion_status = target_status
    mutable_listing.available_for_promo = target_status == "declined"
    mutable_listing.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    status_text = "accepted" if target_status == "accepted" else "declined"
    sim_db.add(
        SimActivityLog(
            creator_id=sim_creator_id,
            event_type=f"promotion_{target_status}",
            description=f"{creator.handle} {status_text} promotion {listing.promotion_id}",
        )
    )
    sim_db.commit()
    core_db.commit()
    core_db.refresh(listing)

    return {
        "sim_creator_id": sim_creator_id,
        "promotion_id": listing.promotion_id,
        "promotion_status": listing.promotion_status,
        "available_for_promo": listing.available_for_promo,
    }
