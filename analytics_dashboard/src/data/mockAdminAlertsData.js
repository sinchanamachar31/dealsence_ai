/**
 * Simulated Smart Admin Alerts dataset and localStorage state helpers.
 * DEMO / SIMULATED DATA ONLY — Alerts are synthetic examples for admin
 * workflow testing and do not represent actual platform incidents.
 */

import { ADMIN_ALERTS_STORAGE_KEY } from '../utils/settingsStorage.js';

export const ALERT_CATEGORIES = [
  'Seller Activity',
  'Creator Activity',
  'Campaign Performance',
  'Matching Performance',
  'Fraud & Anomaly',
  'Platform Health',
];

export const ALERT_SEVERITIES = ['Critical', 'High', 'Medium', 'Low'];

export const SEVERITY_WEIGHT = {
  Critical: 4,
  High: 3,
  Medium: 2,
  Low: 1,
};

export const INITIAL_SIMULATED_ALERTS = [
  {
    id: 'ALT-901',
    title: 'Sudden creator engagement spike flagged for review',
    category: 'Fraud & Anomaly',
    severity: 'Critical',
    createdAt: '2026-12-09 23:40',
    status: 'Unresolved',
    isRead: false,
    relatedEntity: 'Devon Mercer (CR-1042)',
    description:
      'Simulated engagement rate jumped to 11.4% (2.65× historical baseline) alongside 36% estimated inorganic followers.',
    reason:
      'Rule engine triggered threshold ≥ 2.2× baseline engagement and ≥ 30% estimated inorganic follower share.',
    suggestedAction:
      'Review recent campaign posts manually and verify audience authenticity before approving next payout.',
  },
  {
    id: 'ALT-902',
    title: 'Simulated API gateway timeout increase on ranking endpoint',
    category: 'Platform Health',
    severity: 'Critical',
    createdAt: '2026-12-09 22:55',
    status: 'Unresolved',
    isRead: false,
    relatedEntity: 'AI Recommendation Engine (/api/v1/recommendations/rank)',
    description:
      'Simulated 504 Gateway Timeout count reached 11 occurrences within 24 hours during peak batch scoring.',
    reason:
      'Average simulated response time rose to 264 ms (exceeding the 220 ms warning threshold).',
    suggestedAction:
      'Inspect simulated batch queue concurrency and verify fallback timeout configuration.',
  },
  {
    id: 'ALT-903',
    title: 'High-demand niche creator supply gap widening in Finance',
    category: 'Matching Performance',
    severity: 'High',
    createdAt: '2026-12-09 20:15',
    status: 'Unresolved',
    isRead: false,
    relatedEntity: 'Finance Niche Pool (Demand 92 vs Supply 44)',
    description:
      'Seller campaign briefs targeting Finance creators outpace verified creator availability by 48 index points.',
    reason:
      'Matching demand-supply gap monitor crossed the 40-point imbalance threshold.',
    suggestedAction:
      'Prioritize creator onboarding outreach in Finance & FinTech verticals or broaden tier matching.',
  },
  {
    id: 'ALT-904',
    title: 'Campaign budget pacing reached 90% ahead of schedule',
    category: 'Campaign Performance',
    severity: 'High',
    createdAt: '2026-12-09 18:30',
    status: 'Unresolved',
    isRead: true,
    relatedEntity: 'Kanso Minimalist Living Tour (CMP-309)',
    description:
      'Simulated campaign spend reached 90% of its $12,800 budget with 11 days remaining in the campaign window.',
    reason:
      'Budget pacing rate exceeded 1.35× planned daily burn threshold.',
    suggestedAction:
      'Notify Kanso Home Studio seller contact to confirm budget top-up or pause non-essential deliverables.',
  },
  {
    id: 'ALT-905',
    title: 'Enterprise seller verification queue aging past 24 hours',
    category: 'Seller Activity',
    severity: 'Medium',
    createdAt: '2026-12-09 15:10',
    status: 'Unresolved',
    isRead: false,
    relatedEntity: 'VoltPulse Audio (SEL-107)',
    description:
      'Newly registered seller storefront has remained in Pending Review status for more than 24 hours.',
    reason:
      'Onboarding SLA monitor detected pending payout & catalog verification exceeding 24h target.',
    suggestedAction:
      'Complete KYB and storefront catalog verification in Seller Operations.',
  },
  {
    id: 'ALT-906',
    title: 'Creator tier milestone reached with 99% on-time delivery',
    category: 'Creator Activity',
    severity: 'Low',
    createdAt: '2026-12-09 11:45',
    status: 'Resolved',
    isRead: true,
    relatedEntity: 'Maya Lin (@mayalintech)',
    description:
      'Creator completed 24 collaborations in Technology with a 6.4% average engagement rate.',
    reason:
      'Automated milestone check detected eligibility for Top 5% Verified Partner badge.',
    suggestedAction:
      'No remediation needed; optionally feature creator in upcoming seller match recommendations.',
  },
  {
    id: 'ALT-907',
    title: 'Campaign ROI fell below break-even threshold (-16.0%)',
    category: 'Campaign Performance',
    severity: 'High',
    createdAt: '2026-12-08 19:20',
    status: 'Unresolved',
    isRead: true,
    relatedEntity: 'Velvet & Oak Flash Capsule (ROI-510)',
    description:
      'Simulated estimated revenue ($7,476) is trailing actual simulated spend ($8,900) with 94 conversions.',
    reason:
      'Estimated ROI formula yielded -16.0%, triggering the negative-ROI review rule (< 0%).',
    suggestedAction:
      'Review creator-product fit and pause underperforming ad creatives.',
  },
  {
    id: 'ALT-908',
    title: 'Unusual 7-day follower surge (+38%) flagged on Beauty profile',
    category: 'Fraud & Anomaly',
    severity: 'High',
    createdAt: '2026-12-08 14:05',
    status: 'Unresolved',
    isRead: false,
    relatedEntity: 'Kira Solis (CR-1089)',
    description:
      'Simulated creator profile gained +38% followers in 7 days alongside a low comment-to-like ratio (0.9%).',
    reason:
      'Triggered both 7-day follower surge (≥ 35%) and atypical comment-to-like ratio (< 1.2%) rules.',
    suggestedAction:
      'Hold automated match prioritization until manual analyst verification is completed.',
  },
  {
    id: 'ALT-909',
    title: 'Match acceptance rate dipped in Fashion & Apparel',
    category: 'Matching Performance',
    severity: 'Medium',
    createdAt: '2026-12-07 16:50',
    status: 'Resolved',
    isRead: true,
    relatedEntity: 'Fashion & Apparel Category (80% win rate)',
    description:
      'Simulated acceptance rate in Fashion & Apparel trailed the 86.5% platform average by 6.5 points.',
    reason:
      'Category match success monitor detected 3 consecutive days below 82% threshold.',
    suggestedAction:
      'Recalibrate brief budget-to-follower-tier weights for Fashion recommendations.',
  },
  {
    id: 'ALT-910',
    title: 'Simulated database read-replica failover drill completed',
    category: 'Platform Health',
    severity: 'Low',
    createdAt: '2026-12-06 09:30',
    status: 'Resolved',
    isRead: true,
    relatedEntity: 'Primary Relational Store (Database)',
    description:
      'Scheduled simulated failover drill completed in 42 seconds with zero data loss.',
    reason:
      'Routine simulated resilience check logged an informational lifecycle event.',
    suggestedAction:
      'Archive simulated drill log for quarterly reliability review.',
  },
];

export const ALERT_TREND_SERIES = [
  { label: 'Dec 3', value: 4 },
  { label: 'Dec 4', value: 6 },
  { label: 'Dec 5', value: 5 },
  { label: 'Dec 6', value: 7 },
  { label: 'Dec 7', value: 8 },
  { label: 'Dec 8', value: 6 },
  { label: 'Dec 9', value: 9 },
];

export function loadAdminAlerts(
  fallbackAlerts = INITIAL_SIMULATED_ALERTS,
  storage = getBrowserStorage()
) {
  if (!storage) {
    return fallbackAlerts.map((a) => ({ ...a }));
  }

  try {
    const raw = storage.getItem(ADMIN_ALERTS_STORAGE_KEY);
    if (!raw) {
      return fallbackAlerts.map((a) => ({ ...a }));
    }
    const overrides = JSON.parse(raw);
    return fallbackAlerts.map((alert) => {
      const saved = overrides?.[alert.id];
      if (!saved) {
        return { ...alert };
      }
      return {
        ...alert,
        status: saved.status === 'Resolved' ? 'Resolved' : 'Unresolved',
        isRead: typeof saved.isRead === 'boolean' ? saved.isRead : alert.isRead,
      };
    });
  } catch {
    return fallbackAlerts.map((a) => ({ ...a }));
  }
}

export function saveAdminAlertsState(alerts, storage = getBrowserStorage()) {
  if (!storage) {
    return false;
  }

  try {
    const map = {};
    alerts.forEach((alert) => {
      map[alert.id] = {
        status: alert.status,
        isRead: alert.isRead,
      };
    });
    storage.setItem(ADMIN_ALERTS_STORAGE_KEY, JSON.stringify(map));
    return true;
  } catch {
    return false;
  }
}

export function computeAlertKpis(alerts) {
  const total = alerts.length;
  const critical = alerts.filter((a) => a.severity === 'Critical').length;
  const unresolved = alerts.filter((a) => a.status === 'Unresolved').length;
  const resolved = alerts.filter((a) => a.status === 'Resolved').length;
  const unread = alerts.filter((a) => !a.isRead).length;

  return { total, critical, unresolved, resolved, unread };
}

export function computeSeverityDistribution(alerts) {
  const counts = { Critical: 0, High: 0, Medium: 0, Low: 0 };
  alerts.forEach((a) => {
    counts[a.severity] = (counts[a.severity] || 0) + 1;
  });

  return [
    { label: 'Critical', count: counts.Critical, color: '#dc2626' },
    { label: 'High', count: counts.High, color: '#d97706' },
    { label: 'Medium', count: counts.Medium, color: '#2563eb' },
    { label: 'Low', count: counts.Low, color: '#059669' },
  ];
}

function getBrowserStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null;
  } catch {
    return null;
  }
}
