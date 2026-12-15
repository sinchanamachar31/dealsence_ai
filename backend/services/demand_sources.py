"""Permission-first selection. Only metadata is read until a release is established."""
import json
from datetime import datetime, timezone
from sqlalchemy import text
from backend.services import monitoring as gate

LIMIT = 200
SOURCES = ("project","monitoring","synthetic")
REQUIRED = gate.READ_SCOPES | {"engagement.aggregate.read"}


def releases(ctx, enterprise, source):
    _,db,runtime,_ = ctx
    stamp = gate.now()
    rows = db.execute(text("""SELECT id,reference FROM demand_releases WHERE enterprise_id=:e
        AND source=:s AND approved_at<=:t AND expires_at>:t AND revoked_at IS NULL
        ORDER BY id DESC LIMIT :cap"""), dict(e=enterprise,s=source,t=stamp,cap=20 if source=="monitoring" else LIMIT)).all()
    if source!="monitoring":
        return {r.id:r.reference for r in rows}
    if not runtime.monitoring_ready:
        return {}
    result={}
    for item in rows:
        live=gate.authorize(db,runtime.monitoring,item.reference,required=REQUIRED)
        if live:
            result[item.id]=live
    return result


def collect(ctx,enterprise,source,read=False):
    _,db,runtime,_=ctx
    allowed=releases(ctx,enterprise,source)
    selected=[]
    if source!="monitoring":
        candidates,posts=db.execute(text("SELECT count(*),count(DISTINCT content_id) FROM sim_comments")).one()
        if allowed:
            fields=",c.text,c.author_handle" if read else ""
            # Only IDs from the verified release set can enter this query.
            query=text(f"""SELECT c.id,c.content_id,c.created_at,p.creator_id,a.display_name,r.id AS release_id
                {fields} FROM demand_releases r JOIN sim_comments c ON c.id=CAST(r.reference AS INTEGER)
                JOIN sim_content p ON p.id=c.content_id JOIN sim_creators a ON p.creator_id=a.id
                WHERE r.id IN (SELECT value FROM json_each(:ids)) AND a.is_active=1
                AND c.created_at IS NOT NULL ORDER BY c.created_at DESC,c.id DESC""")
            for row in db.execute(query,dict(ids=json.dumps(list(allowed)))).mappings():
                timestamp=datetime.fromisoformat(row["created_at"])
                if timestamp.tzinfo is None:
                    timestamp=timestamp.replace(tzinfo=timezone.utc)
                selected.append(dict(reference=str(row["id"]),release_id=row["release_id"],
                    creator_id=row["creator_id"],content_id=row["content_id"],observed_at=int(timestamp.timestamp()),
                    name=row["display_name"],body=row.get("text"),author=row.get("author_handle"),
                    provenance=source+"_record_release",quality=.6 if source=="synthetic" else .8))
    else:
        # Never reveal other enterprises' monitoring volumes.
        grants=[grant["id"] for grant,_ in allowed.values()]
        candidates,posts=db.execute(text("""SELECT count(*),count(DISTINCT content_id)
            FROM authorized_comment_observations WHERE grant_id IN (SELECT value FROM json_each(:ids))
            AND invalidated_at IS NULL"""),dict(ids=json.dumps(grants))).one()
        for key,(grant,link) in allowed.items():
            if len(selected)>=LIMIT:
                break
            if not read:
                count=db.scalar(text("""SELECT count(*) FROM authorized_comment_observations
                    WHERE grant_id=:g AND invalidated_at IS NULL AND fence=:v"""),
                    dict(g=grant["id"],v=grant["version"]))
                selected.extend([None]*min(count,LIMIT-len(selected)))
                continue
            items=gate.current_observations(db,runtime.monitoring,link["core_account_id"],grant["id"],
                                            limit=LIMIT-len(selected))
            for x in items:
                selected.append(dict(reference=x["id"],release_id=key,creator_id=link["creator_id"],
                    content_id=x["content_id"],observed_at=x["source_at"],name=link["handle"],body=x["body"],
                    author=x.get("author_id"),provenance=x["provenance"],quality=1 if x["provenance"]=="native_verified" else .6))
    return dict(source=source,candidate_content_count=posts,candidates=candidates,available=len(selected),releases=len(allowed),
                excluded=candidates-len(selected)),selected


def permitted(ctx,run):
    """Hide the entire derived snapshot when even one contributing authorization is lost."""
    _,db,_,core=ctx
    source=run["requested_source"]
    allowed=releases(ctx,run["enterprise_id"],source)
    refs=core.execute(text("""SELECT reference,release_id,creator_id,content_id FROM audience_intent_signals
        WHERE run_id=:r"""),dict(r=run["id"])).all()
    if len(refs)!=run["authorized_count"] or any(r.release_id not in allowed for r in refs):
        return False
    if not refs:
        return True
    if source=="monitoring":
        # Check fences and current native revisions without reading bodies on GET.
        current={x.id:x for x in db.execute(text("""SELECT o.id,o.grant_id,o.fence,o.creator_id,o.content_id
            FROM authorized_comment_observations o JOIN sim_content p ON p.id=o.content_id AND p.creator_id=o.creator_id
            LEFT JOIN native_comments n ON o.comment_key=n.id
            WHERE o.id IN (SELECT value FROM json_each(:ids)) AND o.invalidated_at IS NULL
            AND ((o.provenance='native_verified' AND n.deleted_at IS NULL AND n.current_revision=o.revision)
                OR (o.provenance='legacy_unverified' AND EXISTS(SELECT 1 FROM sim_comments c
                    WHERE 'legacy:'||c.id=o.comment_key AND c.content_id=o.content_id)))"""),
            dict(ids=json.dumps([r.reference for r in refs])))}
        for r in refs:
            grant,link=allowed[r.release_id]
            x=current.get(r.reference)
            if not x or (x.grant_id,x.fence,x.creator_id,x.content_id)!=(
                    grant["id"],grant["version"],link["creator_id"],r.content_id):
                return False
        return True
    current={(str(x.id),x.creator_id,x.content_id) for x in db.execute(text("""SELECT c.id,p.creator_id,c.content_id
        FROM sim_comments c JOIN sim_content p ON p.id=c.content_id JOIN sim_creators a ON a.id=p.creator_id
        WHERE c.id IN (SELECT value FROM json_each(:ids)) AND a.is_active=1"""),
        dict(ids=json.dumps([int(r.reference) for r in refs])))}
    return all(allowed[r.release_id]==r.reference and (r.reference,r.creator_id,r.content_id) in current for r in refs)
