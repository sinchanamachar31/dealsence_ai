"""Trusted workstation operators only. Never exposed as a self-claim HTTP endpoint."""
import argparse
from contextlib import closing
import getpass
import time
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database.audience_runtime import sqlite_engine
from backend.scripts.phase1_snapshot import ACTIVE, backup, require, connect
from backend.services.monitoring import effective_status


def inspect_access(pair, account=None):
    """Local read-only projection. Never select credentials or session material."""
    with closing(connect(pair / "sim.sqlite")) as db:
        db.execute("ATTACH DATABASE ? AS core", ((pair / "core.sqlite").resolve().as_uri()+"?mode=ro",))
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        businesses = db.execute("""SELECT e.id,e.company_name,o.account_id
            FROM core.enterprises e LEFT JOIN core.enterprise_owners o ON o.enterprise_id=e.id""").fetchall()
        accounts = db.execute("""SELECT a.username,a.id,a.role,a.active,r.requested_at,r.approved_enterprise_id
            FROM core_accounts a LEFT JOIN core.enterprise_access_requests r ON r.account_id=a.id
            WHERE (a.role='enterprise' AND ? IS NULL) OR a.id=?""", (account,account)).fetchall()
        return {"businesses (id, name, owner)":businesses,
                "accounts (username, id, role, active, requested, approved business)":accounts}


def maintain(pair, operation, enterprise=None, account=None, reason=None):
    sim, core = [sqlite_engine(pair / name) for name in ("sim.sqlite", "core.sqlite")]
    operator = getpass.getuser()
    try:
        with Session(sim, autoflush=False) as source, Session(core) as target:
            source.execute(text("BEGIN IMMEDIATE"))
            if operation == "audit":
                timestamp = int(time.time())
                count = 0
                for entity, query in (
                    ("authorization", "SELECT id,status,expires_at,ended_at,1 AS connected FROM creator_authorizations"),
                    ("monitoring", """SELECT r.id,r.status,r.expires_at,l.ended_at IS NULL AS connected
                         FROM monitoring_requests r JOIN creator_links l ON r.link_id=l.id""")):
                    for row in source.execute(text(query)).mappings():
                        status = effective_status(row,timestamp,connected=row["connected"])
                        if status != row["status"]:
                            count += source.execute(text("""INSERT INTO lifecycle_audit VALUES
                               (:entity,:id,:old,:new,:at,:operator) ON CONFLICT DO NOTHING"""),
                               dict(entity=entity,id=row["id"],old=row["status"],new=status,
                                    at=timestamp,operator=operator)).rowcount
                source.commit()
                return count
            target.execute(text("BEGIN IMMEDIATE"))
            if operation == "link":
                require(enterprise and account and reason and reason.strip(), "Supply enterprise ID, account ID and reason")
                require(source.scalar(text("SELECT 1 FROM core_accounts WHERE id=:id AND active=1 AND role='enterprise'"),
                                      dict(id=account)), "No active enterprise account")
                target.execute(text("INSERT INTO enterprise_owners VALUES (:e,:a,:at,:op,:reason)"),
                               dict(e=enterprise,a=account,at=datetime.now(timezone.utc).isoformat(),
                                    op=operator,reason=reason))
                target.execute(text("""UPDATE enterprise_access_requests
                    SET approved_enterprise_id=:e,approved_at=:at
                    WHERE account_id=:a AND approved_at IS NULL"""),
                    dict(e=enterprise,a=account,at=datetime.now(timezone.utc).isoformat()))
                count = 1
            elif operation == "provision":
                from backend.api.internal_bridge import sync_creator_promotion_listing
                existing = set(target.scalars(text("SELECT sim_creator_id FROM creator_promotion_listings")))
                missing = set(source.scalars(text("SELECT id FROM sim_creators WHERE is_active=1"))) - existing
                for cid in sorted(missing):
                    require(sync_creator_promotion_listing(source,target,cid) is not None, "Missing creator")
                count = len(missing)
            else:
                raise ValueError(operation)
            target.commit()
            # The source session always rolls back incidental ORM changes from metric computation.
            return count
    finally:
        sim.dispose()
        core.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("inspect","link","audit","provision"))
    parser.add_argument("--enterprise", type=int)
    parser.add_argument("--account")
    parser.add_argument("--reason")
    args = parser.parse_args()
    if args.operation == "inspect":
        import json
        print(json.dumps(inspect_access(ACTIVE,args.account),indent=2))
        raise SystemExit(0)
    backup()
    print("New records",maintain(ACTIVE, **vars(args)))
