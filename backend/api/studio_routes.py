"""Profile-only discovery through the existing read-only social session."""
import json
import os
import secrets
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ConfigDict, Field, BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api.match_routes import TargetText, MatchRequest
from backend.database.sim_db import get_sim_db
from backend.models.sim_models import SimCreator
from backend.services import instagram_ai_bridge as bridge

router = APIRouter(prefix="/api/instagram/studio", tags=["Match Studio"])
bearer = HTTPBearer(auto_error=False)
REPORT = Path(__file__).resolve().parents[2] / "dealsense/ai_engine/evaluation/phase6_results.json"


class Brief(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    product_name: TargetText
    category: TargetText
    description: str = Field(min_length=1, max_length=2000)
    budget: float = Field(gt=0, allow_inf_nan=False)
    strict_budget: bool = False
    target_location: TargetText | None = None
    target_gender: TargetText | None = None
    target_age_range: str | None = Field(None, pattern=r"^\d{1,3}(-\d{1,3}|\+)$")
    target_interests: list[TargetText] = Field(default_factory=list, max_length=20)
    tier: Literal["any", "nano", "micro", "macro", "mega"] = "any"
    top_k: int = Field(default=8, ge=1, le=25)


def protected(request: Request):
    return any(getattr(request.app.state, name, None) is not None
               for name in ("pg_runtime", "audience_runtime"))


def authorize(request: Request, token: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if protected(request):
        expected = os.getenv("DEALSENSE_STUDIO_READ_TOKEN", "")
        if not expected:
            raise HTTPException(503, "Studio read access is not configured.")
        if not token or not secrets.compare_digest(expected.encode(), token.credentials.encode()):
            raise HTTPException(401, "Studio read token required.", headers={"WWW-Authenticate": "Bearer"})


def profiles(db: Session):
    """No relationships, core listings, contact fields, comments or implicit flushes."""
    c = SimCreator
    query = select(c.id, c.handle, c.display_name, c.bio, c.niche, c.follower_count,
                   c.engagement_rate, c.audience_age, c.audience_gender_distribution,
                   c.audience_location).where(c.is_active.is_(True)).order_by(c.id)
    with db.no_autoflush:
        return [dict(row) for row in db.execute(query).mappings()
                if row.handle and row.handle.strip() and row.niche and row.niche.strip()]


@router.get("/status")
def status(request: Request, response: Response, db: Session = Depends(get_sim_db)):
    """Aggregate availability and the checked-in offline benchmark only."""
    response.headers["Cache-Control"] = "no-store"
    try:
        report = json.loads(REPORT.read_text(encoding="utf-8"))
        evaluation = {"source": report["source"], "creator_count": report["creator_count"],
                      "metrics": {name: report["summary"][name] for name in
                                  ("category", "tfidf", "minilm", "hybrid", "max_reach",
                                   "min_cost_per_click", "max_engagement")}}
    except (OSError, ValueError, KeyError):
        evaluation = None
    with db.no_autoflush:
        count = db.query(SimCreator.id).filter(SimCreator.is_active.is_(True)).count()
    return {"database": db.get_bind().dialect.name, "active_creators": count,
            "token_required": protected(request), "initialized": bridge.is_engine_initialized(),
            "local_model": (REPORT.parents[1] / "artifacts/models/all-MiniLM-L6-v2/model.safetensors").is_file(),
            "evaluation": evaluation}


@router.post("/recommend", dependencies=[Depends(authorize)])
def recommend(brief: Brief, response: Response, db: Session = Depends(get_sim_db)):
    """Rank only active simulated profiles. No comment or consent evidence is consumed."""
    response.headers["Cache-Control"] = "no-store"
    try:
        MatchRequest.validate_age(brief.target_age_range)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    rows = profiles(db)
    result = {"basis": "discovery_only", "authorized_demand_evidence": False,
              "candidate_count": len(rows), "results": []}
    if not rows:
        return result
    try:
        candidates = bridge.adapt_creators_for_ai(rows)
        product, _ = bridge.prepare_enriched_product({
            "product_name": brief.product_name, "product_category": brief.category,
            "product_description": brief.description, "marketing_budget": brief.budget,
            "target_customer_gender": brief.target_gender, "target_customer_age": brief.target_age_range,
            "target_customer_interests": brief.target_interests, "target_location": brief.target_location,
        })
        bundle = bridge.get_matching_engine().recommend_paginated(
            product_profile=product, external_candidates=candidates, candidate_source="instagram_backend",
            preferred_tier=brief.tier, strict_budget=brief.strict_budget, page_size=brief.top_k,
            matching_mode="hybrid")
    except ImportError as exc:
        raise HTTPException(503, "Studio ML libraries unavailable.") from exc
    except ValueError as exc:
        raise HTTPException(422, "Check the campaign inputs and creator data.") from exc
    by_id = {str(row["id"]): row for row in rows}
    for item in bundle["results"]:
        row = by_id[item["external_creator_id"]]
        item["audience_evidence"] = {
            "age": bool(row["audience_age"]), "gender": bool(row["audience_gender_distribution"]),
            "location": bool(row["audience_location"]), "interests": False,
        }
        result["results"].append(item)
    return result
