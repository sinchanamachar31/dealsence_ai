import {
  DATE_RANGES,
  OVERVIEW_DATA_BY_RANGE,
  RECENT_ACTIVITY,
} from './mockOverviewData.js';
import {
  SELLER_CATEGORY_DISTRIBUTION,
  SELLER_KPIS_BY_RANGE,
  SELLERS_TABLE_DATA,
} from './mockSellerData.js';
import {
  CREATOR_KPIS_BY_RANGE,
  CREATOR_NICHE_DISTRIBUTION,
  CREATORS_DIRECTORY_DATA,
} from './mockCreatorData.js';
import {
  BUDGET_BY_CATEGORY,
  CAMPAIGN_KPIS_BY_RANGE,
  CAMPAIGNS_DIRECTORY_DATA,
} from './mockCampaignData.js';
import {
  MATCHING_KPIS_BY_RANGE,
  MATCHING_RECORDS_DATA,
  NICHE_DEMAND_VS_SUPPLY,
} from './mockMatchingData.js';

export const REPORT_CATEGORIES = [
  {
    id: 'platform-overview',
    title: 'Platform Overview Report',
    shortName: 'Platform Overview',
    description:
      'Executive summary of marketplace sellers, creators, active campaigns, and matching velocity.',
    icon: 'grid',
    filePrefix: 'dealsense-platform-overview',
  },
  {
    id: 'seller-analytics',
    title: 'Seller Analytics Report',
    shortName: 'Seller Analytics',
    description:
      'Seller onboarding trends, category footprint, geographic distribution, and budget commitments.',
    icon: 'store',
    filePrefix: 'dealsense-seller-analytics',
  },
  {
    id: 'creator-analytics',
    title: 'Creator Analytics Report',
    shortName: 'Creator Analytics',
    description:
      'Creator registrations, follower-tier distribution, niche engagement benchmarks, and directory.',
    icon: 'users',
    filePrefix: 'dealsense-creator-analytics',
  },
  {
    id: 'campaign-performance',
    title: 'Campaign Performance Report',
    shortName: 'Campaign Performance',
    description:
      'Campaign creation velocity, status breakdown, category budget allocation, and ROI outcomes.',
    icon: 'megaphone',
    filePrefix: 'dealsense-campaign-performance',
  },
  {
    id: 'matching-performance',
    title: 'Matching Performance Report',
    shortName: 'Matching Performance',
    description:
      'Match success rates, quality score distributions, niche supply-demand gaps, and match records.',
    icon: 'sparkles',
    filePrefix: 'dealsense-matching-performance',
  },
];

export const REPORT_FORMATS = ['CSV', 'PDF'];

export function getReportSnapshot(categoryId, dateRangeId = '30d') {
  const rangeMeta =
    DATE_RANGES.find((r) => r.id === dateRangeId) || DATE_RANGES[1];
  const category =
    REPORT_CATEGORIES.find((c) => c.id === categoryId) || REPORT_CATEGORIES[0];

  switch (category.id) {
    case 'seller-analytics': {
      const data =
        SELLER_KPIS_BY_RANGE[dateRangeId] || SELLER_KPIS_BY_RANGE['30d'];
      const topCategory = SELLER_CATEGORY_DISTRIBUTION[0];
      return {
        category,
        dateRange: rangeMeta,
        kpis: data.cards,
        chartType: 'line',
        chartTitle: `Seller Registrations (${rangeMeta.label})`,
        chartSeriesLabel: 'Seller Registrations',
        chartUnitLabel: 'sellers',
        chartData: data.growthSeries,
        insights: [
          `Total registered sellers stand at ${data.cards[0].value} with ${data.cards[2].value} new registrations (${rangeMeta.label}).`,
          `${topCategory.label} leads seller volume with ${topCategory.count.toLocaleString()} accounts (${topCategory.share}% share).`,
          `Active seller participation is ${data.cards[1].value}, maintaining strong retention across core US hubs.`,
          `Average campaign budget is ${data.cards[3].value} (${data.cards[3].growth >= 0 ? '+' : ''}${data.cards[3].growth}% ${rangeMeta.comparisonText}).`,
        ],
        csvHeaders: [
          'Date Window',
          'Seller Name',
          'Business Name',
          'Category',
          'Location',
          'Campaign Count',
          'Total Budget (USD)',
          'Account Status',
        ],
        csvRows: SELLERS_TABLE_DATA.map((row) => [
          rangeMeta.label,
          row.sellerName,
          row.businessName,
          row.category,
          row.location,
          row.campaignCount,
          row.totalBudget,
          row.status,
        ]),
      };
    }

    case 'creator-analytics': {
      const data =
        CREATOR_KPIS_BY_RANGE[dateRangeId] || CREATOR_KPIS_BY_RANGE['30d'];
      const topNiche = CREATOR_NICHE_DISTRIBUTION[0];
      return {
        category,
        dateRange: rangeMeta,
        kpis: data.cards,
        chartType: 'line',
        chartTitle: `Creator Registrations (${rangeMeta.label})`,
        chartSeriesLabel: 'Creator Registrations',
        chartUnitLabel: 'creators',
        chartData: data.growthSeries,
        insights: [
          `Platform network reached ${data.cards[0].value} registered creators with ${data.cards[1].value} active profiles.`,
          `Average engagement rate is ${data.cards[3].value} across all verticals, led by Fitness (6.2%) and Food (5.8%).`,
          `${topNiche.label} represents the largest creator niche (${topNiche.count.toLocaleString()} creators, ${topNiche.share}% share).`,
          `Average creator audience size is ${data.cards[2].value} followers (${rangeMeta.comparisonText}).`,
        ],
        csvHeaders: [
          'Date Window',
          'Creator Name',
          'Username',
          'Niche',
          'Followers',
          'Engagement Rate (%)',
          'Location',
          'Collaborations',
          'Account Status',
        ],
        csvRows: CREATORS_DIRECTORY_DATA.map((row) => [
          rangeMeta.label,
          row.creatorName,
          row.username,
          row.niche,
          row.followers,
          row.engagementRate,
          row.location,
          row.collaborationCount,
          row.status,
        ]),
      };
    }

    case 'campaign-performance': {
      const data =
        CAMPAIGN_KPIS_BY_RANGE[dateRangeId] || CAMPAIGN_KPIS_BY_RANGE['30d'];
      const topBudgetCat = BUDGET_BY_CATEGORY[0];
      return {
        category,
        dateRange: rangeMeta,
        kpis: data.cards,
        chartType: 'line',
        chartTitle: `Campaign Creation Trend (${rangeMeta.label})`,
        chartSeriesLabel: 'Campaigns Created',
        chartUnitLabel: 'campaigns',
        chartData: data.creationSeries,
        insights: [
          `${data.cards[0].value} total campaigns tracked with ${data.cards[1].value} currently active and ${data.cards[2].value} completed.`,
          `Committed platform campaign budget totals ${data.cards[3].value}, averaging ${data.cards[4].value} per campaign.`,
          `${topBudgetCat.label} commands the highest category spend (${topBudgetCat.share}% of total budget, ${topBudgetCat.growth} growth).`,
          `Overall campaign completion rate stands at 88.6% with 91.4% on-time milestone delivery.`,
        ],
        csvHeaders: [
          'Date Window',
          'Campaign Name',
          'Seller / Business',
          'Category',
          'Budget (USD)',
          'Creators',
          'Engagement Rate (%)',
          'Start Date',
          'Status',
        ],
        csvRows: CAMPAIGNS_DIRECTORY_DATA.map((row) => [
          rangeMeta.label,
          row.campaignName,
          row.sellerName,
          row.category,
          row.budget,
          row.creatorCount,
          row.engagementRate,
          row.startDate,
          row.status,
        ]),
      };
    }

    case 'matching-performance': {
      const data =
        MATCHING_KPIS_BY_RANGE[dateRangeId] || MATCHING_KPIS_BY_RANGE['30d'];
      const gapNiches = NICHE_DEMAND_VS_SUPPLY.filter(
        (item) => item.isUnderserved
      )
        .map((item) => item.niche)
        .join(' and ');
      return {
        category,
        dateRange: rangeMeta,
        kpis: data.cards,
        chartType: 'multiLine',
        chartTitle: `Matching Volume & Outcomes (${rangeMeta.label})`,
        chartData: data.trendSeries,
        insights: [
          `Generated ${data.cards[0].value} matches with ${data.cards[1].value} successful pairings (${data.cards[4].value} success rate).`,
          `Average composite match score is ${data.cards[2].value}/100, anchored by a ${data.cards[3].value} brand fit score.`,
          `78% of all generated matches scored in the Excellent (90+) or Good (75–89) quality tiers.`,
          `Supply-demand monitoring flags ${gapNiches} as high-demand niches with constrained creator availability.`,
        ],
        csvHeaders: [
          'Date Window',
          'Seller / Business',
          'Product Category',
          'Creator Name',
          'Creator Niche',
          'Match Score',
          'Engagement Score',
          'Audience Score',
          'Brand Fit Score',
          'Match Status',
        ],
        csvRows: MATCHING_RECORDS_DATA.map((row) => [
          rangeMeta.label,
          row.sellerName,
          row.productCategory,
          row.creatorName,
          row.creatorNiche,
          row.matchScore,
          row.engagementScore,
          row.audienceScore,
          row.brandFitScore,
          row.status,
        ]),
      };
    }

    case 'platform-overview':
    default: {
      const data =
        OVERVIEW_DATA_BY_RANGE[dateRangeId] || OVERVIEW_DATA_BY_RANGE['30d'];
      return {
        category,
        dateRange: rangeMeta,
        kpis: data.kpis,
        chartType: 'line',
        chartTitle: `Platform Match Velocity (${rangeMeta.label})`,
        chartSeriesLabel: 'Matches Completed',
        chartUnitLabel: 'matches',
        chartData: data.trendSeries.map((pt) => ({
          label: pt.label,
          value: pt.matches,
        })),
        insights: [
          `Marketplace network includes ${data.kpis[0].value} sellers and ${data.kpis[1].value} creators (${rangeMeta.label}).`,
          `${data.kpis[2].value} active campaigns are live while ${data.kpis[3].value} total matches were completed.`,
          `Tech & SaaS (${data.matchBreakdown[0].share}%) and Beauty & Lifestyle (${data.matchBreakdown[1].share}%) lead vertical match share.`,
          `${RECENT_ACTIVITY.length} notable platform operational events logged in the latest activity window.`,
        ],
        csvHeaders: [
          'Date Window',
          'Section',
          'Metric / Event',
          'Value / Detail',
          'Growth / Actor',
          'Context / Status',
        ],
        csvRows: [
          ...data.kpis.map((kpi) => [
            rangeMeta.label,
            'KPI Summary',
            kpi.label,
            kpi.value,
            `${kpi.growth >= 0 ? '+' : ''}${kpi.growth}%`,
            kpi.subtitle,
          ]),
          ...data.matchBreakdown.map((item) => [
            rangeMeta.label,
            'Vertical Share',
            item.label,
            item.count,
            item.growth,
            `${item.share}% share`,
          ]),
          ...RECENT_ACTIVITY.map((act) => [
            rangeMeta.label,
            'Platform Activity',
            act.title,
            act.detail,
            act.actor,
            `${act.status} (${act.timestamp})`,
          ]),
        ],
      };
    }
  }
}

export const INITIAL_REPORT_HISTORY = [
  {
    id: 'rep-101',
    reportName: 'Executive Platform Summary — 30D',
    categoryId: 'platform-overview',
    categoryLabel: 'Platform Overview Report',
    dateRangeId: '30d',
    generatedDate: '2026-12-09',
    format: 'PDF',
    status: 'Completed',
  },
  {
    id: 'rep-102',
    reportName: 'Q4 Seller Onboarding & Budget Export',
    categoryId: 'seller-analytics',
    categoryLabel: 'Seller Analytics Report',
    dateRangeId: '90d',
    generatedDate: '2026-12-08',
    format: 'CSV',
    status: 'Completed',
  },
  {
    id: 'rep-103',
    reportName: 'Creator Niche & Engagement Audit',
    categoryId: 'creator-analytics',
    categoryLabel: 'Creator Analytics Report',
    dateRangeId: '30d',
    generatedDate: '2026-12-06',
    format: 'CSV',
    status: 'Completed',
  },
  {
    id: 'rep-104',
    reportName: 'Holiday Campaign Performance Brief',
    categoryId: 'campaign-performance',
    categoryLabel: 'Campaign Performance Report',
    dateRangeId: '90d',
    generatedDate: '2026-12-04',
    format: 'PDF',
    status: 'Completed',
  },
  {
    id: 'rep-105',
    reportName: 'Matching Quality & Supply-Gap Report',
    categoryId: 'matching-performance',
    categoryLabel: 'Matching Performance Report',
    dateRangeId: '30d',
    generatedDate: '2026-12-02',
    format: 'PDF',
    status: 'Completed',
  },
  {
    id: 'rep-106',
    reportName: 'Annual Matching Outcomes Ledger',
    categoryId: 'matching-performance',
    categoryLabel: 'Matching Performance Report',
    dateRangeId: 'ytd',
    generatedDate: '2026-11-28',
    format: 'CSV',
    status: 'Completed',
  },
  {
    id: 'rep-107',
    reportName: 'November Seller Directory Snapshot',
    categoryId: 'seller-analytics',
    categoryLabel: 'Seller Analytics Report',
    dateRangeId: '30d',
    generatedDate: '2026-11-25',
    format: 'CSV',
    status: 'Completed',
  },
];
