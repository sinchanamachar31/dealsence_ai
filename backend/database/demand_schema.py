"""SQLite migration 4. Permissions start empty and are scoped to a single enterprise."""
SIM = [
    """CREATE TABLE main.demand_releases(
        id INTEGER PRIMARY KEY, enterprise_id INTEGER NOT NULL,
        source TEXT NOT NULL CHECK(source IN ('project','synthetic','monitoring')),
        reference TEXT NOT NULL, evidence_ref TEXT NOT NULL, operator TEXT NOT NULL,
        approved_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, revoked_at INTEGER,
        CHECK(expires_at>approved_at))""",
    """CREATE UNIQUE INDEX main.uq_demand_release ON demand_releases(enterprise_id,source,reference)
       WHERE revoked_at IS NULL""",
    *[f"""CREATE TRIGGER main.demand_release_{action.lower()} AFTER {action} ON sim_comments
       BEGIN UPDATE demand_releases SET revoked_at=unixepoch()
       WHERE source IN ('project','synthetic') AND reference=CAST(OLD.id AS TEXT)
       AND revoked_at IS NULL; END""" for action in ("UPDATE","DELETE")]
]

CORE = [
    """CREATE TABLE core.audience_analysis_runs(
       id INTEGER PRIMARY KEY, enterprise_id INTEGER NOT NULL REFERENCES enterprises(id),
       promotion_id INTEGER NOT NULL, brief_version INTEGER NOT NULL, requested_by TEXT NOT NULL,
       requested_source TEXT NOT NULL, actual_source TEXT, engine_version TEXT NOT NULL,
       taxonomy_version TEXT NOT NULL, config JSON NOT NULL, fingerprint TEXT,
       candidate_count INTEGER, authorized_count INTEGER, candidate_content_count INTEGER,
       authorized_content_count INTEGER, classified_count INTEGER, excluded_count INTEGER,
       uncertain_count INTEGER, status TEXT NOT NULL CHECK(status IN ('running','completed','insufficient','failed')),
       started_at TEXT NOT NULL, completed_at TEXT, failure TEXT,
       FOREIGN KEY(promotion_id,enterprise_id) REFERENCES deals_promotions(id,enterprise_id),
       FOREIGN KEY(promotion_id,brief_version) REFERENCES promotion_brief_versions(promotion_id,version))""",
    """CREATE INDEX core.ix_demand_history ON audience_analysis_runs
       (enterprise_id,promotion_id,brief_version,id DESC)""",
    """CREATE TABLE core.audience_intent_signals(
       id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES audience_analysis_runs(id),
       source TEXT NOT NULL, reference TEXT NOT NULL, release_id INTEGER NOT NULL,
       creator_id INTEGER NOT NULL, content_id INTEGER NOT NULL,
       intent TEXT NOT NULL, secondary JSON NOT NULL, category TEXT NOT NULL,
       relevance TEXT NOT NULL, mention TEXT, sentiment TEXT, confidence REAL NOT NULL,
       quality REAL NOT NULL, language TEXT NOT NULL, method TEXT NOT NULL, uncertainty TEXT,
       observed_at INTEGER NOT NULL, provenance TEXT NOT NULL, included INTEGER NOT NULL,
       UNIQUE(run_id,source,reference))""",
    "CREATE INDEX core.ix_signal_access ON audience_intent_signals(run_id,release_id)",
    """CREATE TABLE core.audience_demand_snapshots(
       id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES audience_analysis_runs(id),
       enterprise_id INTEGER NOT NULL REFERENCES enterprises(id), promotion_id INTEGER NOT NULL REFERENCES deals_promotions(id),
       creator_id INTEGER NOT NULL, creator_name TEXT, category TEXT NOT NULL,
       eligible INTEGER NOT NULL, relevant INTEGER NOT NULL, counts JSON NOT NULL, secondary_counts JSON NOT NULL,
       indicator REAL CHECK(indicator BETWEEN 0 AND 100), confidence REAL NOT NULL, coverage REAL NOT NULL,
       uncertainty REAL NOT NULL, metrics JSON NOT NULL, window_start INTEGER, window_end INTEGER,
       created_at TEXT NOT NULL, UNIQUE(run_id,creator_id))""",
    "CREATE INDEX core.ix_creator_demand ON audience_demand_snapshots(enterprise_id,promotion_id,creator_id,run_id DESC)",
]
