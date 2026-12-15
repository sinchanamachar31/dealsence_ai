
"""Social-authoritative consent and the shared current-evidence gateway."""
from datetime import timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import and_, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from backend.services.audience_auth import now

DAY = 86400
REQUEST_TTL = 900
GRANT_TTL = 30 * DAY
PURPOSE = "comment_observation"
READ_SCOPES = frozenset({"profile.read", "content.read", "comments.read"})
SCOPES = READ_SCOPES | {"engagement.aggregate.read", "engagement.actor.read", "audience.public.read"}
IDENTITY_SCOPES = {"engagement.actor.read", "audience.public.read"}
COMMENT_KINDS = ("comment_created", "comment_edited", "comment_deleted")


def validate_scopes(values):
    scopes = set(values)
    if (len(scopes) != len(values) or not READ_SCOPES <= scopes <= SCOPES
        or ("engagement.actor.read" in scopes and "engagement.aggregate.read" not in scopes)
        or ("audience.public.read" in scopes and "engagement.actor.read" not in scopes)):
        raise HTTPException(422, "Select the required comment scopes and include dependencies for any actor permissions.")
    return sorted(scopes)


def row(db, query):
    return db.execute(query).mappings().one_or_none()


def insert_unique(db, table, values, keys):
    builder = pg_insert if db.dialect.name == "postgresql" else sqlite_insert
    return db.execute(builder(table).values(**values).on_conflict_do_nothing(index_elements=keys))


def live_links(schema):
    s = schema.source
    social, core, link = s.accounts["social"], s.accounts["core"], s.links
    return select(link, s.creators.c.handle).join(s.creators, s.creators.c.id == link.c.creator_id).join(
        s.owners, and_(s.owners.c.creator_id == link.c.creator_id, s.owners.c.account_id == link.c.social_account_id)
    ).join(social, social.c.id == link.c.social_account_id).join(core, core.c.id == link.c.core_account_id).where(
        link.c.ended_at.is_(None), s.creators.c.is_active.is_(True), social.c.active.is_(True),
        core.c.active.is_(True), social.c.role == "creator", core.c.role == "creator")


def lock_creator(db, s, creator_id):
    return db.scalar(select(s.creators.c.id).where(s.creators.c.id == creator_id).with_for_update(of=s.creators))


def link_by_id(db, schema, link_id, *, lock=False):
    link = schema.source.links
    if lock:
        creator = db.scalar(select(link.c.creator_id).where(link.c.id == link_id))
        if creator is None:
            return None
        lock_creator(db, schema.source, creator)
    query = live_links(schema).where(link.c.id == link_id)
    return row(db, query.with_for_update(of=link) if lock else query)


def require_link(db, schema, link_id, platform, account_id):
    link = link_by_id(db, schema, link_id, lock=True)
    if not link or link[platform + "_account_id"] != account_id:
        raise HTTPException(404, "Linked creator unavailable.")
    return link


def note(db, schema, account):
    channels = schema.channels
    insert_unique(db, channels, {"account_id": account, "position": 0}, [channels.c.account_id])
    position = db.scalar(update(channels).where(channels.c.account_id == account)
                         .values(position=channels.c.position + 1).returning(channels.c.position))
    db.execute(insert(schema.notices).values(id=str(uuid4()), account_id=account, position=position, created_at=now()))


def audit(db, schema, link, action, subject, actor=None, *, notify=True):
    db.execute(insert(schema.audit).values(id=str(uuid4()), link_id=link["id"], action=action,
                                         subject_id=subject, actor_id=actor, at=now()))
    if notify:
        note(db, schema, link["core_account_id"])


def effective_status(row, timestamp, *, connected=True):
    status = row["status"]
    if row.get("ended_at") is not None or status == "revoked":
        return "revoked"
    if status in ("pending", "approved") and row["expires_at"] <= timestamp:
        return "expired"
    if not connected and status in ("pending", "approved"):
        return "disconnected"
    return status


def grant_status(grant, timestamp):
    if grant["ended_at"] is not None:
        return grant["ended_reason"]
    if timestamp >= grant["ends_at"]:
        return "expired"
    return "scheduled" if timestamp < grant["starts_at"] else "active"


def open_grant(db, schema, link_id):
    table = schema.grants
    return row(db, select(table).where(table.c.link_id == link_id, table.c.ended_at.is_(None)))


def expire_requests(db, schema, link, timestamp):
    requests = schema.requests
    expired = db.scalars(update(requests).where(requests.c.link_id == link["id"],
        requests.c.status == "pending", requests.c.expires_at <= timestamp
    ).values(status="expired", decided_at=timestamp).returning(requests.c.id)).all()
    for request_id in expired:
        audit(db, schema, link, "request_expired", request_id)


def submit(db, schema, link, actor, scopes, history_days):
    if history_days not in (0, 7, 30, 90):
        raise HTTPException(422, "Choose prospective monitoring or a 7, 30, or 90 day lookback.")
    timestamp, request_id = now(), str(uuid4())
    scopes = validate_scopes(scopes)
    table = schema.requests
    expire_requests(db, schema, link, timestamp)
    if db.scalar(select(table.c.id).where(table.c.link_id == link["id"], table.c.status == "pending")):
        raise HTTPException(409, "A monitoring request is already pending.")
    db.execute(insert(table).values(id=request_id, link_id=link["id"], purpose=PURPOSE, scopes=scopes,
                                    history_days=history_days, created_at=timestamp, expires_at=timestamp + REQUEST_TTL,
                                    status="pending"))
    audit(db, schema, link, "requested", request_id, actor)
    return request_id


def invalidate_where(db, schema, condition, reason):
    table = schema.observations
    return db.execute(update(table).where(condition, table.c.invalidated_at.is_(None)).values(
        invalidated_at=now(), invalidated_reason=reason, body=None, author_id=None)).rowcount


def close_grant(db, schema, link, grant, reason, actor=None):
    db.execute(update(schema.grants).where(schema.grants.c.id == grant["id"], schema.grants.c.ended_at.is_(None))
               .values(ended_at=now(), ended_reason=reason))
    invalidate_where(db, schema, schema.observations.c.grant_id == grant["id"], reason)
    jobs = schema.jobs
    db.execute(update(jobs).where(jobs.c.grant_id == grant["id"], jobs.c.state.in_(("ready","leased","retry","failed")))
               .values(state="discarded", reason=reason, updated_at=now(), lease_until=None, epoch=jobs.c.epoch + 1))
    audit(db, schema, link, reason, grant["id"], actor)


def decide(db, schema, link, request_id, actor, approve, history_days):
    request = row(db, select(schema.requests).where(schema.requests.c.id == request_id, schema.requests.c.link_id == link["id"]))
    timestamp = now()
    if not request or effective_status(request, timestamp) != "pending":
        raise HTTPException(409, "This monitoring request is no longer pending.")
    if approve and history_days != request["history_days"]:
        raise HTTPException(422, "Explicitly confirm the exact historical window offered in the request.")
    status = "approved" if approve else "rejected"
    db.execute(update(schema.requests).where(schema.requests.c.id == request_id)
               .values(status=status, decided_at=timestamp, decided_by=actor))
    if not approve:
        audit(db, schema, link, status, request_id, actor)
        return None
    old = open_grant(db, schema, link["id"])
    if old:
        close_grant(db, schema, link, old, "expired" if old["ends_at"] <= timestamp else "superseded", actor)
    grants = schema.grants
    version = db.scalar(select(func.max(grants.c.version)).where(grants.c.link_id == link["id"])) or 0
    # Social source timestamps have second precision. Start at the next full
    # second so a source written before approval in this second cannot qualify.
    start = timestamp + 1
    grant_id = str(uuid4())
    db.execute(insert(grants).values(id=grant_id, request_id=request_id, link_id=link["id"], version=version + 1,
        purpose=request["purpose"], scopes=request["scopes"], starts_at=start, ends_at=start + GRANT_TTL,
        history_since=timestamp - history_days * DAY if history_days else None,
        history_until=timestamp if history_days else None, history_done=not bool(history_days)))
    audit(db, schema, link, status, grant_id, actor)
    return grant_id


def authorize(db, schema, grant_id, *, fence=None, creator_id=None, account_id=None, required=READ_SCOPES):
    """Return the live authority or fail closed. Call again at every publish/read."""
    grant = row(db, select(schema.grants).where(schema.grants.c.id == grant_id))
    if (not grant or grant["purpose"] != PURPOSE or grant_status(grant, now()) != "active"
        or (fence is not None and grant["version"] != fence) or not required <= set(grant["scopes"])):
        return None
    link = link_by_id(db, schema, grant["link_id"])
    if (not link or (creator_id is not None and link["creator_id"] != creator_id)
        or (account_id is not None and link["core_account_id"] != account_id)):
        return None
    return grant, link


def eligible_time(grant, timestamp):
    return (grant["starts_at"] <= timestamp < grant["ends_at"] or
            (grant["history_since"] is not None and grant["history_since"] <= timestamp < grant["history_until"]))


def visible_source(schema, query, content_column, creator_id):
    source = schema.source
    query = query.join(source.content, source.content.c.id == content_column).where(source.content.c.creator_id == creator_id)
    if "state" in source.content.c:
        query = query.where(source.content.c.state == "published", source.content.c.timestamp_status == "verified")
    return query


def native(db, schema, grant, creator_id, event_id):
    s = schema.source
    events, comments, revisions = s.outbox, s.comments, s.revisions
    query = select(events, comments.c.created_at.label("original_at"), revisions.c.body).join(
        comments, and_(comments.c.id == events.c.comment_id, comments.c.content_id == events.c.content_id,
                       comments.c.current_revision == events.c.revision, comments.c.account_id == events.c.account_id)
    ).join(revisions, and_(revisions.c.comment_id == comments.c.id, revisions.c.revision == comments.c.current_revision))
    item = row(db, visible_source(schema, query, events.c.content_id, creator_id).where(
        events.c.id == event_id, events.c.kind.in_(("comment_created","comment_edited")),
        events.c.creator_id == creator_id, comments.c.deleted_at.is_(None), revisions.c.body.is_not(None)))
    if not item or not eligible_time(grant, item["occurred_at"]) or not eligible_time(grant, item["original_at"]):
        return None
    return {"content_id": item["content_id"], "comment_key": item["comment_id"], "revision": item["revision"],
            "body": item["body"], "source_at": item["occurred_at"], "provenance": "native_verified",
            "author_id": item["account_id"] if IDENTITY_SCOPES <= set(grant["scopes"]) else None}


def historical(db, schema, grant, creator_id, legacy_id):
    table = schema.legacy
    if grant["history_since"] is None:
        return None
    query = select(table.c.id, table.c.content_id, table.c.created_at)
    if hasattr(schema, "legacy_revisions"):
        revision = schema.legacy_revisions
        query = query.add_columns(revision.c.body, revision.c.revision).join(revision,
            and_(revision.c.comment_id == table.c.id, revision.c.revision == table.c.current_revision))
        query = query.where(table.c.attribution == "legacy_unverified", table.c.deleted_at.is_(None),
                            revision.c.deletion.is_(False))
    else:
        query = query.add_columns(table.c.text.label("body"))
    item = row(db, visible_source(schema, query, table.c.content_id, creator_id).where(table.c.id == legacy_id))
    if not item or not item["created_at"] or item["body"] is None:
        return None
    timestamp = item["created_at"]
    source_at = int((timestamp if timestamp.tzinfo else timestamp.replace(tzinfo=timezone.utc)).timestamp())
    if not grant["history_since"] <= source_at < grant["history_until"]:
        return None
    return {"content_id": item["content_id"], "comment_key": f"legacy:{legacy_id}", "revision": item.get("revision", 1),
            "body": item["body"], "source_at": source_at, "provenance": "legacy_unverified", "author_id": None}


def current_observations(db, schema, account, grant_id, limit=25):
    """The only read interface for future extraction, aggregation or ranking."""
    authority = authorize(db, schema, grant_id, account_id=account)
    if not authority:
        return []
    grant, link = authority
    observations, jobs = schema.observations, schema.jobs
    query = select(observations, jobs.c.legacy_id).join(jobs, and_(jobs.c.event_id == observations.c.event_id,
        jobs.c.grant_id == observations.c.grant_id)).where(observations.c.grant_id == grant_id,
        observations.c.fence == grant["version"], observations.c.invalidated_at.is_(None))
    found = []
    for item in db.execute(query.order_by(observations.c.observed_at.desc(), observations.c.id).limit(limit * 4)).mappings():
        source = (historical(db, schema, grant, link["creator_id"], item["legacy_id"]) if item["legacy_id"] is not None
                  else native(db, schema, grant, link["creator_id"], item["event_id"]))
        if source and source["revision"] == item["revision"]:
            found.append({"id": item["id"], "grant_id": grant_id, "event_id": item["event_id"],
                          "creator_id": item["creator_id"], "observed_at": item["observed_at"], **source})
            if len(found) == limit:
                break
    return found if authorize(db, schema, grant_id, account_id=account, fence=grant["version"]) else []
