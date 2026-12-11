# Platform Health Monitor — DealSense Analytics Dashboard

## Overview

The **Platform Health Monitor** section (`src/pages/PlatformHealthPage.jsx`) provides a standalone, SaaS-style system telemetry and diagnostics view inside **DealSense Analytics Dashboard**. It is accessible from the **Platform Health** item under the Administration section of the sidebar.

## Features Implemented

1. **DEMO / SIMULATED DATA Banner:** Prominent top notice explicitly labeling all metrics, service statuses, and alerts as simulated demo data.
2. **Time Filters (`HealthTimeFilter.jsx`):** Switch between **24 Hours (`24H`)**, **7 Days (`7D`)**, and **30 Days (`30D`)** to inspect simulated KPIs, charts, service telemetry, alerts, and error counts across each window.
3. **Health KPI Cards (`StatCard.jsx`):**
   - Overall System Status
   - API Uptime Percentage
   - Average API Response Time
   - Total API Requests
   - Failed Requests
4. **Service Monitoring Cards (`ServiceHealthCards.jsx`):** Displays simulated uptime, average latency, error rate, and status badges (`Operational`, `Elevated Latency`, `Degraded`) for:
   - Frontend
   - Backend API
   - Database
   - AI Recommendation Engine
   - Matching Engine
5. **Visualizations:**
   - **API Response Time Trend** (`LineTrendChart.jsx`, in `ms`)
   - **API Request Volume Over Time** (`LineTrendChart.jsx`, in `requests`)
   - **Successful vs. Failed Requests** (`DonutStatusChart.jsx`)
   - **Service Health Breakdown** (`ServiceBreakdownCard.jsx`)
6. **Simulated Health Alerts (`HealthAlertsPanel.jsx`):** Filterable alerts (`All`, `Downtime`, `Slow API Response`, `Increased Failure Rate`) displaying severity, affected service, timestamp, and status.
7. **Error Monitoring Table (`ErrorMonitoringTable.jsx`):** Displays Error Type, Endpoint, Occurrence Count, Severity, and Last Occurrence with working search, severity filtering, and column sorting.

## Isolated Mock Data Structure

All monitoring data is isolated in `src/data/mockPlatformHealthData.js` (`HEALTH_TIME_FILTERS` and `PLATFORM_HEALTH_DATA_BY_RANGE`), structured so future API integration can replace static lookups with live observability endpoints without rewriting UI components.

## Simulated-Data Limitations

- **No Live Backend Telemetry:** This dashboard does **not** connect to the original DealSense AI backend, database, APM, or logging infrastructure.
- **Not Real Uptime or SLA Proof:** Displayed uptime percentages (`99.81%–99.99%`), response times, request counts, service health states, and error occurrences are static simulated values and do not measure actual system availability or performance.
- **Static Alert Feed:** Simulated alerts for downtime, slow API responses, and increased failure rates are pre-authored demo records rather than live webhook/monitoring triggers.
- **Integration Next Steps:** Before production use, connect `PlatformHealthPage` to authenticated observability APIs (e.g., Prometheus, Datadog, OpenTelemetry, or DealSense AI health-check endpoints) with real-time polling or streaming and server-side RBAC.
