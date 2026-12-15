"""Trusted operator records existing, independently reviewed evidence permissions. Never creates grants."""
import argparse
from contextlib import closing
import getpass
from backend.services import monitoring

from backend.scripts.phase1_snapshot import ACTIVE,backup,connect,require
from backend.services.demand_sources import SOURCES


def record(pair,enterprise,source,reference,evidence,days=7,revoke=False):
    require(source in SOURCES and 1<=days<=30 and evidence.strip(),"Check source, lifetime and evidence reference")
    stamp=monitoring.now()
    with closing(connect(pair/"sim.sqlite","rw")) as db:
        db.execute("ATTACH DATABASE ? AS core",((pair/"core.sqlite").resolve().as_uri()+"?mode=rw",))
        db.execute("BEGIN IMMEDIATE")
        params=(enterprise,source,str(reference))
        if revoke:
            require(db.execute("""UPDATE demand_releases SET revoked_at=? WHERE enterprise_id=? AND source=?
                AND reference=? AND revoked_at IS NULL""",(stamp,*params)).rowcount==1,"Release not found")
        else:
            require(db.execute("SELECT 1 FROM core.enterprise_owners WHERE enterprise_id=?",(enterprise,)).fetchone(),
                    "No enterprise owner")
            if source=="monitoring":
                require(db.execute("""SELECT 1 FROM monitoring_grants WHERE id=? AND ended_at IS NULL
                     AND starts_at<=? AND ends_at>? AND purpose='comment_observation'
                     AND EXISTS(SELECT 1 FROM json_each(scopes) WHERE value='engagement.aggregate.read')""",
                     (reference,stamp,stamp)).fetchone(),"No active aggregate grant")
            else:
                require(str(int(reference))==str(reference) and db.execute(
                    "SELECT 1 FROM sim_comments WHERE id=?",(reference,)).fetchone(),"Invalid record reference")
                require(not db.execute("""SELECT 1 FROM demand_releases WHERE reference=? AND source<>?
                    AND source<>'monitoring' AND revoked_at IS NULL AND expires_at>?""",
                    (str(reference),source,stamp)).fetchone(),"Conflicting classification")
            db.execute("""UPDATE demand_releases SET revoked_at=? WHERE enterprise_id=? AND source=?
                       AND reference=? AND revoked_at IS NULL AND expires_at<=?""",(stamp,*params,stamp))
            db.execute("""INSERT INTO demand_releases(enterprise_id,source,reference,evidence_ref,operator,
                       approved_at,expires_at) VALUES(?,?,?,?,?,?,?)""",
                       (*params,evidence,getpass.getuser(),stamp,stamp+86400*days))
        db.commit()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--enterprise",required=True,type=int)
    parser.add_argument("--source",required=True,choices=SOURCES)
    parser.add_argument("--reference",required=True)
    parser.add_argument("--evidence",required=True)
    parser.add_argument("--days",type=int,default=7)
    parser.add_argument("--revoke",action="store_true")
    args=parser.parse_args()
    backup()
    record(ACTIVE,**vars(args))
