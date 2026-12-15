# StudyNest local demo

## Findings before implementation · 15 December 2026

The active SQLite pair is at version 6. The identity registry validates 120 reviewed
profiles plus one authenticated demo registration. Creator 121 is linked, available,
and listed under General. Its followers, engagement and marketplace demand are zero.

- PromotionCreate in backend/api/enterprise_routes.py allows min_demand_score
  from 0 to 100 per brief. A zero-history applicant can qualify with a zero
  threshold. Neither the classification nor the campaign shortlist requires
  positive followers, posts or engagement. Existing minima are 35 and 40.
- Social registration sets the initial niche. The existing social actions cover
  follows, reactions and comments. There is no authenticated creator niche editor.
  The public profile exposes niche and bio. The AI adapter reads these fields.
  Self-declared interests must not populate measured audience attributes.
- backend/services/demand_scoring.py derives listing engagement from recorded
  likes, comment counts, views and follower count. Its demand formula uses
  weighted intent and high-intent comments. No simulated activity, classification,
  consent or evidence release is required to configure an emerging-creator brief.
- backend/services/saved_matches.py uses the existing hybrid model (MiniLM 60%,
  TF-IDF 40%, with TF-IDF fallback), persisted components and engine fingerprint.
  Ranking weights are niche 38%, audience 27%, engagement 17%, budget 11% and
  location 7%. Rank and invitation eligibility are separate.
- backend/api/campaign_routes.py requires a completed saved simulated result
  matching the current promotion and brief, enterprise ownership, a live creator
  link, available matching listing, sufficient demand and budget and an open
  READY or ACTIVE campaign. It rechecks eligibility. A historical eligibility
  flag alone is insufficient. Only the linked creator can accept a SENT offer.
  A valid acceptance creates one assignment and its deliverables atomically.

## Local workflow

PUT /api/accounts/demo/creators/{creator_id}/profile requires the authenticated
social creator session and CSRF token on loopback, an owned local registration
and a matching live connection and listing. Supply niche, secondary and interests.
It updates the primary niche and labeled public bio together with the listing
niche under one SQLite transaction. No audience or engagement field is writable.

After verifying backups and profile ID 121, run node frontend/scripts/studynest.cjs
from the integration root with the local API and console running. The script
uses the existing local Playwright installation and opens a dedicated Edge
window. Sign in as the enterprise owner and leave the window open. The script
verifies the user and enterprise, creates or reuses the brief, opens or saves
a simulated Instagram recommendation run, and checks eligibility again before
sending one invitation. It never accepts, declines or marks notifications read.

The demo uses an INR 5,000 budget, INR 2,500 flat fee, no commission, a seven-day
response window, a single simulated Reel due in 21 days and a 30-day campaign.
There is no payment or external publication. Existing offers are never resent.
In Match Studio, select the product, open the saved run and search for creator
ID 121. Filtered results retain their original rank. The engagement component
is a model score, not a measured interaction rate.
