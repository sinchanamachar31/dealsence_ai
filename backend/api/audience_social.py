
"""Native social actions. Legacy engagement and original comments remain immutable."""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, func, insert, select, update

from backend.api.audience_accounts import runtime_for
from backend.services import audience_auth as auth

router = APIRouter(prefix="/api/community")


class CommentText(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class NewComment(CommentText):
    parent_id: UUID | None = None


class Toggle(BaseModel):
    active: bool


def active_target(db, tables, *, content_id=None, creator_id=None, lock=False):
    query = select(tables.creators.c.id).where(tables.creators.c.is_active.is_(True))
    if content_id is not None:
        query = query.join(tables.content, tables.content.c.creator_id == tables.creators.c.id)
        query = query.where(tables.content.c.id == content_id)
        if "state" in tables.content.c:
            query = query.where(tables.content.c.state == "published", tables.content.c.timestamp_status == "verified")
    else:
        query = query.where(tables.creators.c.id == creator_id)
    target = db.scalar(query.with_for_update() if lock else query)
    if target is None:
        raise HTTPException(404, "This content or creator is unavailable.")
    return target


def actor(db, request, runtime):
    session = auth.require_session(db, request, runtime, "social", write=True)
    if session["role"] not in {"creator", "audience"}:
        raise HTTPException(403, "This account cannot perform social actions.")
    return session["account_id"]


def viewer(db, request, runtime):
    try:
        return auth.require_session(db, request, runtime, "social")["account_id"]
    except HTTPException as error:
        if error.status_code == 401:
            return None
        raise


def log_event(db, tables, kind, account, creator, *, content=None, comment=None, revision=None):
    db.execute(insert(tables.outbox).values(id=str(uuid4()), kind=kind,
        account_id=account, creator_id=creator, content_id=content, comment_id=comment,
        revision=revision, occurred_at=auth.now()))


def count(db, table, condition):
    return db.scalar(select(func.count()).select_from(table).where(condition))


@router.get("/content/{content_id}")
def content_state(content_id: int, request: Request, response: Response, include_comments: bool = False):
    runtime = runtime_for(request)
    tables = runtime.schema
    comments, revisions, accounts = tables.comments, tables.revisions, tables.accounts["social"]
    response.headers["Cache-Control"] = "no-store"
    with runtime.transaction() as db:
        active_target(db, tables, content_id=content_id)
        account = viewer(db, request, runtime)
        rows = db.execute(select(comments, revisions.c.body, accounts.c.username).join(
            revisions, and_(comments.c.id == revisions.c.comment_id,
                            comments.c.current_revision == revisions.c.revision)
        ).join(accounts, accounts.c.id == comments.c.account_id).where(
            comments.c.content_id == content_id
        ).order_by(comments.c.created_at, comments.c.id)).mappings().all() if include_comments else []
        state = {"observed_likes": count(db, tables.likes, tables.likes.c.content_id == content_id),
                 "observed_comments": count(db, comments, and_(comments.c.content_id == content_id,
                     comments.c.deleted_at.is_(None)))}
        for kind, table in (("liked", tables.likes), ("saved", tables.saves)):
            state[kind] = bool(account and db.scalar(select(table.c.account_id).where(
                table.c.content_id == content_id, table.c.account_id == account)))
        state["comments"] = [
            {"id": row["id"], "parent_id": row["parent_id"], "provenance": "native_verified",
             "author_handle": "@" + row["username"], "text": row["body"],
             "created_at": datetime.fromtimestamp(row["created_at"], timezone.utc).isoformat(),
             "deleted": row["deleted_at"] is not None,
             "owned": row["account_id"] == account and row["deleted_at"] is None}
            for row in rows
        ]
        return state


@router.get("/creators/{creator_id}")
def follow_state(creator_id: int, request: Request, response: Response):
    runtime = runtime_for(request)
    table = runtime.schema.follows
    response.headers["Cache-Control"] = "no-store"
    with runtime.transaction() as db:
        active_target(db, runtime.schema, creator_id=creator_id)
        account = viewer(db, request, runtime)
        return {"followed": bool(account and db.scalar(select(table.c.account_id).where(
            table.c.creator_id == creator_id, table.c.account_id == account))),
            "observed_followers": count(db, table, table.c.creator_id == creator_id)}


def toggle(request, action, target, active):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    auth.rate_limit(runtime, "social", request, "interaction", maximum=45)
    tables = runtime.schema
    table = {"like": tables.likes, "save": tables.saves, "follow": tables.follows}[action]
    field = table.c.creator_id if action == "follow" else table.c.content_id
    content = None if action == "follow" else target
    with runtime.transaction(write=True) as db:
        account = actor(db, request, runtime)
        creator = active_target(db, tables, creator_id=target, content_id=content, lock=True)
        condition = and_(field == target, table.c.account_id == account)
        exists = bool(db.scalar(select(table.c.account_id).where(condition)))
        if exists != active:
            if active:
                db.execute(insert(table).values(account_id=account, created_at=auth.now(), **{field.name: target}))
            else:
                db.execute(delete(table).where(condition))
            log_event(db, tables, action if active else "un" + action, account, creator, content=content)
        return {"active": active, "observed": count(db, table, field == target) if action != "save" else None}


@router.put("/content/{content_id}/{action}")
def content_toggle(content_id: int, action: Literal["like", "save"], form: Toggle, request: Request):
    return toggle(request, action, content_id, form.active)


@router.put("/creators/{creator_id}/follow")
def follow_toggle(creator_id: int, form: Toggle, request: Request):
    return toggle(request, "follow", creator_id, form.active)


def comment_body(form):
    body = form.text.strip()
    if not body:
        raise HTTPException(422, "Enter a comment.")
    return body


@router.post("/content/{content_id}/comments", status_code=201)
def add_comment(content_id: int, form: NewComment, request: Request):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    auth.rate_limit(runtime, "social", request, "comment", maximum=12)
    tables = runtime.schema
    body, cid, timestamp = comment_body(form), str(uuid4()), auth.now()
    parent = str(form.parent_id) if form.parent_id else None
    with runtime.transaction(write=True) as db:
        account = actor(db, request, runtime)
        creator = active_target(db, tables, content_id=content_id, lock=True)
        if parent:
            row = db.execute(select(tables.comments).where(tables.comments.c.id == parent,
                tables.comments.c.content_id == content_id).with_for_update()).mappings().one_or_none()
            if not row or row["deleted_at"] is not None or row["parent_id"] is not None:
                raise HTTPException(422, "Reply to an available top-level comment on this post.")
        db.execute(insert(tables.comments).values(id=cid, content_id=content_id, account_id=account,
            parent_id=parent, current_revision=1, created_at=timestamp))
        db.execute(insert(tables.revisions).values(comment_id=cid, revision=1, body=body, created_at=timestamp))
        log_event(db, tables, "comment_created", account, creator, content=content_id, comment=cid, revision=1)
    return {"id": cid}


def revise_comment(content_id, comment_id, request, body):
    runtime = runtime_for(request)
    auth.require_origin(request, runtime)
    auth.rate_limit(runtime, "social", request, "comment", maximum=12)
    tables = runtime.schema
    timestamp = auth.now()
    comment = str(comment_id)
    with runtime.transaction(write=True) as db:
        account = actor(db, request, runtime)
        creator = active_target(db, tables, content_id=content_id, lock=True)
        row = db.execute(select(tables.comments).where(tables.comments.c.id == comment,
            tables.comments.c.content_id == content_id).with_for_update()).mappings().one_or_none()
        if not row or row["deleted_at"] is not None:
            raise HTTPException(404, "Comment unavailable.")
        if row["account_id"] != account:
            raise HTTPException(403, "Only the author can change this comment.")
        revision = row["current_revision"] + 1
        db.execute(insert(tables.revisions).values(comment_id=comment, revision=revision,
            body=body, created_at=timestamp))
        db.execute(update(tables.comments).where(tables.comments.c.id == comment).values(
            current_revision=revision, deleted_at=timestamp if body is None else None))
        log_event(db, tables, "comment_deleted" if body is None else "comment_edited", account,
                  creator, content=content_id, comment=comment, revision=revision)
    return {"id": comment, "revision": revision}


@router.patch("/content/{content_id}/comments/{comment_id}")
def edit_comment(content_id: int, comment_id: UUID, form: CommentText, request: Request):
    return revise_comment(content_id, comment_id, request, comment_body(form))


@router.delete("/content/{content_id}/comments/{comment_id}")
def delete_comment(content_id: int, comment_id: UUID, request: Request):
    return revise_comment(content_id, comment_id, request, None)
