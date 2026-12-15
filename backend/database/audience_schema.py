
"""Additive account, audience and interaction storage for DS-03A/DS-02E-Lite."""
from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Column, ForeignKey, ForeignKeyConstraint,
    Index, Integer, JSON, MetaData, String, Table, Text, UniqueConstraint, text,
)

SOCIAL = "instagram_sim"
CORE = "dealsense_core"
SQLITE_SCHEMAS = {SOCIAL: None, CORE: None}


def install_sqlite_username_guards(connection):
    for table, other in (("sim_usernames", "audience_username_claims"),
                         ("audience_username_claims", "sim_usernames")):
        for operation in ("INSERT", "UPDATE"):
            connection.exec_driver_sql(f'''
                CREATE TRIGGER IF NOT EXISTS ds03a_{table}_{operation.lower()}
                BEFORE {operation} ON {table}
                WHEN EXISTS (SELECT 1 FROM {other} WHERE username_key=NEW.username_key)
                BEGIN SELECT RAISE(ABORT, 'Username already claimed'); END
            ''')


class AudienceSchema:
    def __init__(self, postgres=False):
        self.metadata = MetaData()
        self.tables = []
        id_type = BigInteger().with_variant(Integer(), "sqlite")
        creator_name = "creator_profiles" if postgres else "sim_creators"
        content_name = "content" if postgres else "sim_content"
        self.creators = Table(creator_name, self.metadata, Column("id", id_type, primary_key=True),
                              Column("handle", Text), Column("display_name", Text), Column("is_active", Boolean), schema=SOCIAL)
        self.content = Table(content_name, self.metadata, Column("id", id_type, primary_key=True),
                             Column("creator_id", id_type), schema=SOCIAL)
        if postgres:
            self.content.append_column(Column("state", Text))
            self.content.append_column(Column("timestamp_status", Text))
        self.legacy_claims = Table("username_claims" if postgres else "sim_usernames", self.metadata,
                                   Column("username_key", String(64), primary_key=True), schema=SOCIAL)
        creator = f"{SOCIAL}.{creator_name}.id"
        content = f"{SOCIAL}.{content_name}.id"
        self.accounts, self.credentials, self.sessions, self.refresh_uses, self.rate_limits = {}, {}, {}, {}, {}
        for platform, schema, roles in (
            ("social", SOCIAL, "'creator','audience','admin'"),
            ("core", CORE, "'creator','enterprise','admin'"),
        ):
            account = self.table(schema, platform + "_accounts",
                Column("id", String(36), primary_key=True),
                Column("username", String(64), nullable=False, unique=True),
                Column("role", String(16), nullable=False),
                Column("active", Boolean, nullable=False, server_default=text("true")),
                Column("created_at", BigInteger, nullable=False),
                CheckConstraint(f"role IN ({roles})"))
            ref = f"{schema}.{account.name}.id"
            self.accounts[platform] = account
            self.credentials[platform] = self.table(schema, platform + "_credentials",
                Column("account_id", ForeignKey(ref), primary_key=True),
                Column("verifier", Text, nullable=False))
            session = self.table(schema, platform + "_sessions",
                Column("id", String(36), primary_key=True),
                Column("account_id", ForeignKey(ref), nullable=False, index=True),
                Column("refresh_digest", String(64), nullable=False, unique=True),
                Column("csrf_nonce", String(64), nullable=False),
                *(Column(name, BigInteger, nullable=False) for name in ("created_at", "seen_at", "expires_at")),
                Column("revoked_at", BigInteger))
            self.sessions[platform] = session
            self.refresh_uses[platform] = self.table(schema, platform + "_session_refresh_uses",
                Column("digest", String(64), primary_key=True),
                Column("session_id", ForeignKey(f"{schema}.{session.name}.id"), nullable=False, index=True),
                Column("consumed_at", BigInteger, nullable=False))
            self.rate_limits[platform] = self.table(schema, platform + "_rate_limits",
                Column("key", String(64), primary_key=True),
                Column("window", BigInteger, primary_key=True, autoincrement=False),
                Column("count", Integer, nullable=False))
        actor = f"{SOCIAL}.social_accounts.id"
        core = f"{CORE}.core_accounts.id"
        self.claims = self.table(SOCIAL, "audience_username_claims",
            Column("username_key", String(64), primary_key=True),
            Column("account_id", ForeignKey(actor), unique=True, nullable=False))
        self.owners = self.table(SOCIAL, "creator_account_profiles",
            Column("creator_id", ForeignKey(creator), primary_key=True),
            Column("account_id", ForeignKey(actor), nullable=False, index=True),
            UniqueConstraint("creator_id", "account_id"))
        self.personas = self.table(SOCIAL, "simulator_personas",
            Column("account_id", ForeignKey(actor), primary_key=True),
            Column("preferences", JSON, nullable=False))
        self.challenges = self.table(CORE, "creator_link_challenges",
            Column("digest", String(64), primary_key=True),
            Column("core_session_id", ForeignKey(f"{CORE}.core_sessions.id"), nullable=False),
            Column("social_session_id", ForeignKey(f"{SOCIAL}.social_sessions.id"), nullable=False),
            Column("core_account_id", ForeignKey(core), nullable=False),
            Column("social_account_id", ForeignKey(actor), nullable=False),
            Column("creator_id", ForeignKey(creator), nullable=False),
            Column("expires_at", BigInteger, nullable=False),
            Column("used_at", BigInteger))
        self.links = self.table(CORE, "creator_links",
            Column("id", String(36), primary_key=True),
            Column("creator_id", ForeignKey(creator), nullable=False),
            Column("core_account_id", ForeignKey(core), nullable=False, index=True),
            Column("social_account_id", ForeignKey(actor), nullable=False),
            Column("created_at", BigInteger, nullable=False),
            Column("ended_at", BigInteger),
            ForeignKeyConstraint(["creator_id", "social_account_id"],
                [f"{SOCIAL}.creator_account_profiles.creator_id", f"{SOCIAL}.creator_account_profiles.account_id"]))
        live = self.links.c.ended_at.is_(None)
        Index("uq_creator_links_live_owner", self.links.c.creator_id, unique=True,
              postgresql_where=live, sqlite_where=live)
        self.comments = self.table(SOCIAL, "native_comments",
            Column("id", String(36), primary_key=True),
            Column("content_id", ForeignKey(content), nullable=False, index=True),
            Column("account_id", ForeignKey(actor), nullable=False),
            Column("parent_id", String(36)),
            Column("current_revision", Integer, nullable=False),
            Column("created_at", BigInteger, nullable=False),
            Column("deleted_at", BigInteger),
            CheckConstraint("current_revision > 0"),
            UniqueConstraint("id", "content_id"),
            ForeignKeyConstraint(["parent_id","content_id"],
                                 [f"{SOCIAL}.native_comments.id",f"{SOCIAL}.native_comments.content_id"]))
        self.revisions = self.table(SOCIAL, "native_comment_revisions",
            Column("comment_id", ForeignKey(f"{SOCIAL}.native_comments.id"), primary_key=True),
            Column("revision", Integer, primary_key=True, autoincrement=False),
            Column("body", Text),
            Column("created_at", BigInteger, nullable=False),
            CheckConstraint("revision > 0 AND (body IS NULL OR length(body) BETWEEN 1 AND 2000)"))
        self.comments.append_constraint(ForeignKeyConstraint(["id", "current_revision"],
            [f"{SOCIAL}.native_comment_revisions.comment_id", f"{SOCIAL}.native_comment_revisions.revision"],
            name="fk_native_comment_current_revision", deferrable=True, initially="DEFERRED", use_alter=True))
        self.likes = self.interaction("content_likes", "content_id", content, actor)
        # Installed separately for the split local onboarding runtime.
        self.onboarding_handoff = Table("creator_onboarding_handoffs", self.metadata,
            Column("core_session_id", ForeignKey(f"{CORE}.core_sessions.id"), primary_key=True),
            Column("digest", String(64), nullable=False, unique=True),
            Column("expires_at", BigInteger, nullable=False),
            Column("creator_id", ForeignKey(creator)),
            Column("policy_version", Integer), schema=CORE)
        self.commercial = Table("creator_commercial_profiles", self.metadata,
            Column("link_id", ForeignKey(f"{CORE}.creator_links.id"), primary_key=True),
            Column("declared_niche", String(100), nullable=False),
            Column("expected_fee_minor", Integer, nullable=False),
            Column("currency", String(3), nullable=False),
            Column("updated_at", BigInteger, nullable=False),
            CheckConstraint("expected_fee_minor >= 0 AND expected_fee_minor <= 100000000"),
            CheckConstraint("currency = 'INR'"), schema=CORE)
        self.saves = self.interaction("content_saves", "content_id", content, actor)
        self.follows = self.interaction("creator_follows", "creator_id", creator, actor)
        self.outbox = self.table(SOCIAL, "social_outbox",
            Column("id", String(36), primary_key=True),
            Column("kind", String(32), nullable=False),
            Column("account_id", ForeignKey(actor), nullable=False),
            Column("creator_id", ForeignKey(creator), nullable=False),
            Column("content_id", ForeignKey(content)),
            Column("comment_id", ForeignKey(f"{SOCIAL}.native_comments.id")),
            Column("revision", Integer),
            Column("occurred_at", BigInteger, nullable=False, index=True))

    def table(self, schema, name, *columns):
        table = Table(name, self.metadata, *columns, schema=schema)
        self.tables.append(table)
        return table

    def interaction(self, name, field, target, actor):
        table = self.table(SOCIAL, name,
            Column("account_id", ForeignKey(actor), primary_key=True),
            Column(field, ForeignKey(target), primary_key=True),
            Column("created_at", BigInteger, nullable=False))
        Index(f"ix_{name}_{field}", table.c[field])
        return table
