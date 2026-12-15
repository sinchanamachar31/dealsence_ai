# Saved promotion matching

## Adopted local demo exception · 15 December 2026

The one-time exception in [the ownership policy](DEMO_ENTERPRISE_OWNERSHIP_POLICY.md) supersedes the independent verification requirement below solely for the self-attested local enterprise 1 assignment specified there. All other safeguards remain in force.


SQLite migration 3 adds ai_match_runs and ai_match_results to core. Follow the backup and restore steps in PHASE1_SQLITE.md for the paired databases. Version 3 requires both ledgers. Never restore just one file. Rehearsal checks the old schema and all old records before appending version rows.

## Operator and account boundary

The original starter enterprise was initialized by backend/api/enterprise_routes.py in commit dc1c879, lines 47–57. That initializer provides no operator designation. The current verification procedure in PHASE1_SQLITE.md requires independent evidence plus explicit approval. An account-level access request has no enterprise ID, expiration, rejection or revocation field. Do not infer business authority from a pending record.

## Using the studio

Open Products & promotions and choose Match next to a saved brief, or open AI Match Studio and select a product and version. Run AI matching creates a new snapshot. Open saved reads an existing snapshot. Rerun uses the original source, filters and brief version with current model inputs. Comparing runs joins on source plus external ID. Missing candidates have no rank for that selection. Discovery through the separate sample brief never changes a saved product.

Use the Match Autopsy and Trust Radar action to inspect stored factor scores, weights, similarity values, adjustments, confidence, consistency checks and missing evidence. Review flags are statistical observations. Availability and proposal eligibility are historical. A proposal requires an explicit action, a current matching version and a fresh server eligibility check. Synthetic profiles never have a simulated creator ID. The proposal uses the saved flat fee and commission, not the model cost estimate.

## API

All paths below use /api/enterprise, authenticated core enterprise cookies and the existing ownership checks. Writes require a trusted origin, account-action intent and current CSRF proof.

| Method | Path | Behavior |
| --- | --- | --- |
| POST | /promotions/{id}/briefs/{version}/runs | Start and persist a match |
| GET | /promotions/{id}/runs | List run metadata across versions |
| GET | /runs/{id} | Read one snapshot |
| GET | /runs/{id}/results?page=1&size=25 | Read completed results in rank order |
| GET | /runs/{id}/compare/{other_id} | Compare completed runs in one enterprise |
| POST | /runs/{id}/rerun | Start a new run referencing its predecessor |

The run body accepts source (combined, instagram_backend or synthetic_dataset), limit (1–200, default 50) and strict_budget (default false). Strict mode requires a positive saved campaign budget. Product fields, enterprise IDs and ranking overrides are rejected. Counts separate the evaluated pool, ranking-filter matches and persisted shortlist. Dashboard graphs cover saved rows, not every evaluated profile.

The engine requires a description. When none exists, the saved path concatenates that version's name and category and records description_fallback. Model-inferred defaults are held separately from the original brief. Candidate inputs use simulated content counters and synthetic data. Matching does not read comment bodies or request monitoring permissions. The input digest covers the brief, model input, candidate data, source, options and configuration. The engine version is the ranking source SHA-256. Model artifacts are hashed at first use per process. Restart after changing artifacts.

Inference runs outside the SQLite writer reservations. The API authorizes again before committing results and completed status together. An error records a sanitized failure with no published results. An interrupted process may leave a running row. Such rows never serve results. An explicit rerun creates another row and preserves the interrupted record. Requests are synchronous, so initial model loading may take longer than later runs.
