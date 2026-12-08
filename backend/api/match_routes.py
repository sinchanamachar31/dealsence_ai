from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.core_db import get_core_db
from backend.database.sim_db import get_sim_db
from backend.models.core_models import Enterprise, MatchFeedback
from backend.models.sim_models import SimCreator
from backend.services.matching import (
    category_baseline,
    compare_rankings,
    rank_creators,
)


router = APIRouter(prefix="/api/match", tags=["Matching"])
Objective = Literal["max_reach", "min_cost_per_click", "max_engagement"]


class MatchRequest(BaseModel):
    product_name: str = Field(min_length=1, max_length=180)
    category: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=2000)
    budget: float = Field(ge=0)
    objective: Objective
    top_k: int = Field(default=10, ge=1, le=100)


class MatchWhatIfRequest(MatchRequest):
    comparison_objective: Objective = "max_reach"
    weights: dict[str, float] | None = None


class MatchFeedbackRequest(BaseModel):
    enterprise_id: int = Field(ge=1)
    sim_creator_id: int = Field(ge=1)
    product_name: str = Field(min_length=1, max_length=180)
    decision: Literal["accept", "reject"]
    reason: str = Field(min_length=1, max_length=1000)


def _rank(payload: MatchRequest, core_db: Session, sim_db: Session, weights=None):
    try:
        return rank_creators(
            product_name=payload.product_name,
            category=payload.category,
            description=payload.description,
            budget=payload.budget,
            objective=payload.objective,
            top_k=payload.top_k,
            core_db=core_db,
            sim_db=sim_db,
            weights=weights,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("")
def match_creators(
    payload: MatchRequest,
    core_db: Session = Depends(get_core_db),
    sim_db: Session = Depends(get_sim_db),
):
    return _rank(payload, core_db, sim_db)


@router.post("/whatif")
def match_what_if(
    payload: MatchWhatIfRequest,
    core_db: Session = Depends(get_core_db),
    sim_db: Session = Depends(get_sim_db),
):
    original = payload.model_copy(update={"objective": payload.comparison_objective})
    before = _rank(original, core_db, sim_db)
    after = _rank(payload, core_db, sim_db, weights=payload.weights)
    return {
        "comparison_objective": payload.comparison_objective,
        "objective": payload.objective,
        "weights": after["weights"],
        "embedding_engine": after["embedding_engine"],
        "old_top_creator_id": before["results"][0]["sim_creator_id"] if before["results"] else None,
        "new_top_creator_id": after["results"][0]["sim_creator_id"] if after["results"] else None,
        "results": after["results"],
        "changes": compare_rankings(before, after),
    }


@router.post("/feedback")
def create_match_feedback(
    payload: MatchFeedbackRequest,
    core_db: Session = Depends(get_core_db),
    sim_db: Session = Depends(get_sim_db),
):
    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(status_code=422, detail="Reason must not be blank.")
    if core_db.query(Enterprise.id).filter(Enterprise.id == payload.enterprise_id).first() is None:
        raise HTTPException(status_code=404, detail="Enterprise not found.")
    if sim_db.query(SimCreator.id).filter(SimCreator.id == payload.sim_creator_id).first() is None:
        raise HTTPException(status_code=404, detail="Creator not found.")

    feedback = MatchFeedback(
        enterprise_id=payload.enterprise_id,
        sim_creator_id=payload.sim_creator_id,
        product_name=payload.product_name.strip(),
        decision=payload.decision,
        reason=reason,
    )
    core_db.add(feedback)
    core_db.commit()
    core_db.refresh(feedback)
    return {
        "id": feedback.id,
        "enterprise_id": feedback.enterprise_id,
        "sim_creator_id": feedback.sim_creator_id,
        "product_name": feedback.product_name,
        "decision": feedback.decision,
        "reason": feedback.reason,
        "created_at": feedback.created_at,
    }


@router.get("/feedback/summary")
def get_feedback_summary(core_db: Session = Depends(get_core_db)):
    return {
        "accepted": core_db.query(MatchFeedback).filter(MatchFeedback.decision == "accept").count(),
        "rejected": core_db.query(MatchFeedback).filter(MatchFeedback.decision == "reject").count(),
        "total": core_db.query(MatchFeedback).count(),
    }


@router.get("/baseline")
def get_category_baseline(
    category: str = Query(min_length=1, max_length=80),
    top_k: int = Query(default=10, ge=1, le=100),
    core_db: Session = Depends(get_core_db),
):
    return category_baseline(category, top_k, core_db)
