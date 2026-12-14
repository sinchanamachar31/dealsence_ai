
"""Database-backed dispatch, lease recovery and fenced observation publication."""
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import and_, delete, exists, func, insert, or_, select, update
from sqlalchemy.exc import DBAPIError

from backend.services import monitoring as gate
from backend.services.audience_auth import now

BATCH = 24
LEASE = 30
ATTEMPTS = 5


def enqueue(db, schema, grant, creator, event, legacy_id=None):
    gate.insert_unique(db, schema.jobs, {
        "id": str(uuid4()), "grant_id": grant["id"], "event_id": event, "legacy_id": legacy_id,
        "creator_id": creator, "fence": grant["version"], "state": "ready", "ready_at": now(),
        "epoch": 0, "attempts": 0, "generation": 0, "updated_at": now(),
    }, [schema.jobs.c.grant_id, schema.jobs.c.event_id])


def dispatch(runtime, schema):
    events, receipts = schema.source.outbox, schema.receipts
    unreceived = ~exists(select(receipts.c.event_id).where(receipts.c.event_id == events.c.id))
    with runtime.transaction() as db:
        candidates = db.execute(select(events.c.id, events.c.creator_id)
            .where(events.c.kind.in_(gate.COMMENT_KINDS), unreceived)
            .order_by(events.c.occurred_at, events.c.id).limit(BATCH)).all()
    for event_id, creator_id in candidates:
        with runtime.transaction(write=True) as db:
            gate.lock_creator(db, schema.source, creator_id)
            event = gate.row(db, select(events).where(events.c.id == event_id)
                             .with_for_update(of=events, skip_locked=True))
            if not event or db.scalar(select(receipts.c.event_id).where(receipts.c.event_id == event_id)):
                continue
            link = gate.row(db, gate.live_links(schema).where(schema.source.links.c.creator_id == creator_id))
            if event["kind"] != "comment_created":
                obs = schema.observations
                changed = gate.invalidate_where(db, schema, and_(obs.c.creator_id == creator_id,
                    obs.c.comment_key == event["comment_id"], obs.c.revision < event["revision"]),
                    "deleted" if event["kind"] == "comment_deleted" else "superseded")
                if changed and link:
                    gate.note(db, schema, link["core_account_id"])
            outcome = "withdrawal" if event["kind"] == "comment_deleted" else "outside_authority"
            grant = gate.open_grant(db, schema, link["id"]) if link else None
            if (event["kind"] != "comment_deleted" and grant
                and gate.authorize(db, schema, grant["id"], creator_id=creator_id)
                and gate.native(db, schema, grant, creator_id, event_id)):
                enqueue(db, schema, grant, creator_id, event_id)
                outcome = "queued"
            db.execute(insert(receipts).values(event_id=event_id, outcome=outcome, recorded_at=now()))
    return len(candidates)


def backfill(runtime, schema):
    grants, jobs = schema.grants, schema.jobs
    timestamp = now()
    with runtime.transaction() as db:
        pending = db.execute(select(grants.c.id, schema.source.links.c.creator_id).join(
            schema.source.links, schema.source.links.c.id == grants.c.link_id
        ).where(grants.c.history_done.is_(False), grants.c.starts_at <= timestamp,
                grants.c.ends_at > timestamp, grants.c.ended_at.is_(None)).limit(BATCH)).all()
    for grant_id, creator_id in pending:
        with runtime.transaction(write=True) as db:
            gate.lock_creator(db, schema.source, creator_id)
            authority = gate.authorize(db, schema, grant_id)
            if not authority or authority[0]["history_done"]:
                continue
            grant, _ = authority
            table, events, comments = schema.legacy, schema.source.outbox, schema.source.comments
            since, until = grant["history_since"], grant["history_until"]
            if db.dialect.name == "sqlite":
                created, low, high = func.unixepoch(table.c.created_at), since, until
            else:
                created = table.c.created_at
                low, high = (datetime.fromtimestamp(t, timezone.utc) for t in (since, until))
            legacy_query = gate.visible_source(schema, select(table.c.id), table.c.content_id, creator_id)
            legacy = list(db.scalars(legacy_query.where(created >= low, created < high,
                ~exists(select(jobs.c.id).where(jobs.c.grant_id == grant_id, jobs.c.legacy_id == table.c.id)))
                .order_by(table.c.id).limit(BATCH)))
            for legacy_id in legacy:
                source_id = str(uuid5(NAMESPACE_URL, f"dealsense/legacy-comment/{legacy_id}"))
                enqueue(db, schema, grant, creator_id, source_id, legacy_id)
            native = list(db.scalars(select(events.c.id).join(comments,
                and_(comments.c.id == events.c.comment_id, comments.c.current_revision == events.c.revision)
            ).where(events.c.creator_id == creator_id, events.c.kind.in_(("comment_created","comment_edited")),
                comments.c.deleted_at.is_(None), comments.c.created_at >= since, comments.c.created_at < until,
                events.c.occurred_at >= since, events.c.occurred_at < until,
                ~exists(select(jobs.c.id).where(jobs.c.grant_id == grant_id, jobs.c.event_id == events.c.id)))
                .order_by(events.c.id).limit(BATCH)))
            for event_id in native:
                enqueue(db, schema, grant, creator_id, event_id)
            if len(legacy) < BATCH and len(native) < BATCH:
                db.execute(update(grants).where(grants.c.id == grant_id).values(history_done=True))


def claim(runtime, schema):
    table, timestamp = schema.jobs, now()
    with runtime.transaction(write=True) as db:
        job = gate.row(db, select(table).where(or_(
            and_(table.c.state.in_(("ready","retry")), table.c.ready_at <= timestamp),
            and_(table.c.state == "leased", table.c.lease_until <= timestamp)
        )).order_by(table.c.ready_at, table.c.id).limit(1).with_for_update(of=table, skip_locked=True))
        if not job:
            return None
        if job["attempts"] >= ATTEMPTS:
            db.execute(update(table).where(table.c.id == job["id"]).values(
                state="failed", reason="lease_exhausted", lease_until=None, updated_at=timestamp))
            return None
        values = {"state": "leased", "lease_until": timestamp + LEASE, "epoch": job["epoch"] + 1,
                  "attempts": job["attempts"] + 1, "updated_at": timestamp}
        db.execute(update(table).where(table.c.id == job["id"]).values(**values))
        return {**job, **values}


def held(db, schema, lease, *, lock=False):
    table = schema.jobs
    query = select(table).where(table.c.id == lease["id"], table.c.state == "leased",
                                table.c.epoch == lease["epoch"], table.c.lease_until > now())
    return gate.row(db, query.with_for_update(of=table) if lock else query)


def fetch_source(db, schema, grant, job):
    if job["legacy_id"] is not None:
        return gate.historical(db, schema, grant, job["creator_id"], job["legacy_id"])
    return gate.native(db, schema, grant, job["creator_id"], job["event_id"])


def begin_work(runtime, schema, lease):
    with runtime.transaction() as db:
        if not held(db, schema, lease):
            return False
        authority = gate.authorize(db, schema, lease["grant_id"], fence=lease["fence"], creator_id=lease["creator_id"])
        return bool(authority and fetch_source(db, schema, authority[0], lease))


def finish(runtime, schema, lease, started):
    table = schema.jobs
    with runtime.transaction(write=True) as db:
        gate.lock_creator(db, schema.source, lease["creator_id"])
        job = held(db, schema, lease, lock=True)
        if not job:
            return False
        authority = gate.authorize(db, schema, job["grant_id"], fence=job["fence"], creator_id=job["creator_id"])
        source = fetch_source(db, schema, authority[0], job) if authority and started else None
        if not source or not held(db, schema, lease) or not gate.authorize(
                db, schema, job["grant_id"], fence=job["fence"], creator_id=job["creator_id"]):
            if held(db, schema, lease):
                db.execute(update(table).where(table.c.id == job["id"]).values(
                    state="discarded", reason="source_or_authority", updated_at=now(), lease_until=None))
            return False
        grant, link = authority
        obs = schema.observations
        gate.invalidate_where(db, schema, and_(obs.c.grant_id == grant["id"],
            obs.c.comment_key == source["comment_key"], obs.c.revision < source["revision"]), "superseded")
        created = gate.insert_unique(db, obs, {**source, "id": str(uuid4()), "grant_id": grant["id"],
            "fence": grant["version"], "event_id": job["event_id"], "creator_id": job["creator_id"], "observed_at": now()},
            [obs.c.grant_id, obs.c.event_id]).rowcount
        db.execute(update(table).where(table.c.id == job["id"]).values(
            state="complete", reason=None, updated_at=now(), lease_until=None))
        if created:
            gate.note(db, schema, link["core_account_id"])
        return True


def retry(runtime, schema, lease):
    table = schema.jobs
    with runtime.transaction(write=True) as db:
        job = held(db, schema, lease, lock=True)
        if job:
            attempts = job["attempts"]
            db.execute(update(table).where(table.c.id == job["id"]).values(
                state="failed" if attempts >= ATTEMPTS else "retry", reason="database_failure",
                ready_at=now() + min(300, 2**attempts) + int(job["id"][-1], 16) % 3,
                lease_until=None, updated_at=now()))


def replay(db, schema, link, job_id, actor):
    table = schema.jobs
    job = gate.row(db, select(table).where(table.c.id == job_id, table.c.creator_id == link["creator_id"])
                   .with_for_update(of=table))
    authority = (gate.authorize(db, schema, job["grant_id"], fence=job["fence"], account_id=actor)
                 if job and job["state"] == "failed" else None)
    if not authority or authority[1]["id"] != link["id"] or not fetch_source(db, schema, authority[0], job):
        return False
    db.execute(update(table).where(table.c.id == job_id).values(state="ready", attempts=0, reason=None,
        ready_at=now(), updated_at=now(), epoch=table.c.epoch + 1, generation=table.c.generation + 1))
    gate.audit(db, schema, link, "replayed", job_id, actor)
    return True


def sweep(runtime, schema):
    grants, links = schema.grants, schema.source.links
    with runtime.transaction() as db:
        items = db.execute(select(grants.c.id, links.c.creator_id).join(links, links.c.id == grants.c.link_id)
            .where(grants.c.ended_at.is_(None), or_(grants.c.ends_at <= now(),
                ~exists(gate.live_links(schema).where(links.c.id == grants.c.link_id).with_only_columns(links.c.id))))
            .limit(BATCH)).all()
    for grant_id, creator in items:
        with runtime.transaction(write=True) as db:
            gate.lock_creator(db, schema.source, creator)
            grant = gate.row(db, select(grants).where(grants.c.id == grant_id, grants.c.ended_at.is_(None)))
            if not grant:
                continue
            link = gate.row(db, select(links).where(links.c.id == grant["link_id"]))
            if grant["ends_at"] <= now() or not gate.link_by_id(db, schema, link["id"]):
                gate.close_grant(db, schema, link, grant, "expired" if grant["ends_at"] <= now() else "ownership_ended")
    request = schema.requests
    with runtime.transaction() as db:
        expired_links = db.scalars(select(request.c.link_id).where(request.c.status == "pending",
            request.c.expires_at <= now()).order_by(request.c.expires_at).limit(BATCH)).all()
    for link_id in expired_links:
        with runtime.transaction(write=True) as db:
            link = gate.row(db, select(links).where(links.c.id == link_id))
            if link:
                gate.lock_creator(db, schema.source, link["creator_id"])
                gate.expire_requests(db, schema, link, now())
    with runtime.transaction(write=True) as db:
        for table, column, days in ((schema.notices, schema.notices.c.created_at, 30),
                                    (schema.observations, schema.observations.c.invalidated_at, 90),
                                    (schema.audit, schema.audit.c.at, 365)):
            db.execute(delete(table).where(table.c.id.in_(select(table.c.id).where(column < now() - days * gate.DAY).limit(BATCH))))
        db.execute(update(schema.jobs).where(schema.jobs.c.reason.is_not(None),
            schema.jobs.c.updated_at < now() - 30 * gate.DAY).values(reason=None))


def tick(runtime, schema):
    dispatch(runtime, schema)
    backfill(runtime, schema)
    for _ in range(BATCH):
        lease = claim(runtime, schema)
        if lease is None:
            break
        try:
            finish(runtime, schema, lease, begin_work(runtime, schema, lease))
        except DBAPIError:
            retry(runtime, schema, lease)
