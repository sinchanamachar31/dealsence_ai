import { useEffect, useState } from 'react';
import { DATE_RANGES } from '../data/mockOverviewData';
import {
  HIGHEST_SCORING_MATCHES,
  MATCH_CONVERSION_FUNNEL,
  MATCH_OUTCOMES_BY_CATEGORY,
  MATCH_QUALITY_SUBSCORES,
  MATCH_SCORE_DISTRIBUTION,
  MATCHING_KPIS_BY_RANGE,
  MATCHING_RECORDS_DATA,
  MOST_MATCHED_NICHES,
  NICHE_DEMAND_VS_SUPPLY,
  TOP_SUCCESSFUL_MATCHES,
} from '../data/mockMatchingData';
import StatCard from '../components/ui/StatCard';
import ChartCard from '../components/ui/ChartCard';
import DateRangeFilter from '../components/dashboard/DateRangeFilter';
import MultiSeriesLineChart from '../components/charts/MultiSeriesLineChart';
import DonutStatusChart from '../components/charts/DonutStatusChart';
import MatchQualityPanels from '../components/matching/MatchQualityPanels';
import NicheMatchingPanels from '../components/matching/NicheMatchingPanels';
import MatchingPerformancePanels from '../components/matching/MatchingPerformancePanels';
import MatchingRecordsTable from '../components/matching/MatchingRecordsTable';
import './MatchingInsightsPage.css';

export default function MatchingInsightsPage({ defaultDateRange = '30d' }) {
  const [dateRange, setDateRange] = useState(defaultDateRange);
  const [selectedNiche, setSelectedNiche] = useState('All');
  const [selectedQuality, setSelectedQuality] = useState('All');

  useEffect(() => {
    setDateRange(defaultDateRange);
  }, [defaultDateRange]);

  const activeRangeMeta =
    DATE_RANGES.find((item) => item.id === dateRange) || DATE_RANGES[1];
  const rangeData =
    MATCHING_KPIS_BY_RANGE[dateRange] || MATCHING_KPIS_BY_RANGE['30d'];

  const handleNicheSelect = (niche) => {
    setSelectedNiche((prev) => (prev === niche ? 'All' : niche));
  };

  const handleQualitySelect = (tier) => {
    setSelectedQuality((prev) => (prev === tier ? 'All' : tier));
  };

  return (
    <div className="matching-page">
      <div className="matching-page__toolbar">
        <div className="matching-page__intro">
          <h2 className="matching-page__heading">Matching Insights</h2>
          <p className="matching-page__subheading">
            Evaluate seller–creator match quality, supply-demand niche gaps,
            and conversion performance across DealSense.
          </p>
        </div>

        <DateRangeFilter value={dateRange} onChange={setDateRange} />
      </div>

      <section
        className="matching-page__kpis"
        aria-label="Matching key performance indicators"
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
        className="matching-page__trends-row"
        aria-label="Matching trends and outcome comparison"
      >
        <ChartCard
          title="Matching Trends"
          subtitle={`Matches generated vs. successful and unsuccessful outcomes (${activeRangeMeta.label.toLowerCase()})`}
          action={
            <span className="matching-page__window-pill">
              {activeRangeMeta.shortLabel} Trend
            </span>
          }
        >
          <MultiSeriesLineChart data={rangeData.trendSeries} />
        </ChartCard>

        <ChartCard
          title="Successful vs. Unsuccessful Matches"
          subtitle={`Outcome split across ${activeRangeMeta.label.toLowerCase()}`}
        >
          <DonutStatusChart
            items={rangeData.outcomeBreakdown}
            totalLabel="Total Matches"
            ariaLabel="Successful versus unsuccessful matches donut chart"
          />
        </ChartCard>
      </section>

      <MatchQualityPanels
        scoreDistribution={MATCH_SCORE_DISTRIBUTION}
        qualitySubscores={MATCH_QUALITY_SUBSCORES}
        selectedQuality={selectedQuality}
        onSelectQuality={handleQualitySelect}
      />

      <NicheMatchingPanels
        mostMatchedNiches={MOST_MATCHED_NICHES}
        demandVsSupply={NICHE_DEMAND_VS_SUPPLY}
        selectedNiche={selectedNiche}
        onSelectNiche={handleNicheSelect}
      />

      <MatchingPerformancePanels
        topSuccessful={TOP_SUCCESSFUL_MATCHES}
        highestScoring={HIGHEST_SCORING_MATCHES}
        outcomesByCategory={MATCH_OUTCOMES_BY_CATEGORY}
        conversionFunnel={MATCH_CONVERSION_FUNNEL}
      />

      <MatchingRecordsTable
        records={MATCHING_RECORDS_DATA}
        selectedNiche={selectedNiche}
        onNicheChange={setSelectedNiche}
        selectedQuality={selectedQuality}
        onQualityChange={setSelectedQuality}
      />
    </div>
  );
}
