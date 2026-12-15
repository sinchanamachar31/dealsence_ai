"""Read-only paired comparison using the actual AI adapter; no model inference or cache writes."""
import csv
from contextlib import closing
from datetime import datetime, timezone
from types import SimpleNamespace

from backend.scripts.phase1_snapshot import ACTIVE, ROOT, connect, require
from backend.services.analytics_contract import engagement, distribution


def shadow():
    import json
    import sqlite3
    import sys
    sys.path.insert(0, str(ROOT / "dealsense"))
    from ai_engine.integration.instagram_adapter import adapt_instagram_creator
    observed = datetime.now(timezone.utc)
    target = ROOT / ".local/audits/phase1" / observed.strftime("%Y%m%dT%H%M%S%fZ")
    target.mkdir(parents=True)
    rows = []
    with closing(connect(ACTIVE / "sim.sqlite")) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        for row in db.execute("SELECT id,handle,display_name,niche,follower_count,engagement_rate,audience_location "
                              "FROM sim_creators WHERE is_active=1 ORDER BY id"):
            data = dict(row)
            data["audience_location"] = json.loads(data["audience_location"])
            data["contents"] = [SimpleNamespace(**dict(p)) for p in db.execute(
                "SELECT likes,comments_count,views FROM sim_content WHERE creator_id=?", (row["id"],))]
            m = engagement(row["engagement_rate"], row["follower_count"], data["contents"], observed.isoformat())
            before = adapt_instagram_creator(data)
            after = adapt_instagram_creator(data, engagement_rate_is_decimal=True)
            require(after["reported_engagement_rate"] == round(row["engagement_rate"]*100, 2), "Wrong ratio")
            require(after["engagement_rate"] == before["engagement_rate"] == m["follower_percent"],
                    "Calculated ER changed")
            rows.append(dict(creator_id=row["id"], **m, before_pct=before["reported_engagement_rate"],
                             after_pct=after["reported_engagement_rate"],
                             location_total=distribution(data["audience_location"])["original_total"]))
    with (target / "shadow.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(target, len(rows), "active,", sum(r["before_pct"]!=r["after_pct"] for r in rows),
          "reported ER changes, 0 calculated ER changes")


if __name__ == "__main__":
    shadow()
