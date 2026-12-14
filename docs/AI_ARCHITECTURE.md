# DealSense AI architecture

Community (`/`) and Instagram intelligence (`/ai`) share Community navigation,
account state and monitoring. The role console (`/login`, `/enterprise`, `/admin`
and the reserved creator routes) retains its role picker and guarded React routes.
The picker is a demo convenience. It cannot authorize protected operations.
Document navigation separates the applications. The host must serve the React
entry point for direct links. Match Studio (`/studio`) links to Community profiles.

## Discovery flow

1. Studio checks API status and asks for a read token in protected modes.
2. FastAPI validates the brief and reads the active creator projection through
   the social session. No comments or promotion listings enter this query.
3. The Instagram bridge normalizes stable IDs, handles, engagement and audience
   distributions. The product analyzer enriches the brief.
4. SmartMatchingEngine ranks only the supplied external candidates. It reuses
   cached profile embeddings and avoids matching database row numbers to
   synthetic matrix positions. MiniLM and TF-IDF have a default 60/40 blend.
   Inspect the per-result mode for fallback. An empty source stays empty.
5. The engine combines niche, audience, engagement, budget and location scores.
   Match Autopsy reports weighted points, bonuses, penalties and caps. Studio
   displays evidence confidence separately from compatibility. Neither predicts
   campaign success.

The incoming standalone engine defaults are 38/27/17/11/7 percent respectively.
The original standalone engine used 30/25/20/15/10. Those defaults differ from
the objective presets of the legacy `/api/match` service. The saved Phase 6
benchmark does not validate a policy change for the Studio pool.

See [the contract](AI_API_CONTRACT.md), [database integration](AI_POSTGRES_INTEGRATION.md)
and [verification](AI_TEST_REPORT.md).
