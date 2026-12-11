import { useEffect, useState } from 'react';
import {
  DATE_RANGES,
  OVERVIEW_DATA_BY_RANGE,
  RECENT_ACTIVITY,
} from '../data/mockOverviewData';
import StatCard from '../components/ui/StatCard';
import ChartCard from '../components/ui/ChartCard';
import DateRangeFilter from '../components/dashboard/DateRangeFilter';
import MatchTrendChart from '../components/charts/MatchTrendChart';
import CategoryBreakdownChart from '../components/charts/CategoryBreakdownChart';
import ActivityFeed from '../components/dashboard/ActivityFeed';
import './OverviewPage.css';

export default function OverviewPage({ searchQuery, defaultDateRange = '30d' }) {
  const [dateRange, setDateRange] = useState(defaultDateRange);

  useEffect(() => {
    setDateRange(defaultDateRange);
  }, [defaultDateRange]);

  const activeRangeMeta =
    DATE_RANGES.find((item) => item.id === dateRange) || DATE_RANGES[1];
  const dataset =
    OVERVIEW_DATA_BY_RANGE[dateRange] || OVERVIEW_DATA_BY_RANGE['30d'];

  return (
    <div className="overview-page">
      <div className="overview-page__toolbar">
        <div className="overview-page__intro">
          <h2 className="overview-page__heading">Platform Overview</h2>
          <p className="overview-page__subheading">
            Marketplace growth, matching velocity, and campaign health across
            DealSense.
          </p>
        </div>

        <DateRangeFilter value={dateRange} onChange={setDateRange} />
      </div>

      <section
        className="overview-page__kpis"
        aria-label="Key performance metrics"
      >
        {dataset.kpis.map((kpi) => (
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
        className="overview-page__charts"
        aria-label="Platform analytics charts"
      >
        <ChartCard
          title="Matching Velocity & Campaign Activity"
          subtitle={`Trend across ${activeRangeMeta.label.toLowerCase()}`}
          action={
            <span className="overview-page__pill">
              {activeRangeMeta.shortLabel} Window
            </span>
          }
        >
          <MatchTrendChart data={dataset.trendSeries} />
        </ChartCard>

        <ChartCard
          title="Matches by Vertical"
          subtitle="Distribution & period growth by category"
        >
          <CategoryBreakdownChart items={dataset.matchBreakdown} />
        </ChartCard>
      </section>

      <ChartCard
        title="Recent Platform Activity"
        subtitle="Latest seller onboarding, creator milestones, campaigns, and matches"
      >
        <ActivityFeed activities={RECENT_ACTIVITY} searchQuery={searchQuery} />
      </ChartCard>
    </div>
  );
}
