# Audience Demand Intelligence

## Use

In the authenticated enterprise console, open Audience Demand, choose the promotion, saved brief version and source. Review availability before starting an analysis. Record evidence check stores an insufficient snapshot if nothing is accessible. Analyze audience and Rerun each start a new run. Open snapshot and compare read stored aggregates. A comparison requires the same owner, promotion, version, engine, taxonomy, configuration and source. Overlapping windows do not constitute a time trend.

Match Studio shows the latest compatible real-source snapshot per simulated creator in the visible page. A withheld latest result does not fall back to an older release. Synthetic-only candidates and synthetic demand are excluded from this overlay. Phase 2 rankings and weights are never updated.

## Source and authority matrix

| Source | What can enter | Required evidence |
| --- | --- | --- |
| project | Individually classified simulated comment IDs on active profiles | A reviewed project record proving public or project-authorized status for this enterprise and aggregate use, including permission to deduplicate by simulated handle |
| monitoring | Current observations obtained through monitoring.current_observations | Verified creator permission to share aggregate analysis with this enterprise, captured by the operator as a release, plus a current comment_observation grant with profile, content, comment and engagement.aggregate.read scopes, live creator link and current fence |
| synthetic | Individually documented fictional comment IDs | Separate synthetic release for this enterprise. A synthetic recommendation candidate alone is never evidence |
| Unknown, withdrawn, expired or inaccessible | Nothing | Excluded by default |

The existing creator observation grant alone does not imply permission to share with a business. A release is an additional audited operator record of permission already obtained. Never use it to manufacture or infer permission. Treat a monitoring release as covering all current observations within that grant, including any authorized lookback. If the evidence permits a narrower purpose or subset, do not issue the release. Identity-based deduplication for observations requires both actor and public audience scopes. No handles, raw comment text, actor IDs, tokens or free-text excerpts enter the derived tables. Source record IDs and release references remain internal.

### Trusted operator procedure

Independently review provenance and scope before recording a release. Retain the supporting approval in controlled storage. Verify the enterprise owner and the exact simulated record ID or grant UUID. Record only a non-sensitive evidence reference. The command takes a verified pair backup and refuses an unowned enterprise. The example below is a template with placeholders, never a live instruction to approve the legacy corpus.

    .venv\Scripts\python -B -m backend.scripts.demand_release --enterprise ENTERPRISE_ID --source SOURCE --reference RECORD_OR_GRANT_ID --evidence APPROVAL_REFERENCE --days 7

Use project, synthetic or monitoring for SOURCE. The lifetime is 1–30 days and never extends a grant. Run the same command with --revoke for withdrawal. The command does not create a monitoring grant or change creator permissions. Only the local operator may use it. Release records are scoped by enterprise, source and reference. Editing or deleting a released legacy comment invalidates the associated record release. An expired release can be superseded only by creating a new one.

The sim writer reservation protects source selection through publication. Each derived read verifies releases again. Monitoring checks include live grant and link, observation invalidation, revision and fence. Loss of any required permission hides the entire affected snapshot, including comparison and Studio values. Old IDs cannot be reactivated by issuing a new release. Historical derived metadata remains in restricted storage for audit. No body is retained there. Existing observation invalidation and retention remain the responsibility of the original monitoring gateway. A browser refreshes availability on focus and every 30 seconds. Already displayed information cannot be recalled instantly.

## Relevance and classification

The input is the exact owned promotion and version. The existing product NLP pipeline expands the saved name, category, description and explicit keywords. Missing descriptions use that brief's own name and category. Generic aliases are grouped by category such as food and nutrition, skincare, home, fitness and technology. No campaign IDs or specific creator outcomes drive relevance. A full product name or distinctive first name token is a product-level proxy. It does not prove registered brand identity. Otherwise require a recognized category term. Unrelated positivity never counts. Conflicting category matches abstain.

Rules-1 applies Unicode NFKC normalization, case folding and token boundaries. It reuses the legacy score_comment_text purchase cue with additional first-person or shopping-question checks. It does not reuse the legacy numeric score or its mutating recomputation path. Spam, unsupported inputs, negations and ambiguous wording take precedence. Positive or negative sentiment is recorded only for supported experience patterns. A price inquiry is not evidence of a transaction.

Primary labels in rule order are purchase, price, recommendation, interest, negative_experience, positive_experience, general, spam and uncertain, with abstention and spam guards first. Additional supported signals are recorded as secondary labels and never counted twice in scoring. Rule confidence is 0.95 for explicit purchase or detected spam, 0.80 for other recognized signals and 0.25 for uncertain. The inclusion threshold is 0.65. These are inspectable ordinal heuristic values without probability calibration.

### Evaluation set

The 15 labelled examples in backend/tests/test_demand_intelligence.py::test_intent are regression fixtures written alongside the rules. They are not an independent test corpus. The observed confusion matrix has diagonal counts of 2 purchase, 3 price, 4 uncertain and 1 each for interest, recommendation, positive experience, negative experience, general and spam. All off-diagonal counts are zero. Micro precision and recall are each 15/15 on those examples only. No production accuracy estimate is available.

Tests exercise English phrases, Kannada examples such as ಓಟ್ಸ್ ಬೆಲೆ ಎಷ್ಟು, mixed-script queries and limited transliterated cues. Script detection and a short dictionary cannot establish broad multilingual performance. Unrecognized phrasing may be missed. Negation, sarcasm, ambiguity and brand homonyms need human review before any expanded use.

## Exact indicator

Analysis uses up to 200 newest released records or up to 20 recent released grants contributing at most 200 current observations. Candidate counts include the simulated catalog for record releases. Monitoring candidate counts are restricted to released grants. Availability is provisional until the observation gateway checks current source revisions. The output represents the selected batch, not all audience activity.

For one run, normalize and deduplicate the accepted sample by normalized text and, where permitted, actor identifier. Deduplication applies across creators within the batch. It is conservative and can suppress repeated identical phrases by different people. Anonymous unique people cannot be inferred.

For each grouping let B be selected authorized records, N be usable records after spam, uncertain and duplicate exclusions, and R be relevant usable records excluding general engagement. Coverage C = N / B or zero for an empty batch. Support S = min(1, R / 10). For each relevant primary label use weight W = rule confidence × evidence quality × relevance. Quality is 1 for verified native, 0.8 for project releases and 0.6 for synthetic or legacy monitoring evidence. Relevance is 1 for product mentions and 0.7 for category-only interest.

Strength is 1 for purchase intent, 0.70 for interest, 0.55 for price, 0.50 for recommendation, 0.35 for positive experience and zero otherwise. Negative experiences remain visible and contribute no positive points. The denominator includes usable unrelated or general engagement.

- Relative indicator = 100 × S × C × sum(strength × W) / N. Round to two decimals. Withhold the indicator when R < 3.
- Confidence = S × C × mean(W) over relevant records, or zero with no relevant records. Uncertainty = 1 − confidence. Round both to four decimals.
- Excluded records = candidate count minus N. Candidate content counts count distinct posts or reels. Window bounds are the earliest and latest selected source timestamps, stored in UTC epoch seconds.

These are relative expressions of interest. They do not estimate verified sales demand, purchase probabilities, conversions, revenue or ROI. Small-sample counts remain aggregate descriptors only.

## Storage and endpoints

SQLite migration 4 uses the paired backup, rollback rehearsal and verification procedure in PHASE1_SQLITE.md. The sim table demand_releases uses a partial unique release index and two change invalidation triggers. The core tables audience_analysis_runs, audience_intent_signals and audience_demand_snapshots use ix_demand_history, ix_signal_access, ix_creator_demand and unique keys for source records and snapshots. Creator ID zero is reserved for the promotion rollup. Historical content and enterprise references across files are checked in application code.

All routes below use /api/enterprise/demand with current enterprise ownership. POST requires the normal origin, intent and CSRF checks. The body accepts only a source. GET responses never include individual signals. All times are UTC in storage and localized in the UI.

| Method | Route | Use |
| --- | --- | --- |
| GET | /promotions/{id}/availability?version=1 | Source metadata and provisional coverage |
| POST | /promotions/{id}/briefs/{version}/runs | New bounded synchronous run |
| GET | /promotions/{id}/runs?version=1&page=1&size=10 | Saved history, up to 25 per page |
| GET | /runs/{id} | Status |
| GET | /runs/{id}/summary | Promotion snapshot |
| GET | /runs/{id}/creators?page=1&size=20 | Up to 50 creator aggregates per page |
| GET | /runs/{id}/categories | Target category and product split |
| GET | /runs/{id}/intents | Primary and secondary intent distributions |
| GET | /runs/{id}/compare/{other} | Compatible snapshots with fingerprint equality |
| GET | /promotions/{id}/latest?version=1&creator_ids=2,3 | Up to 20 current Studio overlays |

A run is created as running, followed by an atomic signal and snapshot transaction. A handled failure rolls back the output and stores a sanitized failed status. An interrupted process can leave a running header, never a completed partial snapshot. Start an explicit new run after resolving the cause. Withheld is an effective read state. No history row is rewritten on revocation. The fingerprint hashes the versioned classification inputs and derived signal manifest, excluding bodies and actor identifiers. It is not a hash of the original comments.

## Verification

Run backend tests with the verified pre-migration fixture variable described in PHASE1_SQLITE.md. Mutation tests use disposable copies. DemandPage.test.js checks the empty state and opening a stored distribution without a new POST. The browser fixture uses explicitly released disposable comments only. Never seed the live audience database for chart demonstrations.
