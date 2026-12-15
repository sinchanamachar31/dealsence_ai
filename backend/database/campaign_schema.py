"""Version 5. Existing assignment rows remain the sole contract records."""
CORE = [
    """CREATE TABLE core.campaigns(
      id INTEGER PRIMARY KEY, enterprise_id INTEGER NOT NULL, promotion_id INTEGER NOT NULL,
      brief_version INTEGER NOT NULL, name TEXT NOT NULL, objective TEXT NOT NULL,
      budget_minor INTEGER NOT NULL CHECK(budget_minor>0), currency TEXT NOT NULL,
      start_date TEXT NOT NULL, end_date TEXT NOT NULL CHECK(end_date>=start_date),
      requirements TEXT NOT NULL, deliverables JSON NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('DRAFT','READY','ACTIVE','PAUSED','COMPLETED','CANCELLED')),
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
      FOREIGN KEY(promotion_id,enterprise_id) REFERENCES deals_promotions(id,enterprise_id),
      FOREIGN KEY(promotion_id,brief_version) REFERENCES promotion_brief_versions(promotion_id,version),
      UNIQUE(enterprise_id,name,promotion_id,brief_version,start_date))""",
    """CREATE TABLE core.campaign_invitations(
      id INTEGER PRIMARY KEY, campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
      result_id INTEGER NOT NULL REFERENCES ai_match_results(id),
      sim_creator_id INTEGER NOT NULL REFERENCES creator_promotion_listings(sim_creator_id),
      creator_account_id TEXT NOT NULL, link_id TEXT NOT NULL,
      terms TEXT NOT NULL, fee_minor INTEGER NOT NULL CHECK(fee_minor>=0),
      deliverables JSON NOT NULL, deadline TEXT NOT NULL, created_at TEXT NOT NULL,
      sent_at TEXT, updated_at TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('DRAFT','SENT','ACCEPTED','DECLINED','EXPIRED','CANCELLED')),
      assignment_id INTEGER UNIQUE REFERENCES campaign_creator_assignments(id),
      CHECK((status='ACCEPTED')=(assignment_id IS NOT NULL)))""",
    """CREATE UNIQUE INDEX core.one_open_invite ON campaign_invitations(campaign_id,sim_creator_id)
       WHERE status IN ('DRAFT','SENT','ACCEPTED')""",
    """CREATE INDEX core.creator_inbox ON campaign_invitations(creator_account_id,sent_at)""",
    """CREATE TABLE core.campaign_deliverables(
      id INTEGER PRIMARY KEY, assignment_id INTEGER NOT NULL REFERENCES campaign_creator_assignments(id),
      kind TEXT NOT NULL, description TEXT NOT NULL, due_date TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('PENDING','SUBMITTED','CHANGES_REQUESTED','RESUBMITTED','APPROVED','REJECTED')),
      reference TEXT, content_id INTEGER, feedback TEXT, updated_at TEXT NOT NULL)""",
    """CREATE TABLE core.campaign_events(
      id INTEGER PRIMARY KEY, campaign_id INTEGER NOT NULL REFERENCES campaigns(id),
      invitation_id INTEGER REFERENCES campaign_invitations(id),
      deliverable_id INTEGER REFERENCES campaign_deliverables(id),
      actor_id TEXT NOT NULL, event TEXT NOT NULL, detail TEXT, created_at TEXT NOT NULL)""",
    """CREATE INDEX core.campaign_history ON campaign_events(campaign_id,id)""",
    """CREATE TABLE core.campaign_notifications(
      id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES campaign_events(id),
      invitation_id INTEGER NOT NULL REFERENCES campaign_invitations(id),
      recipient TEXT NOT NULL, read_at TEXT, UNIQUE(event_id,recipient))""",
    """CREATE TABLE core.campaign_observations(
      deliverable_id INTEGER PRIMARY KEY REFERENCES campaign_deliverables(id),
      content_id INTEGER UNIQUE NOT NULL, observed_at TEXT NOT NULL, posted_at TEXT NOT NULL,
      likes INTEGER, views INTEGER, comments_count INTEGER, source TEXT NOT NULL CHECK(source='sim_content'))""",
    *[f"""CREATE TRIGGER core.freeze_campaign_events_{op} BEFORE {op} ON campaign_events
       BEGIN SELECT RAISE(ABORT,'Immutable campaign history'); END""" for op in ('UPDATE','DELETE')]
]
