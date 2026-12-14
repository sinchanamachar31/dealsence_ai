# Match Studio API

Base path `/api/instagram/studio`. The integration preserves the existing
`/api/instagram/recommend` and legacy `/api/match` contracts. OpenAPI is served
at `/openapi.json`.

## GET /status

The response includes the database dialect, active creator count, whether a
read token is required, engine initialization and local weights file presence.
`evaluation` is a subset of the saved Phase 6 JSON, or null when unavailable.
AI-assisted synthetic relevance labels are weak evidence. This is not a live
evaluation of the current creator pool. The profile source has no verified
refresh timestamp.

## POST /recommend

Send JSON and, for protected modes, an `Authorization: Bearer <read-token>`
header. The server reads the secret from `DEALSENSE_STUDIO_READ_TOKEN`.
Do not place it in the query string or frontend build.

```json
{
  "product_name": "Trail watch",
  "category": "Technology & Gadgets",
  "description": "GPS smartwatch for running",
  "budget": 50000,
  "strict_budget": true,
  "target_age_range": "18-34",
  "target_interests": ["running"],
  "tier": "any",
  "top_k": 8
}
```

The first four fields are required. Budget must be positive and finite. Optional
gender and location fields are `target_gender` and `target_location`. The result
limit is 1–25. Tier options are any, nano, micro, macro and mega.
The endpoint rejects source overrides and unknown fields.

A successful response contains `basis=discovery_only`,
`authorized_demand_evidence=false`, `candidate_count` before ranking and
`results` ordered by rank. An empty array is a valid outcome. Each result includes
the external creator ID, handle, match score (0–100), mode, normalized similarity
components, fee estimate, evidence availability, Match Autopsy and Trust Radar.
Missing semantic similarity is unavailable, not zero. Interest signals are
profile-derived proxies. No direct audience interest distribution is available.

Missing or invalid access returns 401. Invalid inputs return 422. Missing
protected-mode configuration or unavailable service dependencies can return
503. Responses containing rankings are marked no-store.
