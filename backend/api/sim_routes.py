from itertools import islice
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy import func, or_, text

from backend.database.creator_media_ds02d import (
    resolve_content_media_paths,
    resolve_creator_avatar_url,
)
from backend.database.sim_db import get_sim_db as get_db
from backend.models.sim_models import (
    SimComment,
    SimContent,
    SimCreator,
)

from backend.services.simulation_feed import diversified_content_ids
from backend.services.username_registry import resolve_creator


router = APIRouter(prefix="/api/sim", tags=["Simulation"])


class DemoAuthRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)
    email: Optional[str] = None


def _comment_payload(comment):
    return {
        "id": comment.id,
        "content_id": comment.content_id,
        "author_handle": comment.author_handle,
        "text": comment.text,
        "intent_label": comment.intent_label,
        "created_at": comment.created_at,
    }


def _content_payload(content, include_creator=False):
    creator_active = bool(content.creator.is_active) if content.creator else True
    thumbnail_path, video_path = resolve_content_media_paths(
        content.id,
        content.thumbnail_path,
        content.video_path,
        is_active=creator_active,
    )
    payload = {
        "id": content.id,
        "creator_id": content.creator_id,
        "content_slug": content.content_slug,
        "media_type": content.media_type,
        "category": content.category,
        "thumbnail_path": thumbnail_path,
        "video_path": video_path,
        "caption": content.caption,
        "views": content.views,
        "likes": content.likes,
        "comments_count": content.comments_count,
        "posted_at": content.posted_at,
        "comments": [_comment_payload(comment) for comment in content.comments],
    }
    if include_creator:
        payload["creator"] = {
            "id": content.creator.id,
            "handle": content.creator.handle,
            "display_name": content.creator.display_name,
            "niche": content.creator.niche,
            "avatar_url": resolve_creator_avatar_url(
                content.creator.id,
                content.creator.avatar_url,
                is_active=bool(content.creator.is_active),
            ),
            "is_demo_creator": content.creator.is_demo_creator,
            "is_active": content.creator.is_active,
            "spotlight_order": content.creator.spotlight_order,
        }
    return payload


def _creator_payload(creator, include_contents=False):
    payload = {
        "id": creator.id,
        "handle": creator.handle,
        "display_name": creator.display_name,
        "login_email": creator.login_email,
        "niche": creator.niche,
        "platform": creator.platform,
        "bio": creator.bio,
        "avatar_url": resolve_creator_avatar_url(
            creator.id,
            creator.avatar_url,
            is_active=bool(creator.is_active),
        ),
        "follower_count": creator.follower_count,
        "engagement_rate": creator.engagement_rate,
        "is_demo_creator": creator.is_demo_creator,
        "is_active": creator.is_active,
        "spotlight_order": creator.spotlight_order,
        "data_source": getattr(creator, "data_source", None) or "simulated_instagram",
        "audience_age": creator.audience_age,
        "audience_gender_distribution": creator.audience_gender_distribution,
        "audience_location": creator.audience_location,
        "previous_brand_collaborations": creator.previous_brand_collaborations,
        "created_at": creator.created_at,
    }
    if include_contents:
        payload["contents"] = [
            _content_payload(content) for content in creator.contents
        ]
    return payload


@router.get("/creators")
def list_creators(
    search: str | None = None,
    niche: str | None = None,
    is_demo: bool | None = None,
    limit: int = 120,
    db: Session = Depends(get_db),
    demo_only: bool | None = None,
    include_contents: bool = False,
):
    query = db.query(SimCreator).filter(SimCreator.is_active.is_(True))
    if include_contents:
        query = query.options(
            selectinload(SimCreator.contents).selectinload(SimContent.comments)
        )
    if is_demo is not None:
        query = query.filter(SimCreator.is_demo_creator == is_demo)
    elif demo_only:
        query = query.filter(SimCreator.is_demo_creator.is_(True))
    if niche is not None:
        query = query.filter(SimCreator.niche == niche)
    if search is not None and search.strip():
        search_pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                SimCreator.handle.ilike(search_pattern),
                SimCreator.display_name.ilike(search_pattern),
                SimCreator.niche.ilike(search_pattern),
            )
        )
    creators = query.order_by(
        SimCreator.is_demo_creator.desc().nulls_last(),
        SimCreator.follower_count.desc().nulls_last(),
        SimCreator.id.asc(),
    ).limit(limit).all()
    return [
        _creator_payload(creator, include_contents=include_contents)
        for creator in creators
    ]


def _demo_session(auth_request: DemoAuthRequest):
    username = auth_request.username.strip()
    if not username:
        raise HTTPException(status_code=422, detail="Username must not be empty")
    display_name = username.replace("_", " ").replace(".", " ").title()
    return {
        "access_token": secrets.token_urlsafe(32),
        "username": username,
        "display_name": display_name,
        "role": "demo_user",
    }


@router.post("/auth/login")
def demo_login(auth_request: DemoAuthRequest):
    return _demo_session(auth_request)


@router.post("/auth/register")
def demo_register(auth_request: DemoAuthRequest):
    return _demo_session(auth_request)


@router.get("/spotlight")
def get_spotlight(db: Session = Depends(get_db)):
    creators = (
        db.query(SimCreator)
        .filter(SimCreator.is_active.is_(True), SimCreator.is_demo_creator.is_(True),
                SimCreator.spotlight_order.is_not(None))
        .order_by(SimCreator.spotlight_order, SimCreator.id)
        .all()
    )
    return [_creator_payload(creator) for creator in creators]


@router.get("/creators/{handle}")
def get_creator(handle: str, db: Session = Depends(get_db)):
    creator = resolve_creator(
        db, handle, options=(selectinload(SimCreator.contents).selectinload(SimContent.comments),)
    )
    if creator is None:
        raise HTTPException(status_code=404, detail="Creator not found")
    return _creator_payload(creator, include_contents=True)


@router.get("/content/{slug}")
def get_content(slug: str, db: Session = Depends(get_db)):
    content = (
        db.query(SimContent)
        .options(joinedload(SimContent.creator), selectinload(SimContent.comments))
        .filter(SimContent.content_slug == slug, SimContent.creator.has(SimCreator.is_active.is_(True)))
        .one_or_none()
    )
    if content is None:
        raise HTTPException(status_code=404, detail="Post not found")
    return _content_payload(content, include_creator=True)


@router.get("/feed")
def get_feed(
    demo_only: bool = True,
    niche: str | None = None,
    media_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
    through_id: int | None = Query(default=None, ge=1),
    include_window: bool = False,
    videos: bool = False,
    db: Session = Depends(get_db),
):
    query = (
        db.query(SimContent.id, SimContent.creator_id)
        .join(SimCreator)
        .filter(SimCreator.is_active.is_(True))
    )
    if demo_only:
        query = query.filter(SimCreator.is_demo_creator.is_(True))
    if niche is not None:
        query = query.filter(SimCreator.niche == niche)
    if media_type is not None:
        query = query.filter(SimContent.media_type == media_type)
    if videos:
        query = query.filter(SimContent.video_path.is_not(None), SimContent.video_path != "")
    if include_window and through_id is None:
        through_id = query.with_entities(func.max(SimContent.id)).scalar()
    if through_id is not None:
        query = query.filter(SimContent.id <= through_id)
    chronological = query.order_by(SimContent.posted_at.desc(), SimContent.id.desc()).yield_per(128)
    ids = list(islice(diversified_content_ids(chronological), offset, offset + limit + int(include_window)))
    has_more = len(ids) > limit
    ids = ids[:limit]
    if not ids:
        return {"items": [], "through_id": through_id, "has_more": False, "next_offset": offset} if include_window else []
    contents = (
        db.query(SimContent)
        .options(joinedload(SimContent.creator), selectinload(SimContent.comments))
        .filter(SimContent.id.in_(ids), SimContent.creator.has(SimCreator.is_active.is_(True)))
        .all()
    )
    by_id = {content.id: content for content in contents}
    items = [_content_payload(by_id[content_id], include_creator=True) for content_id in ids if content_id in by_id]
    if include_window:
        return {"items": items, "through_id": through_id, "has_more": has_more, "next_offset": offset + len(ids)}
    return items


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    if db.get_bind().dialect.name == "postgresql":
        return dict(db.execute(text("SELECT * FROM instagram_sim.browse_stats")).mappings().one())
    total, active, demos = db.query(
        func.count(SimCreator.id),
        func.count(SimCreator.id).filter(SimCreator.is_active.is_(True)),
        func.count(SimCreator.id).filter(SimCreator.is_active.is_(True), SimCreator.is_demo_creator.is_(True)),
    ).one()
    return {
        "demo_creators": demos,
        "active_creators": active,
        "inactive_creators": total - active,
        "total_creators": total,
        "total_contents": db.query(SimContent).count(),
        "total_comments": db.query(SimComment).count(),
    }
