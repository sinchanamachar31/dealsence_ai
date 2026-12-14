"""Run the migration-free integration selection in its own Python process.

This is a fixture-based check, not a live PostgreSQL or migration test.
Run from the repository root with python -B -m backend.scripts.check_integration.
"""
import os
from pathlib import Path
import secrets
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]
CASES = [
    "ai_engine/tests", "tests",
    "../backend/tests/test_audience_milestone.py",
    "../backend/tests/test_monitoring_ingestion.py",
    "../backend/tests/test_backend.py",
    "../backend/tests/test_creator_routes.py",
    "../backend/tests/test_integration_route_guards.py",
    "../backend/tests/test_postgres_integration.py",
    "../backend/tests/test_postgres_foundation.py",
    "../backend/tests/test_matching.py",
    "../backend/tests/test_hybrid_match.py",
    "../backend/tests/test_studio.py",
    "../backend/tests/test_combined_pool.py",
    "../backend/tests/test_instagram_integration.py",
    "../backend/tests/test_creator_identity.py::test_username_normalization",
    "../backend/tests/test_creator_roster.py::test_roster_rejects_invalid_and_colliding_handles",
    "../backend/tests/test_creator_roster.py::test_diversification_handles_empty_and_uneven_populations",
    "../backend/tests/test_ds02d_media_integration.py::test_ds02d_manifest_and_static_assets_match_hashes",
    "../backend/tests/test_ds02d_media_integration.py::test_archived_creators_and_shared_content_keep_boundaries",
]


def main():
    scratch = ROOT / ".local"
    (scratch / "tmp").mkdir(parents=True, exist_ok=True)
    os.environ.update(
        SIM_DATABASE_URL="sqlite://", DEALSENSE_DATABASE_URL="sqlite://",
        CORE_DATABASE_URL="sqlite://", DEALSENSE_DB_MODE="sqlite",
        DEALSENSE_PRELOAD_AI="false", DEALSENSE_AUDIENCE_DB="",
        HF_HOME=str(scratch / "hf"), HF_HUB_CACHE=str(scratch / "hf/hub"),
        XDG_CACHE_HOME=str(scratch / "cache"), TORCH_HOME=str(scratch / "torch"),
        HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1",
        OMP_NUM_THREADS="2", TMP=str(scratch / "tmp"), TEMP=str(scratch / "tmp"),
        TMPDIR=str(scratch / "tmp"), PYTHON_DOTENV_DISABLED="1",
    )
    sys.path.insert(0, str(ROOT / "dealsense"))
    # Append optional library paths after this interpreter's packages.
    sys.path.extend(filter(None, os.getenv("DEALSENSE_TEST_LIBS", "").split(os.pathsep)))
    os.environ["PYTHONPATH"] = os.pathsep.join(str(Path(p).resolve()) for p in sys.path if p)

    import pytest
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool
    from backend.database.audience_runtime import AudienceRuntime, sqlite_engine
    from backend.database.audience_schema import install_sqlite_username_guards
    from backend.database.creator_roster import reviewed_roster
    from backend.database.sim_db import Base, get_sim_db
    from backend.main import app
    from backend.models.sim_models import SimCreator, SimContent, SimComment, SimUsername
    from backend.tests import test_audience_milestone as accounts, test_monitoring_ingestion as monitoring

    @pytest.fixture
    def runtime(tmp_path, monkeypatch, request):
        """Replace only the migrated snapshot fixture with a fresh current-schema store."""
        if request.module is monitoring:
            request.getfixturevalue("clock")
        engine = sqlite_engine(tmp_path / "isolated.sqlite")
        request.addfinalizer(engine.dispose)
        isolated = AudienceRuntime(engine, secrets.token_bytes(32), [accounts.ORIGIN], loopback_http=True)
        with engine.begin() as db:
            Base.metadata.create_all(db)
            isolated.schema.metadata.create_all(db, tables=isolated.schema.tables + isolated.monitoring.tables)
            install_sqlite_username_guards(db)
        with Session(engine) as session:
            for creator, name in [(1, "maya.spoonful"), (2, "kiara.in.daylight"),
                                  (3, "rey.roomtorep"), (101, "old.fixture")]:
                session.add(SimCreator(id=creator, handle="@" + name, display_name=name,
                                       niche="Fitness", is_active=creator != 101))
                session.flush()
                session.add(SimUsername(username_key=name, creator_id=creator,
                                        canonical=True, provenance="fixture"))
            for cid, owner in [(1, 1), (13, 2), (24, 3)]:
                session.add(SimContent(id=cid, creator_id=owner, content_slug=str(cid),
                                       caption="example", thumbnail_path="/fixture.jpg", media_type="post"))
            session.flush()
            session.add_all([SimComment(content_id=24, author_handle="@tester", text="example")
                             for _ in range(3)])
            session.commit()
        isolated.monitoring_ready = True
        monkeypatch.setattr(app.state, "audience_runtime", isolated, raising=False)
        return isolated

    accounts.runtime = monitoring.runtime = runtime

    class Isolated:
        warnings = Counter()

        def pytest_warning_recorded(self, warning_message):
            self.warnings[warning_message.category.__name__, str(warning_message.message)[:100]] += 1

        def pytest_terminal_summary(self, terminalreporter):
            for message, count in self.warnings.most_common(12):
                terminalreporter.write_line(f"{count} {message}")

        @pytest.fixture(autouse=True)
        def isolated(self, request, monkeypatch):
            name = request.module.__name__
            if name.endswith("test_instagram_integration"):
                monkeypatch.setattr(request.module, "init_sim_db", Base.metadata.create_all)
            if name.endswith("test_combined_pool"):
                engine = create_engine("sqlite://", poolclass=StaticPool,
                                       connect_args={"check_same_thread": False})
                request.addfinalizer(engine.dispose)
                Base.metadata.create_all(engine)
                with Session(engine) as session:
                    for row in reviewed_roster():
                        session.add(SimCreator(id=row.creator_id, handle=row.new_username,
                                               display_name=row.full_name, niche=row.niche,
                                               is_active=row.is_active, bio=row.niche))
                    session.commit()

                def override():
                    with Session(engine) as db:
                        yield db

                monkeypatch.setitem(app.dependency_overrides, get_sim_db, override)

    os.chdir(ROOT / "dealsense")
    return pytest.main(["-p", "no:cacheprovider", "-q", "--tb=short", "--disable-warnings",
                        "-k", "not test_safe_migration_adds_missing_columns_and_preserves_data",
                        *CASES], plugins=[Isolated()])


if __name__ == "__main__":
    raise SystemExit(main())
