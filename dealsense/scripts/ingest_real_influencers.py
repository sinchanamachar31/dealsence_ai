'''ingest_real_influencers.py

Utility script to import a legally‑sourced real influencer dataset into the DealSense
project. The script expects a CSV file with at least the following columns:

- influencer_id
- instagram_handle
- name
- platform
- content_niche
- bio
- bio_keywords (semicolon‑separated string or JSON array)
- content_text
- followers
- follower_tier (nano/micro/macro/mega)
- engagement_rate
- average_likes
- average_comments
- average_views
- audience_age
- audience_gender_distribution
- audience_interests (semicolon‑separated string or JSON array)

All records are normalised into the unified schema used by the rest of the codebase
and a new field ``data_source_type`` with value ``"REAL"`` is added.

Usage (from the repository root):

    python scripts/ingest_real_influencers.py <path_to_csv>

The script will:
  1️⃣ Load the CSV (pandas is used – it is already a dependency).
  2️⃣ Validate required columns.
  3️⃣ Convert ``bio_keywords`` and ``audience_interests`` to JSON arrays if they are
     provided as ``;``‑separated strings.
  4️⃣ Add ``data_source_type = "REAL"`` to each record.
  5️⃣ Write the processed JSON to ``datasets/real/real_influencers.json``.
  6️⃣ Update ``datasets/dataset_registry.json`` with the actual record count.

If the CSV cannot be read or required columns are missing, the script aborts with
an explanatory error message.
'''\n\nimport sys, json, os\nimport pandas as pd\n\nREQUIRED_COLUMNS = [\n    "influencer_id", "instagram_handle", "name", "platform", "content_niche",\n    "bio", "bio_keywords", "content_text", "followers", "follower_tier",\n    "engagement_rate", "average_likes", "average_comments", "average_views",\n    "audience_age", "audience_gender_distribution", "audience_interests"\n]\n\ndef _parse_semicolon_field(val):\n    """Convert a ``;``‑separated string into a list, handling empty values."""\n    if pd.isna(val):\n        return []\n    if isinstance(val, list):\n        return val\n    return [item.strip() for item in str(val).split(";") if item.strip()]\n\ndef main(csv_path: str):\n    if not os.path.exists(csv_path):\n        print(f"[ERROR] File not found: {csv_path}")\n        sys.exit(1)\n\n    df = pd.read_csv(csv_path)\n    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]\n    if missing:\n        print(f"[ERROR] Missing required columns: {missing}")\n        sys.exit(1)\n\n    # Normalise list‑type columns\n    df["bio_keywords"] = df["bio_keywords"].apply(_parse_semicolon_field)\n    df["audience_interests"] = df["audience_interests"].apply(_parse_semicolon_field)\n\n    # Ensure numeric types where appropriate\n    numeric_cols = ["followers", "engagement_rate", "average_likes", "average_comments", "average_views"]\n    for col in numeric_cols:\n        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)\n\n    # Add data_source_type flag\n    df["data_source_type"] = "REAL"\n\n    records = df.to_dict(orient="records")\n\n    # Write unified JSON for real data\n    output_path = os.path.join("datasets", "real", "real_influencers.json")\n    os.makedirs(os.path.dirname(output_path), exist_ok=True)\n    with open(output_path, "w", encoding="utf-8") as f:\n        json.dump(records, f, indent=2)\n    print(f"[INFO] Wrote {len(records)} real influencer records to {output_path}")\n\n    # Update dataset_registry.json record count for the REAL placeholder\n    registry_path = os.path.join("datasets", "dataset_registry.json")\n    if os.path.exists(registry_path):\n        with open(registry_path, "r", encoding="utf-8") as f:\n            reg = json.load(f)\n        for ds in reg.get("datasets", []):\n            if ds.get("type") == "REAL" and ds.get("name") == "real_influencers_placeholder":\n                ds["record_count"] = len(records)\n                ds["location"] = output_path.replace("\\", "/")\n        with open(registry_path, "w", encoding="utf-8") as f:\n            json.dump(reg, f, indent=2)\n        print(f"[INFO] Updated dataset_registry.json with real record count.")\n    else:\n        print(f"[WARN] dataset_registry.json not found – unable to update record count.")\n\nif __name__ == "__main__":\n    if len(sys.argv) != 2:\n        print("Usage: python scripts/ingest_real_influencers.py <path_to_csv>")\n        sys.exit(1)\n    main(sys.argv[1])\n