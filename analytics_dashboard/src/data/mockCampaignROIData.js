/**
 * Simulated Campaign ROI Analytics dataset & calculation helpers.
 * DEMO / SIMULATED DATA ONLY — Estimated revenue and ROI figures are
 * simulated estimates and do not represent actual financial performance.
 */

export const ROI_CATEGORIES = [
  'Tech & Electronics',
  'Beauty & Skincare',
  'Fitness & Wellness',
  'Home & Living',
  'Fashion & Apparel',
  'Food & Beverage',
];

export const ROI_STATUSES = ['Active', 'Completed', 'Pending', 'Paused'];

export const ROI_RANGE_OPTIONS = [
  { id: 'all', label: 'All ROI Ranges' },
  { id: 'high', label: 'High (≥ 150%)' },
  { id: 'positive', label: 'Positive (50%–149%)' },
  { id: 'moderate', label: 'Moderate (0%–49%)' },
  { id: 'negative', label: 'Negative (< 0%)' },
  { id: 'na', label: 'Zero Spend (N/A)' },
];

/**
 * ROI (%) = ((Estimated Revenue - Actual Spend) / Actual Spend) * 100
 * Returns null when Actual Spend <= 0 to prevent division by zero.
 */
export function calculateRoiPercent(estimatedRevenue, actualSpend) {
  if (!Number.isFinite(actualSpend) || actualSpend <= 0) {
    return null;
  }
  return Number((((estimatedRevenue - actualSpend) / actualSpend) * 100).toFixed(1));
}

/**
 * CPE = Actual Spend / Engagements
 * Returns null when Engagements <= 0 to prevent division by zero.
 */
export function calculateCpe(actualSpend, engagements) {
  if (!Number.isFinite(engagements) || engagements <= 0) {
    return null;
  }
  if (!Number.isFinite(actualSpend) || actualSpend < 0) {
    return null;
  }
  return Number((actualSpend / engagements).toFixed(2));
}

export function matchesRoiRange(roiPct, rangeId) {
  if (rangeId === 'all') {
    return true;
  }
  if (roiPct === null) {
    return rangeId === 'na';
  }
  switch (rangeId) {
    case 'high':
      return roiPct >= 150;
    case 'positive':
      return roiPct >= 50 && roiPct < 150;
    case 'moderate':
      return roiPct >= 0 && roiPct < 50;
    case 'negative':
      return roiPct < 0;
    case 'na':
      return false;
    default:
      return true;
  }
}

export const RAW_CAMPAIGN_ROI_RECORDS = [
  {
    campaignId: 'ROI-501',
    campaignName: 'NovaGear Holiday Audio Drop',
    seller: 'NovaGear Audio',
    category: 'Tech & Electronics',
    budget: 38000,
    actualSpend: 34200,
    estimatedRevenue: 112860,
    engagements: 142500,
    conversions: 1840,
    status: 'Active',
    startDate: '2026-11-18',
  },
  {
    campaignId: 'ROI-502',
    campaignName: 'Lumina Winter Glow Bundle',
    seller: 'Lumina Skincare Co.',
    category: 'Beauty & Skincare',
    budget: 32500,
    actualSpend: 29800,
    estimatedRevenue: 92380,
    engagements: 165500,
    conversions: 2110,
    status: 'Active',
    startDate: '2026-11-24',
  },
  {
    campaignId: 'ROI-503',
    campaignName: 'PulseFit New Year Prep',
    seller: 'PulseFit Nutrition',
    category: 'Fitness & Wellness',
    budget: 24000,
    actualSpend: 21400,
    estimatedRevenue: 62060,
    engagements: 118900,
    conversions: 1390,
    status: 'Active',
    startDate: '2026-12-01',
  },
  {
    campaignId: 'ROI-504',
    campaignName: 'PeakForm Desk Upgrade Series',
    seller: 'PeakForm Ergonomics',
    category: 'Home & Living',
    budget: 21500,
    actualSpend: 20800,
    estimatedRevenue: 54080,
    engagements: 74200,
    conversions: 615,
    status: 'Completed',
    startDate: '2026-10-14',
  },
  {
    campaignId: 'ROI-505',
    campaignName: 'Solace Craft Espresso Reels',
    seller: 'Solace Roasters',
    category: 'Food & Beverage',
    budget: 14200,
    actualSpend: 13600,
    estimatedRevenue: 31280,
    engagements: 91000,
    conversions: 1120,
    status: 'Completed',
    startDate: '2026-10-22',
  },
  {
    campaignId: 'ROI-506',
    campaignName: 'Sora Clean Serum Launch',
    seller: 'Sora Botanicals',
    category: 'Beauty & Skincare',
    budget: 19800,
    actualSpend: 18500,
    estimatedRevenue: 48100,
    engagements: 88400,
    conversions: 960,
    status: 'Completed',
    startDate: '2026-09-29',
  },
  {
    campaignId: 'ROI-507',
    campaignName: 'Atelier Autumn Outerwear',
    seller: 'Atelier Thread',
    category: 'Fashion & Apparel',
    budget: 27400,
    actualSpend: 24100,
    estimatedRevenue: 43380,
    engagements: 68800,
    conversions: 540,
    status: 'Active',
    startDate: '2026-11-05',
  },
  {
    campaignId: 'ROI-508',
    campaignName: 'TrailGrid Backcountry Kit',
    seller: 'TrailGrid Gear',
    category: 'Fitness & Wellness',
    budget: 15400,
    actualSpend: 14900,
    estimatedRevenue: 28310,
    engagements: 53200,
    conversions: 412,
    status: 'Completed',
    startDate: '2026-10-03',
  },
  {
    campaignId: 'ROI-509',
    campaignName: 'Kanso Minimalist Living Tour',
    seller: 'Kanso Home Studio',
    category: 'Home & Living',
    budget: 12800,
    actualSpend: 11200,
    estimatedRevenue: 14560,
    engagements: 31000,
    conversions: 195,
    status: 'Paused',
    startDate: '2026-11-10',
  },
  {
    campaignId: 'ROI-510',
    campaignName: 'Velvet & Oak Flash Capsule',
    seller: 'Velvet & Oak',
    category: 'Fashion & Apparel',
    budget: 9500,
    actualSpend: 8900,
    estimatedRevenue: 7476,
    engagements: 19200,
    conversions: 94,
    status: 'Paused',
    startDate: '2026-09-15',
  },
  {
    campaignId: 'ROI-511',
    campaignName: 'CircuitCraft Smart Hub Unboxing',
    seller: 'CircuitCraft Labs',
    category: 'Tech & Electronics',
    budget: 16500,
    actualSpend: 0,
    estimatedRevenue: 0,
    engagements: 0,
    conversions: 0,
    status: 'Pending',
    startDate: '2026-12-09',
  },
];

export const ENRICHED_CAMPAIGN_ROI_RECORDS = RAW_CAMPAIGN_ROI_RECORDS.map(
  (record) => ({
    ...record,
    estimatedRoi: calculateRoiPercent(
      record.estimatedRevenue,
      record.actualSpend
    ),
    cpe: calculateCpe(record.actualSpend, record.engagements),
  })
);

export const ROI_TREND_SERIES_BY_RANGE = {
  '7d': {
    kpiMultiplier: 0.28,
    roiShift: 4.2,
    series: [
      { label: 'Mon', value: 148 },
      { label: 'Tue', value: 154 },
      { label: 'Wed', value: 162 },
      { label: 'Thu', value: 159 },
      { label: 'Fri', value: 171 },
      { label: 'Sat', value: 168 },
      { label: 'Sun', value: 174 },
    ],
  },
  '30d': {
    kpiMultiplier: 1,
    roiShift: 0,
    series: [
      { label: 'Wk 1', value: 142 },
      { label: 'Wk 2', value: 156 },
      { label: 'Wk 3', value: 164 },
      { label: 'Wk 4', value: 172 },
    ],
  },
  '90d': {
    kpiMultiplier: 2.6,
    roiShift: -6.5,
    series: [
      { label: 'Oct 1', value: 132 },
      { label: 'Oct 15', value: 141 },
      { label: 'Nov 1', value: 149 },
      { label: 'Nov 15', value: 158 },
      { label: 'Dec 1', value: 166 },
      { label: 'Dec 9', value: 172 },
    ],
  },
  ytd: {
    kpiMultiplier: 7.4,
    roiShift: -9.8,
    series: [
      { label: 'Q1', value: 118 },
      { label: 'Q2', value: 134 },
      { label: 'Q3', value: 149 },
      { label: 'Q4', value: 166 },
    ],
  },
};

export function computeCampaignRoiSummary(records, rangeId = '30d') {
  const bucket =
    ROI_TREND_SERIES_BY_RANGE[rangeId] || ROI_TREND_SERIES_BY_RANGE['30d'];
  const mult = bucket.kpiMultiplier;

  const baseBudget = records.reduce((s, r) => s + r.budget, 0);
  const baseSpend = records.reduce((s, r) => s + r.actualSpend, 0);
  const baseRevenue = records.reduce((s, r) => s + r.estimatedRevenue, 0);
  const baseEngagements = records.reduce((s, r) => s + r.engagements, 0);

  const totalBudget = Math.round(baseBudget * mult);
  const totalSpend = Math.round(baseSpend * mult);
  const totalEstimatedRevenue = Math.round(baseRevenue * mult);
  const totalEngagements = Math.round(baseEngagements * mult);

  const baseOverallRoi = calculateRoiPercent(baseRevenue, baseSpend);
  const avgRoi =
    baseOverallRoi !== null
      ? Number((baseOverallRoi + bucket.roiShift).toFixed(1))
      : null;

  const avgCpe = calculateCpe(totalSpend, totalEngagements);

  return {
    totalBudget,
    totalSpend,
    totalEstimatedRevenue,
    avgRoi,
    avgCpe,
    trendSeries: bucket.series,
  };
}

export function computeRoiByCategory(records) {
  const grouped = {};
  records.forEach((r) => {
    if (!grouped[r.category]) {
      grouped[r.category] = {
        category: r.category,
        budget: 0,
        spend: 0,
        revenue: 0,
        engagements: 0,
        count: 0,
      };
    }
    grouped[r.category].budget += r.budget;
    grouped[r.category].spend += r.actualSpend;
    grouped[r.category].revenue += r.estimatedRevenue;
    grouped[r.category].engagements += r.engagements;
    grouped[r.category].count += 1;
  });

  return Object.values(grouped)
    .map((g) => ({
      category: g.category,
      budget: g.budget,
      actualSpend: g.spend,
      estimatedRevenue: g.revenue,
      roiPct: calculateRoiPercent(g.revenue, g.spend),
      cpe: calculateCpe(g.spend, g.engagements),
      campaignCount: g.count,
    }))
    .sort((a, b) => (b.roiPct ?? -999) - (a.roiPct ?? -999));
}
