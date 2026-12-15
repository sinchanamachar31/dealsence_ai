"""Additive SQLite pair migrations. Rehearse and verify recovery before live application."""
import argparse
from contextlib import closing
from datetime import datetime, timezone

from backend.database import demand_schema, campaign_schema, demo_registration
from backend.scripts.phase1_snapshot import (
    ACTIVE, BACKUPS, FILES, ROOT, backup, connect, inventory, recover, require,
)

LEDGER = """CREATE TABLE IF NOT EXISTS {db}.ds_sqlite_versions(
    version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"""

CORE = [
    """CREATE TABLE core.enterprise_owners(
        enterprise_id INTEGER PRIMARY KEY REFERENCES enterprises(id),
        account_id TEXT NOT NULL, linked_at TEXT NOT NULL,
        operator TEXT NOT NULL, reason TEXT NOT NULL)""",
    "CREATE INDEX core.ix_owner_account ON enterprise_owners(account_id)",
    """CREATE TABLE core.promotion_brief_versions(
        promotion_id INTEGER NOT NULL REFERENCES deals_promotions(id),
        version INTEGER NOT NULL CHECK(version>0),
        product_name TEXT NOT NULL, category TEXT NOT NULL, product_description TEXT,
        product_keywords JSON, campaign_objective TEXT, campaign_budget REAL CHECK(campaign_budget>=0),
        target_audience JSON, target_locations JSON, preferred_creator_niches JSON,
        min_demand_score REAL NOT NULL, compensation_model TEXT NOT NULL,
        flat_fee REAL NOT NULL, commission_pct REAL NOT NULL,
        starts_at TEXT, ends_at TEXT, created_at TEXT NOT NULL,
        PRIMARY KEY(promotion_id,version))""",
    """INSERT INTO core.promotion_brief_versions
        (promotion_id,version,product_name,category,min_demand_score,compensation_model,
         flat_fee,commission_pct,created_at)
        SELECT id,1,product_name,category,min_demand_score,compensation_model,
               flat_fee,commission_pct,strftime('%Y-%m-%dT%H:%M:%fZ','now')
        FROM core.deals_promotions""",
    "CREATE UNIQUE INDEX core.uq_promotion_owner ON deals_promotions(id,enterprise_id)",
    """CREATE TABLE core.campaign_creator_assignments(
        id INTEGER PRIMARY KEY, enterprise_id INTEGER NOT NULL REFERENCES enterprises(id),
        promotion_id INTEGER NOT NULL, brief_version INTEGER NOT NULL,
        creator_source TEXT NOT NULL CHECK(creator_source='instagram_backend'),
        creator_source_id TEXT NOT NULL, sim_creator_id INTEGER NOT NULL REFERENCES creator_promotion_listings(sim_creator_id),
        link_id TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN
         ('proposed','accepted','rejected','active','completed','cancelled')),
        proposed_fee REAL NOT NULL CHECK(proposed_fee>=0), agreed_fee REAL CHECK(agreed_fee>=0),
        commission_pct REAL NOT NULL CHECK(commission_pct BETWEEN 0 AND 100),
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, accepted_at TEXT, rejected_at TEXT,
        CHECK(creator_source_id=CAST(sim_creator_id AS TEXT)),
        FOREIGN KEY(promotion_id,enterprise_id) REFERENCES deals_promotions(id,enterprise_id),
        FOREIGN KEY(promotion_id,brief_version) REFERENCES promotion_brief_versions(promotion_id,version))""",
    """CREATE UNIQUE INDEX core.uq_open_assignment ON campaign_creator_assignments(sim_creator_id)
        WHERE status IN ('proposed','accepted','active')""",
    "CREATE INDEX core.ix_assignment_promotion ON campaign_creator_assignments(promotion_id,status)",
    """CREATE TRIGGER core.assignment_transition BEFORE UPDATE OF status ON campaign_creator_assignments
       WHEN NOT ((OLD.status='proposed' AND NEW.status IN ('accepted','rejected','cancelled'))
       OR (OLD.status='accepted' AND NEW.status IN ('active','cancelled'))
       OR (OLD.status='active' AND NEW.status IN ('completed','cancelled')))
       BEGIN SELECT RAISE(ABORT,'invalid assignment transition'); END""",
]
SIM = [
    """CREATE TABLE main.lifecycle_audit(
       entity TEXT NOT NULL, record_id TEXT NOT NULL, previous_status TEXT NOT NULL,
       effective_status TEXT NOT NULL, recorded_at INTEGER NOT NULL, operator TEXT NOT NULL,
       PRIMARY KEY(entity,record_id,effective_status))""",
]
REQUESTS = ["""CREATE TABLE core.enterprise_access_requests(
    account_id TEXT PRIMARY KEY NOT NULL,
    requested_at TEXT NOT NULL,
    approved_enterprise_id INTEGER REFERENCES enterprises(id),
    approved_at TEXT,
    CHECK ((approved_enterprise_id IS NULL) = (approved_at IS NULL)))"""]
MATCHES = [
    """CREATE TABLE core.ai_match_runs(
        id INTEGER PRIMARY KEY, enterprise_id INTEGER NOT NULL REFERENCES enterprises(id),
        promotion_id INTEGER NOT NULL, brief_version INTEGER NOT NULL, requested_by TEXT NOT NULL,
        product_context JSON NOT NULL, nlp_context JSON, requested_source TEXT NOT NULL, actual_source TEXT,
        requested_mode TEXT NOT NULL, actual_mode TEXT, ranking_weights JSON, semantic_weights JSON,
        model_name TEXT, artifact_sha256 TEXT, engine_version TEXT, filters JSON NOT NULL,
        candidate_count INTEGER, eligible_count INTEGER, result_count INTEGER, input_sha256 TEXT NOT NULL,
        started_at TEXT NOT NULL, completed_at TEXT, status TEXT NOT NULL CHECK(status IN ('running','completed','failed')),
        failure TEXT, rerun_of INTEGER REFERENCES ai_match_runs(id),
        CHECK(status!='completed' OR (completed_at IS NOT NULL AND result_count IS NOT NULL AND failure IS NULL)),
        FOREIGN KEY(promotion_id,enterprise_id) REFERENCES deals_promotions(id,enterprise_id),
        FOREIGN KEY(promotion_id,brief_version) REFERENCES promotion_brief_versions(promotion_id,version))""",
    "CREATE INDEX core.ix_match_history ON ai_match_runs(enterprise_id,promotion_id,id DESC)",
    """CREATE TABLE core.ai_match_results(
        id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES ai_match_runs(id), rank INTEGER NOT NULL CHECK(rank>0),
        candidate_source TEXT NOT NULL, external_id TEXT NOT NULL, sim_creator_id INTEGER,
        display JSON NOT NULL, match_score REAL NOT NULL, components JSON NOT NULL, ranking_weights JSON NOT NULL,
        semantic_similarity REAL, tfidf_similarity REAL, match_autopsy JSON NOT NULL, trust_radar JSON NOT NULL,
        confidence REAL, estimated_fee REAL, pricing_source TEXT, assignment_eligible INTEGER NOT NULL,
        eligibility_reason TEXT NOT NULL, available INTEGER, created_at TEXT NOT NULL,
        UNIQUE(run_id,rank), UNIQUE(run_id,candidate_source,external_id),
        CHECK((candidate_source='synthetic_dataset' AND sim_creator_id IS NULL AND assignment_eligible=0)
           OR (candidate_source='instagram_backend' AND sim_creator_id IS NOT NULL)))""",
]
MIGRATIONS = {1: (SIM, CORE), 2: ([], REQUESTS), 3: ([], MATCHES),
              4: (demand_schema.SIM, demand_schema.CORE), 5: ([], campaign_schema.CORE),
              6: (demo_registration.SIM, [])}


def validate_links(db):
    invalid = db.execute("""SELECT count(*) FROM core.creator_promotion_listings l
        LEFT JOIN main.sim_creators c ON c.id=l.sim_creator_id
        WHERE c.id IS NULL OR c.handle<>l.creator_handle OR (c.is_active=0 AND l.available_for_promo=1)""").fetchone()[0]
    require(not invalid, "Invalid cross-database listings: " + str(invalid))
    require(not db.execute("""SELECT 1 FROM core.enterprise_owners o LEFT JOIN main.core_accounts a
        ON a.id=o.account_id WHERE a.id IS NULL OR a.role<>'enterprise'""").fetchone(), "Invalid owner")
    require(not db.execute("""SELECT 1 FROM core.campaign_creator_assignments a
        LEFT JOIN main.creator_links l ON a.link_id=l.id AND a.sim_creator_id=l.creator_id
        WHERE l.id IS NULL""").fetchone(), "Invalid assignment reference")


def migrate(pair, expected=None, *, interrupt=False):
    with closing(connect(pair / FILES[0], "rw")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("ATTACH DATABASE ? AS core", ((pair / FILES[1]).resolve().as_uri()+"?mode=rw",))
        aliases = ("main", "core")
        for alias in aliases:
            require(db.execute(f"PRAGMA {alias}.journal_mode").fetchone()[0] == "delete",
                    "Atomic pair migration requires rollback journals")
            db.execute(f"PRAGMA {alias}.synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        try:
            before = [inventory(db, a) for a in aliases]
            if expected is not None:
                require(before == expected, "Pair changed since snapshot, take a fresh backup")
            for a in aliases:
                db.execute(LEDGER.format(db=a))
            versions = [set(r[0] for r in db.execute(f"SELECT version FROM {a}.ds_sqlite_versions"))
                        for a in aliases]
            require(versions[0] == versions[1] and versions[0] <= MIGRATIONS.keys(), "Migration version mismatch")
            for version, steps in MIGRATIONS.items():
                if version in versions[0]:
                    continue
                for alias, statements in zip(aliases, steps):
                    for statement in statements:
                        db.execute(statement)
            validate_links(db)
            for alias, baseline in zip(aliases, before):
                require(baseline.items() <= inventory(db, alias).items(), "Existing rows or schema changed")
            # Verify the old ledger along with every original object before appending
            # the new version rows. Both appends remain inside the same transaction.
            for version in sorted(MIGRATIONS.keys() - versions[0]):
                applied = datetime.now(timezone.utc).isoformat()
                for alias in aliases:
                    db.execute(f"INSERT INTO {alias}.ds_sqlite_versions VALUES (?,?)", (version, applied))
            for alias in aliases:
                recorded = {r[0] for r in db.execute(f"SELECT version FROM {alias}.ds_sqlite_versions")}
                require(recorded == MIGRATIONS.keys(), "Incomplete migration ledger")
            if interrupt:
                raise InterruptedError("Rollback rehearsal")
            db.commit()
        except BaseException:
            db.rollback()
            raise


def check(pair):
    result = []
    for name in FILES:
        with closing(connect(pair / name)) as db:
            result.append(inventory(db))
    return result


def rehearse(folder):
    target = ROOT / ".local/phase1" / folder.name / "trial"
    recover(folder, target)
    before = check(target)
    try:
        migrate(target, before, interrupt=True)
    except InterruptedError:
        pass
    require(check(target) == before, "Rollback failed")
    migrate(target, before)
    after = check(target)
    migrate(target)
    require(after == check(target), "Migration not repeatable")
    print("Recovery, rollback, migration and repeat execution verified:", target)
    return before


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--rehearse")
    group.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.apply:
        baseline = rehearse(backup())
        migrate(ACTIVE, baseline)
        print("Applied and verified", ACTIVE)
    else:
        rehearse(BACKUPS / args.rehearse)
