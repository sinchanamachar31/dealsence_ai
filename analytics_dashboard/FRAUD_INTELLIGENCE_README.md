# Fraud & Anomaly Intelligence — DealSense Analytics Dashboard

## Overview

The **Fraud & Anomaly Intelligence** section (`src/pages/FraudIntelligencePage.jsx`) provides a standalone, rule-based anomaly monitoring workspace inside **DealSense Analytics Dashboard**. It is accessible via **Fraud & Anomaly Intelligence** in the sidebar navigation.

## Separated Files

- **Simulated Dataset:** `src/data/mockFraudData.js` (`SIMULATED_CREATORS_RAW`, `SUSPICIOUS_ACTIVITY_TRENDS_BY_RANGE`, `FLAGGED_ANOMALY_EVENTS`)
- **Rule-Based Detection Engine:** `src/utils/fraudDetectionUtils.js` (`evaluateCreatorRisk`, `evaluateAllCreators`, `computeRiskSummary`, `computeRiskDistribution`, `computeRiskByNiche`, `computeEngagementAnomalies`)

## Transparent Rule-Based Detection Logic

Each simulated creator starts at `0` risk points and accumulates points across five deterministic rules (capped at `100`):

| Rule | Condition | Points | Purpose |
| :--- | :--- | :--- | :--- |
| **1. Inorganic Follower Estimate** | `fakeFollowerPct >= 30%` / `18%–29%` / `10%–17%` | `+35` / `+20` / `+8` | Flags estimated inactive or bot-like follower concentration |
| **2. Sudden Engagement Spike** | `engagementRate / baselineEngagementRate >= 2.2×` / `1.6×–2.19×` | `+25` / `+14` | Identifies abrupt spikes relative to historical creator baseline |
| **3. Unusual 7-Day Follower Growth** | `followerGrowthPct7d >= 35%` / `20%–34%` | `+20` / `+10` | Flags rapid short-term follower surges |
| **4. Audience Metric Consistency** | `audienceConsistencyScore < 60` / `60–74` | `+15` / `+7` | Detects demographic or geographic mismatch vs. declared niche |
| **5. Comment-to-Like Pattern Outlier** | `commentLikeRatio < 1.2%` or `> 18.0%` | `+10` | Flags atypical comment-to-like ratios |

### Risk Level Thresholds

- **High Risk:** `70–100`
- **Medium Risk:** `40–69`
- **Low Risk:** `0–39`

## Simulated Flags vs. Verified Fraud

- **Anomalies Are Not Fraud Proof:** A high risk score or flagged activity only indicates a statistical/behavioral outlier on simulated metrics. Legitimate viral posts, giveaway collaborations, or creator cross-promotions can trigger similar spikes.
- **Explicit Distinction in UI:** Flagged creators and events are labeled **`Simulated Anomaly Flag — Pending Human Review (Not Verified Fraud)`**, and the page includes a prominent **`DEMO / SIMULATED DATA`** banner.

## Limitations

- **Simulated Telemetry Only:** Does not connect to the original DealSense AI backend, social-platform APIs, or production fraud pipelines.
- **Static Rules & Weights:** Production deployment should calibrate thresholds per niche, incorporate longitudinal time-series baselines, and require analyst sign-off workflows backed by server-side RBAC.
