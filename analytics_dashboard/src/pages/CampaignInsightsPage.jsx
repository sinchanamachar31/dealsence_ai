import { useEffect, useState } from 'react';
import { DATE_RANGES } from '../data/mockOverviewData';
import {
  AVG_BUDGET_BY_CATEGORY,
  BUDGET_BY_CATEGORY,
  BUDGET_TIER_DISTRIBUTION,
  CAMPAIGN_COMPLETION_SUMMARY,
  CAMPAIGN_KPIS_BY_RANGE,
  CAMPAIGN_PERFORMANCE_BY_NICHE,
  CAMPAIGN_STATUS_DISTRIBUTION,
  CAMPAIGNS_DIRECTORY_DATA,
  HIGHEST_ENGAGEMENT_CAMPAIGNS,
  TOP_PERFORMING_CAMPAIGNS,
} from '../data/mockCampaignData';
import StatCard from '../components/ui/StatCard';
import ChartCard from '../components/ui/ChartCard';
import DateRangeFilter from '../components/dashboard/DateRangeFilter';
import LineTrendChart from '../components/charts/LineTrendChart';
import DonutStatusChart from '../components/charts/DonutStatusChart';
import BudgetAnalyticsPanels from '../components/campaign/BudgetAnalyticsPanels';
import CampaignPerformancePanels from '../components/campaign/CampaignPerformancePanels';
import CampaignDirectoryTable from '../components/campaign/CampaignDirectoryTable';
import './CampaignInsightsPage.css';

export default function CampaignInsightsPage({ defaultDateRange = '30d' }) {
  const [dateRange, setDateRange] = useState(defaultDateRange);
  const [selectedCategory, setSelectedCategory] = useState('All');

  useEffect(() => {
    setDateRange(defaultDateRange);
  }, [defaultDateRange]);

  const activeRangeMeta =
    DATE_RANGES.find((item) => item.id === dateRange) || DATE_RANGES[1];
  const rangeData =
    CAMPAIGN_KPIS_BY_RANGE[dateRange] || CAMPAIGN_KPIS_BY_RANGE['30d'];

  const handleCategorySelect = (category) => {
    setSelectedCategory((prev) => (prev === category ? 'All' : category));
  };

  return (
    <div className="campaign-page">
      <div className="campaign-page__toolbar">
        <div className="campaign-page__intro">
          <h2 className="campaign-page__heading">Campaign Insights</h2>
          <p className="campaign-page__subheading">
            Monitor campaign creation velocity, status health, budget
            allocation, and creator engagement across DealSense.
          </p>
        </div>

        <DateRangeFilter value={dateRange} onChange={setDateRange} />
      </div>

      <section
        className="campaign-page__kpis"
        aria-label="Campaign key performance indicators"
      >
        {rangeData.cards.map((kpi) => (
          <StatCard
            key={kpi.id}
            label={kpi.label}
            value={kpi.value}
            growth={kpi.growth}
            icon={kpi.icon}
            subtitle={kpi.subtitle}
            comparisonText={activeRangeMeta.comparisonText}
            accent={kpi.accent}
          />
        ))}
      </section>

      <section
        className="campaign-page__trends-row"
        aria-label="Campaign creation trends and status breakdown"
      >
        <ChartCard
          title="Campaign Creation Trends"
          subtitle={`New campaigns launched across ${activeRangeMeta.label.toLowerCase()}`}
          action={
            <span className="campaign-page__window-pill">
              {activeRangeMeta.shortLabel} Creation Volume
            </span>
          }
        >
          <LineTrendChart
            data={rangeData.creationSeries}
            seriesLabel="Campaigns Created"
            unitLabel="campaigns"
          />
        </ChartCard>

        <ChartCard
          title="Campaign Status"
          subtitle="Active, Completed, Pending, Paused & Cancelled breakdown"
        >
          <DonutStatusChart
            items={CAMPAIGN_STATUS_DISTRIBUTION}
            totalLabel="Total Campaigns"
            ariaLabel="Campaigns by status donut chart"
          />
        </ChartCard>
      </section>

      <BudgetAnalyticsPanels
        budgetByCategory={BUDGET_BY_CATEGORY}
        budgetDistribution={BUDGET_TIER_DISTRIBUTION}
        avgBudgetByCategory={AVG_BUDGET_BY_CATEGORY}
        selectedCategory={selectedCategory}
        onSelectCategory={handleCategorySelect}
      />

      <CampaignPerformancePanels
        topPerforming={TOP_PERFORMING_CAMPAIGNS}
        highestEngagement={HIGHEST_ENGAGEMENT_CAMPAIGNS}
        completionSummary={CAMPAIGN_COMPLETION_SUMMARY}
        nichePerformance={CAMPAIGN_PERFORMANCE_BY_NICHE}
      />

      <CampaignDirectoryTable
        campaigns={CAMPAIGNS_DIRECTORY_DATA}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
      />
    </div>
  );
}
