# Smart Admin Alerts — DealSense Analytics Dashboard

## Overview

The **Smart Admin Alerts** section (`src/pages/SmartAlertsPage.jsx`) provides a standalone alert triage and management interface inside **DealSense Analytics Dashboard**, accessible from **Smart Admin Alerts** under Administration in the sidebar navigation.

## Isolated Data & Persistence

- **Simulated Dataset & Helpers:** `src/data/mockAdminAlertsData.js` (`INITIAL_SIMULATED_ALERTS`, `ALERT_CATEGORIES`, `ALERT_SEVERITIES`, `ALERT_TREND_SERIES`, `loadAdminAlerts`, `saveAdminAlertsState`, `computeAlertKpis`, `computeSeverityDistribution`).
- **Local State Persistence:** Read/unread (`isRead`) and resolved/unresolved (`status`) states are stored in `localStorage` under `dealsense_analytics_admin_alerts_state_v1`, persisting across page refreshes and clearing cleanly when **Reset Demo Data** is confirmed in Settings.

## Implemented Features

- **KPI Cards:** Total Alerts, Critical Alerts, Unresolved Alerts, and Resolved Alerts (updated dynamically as alerts are resolved, reopened, or marked read/unread).
- **6 Alert Categories:** Seller Activity, Creator Activity, Campaign Performance, Matching Performance, Fraud & Anomaly, and Platform Health.
- **4 Severity Levels:** Critical, High, Medium, and Low.
- **Visualizations:** Simulated Alert Trend (`LineTrendChart`) and Severity Distribution (`DonutStatusChart`).
- **Alert Management Table (`AdminAlertsTable.jsx`):** Displays Alert ID, Alert Title, Category, Severity, Created At, Status, Related Entity, and Description with search, category/severity/status filters, column sorting, and quick Resolve/Reopen and Read/Unread actions.
- **Alert Detail Panel (`AlertDetailPanel.jsx`):** Displays description, trigger reason, affected entity, suggested admin action, and action controls.

## Limitations

- **Simulated Alerts Only:** All alerts are pre-authored demo records stored locally; they are **not** actual platform incidents, live webhook events, or DealSense AI backend notifications.
- **Single-User Local Persistence:** `localStorage` persistence applies only to the current browser and does not synchronize across administrators or enforce server-side audit logging.
