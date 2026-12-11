/**
 * Local rule-based analytics assistant engine.
 * Reads directly from the dashboard's simulated mock datasets and computes
 * deterministic answers without external AI APIs, LLMs, or API keys.
 */

import { OVERVIEW_DATA_BY_RANGE } from '../data/mockOverviewData.js';
import {
  SELLER_CATEGORY_DISTRIBUTION,
  SELLER_KPIS_BY_RANGE,
  SELLER_LOCATION_DISTRIBUTION,
} from '../data/mockSellerData.js';
import {
  AVG_ENGAGEMENT_BY_NICHE,
  CREATOR_KPIS_BY_RANGE,
  CREATOR_NICHE_DISTRIBUTION,
  CREATORS_DIRECTORY_DATA,
} from '../data/mockCreatorData.js';
import {
  BUDGET_BY_CATEGORY,
  CAMPAIGN_COMPLETION_SUMMARY,
  CAMPAIGN_KPIS_BY_RANGE,
} from '../data/mockCampaignData.js';
import {
  MATCHING_KPIS_BY_RANGE,
  NICHE_DEMAND_VS_SUPPLY,
} from '../data/mockMatchingData.js';
import {
  SIMULATED_CREATORS_RAW,
  SUSPICIOUS_ACTIVITY_TRENDS_BY_RANGE,
} from '../data/mockFraudData.js';
import {
  evaluateAllCreators,
  computeRiskByNiche,
  computeRiskSummary,
} from './fraudDetectionUtils.js';
import {
  computeCampaignRoiSummary,
  computeRoiByCategory,
  ENRICHED_CAMPAIGN_ROI_RECORDS,
} from '../data/mockCampaignROIData.js';
import { PLATFORM_HEALTH_DATA_BY_RANGE } from '../data/mockPlatformHealthData.js';
import {
  computeAlertKpis,
  INITIAL_SIMULATED_ALERTS,
  loadAdminAlerts,
} from '../data/mockAdminAlertsData.js';
import { ASSISTANT_HISTORY_STORAGE_KEY } from './settingsStorage.js';

export const SUGGESTED_QUESTIONS = [
  'Which creator niche has the highest engagement?',
  'Which campaigns have the highest estimated ROI?',
  'How many creators are classified as high risk?',
  'Which category has the most sellers?',
  'What is the matching success rate?',
  'Summarize platform performance.',
];

export function createWelcomeMessage() {
  return {
    id: 'msg-welcome',
    role: 'assistant',
    timestamp: formatNowTime(),
    matchedTopic: 'welcome',
    answer:
      'Hello! I am the local rule-based DealSense Analytics Assistant. Ask me about simulated creator engagement, campaign ROI estimates, fraud risk flags, seller categories, matching rates, platform health, or admin alerts.',
    kpis: [],
    insights: [
      'All responses are computed locally from the dashboard mock datasets—no external LLM or API key is used.',
      'Select any suggested question above or type your own analytics question below.',
    ],
    followUps: SUGGESTED_QUESTIONS.slice(0, 3),
    dataSources: ['Local Simulated Datasets'],
  };
}

export function answerAnalyticsQuestion(rawQuery) {
  const query = String(rawQuery || '').trim();
  const q = query.toLowerCase();

  if (!q) {
    return buildUnsupportedResponse(query);
  }

  // 1. Platform Performance Summary (check before specific keywords if explicitly asking for summary/overview)
  if (
    hasAny(q, [
      'summarize platform',
      'platform performance',
      'overall performance',
      'executive summary',
      'platform summary',
      'overview',
    ])
  ) {
    return buildPlatformSummaryResponse();
  }

  // 2. Creator Niche Highest Engagement
  if (
    (q.includes('niche') && q.includes('engagement')) ||
    hasAny(q, ['highest engagement', 'best engagement', 'creator engagement'])
  ) {
    return buildHighestEngagementNicheResponse();
  }

  // 3. Campaign Estimated ROI / CPE
  if (
    hasAny(q, [
      'roi',
      'return on investment',
      'cost per engagement',
      'cpe',
      'estimated revenue',
      'highest revenue',
    ])
  ) {
    return buildCampaignRoiResponse();
  }

  // 4. Fraud & High-Risk Creators
  if (
    hasAny(q, [
      'high risk',
      'high-risk',
      'risk score',
      'fraud',
      'anomaly',
      'fake follower',
      'suspicious',
    ])
  ) {
    return buildFraudRiskResponse();
  }

  // 5. Seller Category / Most Sellers
  if (
    hasAny(q, [
      'most sellers',
      'seller category',
      'sellers',
      'seller',
      'registered sellers',
    ])
  ) {
    return buildSellerCategoryResponse();
  }

  // 6. Matching Success Rate / Demand vs Supply
  if (
    hasAny(q, [
      'matching',
      'match success',
      'match rate',
      'match score',
      'brand fit',
      'supply gap',
    ])
  ) {
    return buildMatchingRateResponse();
  }

  // 7. Platform Health & Errors
  if (
    hasAny(q, [
      'health',
      'uptime',
      'latency',
      'response time',
      'failed request',
      'api request',
      'service',
    ])
  ) {
    return buildPlatformHealthResponse();
  }

  // 8. Smart Admin Alerts
  if (
    hasAny(q, ['alert', 'unresolved', 'critical alert', 'notifications'])
  ) {
    return buildAdminAlertsResponse();
  }

  // 9. General Campaign Insights (budget / completion / active campaigns)
  if (hasAny(q, ['campaign', 'completion rate', 'campaign budget'])) {
    return buildCampaignInsightsResponse();
  }

  // 10. General Creator Count / Niches
  if (hasAny(q, ['creator', 'followers', 'niches'])) {
    return buildCreatorOverviewResponse();
  }

  return buildUnsupportedResponse(query);
}

function buildHighestEngagementNicheResponse() {
  const sortedNiches = [...AVG_ENGAGEMENT_BY_NICHE].sort(
    (a, b) => b.rate - a.rate
  );
  const topNiche = sortedNiches[0];
  const runnerUp = sortedNiches[1];
  const creatorKpis = CREATOR_KPIS_BY_RANGE['30d'].cards;
  const avgEngKpi = creatorKpis.find((c) => c.id === 'avg-engagement-rate');
  const topCreator = [...CREATORS_DIRECTORY_DATA].sort(
    (a, b) => b.engagementRate - a.engagementRate
  )[0];
  const topNicheVolume = CREATOR_NICHE_DISTRIBUTION[0];

  return {
    matchedTopic: 'creator-engagement',
    answer: `Based on the simulated Creator Analytics dataset, ${topNiche.niche} has the highest average engagement rate at ${topNiche.rate.toFixed(1)}%, followed by ${runnerUp.niche} at ${runnerUp.rate.toFixed(1)}%.`,
    kpis: [
      { label: 'Top Engagement Niche', value: `${topNiche.niche} (${topNiche.rate.toFixed(1)}%)` },
      { label: 'Runner-Up Niche', value: `${runnerUp.niche} (${runnerUp.rate.toFixed(1)}%)` },
      { label: 'Platform Avg Engagement (30D)', value: avgEngKpi?.value || '4.92%' },
      { label: 'Top Creator Engagement', value: `${topCreator.creatorName} (${topCreator.engagementRate}%)` },
    ],
    insights: [
      `${topNiche.niche} outperforms the 30-day platform average (${avgEngKpi?.value}) by ${(topNiche.rate - 4.92).toFixed(2)} percentage points.`,
      `By creator headcount, ${topNicheVolume.label} is the largest niche (${topNicheVolume.count.toLocaleString()} creators, ${topNicheVolume.share}% share), even though its engagement averages 4.6%.`,
      `${topCreator.creatorName} (${topCreator.username}) leads the creator directory at ${topCreator.engagementRate}% engagement in ${topCreator.niche}.`,
    ],
    followUps: [
      'Which campaigns have the highest estimated ROI?',
      'What is the matching success rate?',
      'How many creators are classified as high risk?',
    ],
    dataSources: ['mockCreatorData.js'],
  };
}

function buildCampaignRoiResponse() {
  const ranked = [...ENRICHED_CAMPAIGN_ROI_RECORDS]
    .filter((r) => r.estimatedRoi !== null)
    .sort((a, b) => b.estimatedRoi - a.estimatedRoi);
  const top1 = ranked[0];
  const top2 = ranked[1];
  const top3 = ranked[2];
  const summary = computeCampaignRoiSummary(ENRICHED_CAMPAIGN_ROI_RECORDS, '30d');
  const byCategory = computeRoiByCategory(ENRICHED_CAMPAIGN_ROI_RECORDS);
  const topCat = byCategory[0];

  return {
    matchedTopic: 'campaign-roi',
    answer: `In the simulated Campaign ROI dataset, "${top1.campaignName}" (${top1.campaignId}) leads with an estimated ROI of ${top1.estimatedRoi.toFixed(1)}%, followed by "${top2.campaignName}" at ${top2.estimatedRoi.toFixed(1)}% and "${top3.campaignName}" at ${top3.estimatedRoi.toFixed(1)}%. (All ROI and revenue values are simulated estimates.)`,
    kpis: [
      { label: '#1 Campaign Est. ROI', value: `${top1.estimatedRoi.toFixed(1)}% (${top1.campaignId})` },
      { label: 'Overall Avg ROI (30D Sim.)', value: `${summary.avgRoi.toFixed(1)}%` },
      { label: 'Total Est. Revenue (30D Sim.)', value: `$${summary.totalEstimatedRevenue.toLocaleString()}` },
      { label: 'Avg Cost Per Engagement', value: `$${summary.avgCpe.toFixed(2)}` },
    ],
    insights: [
      `${top1.campaignName} generated $${top1.estimatedRevenue.toLocaleString()} in simulated estimated revenue on $${top1.actualSpend.toLocaleString()} spend.`,
      `At the category level, ${topCat.category} leads with ${topCat.roiPct.toFixed(1)}% estimated ROI ($${topCat.cpe.toFixed(2)} CPE).`,
      `Total simulated spend across the tracked cohort is $${summary.totalSpend.toLocaleString()} against $${summary.totalBudget.toLocaleString()} allocated budget.`,
    ],
    followUps: [
      'Which creator niche has the highest engagement?',
      'Which category has the most sellers?',
      'Summarize platform performance.',
    ],
    dataSources: ['mockCampaignROIData.js'],
  };
}

function buildFraudRiskResponse() {
  const evaluated = evaluateAllCreators(SIMULATED_CREATORS_RAW);
  const summary = computeRiskSummary(evaluated);
  const byNiche = computeRiskByNiche(evaluated);
  const highRiskCreators = evaluated
    .filter((c) => c.riskLevel === 'High')
    .sort((a, b) => b.riskScore - a.riskScore);
  const trend30d = SUSPICIOUS_ACTIVITY_TRENDS_BY_RANGE['30d'];

  return {
    matchedTopic: 'fraud-intelligence',
    answer: `Out of ${summary.totalCreatorsAnalyzed} rule-evaluated creators in the simulated Fraud & Anomaly dataset, ${summary.highRiskCount} creators are classified as High Risk (score ≥ 70) and ${summary.mediumRiskCount} as Medium Risk. These are simulated anomaly flags for human review—not verified fraud.`,
    kpis: [
      { label: 'High-Risk Creators', value: String(summary.highRiskCount) },
      { label: 'Creators Analyzed', value: String(summary.totalCreatorsAnalyzed) },
      { label: 'Average Risk Score', value: `${summary.avgRiskScore}/100` },
      { label: 'Suspicious Activities (30D)', value: String(trend30d.totalActivities) },
    ],
    insights: [
      `Top high-risk flagged profiles: ${highRiskCreators
        .map((c) => `${c.creatorName} (${c.creatorId}: ${c.riskScore}/100)`)
        .join(', ')}.`,
      `${byNiche[0].label} currently has the highest average simulated risk score (${byNiche[0].avgScore}/100).`,
      `${summary.flaggedCampaigns} campaigns are linked to creators with unverified anomaly flags.`,
    ],
    followUps: [
      'Which creator niche has the highest engagement?',
      'Summarize platform performance.',
      'How many unresolved admin alerts exist?',
    ],
    dataSources: ['mockFraudData.js', 'fraudDetectionUtils.js'],
  };
}

function buildSellerCategoryResponse() {
  const topCat = SELLER_CATEGORY_DISTRIBUTION[0];
  const secondCat = SELLER_CATEGORY_DISTRIBUTION[1];
  const sellerKpis = SELLER_KPIS_BY_RANGE['30d'].cards;
  const topLocation = SELLER_LOCATION_DISTRIBUTION[0];

  return {
    matchedTopic: 'seller-analytics',
    answer: `In the simulated Seller Analytics dataset, ${topCat.label} has the most sellers with ${topCat.count.toLocaleString()} registered accounts (${topCat.share}% of all ${sellerKpis[0].value} sellers), followed by ${secondCat.label} with ${secondCat.count.toLocaleString()} sellers (${secondCat.share}%).`,
    kpis: [
      { label: 'Top Seller Category', value: `${topCat.label} (${topCat.count})` },
      { label: 'Total Registered Sellers', value: sellerKpis[0].value },
      { label: 'Active Sellers', value: sellerKpis[1].value },
      { label: 'Avg Campaign Budget (30D)', value: sellerKpis[3].value },
    ],
    insights: [
      `${topCat.label} grew ${topCat.badge} in seller count, while Fitness & Wellness posted the fastest category growth (${SELLER_CATEGORY_DISTRIBUTION[4].badge}).`,
      `${topLocation.label} is the largest metropolitan seller hub with ${topLocation.count} sellers (${topLocation.share}% share).`,
      `${sellerKpis[2].value} new sellers registered in the 30-day window (${sellerKpis[2].subtitle}).`,
    ],
    followUps: [
      'What is the matching success rate?',
      'Which campaigns have the highest estimated ROI?',
      'Summarize platform performance.',
    ],
    dataSources: ['mockSellerData.js'],
  };
}

function buildMatchingRateResponse() {
  const cards = MATCHING_KPIS_BY_RANGE['30d'].cards;
  const totalMatches = cards[0];
  const successfulMatches = cards[1];
  const avgMatchScore = cards[2];
  const avgBrandFit = cards[3];
  const successRate = cards[4];
  const underserved = NICHE_DEMAND_VS_SUPPLY.filter((n) => n.isUnderserved);

  return {
    matchedTopic: 'matching-insights',
    answer: `In the 30-day simulated Matching Insights dataset, the match success rate is ${successRate.value} (${successfulMatches.value} successful out of ${totalMatches.value} matches generated), with an average composite match score of ${avgMatchScore.value}/100.`,
    kpis: [
      { label: 'Match Success Rate (30D)', value: successRate.value },
      { label: 'Successful Matches (30D)', value: successfulMatches.value },
      { label: 'Avg Match Score', value: `${avgMatchScore.value}/100` },
      { label: 'Avg Brand Fit Score', value: `${avgBrandFit.value}/100` },
    ],
    insights: [
      `Match success rate improved by +${successRate.growth.toFixed(1)}% compared to the previous 30-day period.`,
      `Supply-demand monitoring identifies ${underserved.map((u) => u.niche).join(' and ')} as high-demand niches with lower creator availability.`,
      `78% of matches score in the Excellent (90–100) or Good (75–89) quality tiers.`,
    ],
    followUps: [
      'Which creator niche has the highest engagement?',
      'Which category has the most sellers?',
      'Summarize platform performance.',
    ],
    dataSources: ['mockMatchingData.js'],
  };
}

function buildPlatformSummaryResponse() {
  const overviewKpis = OVERVIEW_DATA_BY_RANGE['30d'].kpis;
  const matchingCards = MATCHING_KPIS_BY_RANGE['30d'].cards;
  const roiSummary = computeCampaignRoiSummary(ENRICHED_CAMPAIGN_ROI_RECORDS, '30d');
  const fraudSummary = computeRiskSummary(evaluateAllCreators(SIMULATED_CREATORS_RAW));
  const health24h = PLATFORM_HEALTH_DATA_BY_RANGE['24h'].kpis;
  const alertsKpis = computeAlertKpis(loadAdminAlerts(INITIAL_SIMULATED_ALERTS));

  return {
    matchedTopic: 'platform-summary',
    answer: `Across the 30-day simulated DealSense datasets, the platform tracks ${overviewKpis[0].value} sellers, ${overviewKpis[1].value} creators, ${overviewKpis[2].value} active campaigns, and ${overviewKpis[3].value} matches (${matchingCards[4].value} match success rate).`,
    kpis: [
      { label: 'Sellers / Creators', value: `${overviewKpis[0].value} / ${overviewKpis[1].value}` },
      { label: 'Active Campaigns', value: overviewKpis[2].value },
      { label: 'Match Success Rate (30D)', value: matchingCards[4].value },
      { label: 'Avg Est. ROI (Sim.)', value: `${roiSummary.avgRoi.toFixed(1)}%` },
    ],
    insights: [
      `Campaign ROI simulation shows $${roiSummary.totalEstimatedRevenue.toLocaleString()} estimated revenue on $${roiSummary.totalSpend.toLocaleString()} spend ($${roiSummary.avgCpe.toFixed(2)} CPE).`,
      `Fraud & Anomaly rules flagged ${fraudSummary.highRiskCount} high-risk profiles out of ${fraudSummary.totalCreatorsAnalyzed} analyzed (avg risk ${fraudSummary.avgRiskScore}/100).`,
      `Simulated Platform Health reports ${health24h[1].value} uptime (${health24h[2].value} avg latency), while Smart Admin Alerts has ${alertsKpis.unresolved} unresolved simulated alerts.`,
    ],
    followUps: [
      'Which creator niche has the highest engagement?',
      'Which campaigns have the highest estimated ROI?',
      'What is the simulated API uptime and response time?',
    ],
    dataSources: [
      'mockOverviewData.js',
      'mockMatchingData.js',
      'mockCampaignROIData.js',
      'mockFraudData.js',
      'mockPlatformHealthData.js',
      'mockAdminAlertsData.js',
    ],
  };
}

function buildPlatformHealthResponse() {
  const health24h = PLATFORM_HEALTH_DATA_BY_RANGE['24h'];
  const kpis = health24h.kpis;
  const elevated = health24h.services.find((s) => s.status !== 'Operational');

  return {
    matchedTopic: 'platform-health',
    answer: `In the 24-hour simulated Platform Health dataset, overall system status is "${kpis[0].value}" with ${kpis[1].value} simulated API uptime, ${kpis[2].value} average response time, and ${kpis[4].value} failed requests out of ${kpis[3].value}.`,
    kpis: [
      { label: 'Simulated Status', value: kpis[0].value },
      { label: 'API Uptime (24H Sim.)', value: kpis[1].value },
      { label: 'Avg Response Time', value: kpis[2].value },
      { label: 'Failed / Total Requests', value: `${kpis[4].value} / ${kpis[3].value}` },
    ],
    insights: [
      elevated
        ? `${elevated.name} shows "${elevated.status}" at ${elevated.avgLatency} average latency (${elevated.errorRate} error rate).`
        : 'All 5 monitored services report Operational simulated status.',
      `Database reports the lowest simulated latency (${health24h.services[2].avgLatency}) and 99.98% uptime.`,
      'These values are simulated demo telemetry and do not reflect live backend infrastructure.',
    ],
    followUps: [
      'How many unresolved admin alerts exist?',
      'Summarize platform performance.',
    ],
    dataSources: ['mockPlatformHealthData.js'],
  };
}

function buildAdminAlertsResponse() {
  const alerts = loadAdminAlerts(INITIAL_SIMULATED_ALERTS);
  const kpis = computeAlertKpis(alerts);
  const topUnresolved = alerts.find((a) => a.status === 'Unresolved');

  return {
    matchedTopic: 'smart-alerts',
    answer: `Smart Admin Alerts currently contains ${kpis.total} simulated alerts: ${kpis.unresolved} unresolved (${kpis.unread} unread), ${kpis.resolved} resolved, and ${kpis.critical} critical severity.`,
    kpis: [
      { label: 'Total Simulated Alerts', value: String(kpis.total) },
      { label: 'Critical Alerts', value: String(kpis.critical) },
      { label: 'Unresolved Alerts', value: String(kpis.unresolved) },
      { label: 'Resolved Alerts', value: String(kpis.resolved) },
    ],
    insights: [
      topUnresolved
        ? `Highest-priority unresolved simulated alert: "${topUnresolved.title}" (${topUnresolved.id}, ${topUnresolved.severity}).`
        : 'All simulated alerts are currently marked as resolved.',
      'Read and resolved statuses reflect your current browser localStorage state.',
    ],
    followUps: [
      'How many creators are classified as high risk?',
      'What is the simulated API uptime and response time?',
    ],
    dataSources: ['mockAdminAlertsData.js'],
  };
}

function buildCampaignInsightsResponse() {
  const cards = CAMPAIGN_KPIS_BY_RANGE['30d'].cards;
  const topBudget = BUDGET_BY_CATEGORY[0];

  return {
    matchedTopic: 'campaign-insights',
    answer: `In the 30-day simulated Campaign Insights dataset, there are ${cards[0].value} total campaigns (${cards[1].value} active, ${cards[2].value} completed) with ${cards[3].value} total budget and an ${CAMPAIGN_COMPLETION_SUMMARY.completionRate}% completion rate.`,
    kpis: [
      { label: 'Total Campaigns', value: cards[0].value },
      { label: 'Active / Completed', value: `${cards[1].value} / ${cards[2].value}` },
      { label: 'Total Campaign Budget', value: cards[3].value },
      { label: 'Completion Rate', value: `${CAMPAIGN_COMPLETION_SUMMARY.completionRate}%` },
    ],
    insights: [
      `${topBudget.label} accounts for the largest category budget share (${topBudget.share}%, ${topBudget.growth} growth).`,
      `Average campaign budget is ${cards[4].value} across the 30-day window.`,
    ],
    followUps: [
      'Which campaigns have the highest estimated ROI?',
      'What is the matching success rate?',
    ],
    dataSources: ['mockCampaignData.js'],
  };
}

function buildCreatorOverviewResponse() {
  const cards = CREATOR_KPIS_BY_RANGE['30d'].cards;
  const topNiche = CREATOR_NICHE_DISTRIBUTION[0];

  return {
    matchedTopic: 'creator-overview',
    answer: `The simulated Creator Analytics dataset tracks ${cards[0].value} registered creators (${cards[1].value} active), with ${cards[2].value} average followers and a ${cards[3].value} average engagement rate.`,
    kpis: [
      { label: 'Total Creators', value: cards[0].value },
      { label: 'Active Creators', value: cards[1].value },
      { label: 'Average Followers', value: cards[2].value },
      { label: 'Avg Engagement Rate', value: cards[3].value },
    ],
    insights: [
      `${topNiche.label} is the largest niche by creator count (${topNiche.count.toLocaleString()} creators, ${topNiche.share}% share).`,
      `Fitness leads all niches by average engagement rate at ${AVG_ENGAGEMENT_BY_NICHE[0].rate.toFixed(1)}%.`,
    ],
    followUps: [
      'Which creator niche has the highest engagement?',
      'How many creators are classified as high risk?',
    ],
    dataSources: ['mockCreatorData.js'],
  };
}

function buildUnsupportedResponse(query) {
  return {
    matchedTopic: 'unsupported',
    answer: query
      ? `I couldn't map "${query}" to a supported analytics rule. This is a local rule-based assistant (not a connected LLM) that only answers questions covered by the dashboard's simulated datasets.`
      : 'Please enter a question or choose one of the suggested analytics prompts.',
    kpis: [],
    insights: [
      'Supported topics: creator niche engagement, campaign ROI & CPE, fraud/high-risk creators, seller categories, matching success rates, platform health, admin alerts, and overall summaries.',
      'External predictions, live DealSense AI queries, and open-ended general knowledge are not supported.',
    ],
    followUps: SUGGESTED_QUESTIONS.slice(0, 4),
    dataSources: [],
  };
}

function hasAny(text, phrases) {
  return phrases.some((phrase) => text.includes(phrase));
}

export function formatNowTime() {
  return new Date().toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function loadAssistantHistory(storage = getBrowserStorage()) {
  const fallback = [createWelcomeMessage()];
  if (!storage) {
    return fallback;
  }

  try {
    const raw = storage.getItem(ASSISTANT_HISTORY_STORAGE_KEY);
    if (!raw) {
      return fallback;
    }
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) && parsed.length > 0 ? parsed : fallback;
  } catch {
    return fallback;
  }
}

export function saveAssistantHistory(messages, storage = getBrowserStorage()) {
  if (!storage) {
    return false;
  }

  try {
    storage.setItem(ASSISTANT_HISTORY_STORAGE_KEY, JSON.stringify(messages));
    return true;
  } catch {
    return false;
  }
}

export function clearAssistantHistory(storage = getBrowserStorage()) {
  const fresh = [createWelcomeMessage()];
  saveAssistantHistory(fresh, storage);
  return fresh;
}

function getBrowserStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null;
  } catch {
    return null;
  }
}
