# Deployment preparation and current release boundary

## Release status

The integrated backend is **not production-ready**. Its PostgreSQL runtime is
a tightly constrained, read-only adapter for a marked disposable database on
`127.0.0.1:5432`. It does not provide production connection configuration or
PostgreSQL-backed writes for Enterprise, persistent accounts, Creator Hub
offers, or consent monitoring. The production `Procfile` selects PostgreSQL
and fails closed instead of exposing the mutable SQLite demo. Do not deploy
the combined application as a complete product until PostgreSQL workflows,
authorization, schema, and remote connection support have been reviewed and
verified.

No live PostgreSQL server, production database, or migration was used for this
preparation. The existing PostgreSQL runners require owner-authorized
credentials and target only explicitly marked disposable databases.

## Intended hosting architecture

Once the PostgreSQL blockers are resolved:

- Serve the React production build from a static host or CDN. Configure
  `REACT_APP_API_URL` at build time to the public HTTPS API origin and configure
  the host to return the SPA entry point for direct routes such as `/studio`.
- Run FastAPI as a long-lived container or VM behind a TLS-terminating reverse
  proxy. Do not use a serverless function without measured cold-start, memory,
  and request-duration evidence for the current model runtime.
- Place PostgreSQL on a private network. Give the API separate, least-privilege
  roles for social reads and core operations; never give the application a
  migration or owner role.
- Package the reviewed MiniLM directory in the backend image. Keep the
  embedding cache on a writable persistent volume outside the image and source
  tree. Set Hugging Face and Transformers offline flags so inference cannot
  trigger downloads.
- Terminate HTTPS at ingress, set exact HTTPS `CORS_ORIGINS`, apply request
  size/time limits and per-IP rate limits at the gateway, and expose only
  `/health` publicly as needed. The Studio read token belongs in the backend
  secret manager and must never be embedded in the frontend build.

MiniLM and PyTorch make each backend worker memory-heavy. The checked-in model
is approximately 91 MB on disk, and the Python runtime adds inference memory.
Start with one worker per container, benchmark cold and warm loads, and scale
horizontally only with a shared external rate limiter and capacity plan. Exact
memory limits and worker counts require deployment measurements.

## Environment template and startup boundary

`deploy/production.env.example` lists supported setting names without
credentials. Supply secret values directly through the platform secret
manager. The template is **not a deployable configuration**: the current
PostgreSQL runtime hard-codes a loopback host and port and validates a
disposable-target marker, so a remote production PostgreSQL service will be
rejected. No generic `DATABASE_URL` fallback is supported.

The production process is started by the repository `Procfile`:

```sh
APP_ENV=production DEALSENSE_DB_MODE=postgresql uvicorn backend.main:app --host 0.0.0.0 --port "${PORT:-8000}"
```

The application refuses non-development SQLite mode, non-HTTPS/loopback
deployed origins, and a missing or short Studio read token. Startup also
validates the marked PostgreSQL target and restricted roles. Do not weaken
these checks to make an unreviewed database pass.

After remote PostgreSQL support and the required workflows are implemented,
the frontend build command is:

```sh
cd frontend
REACT_APP_API_URL=https://api.example.com npm run build
```

The backend image must install pinned dependencies from a dedicated
production requirements set, include the Git-LFS-materialized model files,
and set `DEALSENSE_SEMANTIC_MODEL_PATH`,
`DEALSENSE_EMBEDDING_CACHE_PATH`, `HF_HOME`, `HF_HUB_OFFLINE=1`, and
`TRANSFORMERS_OFFLINE=1`. The current `requirements-integration.txt` also
contains test and migration tooling; it is not a final runtime dependency lock.

## Database change, backup, and rollback plan

No schema change is proposed here. Before any future schema change:

1. Prepare a reviewed Alembic migration and test upgrade, data invariants,
   rollback, and application compatibility against a fresh disposable database.
2. Obtain explicit owner approval, capture a verified backup and restore plan,
   and rehearse rollback on a separate disposable target.
3. Use a separate migration identity for the migration job; never grant it to
   the runtime service.
4. For release rollback, restore the previous application image and compatible
   database snapshot together. Preserve audit and consent revocation state;
   never restore stale consent grants from a backup.

The existing recovery runner only validates isolated local targets. It is not
a production backup, disaster-recovery, or cutover procedure.

## Post-deployment smoke tests (future release gate)

After remote PostgreSQL support and write workflows are delivered, automate:

- `/health` reports PostgreSQL mode and both scoped connections healthy.
- Anonymous Studio recommendation is rejected; an authorized token succeeds,
  and validation errors never echo request secrets.
- Public creator responses contain only approved active profile fields.
- Enterprise campaign creation, creator discovery, assignment and Creator Hub
  response use one stable creator identity and enforce ownership.
- Consent-gated monitoring remains unavailable until explicit grant, and
  revocation prevents subsequent observation reads.
- Community, Explore, Reels, creator profiles and AI routes call the configured
  API origin; loading, empty, error, and permission-denied states are checked.
- No request can write through the read-only discovery role; transaction
  rollback and audit behavior are tested against the disposable PostgreSQL
  target.
