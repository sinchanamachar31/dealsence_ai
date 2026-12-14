# DealSense AI — Agent Operating Index

> Concise repository index for implementation agents. Do not duplicate audit reports here; read the linked authoritative files before modifying code or data.

## 1. Project Vision & Simulated-Only Boundary
- **Vision**: AI-powered, demand-first creator and enterprise collaboration platform connecting a locally simulated Instagram-style social app (`instagram_sim`) with DealSense AI (`dealsense_core`) for product-demand extraction, dynamic audience intelligence, and explainable recommendations.
- **Simulated-only boundary**: 100% locally simulated fictional creators, audience actors, and social interactions.
- **Prohibited**: Real Instagram integration, Meta Graph API calls, external scraping, real influencer data collection, or real social credentials.

## 2. Protected Baseline & Git Rules
- **Active worktree**: `D:\dealsence_ai-live-intelligence`
- **Authorized branch**: `feature/dealsense-live-intelligence`
- **Protected (never modify)**: `D:\dealsence_ai`, `D:\dealsence_ai\dealsence_ai`, and stash `82a45c85a9ba78530d35b74fdd7ccc9813ba7ba0`.
- **Git approval**: Never stage, commit, push, merge into `main`, reset, switch branches, clean, or apply the stash without explicit owner authorization.

## 3. Current Runtime Entry Points
- **Backend**: FastAPI `backend.main:app` on port `8000` using `.venv\Scripts\python.exe` (Python `3.13.5`, local `all-MiniLM-L6-v2` + TF-IDF fallback).
- **Frontend**: Create React App in `frontend/` using `npm start` on port `3000` (not `npm run dev`).
- **Environment & setup**: Follow [README.md](README.md) and [dealsense/README.md](dealsense/README.md).

## 4. Database Restrictions
- **SQLite (active dev source)**: Point `SIM_DATABASE_URL` and `DEALSENSE_DATABASE_URL`/`CORE_DATABASE_URL` to isolated copies under `.local/dealsense-data/`; preserve root snapshots `dealsense_sim.db` and `dealsense_core.db`.
- **PostgreSQL (read-only compatibility)**: `DEALSENSE_DB_MODE=postgresql` enforces HTTP 501 write denials across 10 foundation tables (`ds02f3b_0001`). No operational cutover is authorized.
- **PostgreSQL references**: See [backend/postgres_migrations/README.md](backend/postgres_migrations/README.md) and [backend/postgres_migrations/COMPATIBILITY.md](backend/postgres_migrations/COMPATIBILITY.md).

## 5. Canonical Creator Identities
- **Registry**: [backend/database/creator_identity_ds02b1c.json](backend/database/creator_identity_ds02b1c.json) (120 creators: 100 active, 20 archived fashion excluded from discovery/AI, 355 username claims). Preserve IDs, handles, aliases, content IDs, and comment relationships.
- **Flagship brand book**: [.local/audits/DS-02B.1A/flagship_creator_brand_book.md](.local/audits/DS-02B.1A/flagship_creator_brand_book.md).
  - ID `2`: Kiara Sethi (`@kiara.in.daylight`) — Clean Skincare & Beauty
  - ID `4`: Vihaan Kapoor (`@vihaan.oneport`) — Tech & Student Productivity
  - ID `1`: Maya Narayanan (`@mayaspoonful`) — Healthy Food & Nutrition
  - ID `5`: Ishani Hegde (`@ishani.keeps`) — Sustainable Home & Decor
  - ID `3`: Reyansh Malhotra (`@rey.roomtorep`) — Home Fitness & Strength

## 6. Revised Lightweight Media Scope (DS-02D-Lite)
- **Media registry**: [creator_media_ds02d.json](backend/database/creator_media_ds02d.json) maps five dedicated flagship portraits and ten shared portraits for the other 95 active creators by stable ID. The social API resolves these paths for SQLite and PostgreSQL without changing stored media fields.
- **Existing posts and Reels**: Content ID 24 uses a versioned warm-up photo. Posts that share its original thumbnail keep that asset. All 20 original flagship Reel files are reused.
- **No heavy local media generation**: Hardware is CPU/iGPU-only (`15.52 GiB` shared RAM, no CUDA). Do not install or download Stable Diffusion, FLUX, ComfyUI, Wan, LTX-Video, MuseTalk, LoRA trainers, or large local media models.
- **Media references**: [.local/audits/DS-02C/DS-02D_HANDOFF.md](.local/audits/DS-02C/DS-02D_HANDOFF.md) and [.local/audits/DS-02D-Lite.1/DS-02D_LITE_PREPARATION_REPORT.md](.local/audits/DS-02D-Lite.1/DS-02D_LITE_PREPARATION_REPORT.md).

## 7. Approved Architecture & AI Rules
- **69-table design**: [.local/audits/DS-02F.2/approved_architecture_decisions.md](.local/audits/DS-02F.2/approved_architecture_decisions.md) (`A1–A17`), [implementation_dependency_and_scope_plan.md](.local/audits/DS-02F.2/implementation_dependency_and_scope_plan.md), and [approved_architecture_amendments.md](.local/audits/DS-02F.3B-R/verified-final/approved_architecture_amendments.md) (`C1–C3`).
- **AI constraints**: Extend `SmartMatchingEngine`; never add hardcoded rankings, flagship scoring bonuses, fabricated evidence, or exposed simulator intent labels. Provisional demand-first weights (`35/20/15/10/10/5/5`) remain future design.

## 8. Current Milestone, Roadmap & Workflow
- **Accepted checkpoint**: DS-02D-Lite.2 (`9b5bcf2586ec63f8b2752b61409f9b5b948b341b`).
- **Active phase**: DS-03A + DS-02E-Lite. Persistent accounts and social actions use an explicitly prepared isolated SQLite pair. See the [implementation report](.local/audits/DS-03A-DS-02E-Lite/implementation_report.md) and [verification instructions](.local/audits/DS-03A-DS-02E-Lite/verification_record.md).
- **Next entry points**: `creator_links` is the ownership input for future social-authoritative consent. Native comment revisions and the reference-only `instagram_sim.social_outbox` are the source for later durable ingestion. Links do not grant monitoring. Keep private persona data out of AI and public projections.
- **Remaining sequence after owner review**:
  - `DS-03B`: Consent-controlled monitoring
  - `DS-04`: Durable real-time event ingestion (transactional outbox)
  - `DS-05`–`DS-08`: AI demand extraction, aggregation, matching, and explainability
  - `DS-09`–`DS-11`: Autonomous comment simulation, campaign workflows, and integration demo
- **Workflow rules**:
  - Execute one owner-approved task at a time within authorized scope.
  - Use free tools and dependencies only; no paid APIs or credit-consuming services without explicit owner approval.
  - Verify actual source before editing; preserve existing working features, IDs, and test suites.
  - Publish durable audit evidence under `.local/audits/` and independent timestamped backups.
  - Stop and report if a dependency, credential, or permission boundary blocks progress.
