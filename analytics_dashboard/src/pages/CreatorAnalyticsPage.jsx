import { useEffect, useState } from 'react';
import { DATE_RANGES } from '../data/mockOverviewData';
import {
  AVG_ENGAGEMENT_BY_NICHE,
  CREATOR_KPIS_BY_RANGE,
  CREATOR_LOCATION_DISTRIBUTION,
  CREATOR_NICHE_DISTRIBUTION,
  CREATOR_STATUS_DISTRIBUTION,
  CREATOR_TIER_DISTRIBUTION,
  CREATORS_DIRECTORY_DATA,
  MOST_ACTIVE_CREATORS,
  TOP_CREATORS_BY_ENGAGEMENT,
  TOP_CREATORS_BY_FOLLOWERS,
} from '../data/mockCreatorData';
import StatCard from '../components/ui/StatCard';
import ChartCard from '../components/ui/ChartCard';
import DateRangeFilter from '../components/dashboard/DateRangeFilter';
import LineTrendChart from '../components/charts/LineTrendChart';
import BreakdownBarList from '../components/charts/BreakdownBarList';
import DonutStatusChart from '../components/charts/DonutStatusChart';
import CreatorPerformancePanels from '../components/creator/CreatorPerformancePanels';
import CreatorDirectoryTable from '../components/creator/CreatorDirectoryTable';
import './CreatorAnalyticsPage.css';

export default function CreatorAnalyticsPage({ defaultDateRange = '30d' }) {
  const [dateRange, setDateRange] = useState(defaultDateRange);
  const [selectedNiche, setSelectedNiche] = useState('All');
  const [selectedTier, setSelectedTier] = useState('All');

  useEffect(() => {
    setDateRange(defaultDateRange);
  }, [defaultDateRange]);

  const activeRangeMeta =
    DATE_RANGES.find((item) => item.id === dateRange) || DATE_RANGES[1];
  const rangeData =
    CREATOR_KPIS_BY_RANGE[dateRange] || CREATOR_KPIS_BY_RANGE['30d'];

  const handleNicheSelect = (niche) => {
    setSelectedNiche((prev) => (prev === niche ? 'All' : niche));
  };

  const handleTierSelect = (tier) => {
    setSelectedTier((prev) => (prev === tier ? 'All' : tier));
  };

  return (
    <div className="creator-page">
      <div className="creator-page__toolbar">
        <div className="creator-page__intro">
          <h2 className="creator-page__heading">Creator Analytics</h2>
          <p className="creator-page__subheading">
            Track creator onboarding, audience reach, niche engagement, and
            collaboration performance across DealSense.
          </p>
        </div>

        <DateRangeFilter value={dateRange} onChange={setDateRange} />
      </div>

      <section
        className="creator-page__kpis"
        aria-label="Creator key performance indicators"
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

      <ChartCard
        title="Creator Growth"
        subtitle={`New creator registrations across ${activeRangeMeta.label.toLowerCase()}`}
        action={
          <span className="creator-page__window-pill">
            {activeRangeMeta.shortLabel} Registration Trend
          </span>
        }
      >
        <LineTrendChart
          data={rangeData.growthSeries}
          seriesLabel="Creator Registrations"
          unitLabel="registrations"
        />
      </ChartCard>

      <section
        className="creator-page__distribution"
        aria-label="Creator distribution breakdowns"
      >
        <ChartCard
          title="Creators by Niche"
          subtitle="Click a niche to filter the creator directory"
          action={
            selectedNiche !== 'All' ? (
              <button
                type="button"
                className="creator-page__clear-chip"
                onClick={() => setSelectedNiche('All')}
              >
                {selectedNiche} &times;
              </button>
            ) : null
          }
        >
          <BreakdownBarList
            items={CREATOR_NICHE_DISTRIBUTION}
            tone="blue"
            onSelect={handleNicheSelect}
            activeLabel={selectedNiche !== 'All' ? selectedNiche : null}
          />
        </ChartCard>

        <ChartCard
          title="Creators by Follower Tier"
          subtitle="Click a tier to filter the creator directory"
          action={
            selectedTier !== 'All' ? (
              <button
                type="button"
                className="creator-page__clear-chip"
                onClick={() => setSelectedTier('All')}
              >
                {selectedTier} &times;
              </button>
            ) : null
          }
        >
          <BreakdownBarList
            items={CREATOR_TIER_DISTRIBUTION}
            tone="navy"
            onSelect={handleTierSelect}
            activeLabel={selectedTier !== 'All' ? selectedTier : null}
          />
        </ChartCard>

        <ChartCard
          title="Creators by Location"
          subtitle="Top metropolitan creator hubs"
        >
          <BreakdownBarList items={CREATOR_LOCATION_DISTRIBUTION} tone="navy" />
        </ChartCard>

        <ChartCard
          title="Creator Account Status"
          subtitle="Verification & standing across 8,940 creators"
        >
          <DonutStatusChart
            items={CREATOR_STATUS_DISTRIBUTION}
            totalLabel="Total Creators"
            ariaLabel="Creators by account status donut chart"
          />
        </ChartCard>
      </section>

      <CreatorPerformancePanels
        topByEngagement={TOP_CREATORS_BY_ENGAGEMENT}
        topByFollowers={TOP_CREATORS_BY_FOLLOWERS}
        mostActive={MOST_ACTIVE_CREATORS}
        avgEngagementByNiche={AVG_ENGAGEMENT_BY_NICHE}
      />

      <CreatorDirectoryTable
        creators={CREATORS_DIRECTORY_DATA}
        selectedNiche={selectedNiche}
        onNicheChange={setSelectedNiche}
        selectedTier={selectedTier}
        onTierChange={setSelectedTier}
      />
    </div>
  );
}
