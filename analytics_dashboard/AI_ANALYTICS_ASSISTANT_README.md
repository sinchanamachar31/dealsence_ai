# AI Analytics Assistant — DealSense Analytics Dashboard

## Overview

The **AI Analytics Assistant** section (`src/pages/AssistantPage.jsx`) provides a conversational Q&A interface inside **DealSense Analytics Dashboard**, accessible via **AI Analytics Assistant** in the sidebar navigation.

It is powered entirely by a **local rule-based analytics engine** (`src/utils/analyticsAssistantEngine.js`) that reads directly from the dashboard's simulated datasets—no external LLM, external AI API, or API keys are used.

## Data Sources Read

`analyticsAssistantEngine.js` computes deterministic answers from the following existing local modules without inventing statistics:

- `src/data/mockOverviewData.js`
- `src/data/mockSellerData.js`
- `src/data/mockCreatorData.js`
- `src/data/mockCampaignData.js`
- `src/data/mockMatchingData.js`
- `src/data/mockFraudData.js` + `src/utils/fraudDetectionUtils.js`
- `src/data/mockCampaignROIData.js`
- `src/data/mockPlatformHealthData.js`
- `src/data/mockAdminAlertsData.js`

## Supported Questions & Rules

1. **Creator Niche Engagement** — *"Which creator niche has the highest engagement?"*  
   Ranks `AVG_ENGAGEMENT_BY_NICHE` (`Fitness: 6.2%`, `Food: 5.8%`) alongside creator directory leaders (`Chloe Vance: 8.4%`) and 30D platform average (`4.92%`).
2. **Campaign Estimated ROI & CPE** — *"Which campaigns have the highest estimated ROI?"*  
   Ranks `ENRICHED_CAMPAIGN_ROI_RECORDS` (`NovaGear Holiday Audio Drop: 230.0%`, `Lumina Winter Glow Bundle: 210.0%`) and reports 30D simulated averages (`150.5%` ROI, `$0.23` CPE).
3. **Fraud & High-Risk Creators** — *"How many creators are classified as high risk?"*  
   Runs `evaluateAllCreators(SIMULATED_CREATORS_RAW)` (`4` High Risk, `2` Medium Risk out of `12` analyzed, `44.8/100` avg score) and notes these are unverified simulated anomaly flags.
4. **Seller Categories** — *"Which category has the most sellers?"*  
   Reads `SELLER_CATEGORY_DISTRIBUTION` (`Tech & Electronics: 412 sellers`, `28%`) and `SELLER_KPIS_BY_RANGE['30d']` (`1,482` total sellers).
5. **Matching Performance** — *"What is the matching success rate?"*  
   Reads `MATCHING_KPIS_BY_RANGE['30d']` (`86.5%` success rate, `85.4/100` avg match score, `88.1/100` brand fit) and underserved supply-demand niches (`Finance`, `Technology`).
6. **Platform Performance Summary** — *"Summarize platform performance."*  
   Aggregates metrics across Overview, Matching, Campaign ROI, Fraud Intelligence, Platform Health, and Smart Admin Alerts.
7. **Additional Supported Topics:** Platform Health uptime/latency/errors, Smart Admin Alerts triage counts, Campaign Insights completion/budgets, and Creator network overview.
8. **Unsupported / Unknown Queries:** Returns an explicit fallback explaining that the query could not be matched to a local rule and offers clickable supported prompts without pretending to understand.

## Persistence

- Conversation history is saved to `localStorage` under `dealsense_analytics_assistant_history_v1`, persists across page refreshes, and can be cleared via **Clear Conversation** or **Reset Demo Data** in Settings.

## Limitations

- **Not a Connected LLM:** Uses deterministic keyword/intent rules rather than natural-language generative reasoning; phrasing outside supported topics triggers the graceful fallback.
- **Simulated Data Only:** All returned KPIs and insights reflect the local mock datasets and do not query live DealSense AI production databases.
