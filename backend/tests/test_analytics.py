import csv
import io
from backend.api.analytics_routes import cell
from backend.tests.test_phase1 import pair, BASE, register, check
from backend.scripts.phase1_admin import maintain


def test_reports(pair):
    folder, runtime, client = pair
    url = BASE+"analytics"
    q = "?enterprise_id=1"
    assert client.get(url+q).status_code == 401
    assert client.get(url+"/reports/overview"+q).status_code == 401
    account = register(client,"core","report.test","enterprise").json()
    client.headers["X-CSRF-Token"] = account["csrf"]
    client.post(BASE+"access-request", json={}).raise_for_status()
    maintain(folder,"link",1,account["id"],"Test owner")
    before = check(folder)
    data = client.get(url+q).json()
    assert data["metrics"]["promotions"] == 2
    assert data["metrics"]["acceptance_rate"] is None and not data["demand"]
    assert not client.get(url+q+"&start=2099-01-01").json()["promotions"]
    assert client.get(url+"/reports/creators"+q+"&selection=987").status_code==404
    assert check(folder)==before
    company = client.post(BASE+"enterprises",json=dict(company_name="=42+5",industry="Test")).json()
    report = client.get(url+"/reports/overview?enterprise_id="+str(company["id"]))
    parsed = list(csv.reader(io.StringIO(report.content.decode("utf-8-sig"))))
    assert parsed[1][1]=="'=42+5"
    assert all(cell(x).startswith("'") for x in ["=1"," +cmd","-2","@example","\t=1","\nvalue"])
