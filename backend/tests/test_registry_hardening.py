"""SQLite creator ownership constraints and the version-two upgrade."""

from contextlib import closing
import sqlite3

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database.sim_db import init_sim_db
from backend.models.sim_models import SimCreator
from backend.scripts.harden_creator_registry import activate_hardening, upgrade_registry
from backend.scripts.migrate_creator_identity import migrate_identity, pair_hashes
from backend.services.username_registry import HARDENING_TRIGGERS
from backend.tests.test_creator_identity import legacy_pair  # noqa: F401


def identity_snapshot(db):
    return {
        table: db.execute(f"SELECT * FROM {table} ORDER BY {order}").fetchall()
        for table, order in (
            ("sim_creators", "id"), ("sim_usernames", "username_key"),
            ("sim_content", "id"), ("sim_comments", "id"), ("sim_activity_logs", "id"),
        )
    }


@pytest.fixture
def completed_pair(legacy_pair):
    migrate_identity(*legacy_pair)
    return legacy_pair


def insert_creator(creator_id, handle):
    return (
        "INSERT OR REPLACE INTO sim_creators(id,handle,display_name,niche) "
        "VALUES (?,?,'Probe','Probe')",
        (creator_id, handle),
    )


@pytest.mark.parametrize("enforce", [False, True], ids=["raw-defaults", "supported-pragmas"])
def test_sqlite_conflicts_preserve_owners_and_relationships(completed_pair, enforce):
    sim, _ = completed_pair
    with closing(sqlite3.connect(sim)) as db:
        if enforce:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA recursive_triggers=ON")
        before = identity_snapshot(db)
        operations = (
            ("INSERT OR REPLACE INTO sim_creators(id,handle,display_name,niche,login_email) "
             "SELECT 1001,'@conflict.probe','Probe',niche,login_email FROM sim_creators WHERE id=2", ()),
            ("UPDATE OR REPLACE sim_creators SET login_email=(SELECT login_email "
             "FROM sim_creators WHERE id=2) WHERE id=4", ()),
            insert_creator(2, "@another.probe"),
            insert_creator(1001, "@kiara.in.daylight"),
            insert_creator(1001, "@MEERA.GLOWLAB"),
            ("UPDATE OR REPLACE sim_creators SET handle='@vihaan.oneport' WHERE id=2", ()),
            ("UPDATE sim_creators SET previous_handle='@kabir.desksetup' WHERE id=2", ()),
            ("DELETE FROM sim_creators WHERE id=2", ()),
            ("DELETE FROM sim_creators WHERE id=101", ()),
            ("UPDATE sim_creators SET id=1001 WHERE id=2", ()),
            ("UPDATE OR REPLACE sim_creators SET rowid=4 WHERE id=2", ()),
            ("INSERT INTO sim_usernames VALUES ('missing.owner',9999,0,'probe')", ()),
            ("INSERT OR REPLACE INTO sim_usernames VALUES ('meera.glowlab',4,0,'probe')", ()),
            ("INSERT INTO sim_usernames VALUES ('wrong.canonical',2,1,'probe')", ()),
            ("UPDATE sim_usernames SET creator_id=4 WHERE username_key='kiara.in.daylight'", ()),
            ("DELETE FROM sim_usernames WHERE username_key='kiara.in.daylight'", ()),
        )
        for sql, parameters in operations:
            db.execute("BEGIN")
            db.execute("UPDATE sim_creators SET display_name='Temporary' WHERE id=8")
            with pytest.raises(sqlite3.IntegrityError), db:
                db.execute(sql, parameters)
            assert identity_snapshot(db) == before, sql
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT count(*) FROM sim_creators WHERE id=2").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM sim_usernames WHERE creator_id=2").fetchone() == (2,)


def test_supported_pool_enforces_pragmas_and_rolls_back_orm_writes(completed_pair):
    sim, _ = completed_pair
    db_engine = create_engine("sqlite:///" + sim.as_posix())
    try:
        # Exercise a connection already in the pool before initialization.
        with db_engine.connect():
            pass
        init_sim_db(db_engine)
        with db_engine.connect() as conn:
            for setting in ("foreign_keys", "recursive_triggers"):
                assert conn.exec_driver_sql(f"PRAGMA {setting}").scalar_one() == 1
                conn.exec_driver_sql(f"PRAGMA {setting}=OFF")
        with db_engine.connect() as conn:
            for setting in ("foreign_keys", "recursive_triggers"):
                assert conn.exec_driver_sql(f"PRAGMA {setting}").scalar_one() == 1

        with closing(sqlite3.connect(sim)) as db:
            before = identity_snapshot(db)
        with Session(db_engine) as session:
            email = session.get(SimCreator, 2).login_email
            session.get(SimCreator, 8).display_name = "Temporary"
            session.flush()
            session.add(SimCreator(id=1001, handle="@orm.probe", login_email=email,
                                   display_name="Probe", niche="Probe"))
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()
            session.delete(session.get(SimCreator, 2))
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()
        with closing(sqlite3.connect(sim)) as db:
            assert identity_snapshot(db) == before
    finally:
        db_engine.dispose()


def test_existing_v1_registry_upgrade_and_rerun_are_schema_only(completed_pair, tmp_path):
    sim, core = completed_pair
    # Construct the exact version-one shape on the disposable fixture.
    with closing(sqlite3.connect(sim)) as db:
        for statement in HARDENING_TRIGGERS:
            db.execute(f"DROP TRIGGER {statement.split()[5]}")
        before_rows = identity_snapshot(db)
    before = pair_hashes(sim, core)
    db_engine = create_engine("sqlite:///" + sim.as_posix())
    try:
        with pytest.raises(RuntimeError, match="backed-up creator registry schema upgrade"):
            init_sim_db(db_engine)
    finally:
        db_engine.dispose()
    assert pair_hashes(sim, core) == before
    result = activate_hardening(sim, core, tmp_path / "guard-backup", expected_hashes=before)
    assert result["schema_changed"] and result["table_rows_written"] == 0
    assert result["backup_verified"] and result["rerun_wrote_zero_bytes"]
    assert result["creator_count"] == result["canonical_count"] == 120
    assert result["registry_count"] == 355
    after = pair_hashes(sim, core)
    assert after[sim.name] != before[sim.name]
    assert after[core.name] == before[core.name]
    assert not upgrade_registry(sim, core)["schema_changed"]
    assert pair_hashes(sim, core) == after
    with closing(sqlite3.connect(sim)) as db:
        assert identity_snapshot(db) == before_rows
