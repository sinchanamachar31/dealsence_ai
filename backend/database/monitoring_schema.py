
"""Additive social consent and core ingestion storage."""
from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer,
    JSON, String, Table, Text, UniqueConstraint, inspect, text,
)

from backend.database.audience_schema import CORE, SOCIAL

REVISION = "ds03b04_0003"
MARKER = "DealSense DS-03B DS-04 disposable verification"


class MonitoringSchema:
    def __init__(self, source, *, postgres=False):
        self.source = source
        self.metadata = source.metadata
        self.tables = []
        legacy = "comments" if postgres else "sim_comments"
        self.legacy = Table(legacy, self.metadata,
            Column("id", BigInteger, primary_key=True), Column("content_id", BigInteger),
            Column("created_at", DateTime(timezone=postgres)), schema=SOCIAL)
        if postgres:
            for name, datatype in (("current_revision", Integer), ("deleted_at", DateTime(timezone=True)), ("attribution", Text)):
                self.legacy.append_column(Column(name, datatype))
            self.legacy_revisions = Table("comment_revisions", self.metadata,
                Column("comment_id", BigInteger, primary_key=True), Column("revision", Integer, primary_key=True),
                Column("body", Text), Column("deletion", Boolean), schema=SOCIAL)
        else:
            self.legacy.append_column(Column("text", Text))

        link = f"{CORE}.creator_links.id"
        core = f"{CORE}.core_accounts.id"
        social = f"{SOCIAL}.social_accounts.id"
        creator = f"{source.creators.fullname}.id"
        content = f"{source.content.fullname}.id"

        self.requests = self.table(SOCIAL, "monitoring_requests",
            Column("id", String(36), primary_key=True),
            Column("link_id", ForeignKey(link), nullable=False, index=True),
            Column("purpose", String(32), nullable=False),
            Column("scopes", JSON, nullable=False),
            Column("history_days", Integer, nullable=False),
            Column("created_at", BigInteger, nullable=False),
            Column("expires_at", BigInteger, nullable=False),
            Column("status", String(12), nullable=False),
            Column("decided_at", BigInteger),
            Column("decided_by", ForeignKey(social)),
            CheckConstraint("history_days IN (0,7,30,90) AND expires_at > created_at"),
            CheckConstraint("status IN ('pending','approved','rejected','expired','cancelled')"))
        pending = self.requests.c.status == "pending"
        Index("uq_monitoring_pending_request", self.requests.c.link_id, unique=True,
              postgresql_where=pending, sqlite_where=pending)

        self.grants = self.table(SOCIAL, "monitoring_grants",
            Column("id", String(36), primary_key=True),
            Column("request_id", ForeignKey(f"{SOCIAL}.monitoring_requests.id"), nullable=False, unique=True),
            Column("link_id", ForeignKey(link), nullable=False),
            Column("version", Integer, nullable=False),
            Column("purpose", String(32), nullable=False),
            Column("scopes", JSON, nullable=False),
            Column("starts_at", BigInteger, nullable=False),
            Column("ends_at", BigInteger, nullable=False),
            Column("history_since", BigInteger),
            Column("history_until", BigInteger),
            Column("history_done", Boolean, nullable=False),
            Column("ended_at", BigInteger),
            Column("ended_reason", String(16)),
            UniqueConstraint("link_id", "version"),
            CheckConstraint("version > 0 AND ends_at > starts_at"),
            CheckConstraint("(history_since IS NULL AND history_until IS NULL) OR "
                            "(history_since IS NOT NULL AND history_until IS NOT NULL AND "
                            "history_since < history_until AND history_until <= starts_at)"))
        open_grant = self.grants.c.ended_at.is_(None)
        Index("uq_monitoring_open_grant", self.grants.c.link_id, unique=True,
              postgresql_where=open_grant, sqlite_where=open_grant)

        self.audit = self.table(SOCIAL, "monitoring_audit",
            Column("id", String(36), primary_key=True),
            Column("link_id", ForeignKey(link), nullable=False, index=True),
            Column("action", String(32), nullable=False),
            Column("subject_id", String(36), nullable=False),
            Column("actor_id", String(36)),
            Column("at", BigInteger, nullable=False, index=True))
        grant = f"{SOCIAL}.monitoring_grants.id"
        self.receipts = self.table(CORE, "observation_receipts",
            Column("event_id", ForeignKey(f"{SOCIAL}.social_outbox.id"), primary_key=True),
            Column("outcome", String(24), nullable=False),
            Column("recorded_at", BigInteger, nullable=False))
        self.jobs = self.table(CORE, "observation_jobs",
            Column("id", String(36), primary_key=True),
            Column("grant_id", ForeignKey(grant), nullable=False),
            Column("event_id", String(36), nullable=False),
            Column("legacy_id", ForeignKey(f"{SOCIAL}.{legacy}.id")),
            Column("creator_id", ForeignKey(creator), nullable=False),
            Column("fence", Integer, nullable=False),
            Column("state", String(16), nullable=False),
            Column("ready_at", BigInteger, nullable=False),
            Column("lease_until", BigInteger),
            Column("epoch", Integer, nullable=False),
            Column("attempts", Integer, nullable=False),
            Column("generation", Integer, nullable=False),
            Column("updated_at", BigInteger, nullable=False),
            Column("reason", String(32)),
            UniqueConstraint("grant_id", "event_id"),
            CheckConstraint("fence > 0 AND epoch >= 0 AND attempts >= 0 AND generation >= 0"),
            CheckConstraint("state IN ('ready','leased','retry','complete','discarded','failed')"))
        Index("ix_observation_jobs_queue", self.jobs.c.state, self.jobs.c.ready_at, self.jobs.c.lease_until)

        self.observations = self.table(CORE, "authorized_comment_observations",
            Column("id", String(36), primary_key=True),
            Column("grant_id", ForeignKey(grant), nullable=False),
            Column("event_id", String(36), nullable=False),
            Column("creator_id", ForeignKey(creator), nullable=False),
            Column("content_id", ForeignKey(content), nullable=False),
            Column("comment_key", String(48), nullable=False),
            Column("revision", Integer, nullable=False),
            Column("fence", Integer, nullable=False),
            Column("body", Text),
            Column("author_id", ForeignKey(social)),
            Column("provenance", String(24), nullable=False),
            Column("source_at", BigInteger, nullable=False),
            Column("observed_at", BigInteger, nullable=False),
            Column("invalidated_at", BigInteger),
            Column("invalidated_reason", String(16)),
            UniqueConstraint("grant_id", "event_id"),
            UniqueConstraint("grant_id", "comment_key", "revision"),
            CheckConstraint("revision > 0 AND fence > 0"),
            CheckConstraint("provenance IN ('native_verified','legacy_unverified')"),
            CheckConstraint("provenance <> 'legacy_unverified' OR author_id IS NULL"),
            CheckConstraint("(invalidated_at IS NULL AND body IS NOT NULL) OR "
                            "(invalidated_at IS NOT NULL AND body IS NULL AND author_id IS NULL)"))
        Index("ix_observation_recent", self.observations.c.grant_id, self.observations.c.observed_at)
        Index("ix_observation_comment", self.observations.c.creator_id, self.observations.c.comment_key)

        self.channels = self.table(CORE, "monitoring_channels",
            Column("account_id", ForeignKey(core), primary_key=True),
            Column("position", BigInteger, nullable=False))
        self.notices = self.table(CORE, "monitoring_notices",
            Column("id", String(36), primary_key=True),
            Column("account_id", ForeignKey(core), nullable=False),
            Column("position", BigInteger, nullable=False),
            Column("created_at", BigInteger, nullable=False, index=True),
            UniqueConstraint("account_id", "position"))

    def table(self, schema, name, *columns):
        result = Table(name, self.metadata, *columns, schema=schema)
        self.tables.append(result)
        return result

    def installed(self, connection):
        return all(inspect(connection).has_table(table.name, schema=table.schema if connection.dialect.name == "postgresql" else None)
                   for table in self.tables)
