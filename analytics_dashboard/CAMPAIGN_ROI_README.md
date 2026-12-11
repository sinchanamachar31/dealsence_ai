# Campaign ROI Analytics — DealSense Analytics Dashboard

## Overview

The **Campaign ROI Analytics** section (`src/pages/CampaignRoiPage.jsx`) provides a standalone campaign financial-efficiency preview inside **DealSense Analytics Dashboard**, accessible via **Campaign ROI Analytics** in the sidebar navigation.

## Isolated Data & Helpers

All simulated campaign financial records and calculation functions live in `src/data/mockCampaignROIData.js`:

- `RAW_CAMPAIGN_ROI_RECORDS` & `ENRICHED_CAMPAIGN_ROI_RECORDS`
- `ROI_TREND_SERIES_BY_RANGE` (`7d`, `30d`, `90d`, `ytd`)
- `calculateRoiPercent(estimatedRevenue, actualSpend)`
- `calculateCpe(actualSpend, engagements)`
- `computeCampaignRoiSummary(records, rangeId)`
- `computeRoiByCategory(records)`
- `matchesRoiRange(roiPct, rangeId)`

## Applied Formulas & Zero-Value Safety

1. **Estimated ROI (%)**
   $$\text{ROI (\%)} = \frac{\text{Estimated Revenue} - \text{Actual Spend}}{\text{Actual Spend}} \times 100$$
   - **Zero-Spend Guard:** If `Actual Spend <= 0` (such as pending campaign `ROI-511`), `calculateRoiPercent` returns `null`, and the UI displays `N/A` instead of `Infinity` or `NaN`.

2. **Cost Per Engagement (CPE)**
   $$\text{CPE} = \frac{\text{Actual Spend}}{\text{Engagements}}$$
   - **Zero-Engagement Guard:** If `Engagements <= 0`, `calculateCpe` returns `null`, and the UI displays `N/A`.

## Implemented Features

- **KPI Cards:** Total Campaign Budget, Total Campaign Spend, Estimated Revenue (Sim.), Average ROI (Sim.), and Avg Cost Per Engagement.
- **Visualizations:** ROI Trends Over Time, Budget vs. Actual Spend, ROI by Campaign Category (clickable to filter table), Top Performing Campaigns, and Cost Per Engagement (CPE) comparison.
- **Campaign Performance Table:** Displays Campaign ID, Campaign Name, Seller, Category, Budget, Actual Spend, Est. Revenue (Sim.), Engagement, Conversions, Est. ROI (Sim.), and Status with search, category, status, and ROI-range filters plus column sorting.
- **Campaign Detail Panel:** Selecting any campaign displays its budget utilization, spend, engagements, conversions, simulated revenue/ROI, CPE, and applied formulas.

## Simulated-Data Limitations

- **SIMULATED ESTIMATES Only:** Revenue, ROI, conversions, and CPE values are synthetic estimates for dashboard prototyping and do **not** reflect actual financial outcomes, attribution data, or live DealSense AI billing/accounting records.
- **No Attribution Modeling:** Real-world integration should connect to verified conversion tracking, multi-touch attribution, and server-validated payout ledgers.
