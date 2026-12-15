# Phase 5 · Enterprise Analytics

Open /enterprise/analytics after signing into an owned enterprise. Navigation is
available from the enterprise sidebar, dashboard and report center. The page
uses existing Lens charts, premium cards and the saved Match Autopsy and Trust
Radar dialog. Chart legends toggle series. Inspect values provides keyboard
access to evidence. Comparison supports up to six snapshots and retains ranks.

## API and privacy

All routes below are GET under /api/enterprise/analytics. The required
enterprise_id is verified against enterprise_owners using the authenticated
core account. No user ID, role or enterprise name supplied by the browser
grants access. The enterprise owner dependency opens a read transaction.
The response is private to that request and caching is disabled.

| Suffix | Purpose |
| --- | --- |
| base | Dashboard with compact projections and metrics |
| /results/{result_id} | One owned saved result including Autopsy and Radar |
| /reports/{kind} | CSV attachment, or printable rows with output=print |

The dashboard and reports accept promotion, campaign, creator (simulated ID),
status (campaign), invitation (invitation status), start and end. Dates use
YYYY-MM-DD in UTC, inclusive. Unknown or unowned scoped IDs are unavailable.
Overview and export share the same projection. Options are enterprise-wide
even when a selection is empty. Reports rerun the authorized read so status
changes between viewing and exporting can change the result.

Campaigns qualify by creation or recorded activity during the interval. Offers
use sent time or draft creation. Tasks are attached to the selected invitation
cohort. Events use their own timestamps. Runs use start time and are associated
to campaigns by promotion and brief version. Current status is not a historical
as-of reconstruction. An invitation filter narrows recommendations to the
originating saved results. Without that filter, comparisons include uninvited
matches. Search, ordering and pagination are local display controls. Select
specific comparison rows to narrow the creator report.

The API returns summaries of matching rows, with evidence fetched only on demand.
No raw comments, authentication data, notification reads or inference calls are
needed. Phase 3 demand output requires the same permission recheck as its own
dashboard. Revocation hides the aggregate. No private comments are read.
No database migrations, persistent analytics copies or new packages were needed.

## Metric definitions

- Sent counts offers ever sent including later cancellations. Pending means
  effectively SENT before the deadline. Expiration is evaluated without writes.
- Acceptance equals accepted divided by sent. Active collaborations count accepted
  or active contracts. Deliverable approval counts currently approved work.
  Submitted counts items awaiting review. Pending includes requested changes.
- Approval and revision rates use distinct ever-submitted items. Revision is
  counted once per affected item. Timeline counts include resubmission events.
  Campaign completion is completed campaigns divided by selected campaigns.
  Delivery progress is approved divided by assigned items, displayed as zero
  for a selected campaign without tasks. Empty rate denominators are unavailable.
- Fixed fee amounts use campaign currency. Proposed totals include sent offers.
  Commitments use agreed fees of accepted, active or completed contracts.
  Whole-campaign allocation includes open reservations and noncancelled agreements.
  Remaining budget deducts those amounts. Commission, payment, profit and ROI
  cannot be inferred. Commitment per approved item is not actual paid cost.
  Promotion budgets follow the existing enterprise INR display convention.
- Saved eligibility can differ from current listing availability. Results are
  counted per run, including repeat creators. The comparison uses source plus
  source ID to align creators. Component scores and observed engagement use
  different units. Original rank is preserved regardless of table sorting.
- Rules flag open invitations, upcoming deadlines within seven days, no assignments,
  pending reviews, at least two revision requests, runs with no eligible results,
  and eligible top-ten results with no corresponding sent offer in scope.

## Reports and verification

Report kinds are overview, campaigns, creators, recommendations and invitations.
The selection parameter is a comma-separated list of up to six owned result IDs.
CSV is UTF-8 with a BOM, metadata and per-section column headers. Formula-like
strings are prefixed with an apostrophe. Print / Save PDF opens a browser
print view using text nodes and the same filtered server projection. Allow
popups and choose Save as PDF. No server-side report files are retained.

Run the existing isolated Phase 1 test setup with PHASE1_TEST_PAIR configured.
Use python -m pytest backend/tests, the frontend Jest suite in runInBand mode,
and a production console build with REACT_APP_SITE=dealsense. The analytics,
campaign, demand and React tests exercise authorization, filters, missing
denominators, workflow rates, observed metrics, CSV safety, export selections
and withdrawal of demand evidence. For browser checks use manual enterprise
login. Never respond to or mark a live invitation read during verification.

## Scale boundaries

This is an interactive local SQLite implementation. Tables paginate in the
browser. The API builds one compact filtered set in memory per request so
charts and comparisons share a single snapshot. For much larger histories,
benchmark database aggregation, cursor pagination and streamed exports before
deployment. The timeline only covers persisted milestones. No payment ledger,
historical listing availability reconstruction or forecasting is included.
