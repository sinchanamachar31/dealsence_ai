"""High‑level Instagram data collector.

- Reads a CSV file of influencer handles.
- For each handle, resolves the Instagram Business/Creator ID via the Graph API.
- Pulls profile fields and (optionally) recent public media.
- Adds provenance metadata.
- Writes the final list to ``ai_engine/datasets/real/instagram_api_influencers.json``.

The CSV path is set to the user‑uploaded ``creators.csv`` file (relative to the repository root).
"""

import csv
import json
import os
from datetime import datetime, timezone

from . import client, config

# ---------------------------------------------------------------------------
# Paths – adjust if you move the CSV or want a different output location.
# ---------------------------------------------------------------------------
CSV_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "../../../creators.csv")
)  # the file you uploaded

OUTPUT_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "../../../datasets/real/instagram_api_influencers.json")
)

def _iso_timestamp() -> str:
    """Current UTC timestamp in ISO‑8601 format."""
    return datetime.now(timezone.utc).isoformat()

def _read_usernames(csv_path: str) -> list[str]:
    """Parse the CSV and return a list of Instagram usernames (without '@')."""
    usernames: list[str] = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            handle = row.get("handle") or row.get("username")
            if handle:
                usernames.append(handle.lstrip("@").strip())
    return usernames

def _collect_one(username: str) -> dict | None:
    """Collect profile data for a single Instagram professional account.

    Returns ``None`` if the account is not a Business/Creator or if the request fails.
    """
    try:
        # Resolve ID, account type and basic fields in a single request.
        resp = client._request_get(
            endpoint=f"/{username}",
            params={
                "fields": "id,username,account_type,biography,followers_count,media_count,follows_count"
            },
        )
    except Exception as exc:
        print(f"[WARN] Failed to resolve {username}: {exc}")
        return None

    account_type = resp.get("account_type")
    if account_type not in {"BUSINESS", "CREATOR"}:
        print(f"[INFO] Skipping {username}: not a professional account (type={account_type})")
        return None

    profile = {
        "instagram_user_id": resp.get("id"),
        "username": resp.get("username"),
        "biography": resp.get("biography"),
        "followers_count": resp.get("followers_count"),
        "following_count": resp.get("follows_count"),
        "media_count": resp.get("media_count"),
    }

    # Provenance metadata
    provenance = {
        "data_source": "instagram_graph_api",
        "collection_timestamp": _iso_timestamp(),
        "account_type": account_type,
        "permission_scope": config.PERMISSION_SCOPE,
        "data_completeness": "full"
        if all(v is not None for v in profile.values())
        else "partial",
    }

    profile.update(provenance)
    return profile

def collect_all(csv_path: str = CSV_PATH, output_path: str = OUTPUT_PATH) -> None:
    """Read usernames from ``csv_path`` and write enriched influencer data to ``output_path``."""
    usernames = _read_usernames(csv_path)
    print(f"[INFO] Found {len(usernames)} usernames in CSV.")

    results: list[dict] = []
    for uname in usernames:
        data = _collect_one(uname)
        if data:
            results.append(data)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"[SUCCESS] Wrote {len(results)} influencer records to {output_path}")

if __name__ == "__main__":
    collect_all()
