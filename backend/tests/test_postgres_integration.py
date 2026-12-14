"""Fast checks for the compatibility boundary; owner runner checks real PostgreSQL."""
import pytest
from fastapi.testclient import TestClient

from backend.database.postgres_integration import PROJECTIONS, Runtime, login_name
from backend.main import app


def test_database_mode_does_not_fall_back(monkeypatch):
    monkeypatch.setenv("DEALSENSE_DB_MODE","not-supported")
    with pytest.raises(RuntimeError,match="must be sqlite or postgresql"):
        with TestClient(app):
            pass


def test_postgres_mode_refuses_operational_or_missing_configuration(monkeypatch):
    monkeypatch.setenv("DEALSENSE_DB_MODE","postgresql")
    monkeypatch.setenv("DEALSENSE_PG_DATABASE","postgres")
    with pytest.raises(ValueError,match="outside the approved"):
        with TestClient(app):
            pass


def test_deployed_configuration_rejects_sqlite_fallback(monkeypatch):
    import backend.main as main

    monkeypatch.setattr(main.settings, "app_env", "production")
    with pytest.raises(RuntimeError, match="SQLite is restricted"):
        main._validate_runtime_configuration("sqlite")


def test_postgres_mode_uses_no_sqlite_initializers(monkeypatch):
    import backend.database.postgres_integration as integration
    import backend.main as main

    class Stub:
        validated=False
        disposed=False

        def validate(self):self.validated=True
        def close(self):self.disposed=True

    stub=Stub()
    monkeypatch.setenv("DEALSENSE_DB_MODE","postgresql")
    monkeypatch.setattr(integration.Runtime,"from_environment",lambda:stub)
    monkeypatch.setattr(main,"init_sim_db",lambda:pytest.fail("SQLite initializer called"))
    monkeypatch.setattr(main.CoreBase.metadata,"create_all",lambda **kw:pytest.fail("DDL on startup"))
    with TestClient(app) as client:
        assert stub.validated
        origin = "http://127.0.0.1:3000"
        for method, path in (
            ("POST", "/api/sim/auth/login"),
            ("POST", "/api/sim/auth/register"),
            ("POST", "/api/sim/comments"),
            ("POST", "/api/sim/posts/1/like"),
            ("POST", "/api/sim/creators/2/follow"),
            ("GET", "/api/enterprise/enterprises"),
            ("POST", "/api/enterprise/promotions"),
            ("POST", "/api/enterprise/creators/2/assign-promotion"),
            ("POST", "/api/internal/comments/sync"),
            ("POST", "/api/internal/creators/recompute-scores"),
        ):
            denied = client.request(method, path, headers={"Origin": origin})
            assert denied.status_code == 501
            assert denied.headers["access-control-allow-origin"] == origin
        preflight = client.options("/api/sim/auth/login", headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == origin
        foreign = client.post("/api/sim/auth/login", headers={"Origin": "https://example.test"})
        assert foreign.status_code == 501
        assert "access-control-allow-origin" not in foreign.headers
    assert stub.disposed


def test_foundation_projections_separate_archive_and_intent():
    assert "p.is_active" in PROJECTIONS["sim_content"]
    assert "published_at IS NOT NULL" in PROJECTIONS["sim_content"]
    assert "timestamp_status='verified'" in PROJECTIONS["sim_content"]
    assert "NULL::text AS intent_label" in PROJECTIONS["sim_comments"]
    assert "c.current_revision" in PROJECTIONS["sim_comments"]
    assert "NULL::text AS login_email" in PROJECTIONS["sim_creators"]


def test_login_roles_and_password_validation():
    target="dealsense_ds02f3_test_20261213t164000z_01234567"
    assert login_name("social",target)=="ds3c_login_social_20261213t164000z_01234567"
    assert login_name("core",target)!="postgres"
    with pytest.raises(ValueError,match="credentials"):
        Runtime(target,None,None)



@pytest.mark.parametrize("failure,match", [
    ("revision","revision does not match"),
    ("permissions","connection or permissions check failed"),
])
def test_runtime_rejects_missing_revision_and_unreadable_views(monkeypatch, failure, match):
    from contextlib import contextmanager
    from sqlalchemy.exc import SQLAlchemyError
    import backend.database.postgres_integration as integration

    target="dealsense_ds02f3_test_20261213t164000z_01234567"
    class FakeResult:
        def __init__(self, value):
            self.value = value

        def one(self):
            return self.value

        def one_or_none(self):
            return self.value

    runtime = object.__new__(Runtime)
    runtime.roles = integration.target_roles(target)

    @contextmanager
    def connect(role):
        class Connection:
            def exec_driver_sql(self, statement):
                if "current_user" in statement:
                    return FakeResult((runtime.roles[role], "on", False, False, False, integration.MARKER, False))
                if role=="core":
                    return FakeResult(None)
                if failure=="permissions":
                    raise SQLAlchemyError("missing privilege")
                return FakeResult(None)

        yield Connection()

    monkeypatch.setattr(runtime,"connection",connect)
    monkeypatch.setattr(integration,"assert_target",lambda conn: runtime.roles)
    with pytest.raises(RuntimeError,match=match):
        runtime.validate()



@pytest.mark.parametrize("tool", ["pg_dump", "pg_restore"])
def test_backup_utilities_reuse_verified_credential_without_prompt_or_leak(monkeypatch, tmp_path, tool):
    import os
    from subprocess import CompletedProcess, DEVNULL
    from backend.scripts import validate_postgres_integration as runner

    monkeypatch.setattr(runner, "STAGE", tmp_path)
    monkeypatch.setenv("PGPASSWORD", "inherited-test-value")
    monkeypatch.setenv("PGSSLMODE", "unrelated-test-value")
    calls = []
    marker = "verified-test-value"

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        if "--version" in command:
            return CompletedProcess(command, 0, stdout=f"{tool} (PostgreSQL) 19.0", stderr="")
        assert "--no-password" in command and "-W" not in command
        assert all(marker not in arg for arg in command)
        assert kwargs["stdin"] == DEVNULL and kwargs["capture_output"]
        assert kwargs["env"]["PGPASSWORD"] == marker
        assert kwargs["env"]["PGPASSFILE"] == str(tmp_path/"unused-no-password-file")
        assert "PGSSLMODE" not in kwargs["env"]
        return CompletedProcess(command, 1, stdout="", stderr=f"password authentication failed: {marker}")

    monkeypatch.setattr(runner.subprocess, "run", fake_run)
    with pytest.raises(runner.BackupUtilityError) as raised:
        runner.pg_utility(tool, marker, "--dbname", "isolated_db")
    assert raised.value.diagnostic == {"tool":tool,"exit_code":1,"classification":"authentication_rejected"}
    assert marker not in str(raised.value)
    assert os.environ["PGPASSWORD"] == "inherited-test-value"
    assert len(calls) == 2


def test_backup_resume_only_accepts_recorded_attempt_before_provisioning():
    from backend.scripts.validate_postgres_integration import can_resume_owner_run

    evidence = {"status":"failed","stage":"custom-format source backup",
                "catalog_before":["postgres"],"recovery_target":"disposable_test"}
    assert can_resume_owner_run(evidence,"custom-format source backup")
    assert not can_resume_owner_run(evidence,"preflight")
    for field in ("backup","restore","catalog_after"):
        assert not can_resume_owner_run({**evidence,field:{}}, "custom-format source backup")
    assert not can_resume_owner_run({**evidence,"status":"passed"}, "custom-format source backup")



def test_parity_resume_requires_a_completed_preserved_restore():
    from backend.scripts.validate_postgres_integration import can_resume_restored

    record = {"status":"failed","stage":"restricted startup and parity",
              "catalog_before":["postgres"],"recovery_target":"disposable_test",
              "foundation_source_unchanged":True,"backup":{"sha256":"verified"},
              "restore":{"compared":True}}
    assert can_resume_restored(record)
    assert not can_resume_restored({**record,"stage":"custom-format source backup"})
    assert not can_resume_restored({**record,"foundation_source_unchanged":False})
    assert not can_resume_restored({**record,"restore":{"compared":False}})
    assert not can_resume_restored({**record,"catalog_after":["postgres","disposable_test"]})


def test_write_probe_tests_grants_and_updates_a_simple_projection(monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace
    from sqlalchemy.exc import SQLAlchemyError
    from backend.scripts import validate_postgres_integration as runner

    def connection(capability):
        class Stub:
            def exec_driver_sql(self, statement, params=None):
                if statement=="SHOW transaction_read_only":
                    return SimpleNamespace(scalar_one=lambda:"on")
                if "has_table_privilege" in statement:
                    return SimpleNamespace(one=lambda:(False,False,False))
                if statement.startswith("UPDATE"):
                    assert "sim_usernames SET canonical" in statement
                error=SQLAlchemyError("denied")
                error.orig=SimpleNamespace(pgcode="42501")
                raise error

        yield Stub()

    fake_runtime=SimpleNamespace(validate=lambda:None,close=lambda:None,connection=contextmanager(connection))
    monkeypatch.setattr(runner,"Runtime",lambda *args:fake_runtime)
    checks=runner.denied_runtime("disposable_test",{"social":"test","core":"test"})
    assert checks["social_view_no_write_grants"] and checks["core_view_no_write_grants"]
    assert checks["social_view_write"]=="42501"



def test_browser_resume_requires_verified_api_and_discovery():
    from backend.scripts.validate_postgres_integration import can_resume_browser

    prior={"status":"failed","stage":"CRA browser verification","restore":{"compared":True},
           "foundation_source_unchanged":True,"backup":{"sha256":"verified"},
           "permission_denials":{"social_core_read":"42501"},
           "parity":{"pagination_order_equal":True},
           "discovery":{"authorized_demand_evidence":False}}
    assert can_resume_browser(prior)
    assert not can_resume_browser({**prior,"parity":{}})
    assert not can_resume_browser({**prior,"permission_denials":{}})
    assert not can_resume_browser({**prior,"discovery":{"authorized_demand_evidence":True}})
    assert not can_resume_browser({**prior,"catalog_after":["postgres"]})
