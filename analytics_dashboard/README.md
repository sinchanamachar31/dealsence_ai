# DealSense Analytics Dashboard

Standalone React (JavaScript) SaaS-style Admin Analytics Dashboard for DealSense Analytics using simulated mock data.

## Folder Structure

```text
├── index.html
├── package.json
├── vite.config.js
└── src/
    ├── App.jsx
    ├── main.jsx
    ├── data/
    │   ├── mockAdminAlertsData.js
    │   ├── mockCampaignData.js
    │   ├── mockCampaignROIData.js
    │   ├── mockCreatorData.js
    │   ├── mockFraudData.js
    │   ├── mockMatchingData.js
    │   ├── mockOverviewData.js
    │   ├── mockPlatformHealthData.js
    │   ├── mockReportsData.js
    │   └── mockSellerData.js
    ├── components/
    │   ├── alerts/
    │   │   ├── AdminAlertsTable.css
    │   │   ├── AdminAlertsTable.jsx
    │   │   ├── AlertDetailPanel.css
    │   │   └── AlertDetailPanel.jsx
    │   ├── campaign/
    │   │   ├── BudgetAnalyticsPanels.css
    │   │   ├── BudgetAnalyticsPanels.jsx
    │   │   ├── CampaignDirectoryTable.css
    │   │   ├── CampaignDirectoryTable.jsx
    │   │   ├── CampaignPerformancePanels.css
    │   │   └── CampaignPerformancePanels.jsx
    │   ├── charts/
    │   │   ├── BreakdownBarList.css
    │   │   ├── BreakdownBarList.jsx
    │   │   ├── CategoryBreakdownChart.css
    │   │   ├── CategoryBreakdownChart.jsx
    │   │   ├── DonutStatusChart.css
    │   │   ├── DonutStatusChart.jsx
    │   │   ├── LineTrendChart.css
    │   │   ├── LineTrendChart.jsx
    │   │   ├── MatchTrendChart.css
    │   │   ├── MatchTrendChart.jsx
    │   │   ├── MultiSeriesLineChart.css
    │   │   └── MultiSeriesLineChart.jsx
    │   ├── creator/
    │   │   ├── CreatorDirectoryTable.css
    │   │   ├── CreatorDirectoryTable.jsx
    │   │   ├── CreatorPerformancePanels.css
    │   │   └── CreatorPerformancePanels.jsx
    │   ├── dashboard/
    │   │   ├── ActivityFeed.css
    │   │   ├── ActivityFeed.jsx
    │   │   ├── DateRangeFilter.css
    │   │   └── DateRangeFilter.jsx
    │   ├── fraud/
    │   │   ├── AnomalyVisualizations.css
    │   │   ├── AnomalyVisualizations.jsx
    │   │   ├── CreatorRiskDetailPanel.css
    │   │   ├── CreatorRiskDetailPanel.jsx
    │   │   ├── CreatorRiskTable.css
    │   │   ├── CreatorRiskTable.jsx
    │   │   ├── FlaggedActivityPanel.css
    │   │   └── FlaggedActivityPanel.jsx
    │   ├── health/
    │   │   ├── ErrorMonitoringTable.css
    │   │   ├── ErrorMonitoringTable.jsx
    │   │   ├── HealthAlertsPanel.css
    │   │   ├── HealthAlertsPanel.jsx
    │   │   ├── HealthTimeFilter.css
    │   │   ├── HealthTimeFilter.jsx
    │   │   ├── ServiceBreakdownCard.css
    │   │   ├── ServiceBreakdownCard.jsx
    │   │   ├── ServiceHealthCards.css
    │   │   └── ServiceHealthCards.jsx
    │   ├── layout/
    │   │   ├── DashboardLayout.css
    │   │   ├── DashboardLayout.jsx
    │   │   ├── Header.css
    │   │   ├── Header.jsx
    │   │   ├── Sidebar.css
    │   │   └── Sidebar.jsx
    │   ├── matching/
    │   │   ├── MatchQualityPanels.css
    │   │   ├── MatchQualityPanels.jsx
    │   │   ├── MatchingPerformancePanels.css
    │   │   ├── MatchingPerformancePanels.jsx
    │   │   ├── MatchingRecordsTable.css
    │   │   ├── MatchingRecordsTable.jsx
    │   │   ├── NicheMatchingPanels.css
    │   │   └── NicheMatchingPanels.jsx
    │   ├── reports/
    │   │   ├── ReportHistoryTable.css
    │   │   ├── ReportHistoryTable.jsx
    │   │   ├── ReportPreviewPanel.css
    │   │   └── ReportPreviewPanel.jsx
    │   ├── roi/
    │   │   ├── CampaignRoiDetailPanel.css
    │   │   ├── CampaignRoiDetailPanel.jsx
    │   │   ├── CampaignRoiTable.css
    │   │   ├── CampaignRoiTable.jsx
    │   │   ├── RoiVisualizations.css
    │   │   └── RoiVisualizations.jsx
    │   ├── seller/
    │   │   ├── SellerActivityPanels.css
    │   │   ├── SellerActivityPanels.jsx
    │   │   ├── SellerDataTable.css
    │   │   └── SellerDataTable.jsx
    │   ├── settings/
    │   │   ├── AdminProfileCard.css
    │   │   └── AdminProfileCard.jsx
    │   └── ui/
    │       ├── ChartCard.css
    │       ├── ChartCard.jsx
    │       ├── ConfirmDialog.css
    │       ├── ConfirmDialog.jsx
    │       ├── Icon.jsx
    │       ├── StatCard.css
    │       ├── StatCard.jsx
    │       ├── ToggleSwitch.css
    │       └── ToggleSwitch.jsx
    ├── pages/
    │   ├── AssistantPage.css
    │   ├── AssistantPage.jsx
    │   ├── CampaignInsightsPage.css
    │   ├── CampaignInsightsPage.jsx
    │   ├── CampaignRoiPage.css
    │   ├── CampaignRoiPage.jsx
    │   ├── CreatorAnalyticsPage.css
    │   ├── CreatorAnalyticsPage.jsx
    │   ├── FraudIntelligencePage.css
    │   ├── FraudIntelligencePage.jsx
    │   ├── MatchingInsightsPage.css
    │   ├── MatchingInsightsPage.jsx
    │   ├── OverviewPage.css
    │   ├── OverviewPage.jsx
    │   ├── PlatformHealthPage.css
    │   ├── PlatformHealthPage.jsx
    │   ├── ReportsPage.css
    │   ├── ReportsPage.jsx
    │   ├── SellerAnalyticsPage.css
    │   ├── SellerAnalyticsPage.jsx
    │   ├── SettingsPage.css
    │   ├── SettingsPage.jsx
    │   ├── SmartAlertsPage.css
    │   └── SmartAlertsPage.jsx
    ├── utils/
    │   ├── analyticsAssistantEngine.js
    │   ├── fraudDetectionUtils.js
    │   ├── reportGenerators.js
    │   └── settingsStorage.js
    └── styles/
        ├── global.css
        └── variables.css
```

## Local Development

```bash
npm install
npm run dev
```

## Production Build

```bash
npm run build
npm run preview
```
