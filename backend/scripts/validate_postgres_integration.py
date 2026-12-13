"""Owner-terminal recovery and API verification on a fresh disposable target."""
from contextlib import contextmanager, closing
from datetime import datetime, timezone
import getpass
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
from time import perf_counter
from urllib.parse import quote as url_quote
from uuid import uuid4
import warnings

from fastapi.testclient import TestClient
from psycopg2.extensions import encrypt_password
from sqlalchemy import URL

from backend.database.postgres_foundation import FOUNDATION, REVISION, ROOT, assert_target, current_revision, quote, target_roles
from backend.database.postgres_integration import MARKER, Runtime, install_projections, login_name
from backend.scripts.validate_postgres_foundation import catalog, engine, genuine_terminal, provision, sql

STAGE = Path(os.environ["TEMP"]) / "dealsense-DS02F3C-32e182f"
BIN = Path(r"C:\Program Files\PostgreSQL\19\bin")
RESULT = STAGE / "owner_verification.json"
PRODUCT = {"product_name":"Gentle face serum","product_category":"skincare",
           "product_description":"Light fragrance-free skincare for sensitive skin."}


def hash_file(path):
    with path.open("rb") as stream:
        return sha256(stream.read()).hexdigest()


def snapshot(conn):
    roles = assert_target(conn)
    evidence = {"revision": current_revision(conn), "tables": {}, "sequences": {}}
    assert evidence["revision"] == REVISION
    for schema, names in FOUNDATION.items():
        for name in names:
            table = f"{schema}.{name}"
            rows = sql(conn, f"SELECT to_jsonb(t)::text FROM {table} t ORDER BY to_jsonb(t)::text").scalars().all()
            evidence["tables"][table] = {"count":len(rows),"sha256":sha256("\n".join(rows).encode()).hexdigest()}
            columns = sql(conn, "SELECT attname FROM pg_attribute WHERE attrelid=%s::regclass AND attidentity<>''",
                          (table,)).scalars().all()
            for col in columns:
                seq, owner = sql(conn, """
                    SELECT pg_get_serial_sequence(%s,%s),pg_get_userbyid(c.relowner)
                    FROM pg_class c JOIN pg_depend d ON c.oid=d.objid AND d.deptype='i'
                    JOIN pg_attribute a ON a.attrelid=d.refobjid AND a.attnum=d.refobjsubid
                    WHERE c.oid=pg_get_serial_sequence(%s,%s)::regclass
                      AND c.relkind='S' AND d.refobjid=%s::regclass AND a.attname=%s
                """,(table,col,table,col,table,col)).one()
                scope="social_owner" if schema=="instagram_sim" else "core_owner"
                assert owner==roles[scope]
                safe=".".join(quote(conn,p) for p in seq.split("."))
                state=sql(conn,f"SELECT last_value,is_called FROM {safe}").one()
                evidence["sequences"][table]={"next_state":list(state),"owner_capability":scope}
    relations=sql(conn,"""SELECT n.nspname,c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname IN ('instagram_sim','dealsense_core') AND c.relkind='r'""").all()
    assert set(relations)=={(s,t) for s,names in FOUNDATION.items() for t in names}|{("dealsense_core","alembic_version")}
    definitions={
      "constraints":"""SELECT n.nspname,c.relname,k.conname,pg_get_constraintdef(k.oid)
        FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname IN ('instagram_sim','dealsense_core') ORDER BY 1,2,3""",
      "indexes":"""SELECT schemaname,tablename,indexname,indexdef FROM pg_indexes
        WHERE schemaname IN ('instagram_sim','dealsense_core') ORDER BY 1,2,3""",
      "triggers":"""SELECT n.nspname,c.relname,t.tgname,pg_get_triggerdef(t.oid)
        FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname IN ('instagram_sim','dealsense_core') AND NOT t.tgisinternal ORDER BY 1,2,3""",
    }
    for key,statement in definitions.items():
        evidence[key]=[list(r) for r in sql(conn,statement)]
    assert len(evidence["sequences"])==7
    return evidence


class BackupUtilityError(RuntimeError):
    """Bounded utility diagnostic without command args, raw output, or credentials."""

    def __init__(self, tool, exit_code, classification):
        super().__init__(f"{tool} failed ({classification}, exit {exit_code}). No automatic retry.")
        self.diagnostic={"tool":tool,"exit_code":exit_code,"classification":classification}


def pg_utility(tool, verified_password, *args):
    if tool not in {"pg_dump","pg_restore"} or not verified_password:
        raise ValueError("Use an approved native utility with the verified maintenance credential.")
    exe=BIN/f"{tool}.exe"
    version=subprocess.run([str(exe),"--version"],capture_output=True,text=True,timeout=10,check=True).stdout.strip()
    # No process-global password, password file or credential-bearing command line.
    child_env={key:value for key,value in os.environ.items() if not key.upper().startswith("PG")}
    passfile=STAGE/"unused-no-password-file"
    if passfile.exists():
        raise RuntimeError("The no-password-file sentinel unexpectedly exists.")
    child_env["PGPASSFILE"]=str(passfile)
    child_env["PGPASSWORD"]=verified_password
    started=perf_counter()
    try:
        p=subprocess.run([str(exe),"--no-password",*args],env=child_env,
                         stdin=subprocess.DEVNULL,capture_output=True,text=True,errors="replace",timeout=100)
    except subprocess.TimeoutExpired:
        raise BackupUtilityError(tool,None,"timeout") from None
    except OSError:
        raise BackupUtilityError(tool,None,"failed_to_start") from None
    if p.returncode:
        known=(
            ("password authentication failed","authentication_rejected"),
            ("no password supplied","credential_unavailable"),
            ("no pg_hba.conf entry","authentication_policy_rejected"),
            ("server version mismatch","server_version_mismatch"),
            ("connection refused","connection_refused"),
            ("could not open output file","output_unavailable"),
            ("permission denied","permission_denied"),
        )
        stderr=p.stderr.casefold()
        kind=next((category for phrase,category in known if phrase in stderr),"native_utility_error")
        raise BackupUtilityError(tool,p.returncode,kind)
    return {"tool":version,"seconds":round(perf_counter()-started,3)}


def private_archive():
    archive=Path(os.environ["LOCALAPPDATA"])/f"DealSense-DS02F3C-recovery-{uuid4().hex[:8]}"
    archive.mkdir(exist_ok=False)
    # This edits only a newly created, empty backup folder under the current user's profile.
    script = """
        $ErrorActionPreference='Stop'
        $path=$env:DEALSENSE_ACL_PATH
        $acl=Get-Acl -LiteralPath $path
        $acl.SetAccessRuleProtection($true,$false)
        $owner=[Security.Principal.WindowsIdentity]::GetCurrent().User
        $allowed=@($owner.Value,'S-1-5-18','S-1-5-32-544')
        foreach($sid in $allowed){
            $identity=[Security.Principal.SecurityIdentifier]::new($sid)
            $rule=[Security.AccessControl.FileSystemAccessRule]::new(
                $identity,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
            $acl.SetAccessRule($rule)
        }
        Set-Acl -LiteralPath $path -AclObject $acl
        $check=Get-Acl -LiteralPath $path
        if(!$check.AreAccessRulesProtected){exit 1}
        $bad=@($check.Access|Where-Object {
             $_.AccessControlType -eq 'Allow' -and
             $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value -notin $allowed
        })
        if($bad.Count){exit 1}
    """
    run=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",script],
        env={**os.environ,"DEALSENSE_ACL_PATH":str(archive)},capture_output=True,timeout=12)
    if run.returncode:
        raise RuntimeError("Cannot establish a private ACL on the new empty recovery directory.")
    return archive


def recover(maintenance, source, target, user, evidence):
    with engine(maintenance.url.set(database=source)).begin() as conn:
        sql(conn,"SET TRANSACTION READ ONLY")
        baseline=snapshot(conn)
    archive=private_archive()
    dump=archive/"foundation.dump"
    connect=("-h","127.0.0.1","-p","5432","-U",user)
    credential=maintenance.url.password
    # This value authenticated the maintenance and source snapshot before any utility runs.
    evidence["stage"]="custom-format source backup"
    started=perf_counter()
    evidence["backup"]=pg_utility("pg_dump",credential,*connect,"--format=custom","--schema=instagram_sim",
        "--schema=dealsense_core","--no-owner","--no-privileges","--file",str(dump),"--dbname",source)
    evidence["backup"].update(path=str(dump),sha256=hash_file(dump),bytes=dump.stat().st_size)
    assert evidence["backup"]["bytes"]>0
    evidence["stage"]="guarded recovery provisioning and restore"
    target_engine,roles=provision(maintenance,target,empty_restore=True)
    restore_start=perf_counter()
    evidence["restore"]=pg_utility("pg_restore",credential,*connect,"--single-transaction","--exit-on-error",
                                  "--no-owner","--no-privileges","--dbname",target,str(dump))
    with target_engine.begin() as conn:
        assert_target(conn)
        for schema,names in FOUNDATION.items():
            own=quote(conn,roles["social_owner" if schema=="instagram_sim" else "core_owner"])
            sql(conn,f"ALTER SCHEMA {schema} OWNER TO {own}")
            for table in names:
                sql(conn,f"ALTER TABLE {schema}.{table} OWNER TO {own}")
            sql(conn,f"REVOKE ALL ON SCHEMA {schema} FROM PUBLIC")
            sql(conn,f"REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA {schema} FROM PUBLIC")
        sql(conn,f"ALTER TABLE dealsense_core.alembic_version OWNER TO {quote(conn,roles['migration'])}")
        for schema, key, names in (
            ("instagram_sim","social",("public_foundation_creators","public_foundation_content")),
            ("dealsense_core","core",("foundation_enterprises","foundation_promotions")),
            ("dealsense_core","audit",("foundation_import_summary",)),
        ):
            cap=quote(conn,roles[key])
            sql(conn,f"GRANT USAGE ON SCHEMA {schema} TO {cap}")
            sql(conn,"GRANT SELECT ON "+", ".join(f"{schema}.{n}" for n in names)+f" TO {cap}")
        for name in ("guard_claim","validate_creator_claims","guard_creator","guard_content_time"):
            sql(conn,f"ALTER FUNCTION instagram_sim.{name}() OWNER TO {quote(conn,roles['social_owner'])}")
        actual=snapshot(conn)
        assert actual==baseline, "Field data, identity state, or native schema differs from the dump source."
        sql(conn,f"COMMENT ON SCHEMA dealsense_core IS '{MARKER}'")
        install_projections(conn)
        assert sql(conn,"""SELECT count(*) FROM instagram_sim.content WHERE published_at IS NULL
                           AND timestamp_status='legacy_timezone_unknown' AND source_published_at IS NOT NULL""").scalar_one()==69
        assert sql(conn,"SELECT legacy_revision FROM dealsense_core.migration_imports").scalar_one()=="DS-02B.1C"
        identities=[dict(r) for r in sql(conn,"""SELECT u.username_key,u.creator_id,p.is_active
          FROM instagram_sim.username_claims u JOIN instagram_sim.creator_profiles p ON p.id=u.creator_id
          ORDER BY u.username_key""").mappings()]
        credentials={}
        for cap in ("social","core"):
            secret=secrets.token_urlsafe(36)
            login=login_name(cap,target)
            login_sql=quote(conn,login)
            hashed=encrypt_password(secret,login,conn.connection.driver_connection,"scram-sha-256")
            sql(conn,f"CREATE ROLE {login_sql} LOGIN NOINHERIT NOSUPERUSER NOCREATEROLE NOCREATEDB "
                "NOREPLICATION NOBYPASSRLS PASSWORD %s",(hashed,))
            sql(conn,f"GRANT {quote(conn,roles[cap])} TO {login_sql} WITH INHERIT FALSE, SET TRUE")
            sql(conn,f"GRANT CONNECT ON DATABASE {quote(conn,target)} TO {login_sql}")
            credentials[cap]=secret
    evidence["restore"].update(source_snapshot=baseline,restored_snapshot=actual,
        compared=True,recovery_elapsed_seconds=round(perf_counter()-restore_start,3),
        total_rehearsal_seconds=round(perf_counter()-started,3),timestamp_exceptions=69)
    with engine(maintenance.url.set(database=source)).begin() as conn:
        sql(conn,"SET TRANSACTION READ ONLY")
        assert snapshot(conn)==baseline
    evidence["foundation_source_unchanged"]=True
    return target_engine,credentials,identities


@contextmanager
def environment(values):
    old={key:os.environ.get(key) for key in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key,value in old.items():
            if value is None:os.environ.pop(key,None)
            else:os.environ[key]=value


def sqlite_fixture(name, source):
    path=STAGE/name
    if path.exists():raise RuntimeError("SQLite regression fixture already exists")
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro&immutable=1",uri=True)) as src:
        with closing(sqlite3.connect(path)) as dest:
            src.backup(dest)
    return "sqlite:///"+path.as_posix()


def response(client,path,method="GET",payload=None):
    r=client.request(method,path,json=payload) if payload is not None else client.request(method,path)
    assert r.status_code==200, f"{method} {path}: {r.status_code}"
    return r.json()


def canonical(value):
    if isinstance(value,list):return [canonical(row) for row in value]
    if isinstance(value,dict):
        return {k:v.removesuffix("+00:00") if k in ("posted_at","created_at") and isinstance(v,str) else canonical(v)
                for k,v in value.items() if k not in ("login_email","intent_label")}
    return value


def browse(client, identities, timing):
    captured={}
    for key,path in (
      ("health","/health"),("creators","/api/sim/creators"),("spotlight","/api/sim/spotlight"),
      ("profile","/api/sim/creators/2"),("feed","/api/sim/feed?demo_only=false&limit=500"),
      ("stats","/api/sim/stats"),("ai_health","/api/instagram/health"),("ai_creators","/api/instagram/creators"),
      ("pool","/api/instagram/creator-pool?candidate_source=instagram_backend")):
        started=perf_counter()
        captured[key]=response(client,path)
        timing[key]=round(1000*(perf_counter()-started),2)
    aliases={}
    for identity in identities:
        key=("@"+identity["username_key"]).upper()
        r=client.get("/api/sim/creators/"+url_quote(key,safe=""))
        assert r.status_code==(200 if identity["is_active"] else 404)
        if r.status_code==200:
            assert r.json()["id"]==identity["creator_id"]
            aliases[key]=r.json()["id"]
    for item in captured["spotlight"]:
        assert response(client,f"/api/sim/creators/ig_sim_{item['id']}")["id"]==item["id"]
    for cid in {r["creator_id"] for r in identities if not r["is_active"]}:
        for alias in (str(cid),f"ig_sim_{cid}"):
            assert client.get("/api/sim/creators/"+alias).status_code==404
            assert client.get("/api/instagram/creators/"+alias+"?candidate_source=instagram_backend").status_code==404
    feed=captured["feed"]
    ceiling=max(row["id"] for row in feed)
    pages=[]
    for offset in range(0,len(feed)+1,53):
        pages.extend(response(client,f"/api/sim/feed?demo_only=false&limit=53&offset={offset}&through_id={ceiling}"))
    assert [r["id"] for r in pages]==[r["id"] for r in feed]
    assert len(set(r["id"] for r in pages))==len(feed)
    captured["aliases"]=aliases
    return captured


def app_checks(target,credentials,identities,evidence):
    common={"SIM_DATABASE_URL":sqlite_fixture("legacy-sim.sqlite",ROOT/".local/dealsense-data/dealsense_sim.dev.db"),
            "DEALSENSE_DATABASE_URL":sqlite_fixture("legacy-core.sqlite",ROOT/".local/dealsense-data/dealsense_core.dev.db"),
            "DEALSENSE_PRELOAD_AI":"false","HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1",
            "CORS_ORIGINS":"http://127.0.0.1:3303,http://localhost:3303",
            "DEALSENSE_EMBEDDING_CACHE_PATH":str(STAGE/"embeddings.npz")}
    pg={"DEALSENSE_DB_MODE":"postgresql","DEALSENSE_PG_DATABASE":target,
        "DEALSENSE_PG_SOCIAL_PASSWORD":credentials["social"],"DEALSENSE_PG_CORE_PASSWORD":credentials["core"]}
    perf=evidence.setdefault("performance",{})
    with environment({**common,"DEALSENSE_DB_MODE":"sqlite"}):
        from backend.main import app
        start=perf_counter()
        with TestClient(app) as legacy:
            perf["sqlite_ms"]={"startup":round(1000*(perf_counter()-start),2)}
            base=browse(legacy,identities,perf["sqlite_ms"])
        start=perf_counter()
        with environment(pg),TestClient(app) as postgres:
            perf["postgresql_ms"]={"startup":round(1000*(perf_counter()-start),2)}
            actual=browse(postgres,identities,perf["postgresql_ms"])
            for key in ("creators","spotlight","stats","feed","profile","aliases"):
                assert canonical(actual[key])==canonical(base[key]), f"Parity difference in {key}"
            assert actual["health"]["read_only"] and actual["ai_health"]["instagram_creators"]==100
            assert len(actual["feed"])==280 and len(identities)==355
            assert all(c["intent_label"] is None for item in actual["feed"] for c in item["comments"])
            blocked=(("POST","/api/sim/auth/login"),("POST","/api/internal/comments/sync"),
                     ("POST","/api/internal/creators/recompute-scores"),("GET","/api/enterprise/enterprises"),
                     ("GET","/api/enterprise/promotions"),("POST","/api/enterprise/creators/2/assign-promotion"),
                     ("POST","/api/sim/comments"))
            for method,path in blocked:
                assert postgres.request(method,path).status_code==501
            evidence["parity"]={"creators":len(actual["creators"]),"flagships":[r["id"] for r in actual["spotlight"]],
                "alias_checks":len(identities),"active_aliases":len(actual["aliases"]),"feed":len(actual["feed"]),
                "public_comments":sum(len(r["comments"]) for r in actual["feed"]),"stats":actual["stats"],
                "pagination_order_equal":True,"blocked_routes":list(blocked)}
            start=perf_counter()
            result=response(postgres,"/api/instagram/recommend","POST",{"product":PRODUCT,"candidate_source":"instagram_backend","top_k":5})
            perf["postgresql_ms"]["recommend"]=round(1000*(perf_counter()-start),2)
            assert result["instagram_candidates_evaluated"]==100 and result["synthetic_candidates_evaluated"]==0
            assert result["recommendation_basis"]=="discovery_only" and not result["authorized_demand_evidence"]
            assert result["recommendations"]
            evidence["discovery"]={"eligible_active_candidates":100,"recommendations":result["recommendations_count"],
                "authorized_demand_evidence":False}
            assert response(postgres,"/api/instagram/analyze-product","POST",PRODUCT)
            assert response(postgres,"/api/instagram/compare","POST",{"creator_a":"2","creator_b":"4",
                "product":PRODUCT,"candidate_source":"instagram_backend"})
            evidence["discovery"].update(product_analysis=True,comparison=True)
    return common,pg





def browser_check(common, pg):
    """Attempt actual CRA browsing using installed Edge and a fresh profile."""
    import socket
    import threading
    from time import sleep
    from urllib.request import urlopen
    import uvicorn

    edge=Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    npm=shutil.which("npm.cmd")
    node=shutil.which("node.exe")
    helper=STAGE/"browser_check.cjs"
    if not edge.is_file() or not npm or not node or not helper.is_file():
        return {"status":"unverified","reason":"Edge, Node, CRA, or the browser verification helper was unavailable."}
    for port in (8303,3303):
        with socket.socket() as probe:
            try: probe.bind(("127.0.0.1",port))
            except OSError:return {"status":"unverified","reason":f"Local test port {port} is occupied."}
    def await_http(url, seconds):
        for _ in range(seconds*2):
            try:
                with urlopen(url,timeout=2) as r:
                    if r.status==200:return
            except OSError:
                sleep(0.5)
        raise RuntimeError("Temporary local HTTP server did not become ready.")
    driver=uvicorn.Server(uvicorn.Config("backend.main:app",host="127.0.0.1",port=8303,log_level="warning"))
    worker=threading.Thread(target=driver.run,daemon=True)
    children=[]
    try:
        with environment({**common,**pg}):
            worker.start()
            await_http("http://127.0.0.1:8303/health",20)
            child_env={k:v for k,v in os.environ.items() if k not in {
                "DEALSENSE_PG_SOCIAL_PASSWORD","DEALSENSE_PG_CORE_PASSWORD"
            }}
            child_env.update(HOST="127.0.0.1",PORT="3303",BROWSER="none",REACT_APP_API_URL="http://127.0.0.1:8303")
            with (STAGE/"cra-owner.log").open("wb") as log:
                frontend=subprocess.Popen(["cmd.exe","/d","/c",npm,"start"],cwd=ROOT/"frontend",
                    env=child_env,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
                children.append(frontend)
                await_http("http://127.0.0.1:3303",40)
                profile=STAGE/"edge-verification-profile"
                proc=subprocess.Popen([str(edge),"--headless=new","--no-first-run","--remote-debugging-port=0",
                    f"--user-data-dir={profile}","about:blank"],env=child_env,stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
                children.append(proc)
                endpoint=profile/"DevToolsActivePort"
                for _ in range(30):
                    if endpoint.exists():break
                    sleep(0.5)
                if not endpoint.exists():raise RuntimeError("Edge could not expose local DevTools in this environment.")
                port=endpoint.read_text(encoding="utf8").splitlines()[0]
                child=subprocess.run([node,str(helper),port],env=child_env,capture_output=True,text=True,timeout=85)
                if child.returncode:
                    return {"status":"unverified","reason":"Browser automation did not complete.","exit":child.returncode}
                return json.loads(child.stdout)
    except (OSError,RuntimeError,subprocess.TimeoutExpired,json.JSONDecodeError) as error:
        return {"status":"unverified","reason":str(error)}
    finally:
        for child in reversed(children):
            if child.poll() is None:
                # Limit cleanup to this run's subprocess tree.
                subprocess.run(["taskkill","/PID",str(child.pid),"/T"],capture_output=True,timeout=10)
        driver.should_exit=True
        if worker.is_alive():worker.join(timeout=13)


def denied_runtime(target, credentials):
    from sqlalchemy.exc import SQLAlchemyError
    runtime=Runtime(target,credentials["social"],credentials["core"])
    passed={}
    try:
        runtime.validate()
        for cap, view in (("social","instagram_sim.sim_usernames"),
                          ("core","dealsense_core.foundation_promotions")):
            with runtime.connection(cap) as conn:
                assert conn.exec_driver_sql("SHOW transaction_read_only").scalar_one()=="on"
                writes=sql(conn,"""SELECT has_table_privilege(current_user,%s,'INSERT'),
                    has_table_privilege(current_user,%s,'UPDATE'),
                    has_table_privilege(current_user,%s,'DELETE')""",(view,view,view)).one()
                assert writes==(False,False,False), f"Runtime write grants exist on {view}."
            passed[f"{cap}_view_no_write_grants"]=True
        for name,cap,statement in (
            ("social_core_read","social","SELECT * FROM dealsense_core.migration_imports"),
            ("core_social_read","core","SELECT * FROM instagram_sim.comments"),
            ("social_view_write","social","UPDATE instagram_sim.sim_usernames SET canonical=false"),
            ("core_ddl","core","CREATE TABLE dealsense_core.forbidden_runtime_probe (id integer)"),
        ):
            try:
                with runtime.connection(cap) as conn:
                    conn.exec_driver_sql(statement)
            except SQLAlchemyError as error:
                code=getattr(error.orig,"pgcode",None)
                assert code in ("42501","25006"), f"Unexpected PostgreSQL rejection: {name}: {code}."
                passed[name]=code
            else:
                raise AssertionError(f"Restricted runtime unexpectedly accepted {name}.")
    finally:
        runtime.close()
    return passed


def can_resume_owner_run(previous, expected_stage):
    return (previous.get("status")=="failed" and previous.get("stage")==expected_stage
            and bool(previous.get("catalog_before")) and bool(previous.get("recovery_target"))
            and not any(field in previous for field in ("backup","restore","catalog_after")))


def can_resume_restored(previous):
    return (previous.get("status")=="failed" and previous.get("stage")=="restricted startup and parity"
            and bool(previous.get("catalog_before")) and bool(previous.get("recovery_target"))
            and previous.get("foundation_source_unchanged") is True
            and bool(previous.get("backup",{}).get("sha256"))
            and previous.get("restore",{}).get("compared") is True
            and "catalog_after" not in previous)


def resume_restored(maintenance, source, target, previous, evidence):
    archive=Path(previous["backup"]["path"]).resolve()
    if (not archive.is_relative_to(Path(os.environ["LOCALAPPDATA"]).resolve())
        or archive.name!="foundation.dump" or hash_file(archive)!=previous["backup"]["sha256"]):
        raise RuntimeError("Verified archive location or checksum changed.")
    source_engine=engine(maintenance.url.set(database=source))
    try:
        with source_engine.begin() as conn:
            sql(conn,"SET TRANSACTION READ ONLY")
            assert snapshot(conn)==previous["restore"]["source_snapshot"], "Retained source differs from its verified snapshot."
    finally:
        source_engine.dispose()

    recovery=engine(maintenance.url.set(database=target))
    creds={}
    try:
        with recovery.begin() as conn:
            roles=assert_target(conn)
            marker=sql(conn,"SELECT obj_description(oid,'pg_namespace') FROM pg_namespace WHERE nspname='dealsense_core'").scalar_one()
            assert marker==MARKER and roles==target_roles(target)
            assert snapshot(conn)==previous["restore"]["restored_snapshot"], "Recovery target differs from its verified snapshot."
            identities=[dict(r) for r in sql(conn,"""SELECT u.username_key,u.creator_id,p.is_active
              FROM instagram_sim.username_claims u JOIN instagram_sim.creator_profiles p ON p.id=u.creator_id
              ORDER BY u.username_key""").mappings()]
            for cap in ("social","core"):
                login=login_name(cap,target)
                caps=sql(conn,"SELECT rolcanlogin,rolinherit,rolsuper,rolcreaterole,rolcreatedb,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=%s",(login,)).one()
                membership=sql(conn,"""SELECT g.rolname,m.inherit_option,m.set_option,m.admin_option
                   FROM pg_auth_members m JOIN pg_roles u ON u.oid=m.member JOIN pg_roles g ON g.oid=m.roleid
                   WHERE u.rolname=%s""",(login,)).all()
                assert caps==(True,False,False,False,False,False,False)
                assert membership==[(roles[cap],False,True,False)]
                assert not sql(conn,"SELECT EXISTS (SELECT FROM pg_stat_activity WHERE usename=%s)",(login,)).scalar_one()
                secret=secrets.token_urlsafe(36)
                hashed=encrypt_password(secret,login,conn.connection.driver_connection,"scram-sha-256")
                sql(conn,f"ALTER ROLE {quote(conn,login)} PASSWORD %s",(hashed,))
                creds[cap]=secret
    except BaseException:
        recovery.dispose()
        raise
    for key in ("backup","restore","foundation_source_unchanged"):
        evidence[key]=previous[key]
    evidence["resumed_without_restore"]=True
    return recovery,creds,identities


def can_resume_browser(previous):
    return (previous.get("status")=="failed" and previous.get("stage")=="CRA browser verification"
            and previous.get("restore",{}).get("compared") is True
            and previous.get("foundation_source_unchanged") is True
            and bool(previous.get("backup",{}).get("sha256"))
            and bool(previous.get("permission_denials"))
            and previous.get("parity",{}).get("pagination_order_equal") is True
            and previous.get("discovery",{}).get("authorized_demand_evidence") is False
            and "catalog_after" not in previous)


def browser_environment(target, credentials):
    common={"SIM_DATABASE_URL":"sqlite:///"+(STAGE/"app-sim.sqlite").as_posix(),
            "DEALSENSE_DATABASE_URL":"sqlite:///"+(STAGE/"app-core.sqlite").as_posix(),
            "DEALSENSE_PRELOAD_AI":"false","HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1",
            "DEALSENSE_EMBEDDING_CACHE_PATH":str(STAGE/"embeddings.npz"),
            "CORS_ORIGINS":"http://127.0.0.1:3303,http://localhost:3303"}
    pg={"DEALSENSE_DB_MODE":"postgresql","DEALSENSE_PG_DATABASE":target,
        "DEALSENSE_PG_SOCIAL_PASSWORD":credentials["social"],"DEALSENSE_PG_CORE_PASSWORD":credentials["core"]}
    return common,pg


def main():
    import sys

    if sys.argv[1:] not in ([], ["--resume-preflight"], ["--resume-backup"], ["--resume-parity"], ["--resume-browser"]):
        print("Use only the reviewed runner or its documented resume options.")
        return 2
    previous = None
    browser_resume=sys.argv[1:]==["--resume-browser"]
    parity_resume=sys.argv[1:]==["--resume-parity"]
    result_path = RESULT
    attempted = STAGE/"owner_run.started"
    if sys.argv[1:]:
        resume_backup=sys.argv[1]=="--resume-backup"
        input_path=(STAGE/"owner_resume_parity.json" if browser_resume else
                    STAGE/"owner_resume_backup.json" if parity_resume else
                    STAGE/"owner_resume_preflight.json" if resume_backup else RESULT)
        if not input_path.is_file():
            print("There is no matching original diagnostic.")
            return 2
        previous=json.loads(input_path.read_text(encoding="utf8"))
        permitted=(can_resume_browser(previous) if browser_resume else
                   can_resume_restored(previous) if parity_resume else
                   can_resume_owner_run(previous,"custom-format source backup" if resume_backup else "preflight"))
        if not permitted:
            print("Resume requires a matching recorded stop and recovery state.")
            return 2
        if browser_resume:
            attempted=STAGE/"owner_resume_browser.started"
            result_path=STAGE/"owner_resume_browser.json"
        elif parity_resume:
            attempted=STAGE/"owner_resume_parity.started"
            result_path=STAGE/"owner_resume_parity.json"
        elif resume_backup:
            attempted=STAGE/"owner_resume_backup.started"
            result_path=STAGE/"owner_resume_backup.json"
        else:
            attempted=STAGE/"owner_resume_preflight.started"
            result_path=STAGE/"owner_resume_preflight.json"
    if result_path.exists() or attempted.exists():
        print("This owner run already started. No automatic retry.");return 2
    if not genuine_terminal() or not (STAGE/"preflight.json").is_file():
        print("Run in a genuine local Windows terminal after verified preflight.");return 2
    user=input("Authorized PostgreSQL maintenance role [postgres]: ").strip() or "postgres"
    if not user.isascii() or not user.replace("_","").isalnum():
        print("Invalid role name. No connection attempted.");return 2
    with warnings.catch_warnings():
        warnings.simplefilter("error",getpass.GetPassWarning)
        try: password=getpass.getpass("PostgreSQL password (hidden): ")
        except (EOFError,getpass.GetPassWarning):
            print("Secure password entry unavailable.");return 2
    if not password:return 2
    # Do not consult pgpass or inherited credentials. Native tools reuse the verified credential.
    for key in tuple(os.environ):
        if key.upper().startswith("PG"):os.environ.pop(key)
    os.environ["PGPASSFILE"]=str(STAGE/"unused-no-password-file")
    with attempted.open("x",encoding="utf8") as f:f.write("One explicitly initiated owner verification run.\n")
    pre=json.loads((STAGE/"preflight.json").read_text(encoding="utf8"))
    source=pre["targets"]["foundation"]
    target=(previous["recovery_target"] if previous else
            "dealsense_ds02f3_test_"+datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz")+"_"+uuid4().hex[:8])
    evidence={"status":"failed","stage":"preflight","source":source,"recovery_target":target}
    maintenance=engine(URL.create("postgresql+psycopg2",username=user,password=password,host="127.0.0.1",port=5432,database="postgres"))
    del password
    target_engine=None
    try:
        with maintenance.begin() as conn:
            sql(conn,"SET TRANSACTION READ ONLY")
            before=catalog(conn)
            expected_catalog=set(pre["postgres_catalog_pre"])
            if parity_resume or browser_resume:
                expected_catalog.add(target)
            assert before==expected_catalog and source in before
            row=sql(conn,"""SELECT current_setting('server_version'),current_setting('listen_addresses'),
                current_setting('password_encryption'),current_setting('ssl')""").one()
            assert row==("19.0","127.0.0.1,::1","scram-sha-256","off")
            evidence["catalog_before"]=sorted(before)
        if parity_resume or browser_resume:
            evidence["stage"]="verify the existing recovery target and runtime roles"
            target_engine,credentials,identities=resume_restored(maintenance,source,target,previous,evidence)
        else:
            target_engine,credentials,identities=recover(maintenance,source,target,user,evidence)
        if browser_resume:
            for key in ("permission_denials","parity","discovery","performance"):
                evidence[key]=previous[key]
            evidence["api_parity_reused"]=True
            common,pg=browser_environment(target,credentials)
        else:
            evidence["stage"]="restricted startup and parity"
            evidence["permission_denials"]=denied_runtime(target,credentials)
            common,pg=app_checks(target,credentials,identities,evidence)
        evidence["stage"]="CRA browser verification"
        evidence["browser"]=browser_check(common,pg)
        evidence["stage"]="postflight"
        with target_engine.begin() as conn:
            sql(conn,"SET TRANSACTION READ ONLY")
            assert snapshot(conn)==evidence["restore"]["restored_snapshot"]
        with maintenance.begin() as conn:
            sql(conn,"SET TRANSACTION READ ONLY")
            after=catalog(conn)
            assert after==before|{target}
            evidence["catalog_after"]=sorted(after)
        evidence["status"]="passed"
        evidence["stage"]="complete"
    except (Exception,KeyboardInterrupt) as error:
        from traceback import extract_tb
        original=getattr(error,"orig",error)
        evidence["failure"]={"class":type(original).__name__,"sqlstate":getattr(original,"pgcode",None),
            "locations":[f"{Path(frame.filename).name}:{frame.lineno}" for frame in extract_tb(error.__traceback__) if "backend" in frame.filename]}
        if isinstance(error,BackupUtilityError):
            evidence["failure"].update(error.diagnostic)
        if isinstance(error,AssertionError) and str(error).startswith(("GET /api/","POST /api/","Parity difference","Unexpected PostgreSQL rejection","Runtime write grants")):
            evidence["failure"]["check"]=str(error)
    finally:
        if target_engine is not None:
            target_engine.dispose()
        maintenance.dispose()
        with result_path.open("x",encoding="utf8",newline="\n") as out:
            json.dump(evidence,out,ensure_ascii=False,indent=2)
    print("Sanitized DS-02F.3C result:",evidence["status"],"stage:",evidence["stage"])
    return 0 if evidence["status"]=="passed" else 1


if __name__=="__main__":
    raise SystemExit(main())
