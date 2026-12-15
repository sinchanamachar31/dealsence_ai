# Phase 4 campaign lifecycle

The integration SQLite pair uses migration 5 in backend/scripts/phase1_migrate.py.
It appends the same ledger version to both files. Only core gains business tables.
Use the existing Phase 1 migration command from the integration root with the intended
SQLite pair configured. The --apply path takes a verified backup outside Git,
recovers into new directories, rehearses interruption and repeat application, then
requires matching inventories before it writes. Never run it against the original
workspace. Do not use database reset or schema recreation.

## Data model

- campaigns holds the operational plan. Enterprise, promotion and immutable
  brief version determine the product and category. Promotions alone have no
  collaboration lifecycle. Campaign names must be distinct per brief and start date.
- campaign_invitations binds a saved result, listing, active creator link and
  creator account to negotiated tasks, deadline, terms and fee. Money is stored
  as integer hundredths in the campaign currency. Sent unexpired offers and
  accepted fees reserve budget. Percentage commission comes from the pinned
  brief and is outside the fixed fee budget.
- Acceptance references one unique campaign_creator_assignments row. The original
  table and global open assignment uniqueness constraint remain in force. The
  listing reflects occupation until completion or cancellation. Legacy proposal
  routes remain separate and cannot transition managed contracts.
- campaign_deliverables has one row per accepted requirement. campaign_events
  records actor, timestamps, transitions, submissions and feedback. Triggers
  disallow edits and deletion of this history. campaign_notifications ties
  an event and invitation to one recipient, unique per recipient and event.
  A nullable read timestamp tracks acknowledgement. No email is sent.
- campaign_observations captures one approval-time snapshot per simulated content
  ID. Reusing that ID for another approved deliverable is blocked.

## Enterprise and creator workflow

Use /enterprise/studio to open a saved match and choose Invite creator in Match
Autopsy for a simulated profile. The link filters /enterprise/campaigns by product
and result. Choose a matching campaign or create a draft and mark it READY.
The server checks the exact saved result, completed run, enterprise, current
brief, active promotion, profile, handle, listing availability, listing minimum
and live account connection. No demand release or analysis is required.
A historical score or marketplace listing alone is insufficient. Synthetic-only
results have no invitation action. Review the draft before explicitly sending.

Campaign transitions are DRAFT → READY → ACTIVE ↔ PAUSED. ACTIVE may become
COMPLETED only with accepted work and every deliverable approved. Any nonterminal
state can become CANCELLED. Closing releases listings and cancels open invitations.
Activation requires today's UTC date within the campaign dates. Delivery and
review are allowed while ACTIVE, including late reviews. The dates do not
automatically close a campaign. Plans and invitation terms are immutable.
Cancel and replace an incorrect draft.

Invitations move from DRAFT to SENT. Only SENT may become ACCEPTED or DECLINED.
Open invitations can become CANCELLED or EXPIRED. Reads calculate expiration
from the stored UTC deadline without writing. Draft creation and campaign
transitions record stale expirations. An expired offer cannot be accepted.
An open invitation guard prevents duplicates for the same creator and campaign.

Sign in at /creator/collaborations with the linked core creator account.
The demo profile picker confers no access. The inbox checks both account and
original live link. Link loss hides private work, including notices. A creator
may decline or explicitly accept. Acceptance rechecks eligibility and budget,
creates the assignment, tasks, event records and notifications in one core
transaction. A repeated acceptance returns the same invitation.

Accepted contracts display CONFIRMED before activation. Active contracts display
IN_PROGRESS until all items are submitted, resubmitted or approved, then SUBMITTED
until the campaign closes. COMPLETED and CANCELLED reflect the terminal contract.
Requiring changes moves an active assignment back to IN_PROGRESS.

A PENDING item can become SUBMITTED. Enterprise review with feedback can mark
APPROVED, CHANGES_REQUESTED or REJECTED. Requested changes permit RESUBMITTED
and another review. Rejection is terminal and prevents full completion. Cancel
a campaign that cannot be fulfilled. Use post, reel, story or other with a
description. Use a public HTTPS reference without a query, fragment or credentials,
or an owned simulated content ID. External references are displayed as text,
never fetched or verified. Simulated content must match the creator, media type
(or other) and campaign dates at submission and approval. It is not real Instagram.

## API and isolation

All paths below are relative to /api/enterprise/campaigns.

| Method | Path | Actor and purpose |
| --- | --- | --- |
| GET | ?enterprise_id=N | Owner dashboard, plans, eligible matches, offers, tasks, history and notices |
| POST | base | Owner creates a draft against a saved brief |
| POST | /{cid}/state/{state} | Owner changes campaign state |
| POST | /{cid}/invitations | Owner drafts offer from a saved result |
| POST | /invitations/{iid}/send or /cancel | Owner confirms or cancels |
| GET | /inbox | Verified creator's own invitations, tasks, history and notices |
| POST | /invitations/{iid}/accept or /decline | Linked creator decides |
| POST | /deliverables/{did}/submit | Creator submits or revises |
| POST | /deliverables/{did}/review | Owner reviews with status and feedback |
| POST | /notifications/{nid}/read | Recipient marks read |

The existing core cookie session, write intent, trusted origin and CSRF checks
apply. Writes reserve the simulator identity snapshot then the core writer.
GET handlers perform no workflow writes. Access uses the session role, current
enterprise ownership or exact live link. No monitoring grant, comment retrieval,
classification, inference, sales tracking or external publication occurs here.

## Reporting and limits

Counts come from persisted workflow state. Acceptance is accepted invitations
divided by ever-sent invitations, including subsequently cancelled or expired
offers in the denominator. Confirmed counts are historical assignments. Pending
includes revisions. Submitted counts work awaiting review. Completion is approved
items divided by all assigned items. Empty denominators are unavailable.
Approval snapshots preserve nullable likes, views and aggregate comment counts.
No real reach, impressions, conversions, sales, revenue, acquisition costs, ROI
or historical engagement trends are inferred. Dashboards load full histories
for local demo volumes and refresh after writes, on focus or by explicit refresh.
There is no background expiry worker, payment processing or live push channel.

## Verification

Use the integration virtual environment and isolated test settings from Phase 1.
Set PHASE1_TEST_PAIR to a verified pre-migration backup containing the demo
roster. Test recovery writes to pytest temporary directories. Run
python -m pytest backend/tests/test_campaigns.py -q and then the full backend/tests
suite. Confirm the pair-dependent tests execute. In frontend run npm test --
--watchAll=false --runInBand and npm run build with REACT_APP_SITE=dealsense.
Use a fresh BUILD_PATH outside the source tree.

For browser checks, recover and migrate a disposable pair, point a separate API
at that pair, use two isolated browser contexts and restrict traffic to the
test API and console. Register a test enterprise and follow the audited demo
approval process on the copy. Provision an unused simulated test profile, then
complete core and social link confirmation on the copy. Save recommendations
for both products and reopen them. Exercise send, explicit acceptance, submission,
revision, approval and completion. Reload both views, restart only the disposable
API, and verify one assignment and unchanged saved runs. Never use live account
credentials or live campaign decisions in this test.
