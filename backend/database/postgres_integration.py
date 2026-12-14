"""Read-only SQLAlchemy connections for DS-02F.3C isolation targets."""
from contextlib import contextmanager
import os

from sqlalchemy import URL, create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database.postgres_foundation import REVISION, assert_target, quote, target_roles

COMPATIBILITY = "ds02f3c_browse_1"
MARKER = "DealSense DS-02F.3C recovered integration"
PROJECTIONS = {
    "sim_creators": """
        SELECT id,handle,previous_handle,is_active,
               CASE WHEN is_active THEN display_name ELSE '' END AS display_name,
               NULL::text AS login_email,
               CASE WHEN is_active THEN niche END AS niche,
               CASE WHEN is_active THEN platform END AS platform,
               CASE WHEN is_active THEN bio END AS bio,
               CASE WHEN is_active THEN avatar_url END AS avatar_url,
               CASE WHEN is_active THEN follower_count END AS follower_count,
               CASE WHEN is_active THEN engagement_rate::double precision END AS engagement_rate,
               CASE WHEN is_active THEN is_demo_creator ELSE false END AS is_demo_creator,
               CASE WHEN is_active THEN spotlight_order END AS spotlight_order,
               CASE WHEN is_active THEN data_source END AS data_source,
               CASE WHEN is_active THEN audience_age::json END AS audience_age,
               CASE WHEN is_active THEN audience_gender_distribution::json END AS audience_gender_distribution,
               CASE WHEN is_active THEN audience_location::json END AS audience_location,
               CASE WHEN is_active THEN previous_brand_collaborations::json END AS previous_brand_collaborations,
               CASE WHEN is_active THEN created_at END AS created_at
        FROM instagram_sim.creator_profiles
    """,
    "sim_usernames": """
        SELECT username_key,creator_id,canonical,provenance FROM instagram_sim.username_claims
    """,
    "sim_content": """
        SELECT c.id,c.creator_id,c.slug AS content_slug,c.kind AS media_type,c.category,c.thumbnail_path,
               c.video_path,c.caption,c.imported_views AS views,c.imported_likes AS likes,
               c.imported_comment_count AS comments_count,c.published_at AS posted_at
        FROM instagram_sim.content c JOIN instagram_sim.creator_profiles p ON p.id=c.creator_id
        WHERE p.is_active AND c.state='published' AND c.timestamp_status='verified' AND c.published_at IS NOT NULL
    """,
    "sim_comments": """
        SELECT c.id,c.content_id,c.original_handle AS author_handle,r.body AS text,
               NULL::text AS intent_label,c.created_at
        FROM instagram_sim.comments c
        JOIN instagram_sim.comment_revisions r ON (r.comment_id,r.revision)=(c.id,c.current_revision)
        JOIN instagram_sim.sim_content v ON v.id=c.content_id
        WHERE c.deleted_at IS NULL AND NOT r.deletion
    """,
    "browse_stats": """
        SELECT count(*) AS total_creators,
               count(*) FILTER (WHERE is_active) AS active_creators,
               count(*) FILTER (WHERE NOT is_active) AS inactive_creators,
               count(*) FILTER (WHERE is_active AND is_demo_creator) AS demo_creators,
               (SELECT count(*) FROM instagram_sim.content) AS total_contents,
               (SELECT count(*) FROM instagram_sim.comments) AS total_comments
        FROM instagram_sim.creator_profiles
    """,
}


def install_projections(connection):
    """Provision the read-only overlay on a verified recovery target only."""
    roles = assert_target(connection)
    marker = connection.exec_driver_sql("""
        SELECT obj_description(oid,'pg_namespace') FROM pg_namespace WHERE nspname='dealsense_core'
    """).scalar_one()
    if marker != MARKER:
        raise RuntimeError("Compatibility projections require the designated recovery target.")
    social = quote(connection, roles["social"])
    core = quote(connection, roles["core"])
    owner = quote(connection, roles["social_owner"])
    for view, query in PROJECTIONS.items():
        connection.exec_driver_sql(f"CREATE VIEW instagram_sim.{view} AS {query}")
        connection.exec_driver_sql(f"ALTER VIEW instagram_sim.{view} OWNER TO {owner}")
        connection.exec_driver_sql(f"GRANT SELECT ON instagram_sim.{view} TO {social}")
    connection.exec_driver_sql(f"""CREATE VIEW dealsense_core.integration_revision AS
        SELECT version_num,'{COMPATIBILITY}'::text AS compatibility FROM dealsense_core.alembic_version""")
    connection.exec_driver_sql(
        f"ALTER VIEW dealsense_core.integration_revision OWNER TO {quote(connection, roles['migration'])}"
    )
    connection.exec_driver_sql(f"GRANT SELECT ON dealsense_core.integration_revision TO {core}")


def login_name(role, database):
    if role not in {"social", "core"}:
        raise ValueError("Unknown PostgreSQL application capability.")
    return target_roles(database)[role].replace("ds_", "ds3c_login_", 1)


class Runtime:
    """Two narrowly scoped login engines. All request transactions are read-only."""

    def __init__(self, database, social_password, core_password):
        self.roles = target_roles(database)
        if not social_password or not core_password:
            raise ValueError("Both PostgreSQL integration credentials are required.")
        self.engines = {}
        for role, password in (("social", social_password), ("core", core_password)):
            url = URL.create("postgresql+psycopg2", username=login_name(role, database),
                             password=password, host="127.0.0.1", port=5432, database=database)
            self.engines[role] = create_engine(
                url, hide_parameters=True, pool_size=2, max_overflow=0, pool_timeout=5,
                connect_args={"connect_timeout": 5, "application_name": f"dealsense_integration_{role}",
                              "options": "-c default_transaction_read_only=on -c timezone=UTC"},
                execution_options={"schema_translate_map": {None: "instagram_sim"}} if role == "social" else {},
            )

    @classmethod
    def from_environment(cls):
        return cls(os.environ.get("DEALSENSE_PG_DATABASE", ""),
                   os.environ.get("DEALSENSE_PG_SOCIAL_PASSWORD"),
                   os.environ.get("DEALSENSE_PG_CORE_PASSWORD"))

    @contextmanager
    def connection(self, role):
        with self.engines[role].connect() as conn, conn.begin():
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql(f"SET LOCAL ROLE {quote(conn, self.roles[role])}")
            yield conn

    @contextmanager
    def social_session(self):
        with self.connection("social") as conn:
            with Session(bind=conn, autoflush=False) as session:
                yield session

    def validate(self):
        try:
            for role in ("social", "core"):
                with self.connection(role) as conn:
                    assert_target(conn)
                    cap = self.roles[role]
                    found, read_only, superuser, create_database, create_role, recovery, login_superuser = conn.exec_driver_sql("""
                        SELECT current_user,current_setting('transaction_read_only'),
                               rol.rolsuper,rol.rolcreatedb,rol.rolcreaterole,
                               obj_description((SELECT oid FROM pg_namespace WHERE nspname='dealsense_core'),'pg_namespace'),
                               account.rolsuper OR account.rolcreatedb OR account.rolcreaterole OR account.rolinherit
                        FROM pg_roles rol CROSS JOIN pg_roles account
                        WHERE rol.rolname=current_user AND account.rolname=session_user
                    """).one()
                    if (found, read_only, superuser, create_database, create_role, recovery, login_superuser) != (
                        cap, "on", False, False, False, MARKER, False
                    ):
                        raise RuntimeError("PostgreSQL integration role or target is unsafe.")
                    if role == "core":
                        revision = conn.exec_driver_sql("SELECT version_num,compatibility FROM dealsense_core.integration_revision").one_or_none()
                        if revision != (REVISION, COMPATIBILITY):
                            raise RuntimeError("PostgreSQL integration schema revision does not match.")
                    else:
                        for view in PROJECTIONS:
                            conn.exec_driver_sql(f"SELECT * FROM instagram_sim.{view} LIMIT 0")
        except SQLAlchemyError:
            raise RuntimeError("PostgreSQL integration connection or permissions check failed.") from None

    def close(self):
        for engine in self.engines.values():
            engine.dispose()
