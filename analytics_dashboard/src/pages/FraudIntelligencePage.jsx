import { useEffect, useMemo, useRef, useState } from 'react';
import { DATE_RANGES } from '../data/mockOverviewData';
import {
  FLAGGED_ANOMALY_EVENTS,
  SIMULATED_CREATORS_RAW,
  SUSPICIOUS_ACTIVITY_TRENDS_BY_RANGE,
} from '../data/mockFraudData';
import {
  computeEngagementAnomalies,
  computeRiskByNiche,
  computeRiskDistribution,
  computeRiskSummary,
  evaluateAllCreators,
} from '../utils/fraudDetectionUtils';
import StatCard from '../components/ui/StatCard';
import DateRangeFilter from '../components/dashboard/DateRangeFilter';
import AnomalyVisualizations from '../components/fraud/AnomalyVisualizations';
import FlaggedActivityPanel from '../components/fraud/FlaggedActivityPanel';
import CreatorRiskTable from '../components/fraud/CreatorRiskTable';
import CreatorRiskDetailPanel from '../components/fraud/CreatorRiskDetailPanel';
import './FraudIntelligencePage.css';

export default function FraudIntelligencePage({ defaultDateRange = '30d' }) {
  const [dateRange, setDateRange] = useState(defaultDateRange);
  const [selectedNiche, setSelectedNiche] = useState('All');
  const [selectedRiskLevel, setSelectedRiskLevel] = useState('All');
  const [searchQuery, setSearchQuery] = useState('');
  const detailRef = useRef(null);

  useEffect(() => {
    setDateRange(defaultDateRange);
  }, [defaultDateRange]);

  const evaluatedCreators = useMemo(
    () => evaluateAllCreators(SIMULATED_CREATORS_RAW),
    []
  );

  const [selectedCreatorId, setSelectedCreatorId] = useState(() => {
    const firstHigh = evaluatedCreators.find((c) => c.riskLevel === 'High');
    return firstHigh
      ? firstHigh.creatorId
      : evaluatedCreators[0]?.creatorId || null;
  });

  const summary = useMemo(
    () => computeRiskSummary(evaluatedCreators),
    [evaluatedCreators]
  );
  const riskDistribution = useMemo(
    () => computeRiskDistribution(evaluatedCreators),
    [evaluatedCreators]
  );
  const riskByNiche = useMemo(
    () => computeRiskByNiche(evaluatedCreators),
    [evaluatedCreators]
  );
  const engagementAnomalies = useMemo(
    () => computeEngagementAnomalies(evaluatedCreators),
    [evaluatedCreators]
  );

  const activeRangeMeta =
    DATE_RANGES.find((item) => item.id === dateRange) || DATE_RANGES[1];
  const trendBucket =
    SUSPICIOUS_ACTIVITY_TRENDS_BY_RANGE[dateRange] ||
    SUSPICIOUS_ACTIVITY_TRENDS_BY_RANGE['30d'];

  const selectedCreator = useMemo(
    () =>
      evaluatedCreators.find((c) => c.creatorId === selectedCreatorId) ||
      evaluatedCreators[0],
    [evaluatedCreators, selectedCreatorId]
  );

  const handleInspectCreator = (creatorId, shouldScroll = false) => {
    setSelectedCreatorId(creatorId);
    if (shouldScroll && detailRef.current) {
      detailRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  };

  const handleNicheToggle = (niche) => {
    setSelectedNiche((prev) => (prev === niche ? 'All' : niche));
  };

  return (
    <div className="fraud-page">
      <div className="fraud-page__demo-banner" role="note">
        <span className="fraud-page__demo-badge">DEMO / SIMULATED DATA</span>
        <p className="fraud-page__demo-text">
          All risk scores, anomaly flags, and creator metrics below are
          generated locally using transparent rule-based heuristics on
          simulated data. Flags indicate statistical outliers for human review
          and do <strong>not</strong> represent verified fraud or live
          DealSense AI telemetry.
        </p>
      </div>

      <div className="fraud-page__toolbar">
        <div className="fraud-page__intro">
          <h2 className="fraud-page__heading">
            Fraud &amp; Anomaly Intelligence
          </h2>
          <p className="fraud-page__subheading">
            Rule-based creator anomaly scoring, engagement spike detection, and
            flagged campaign review queue.
          </p>
        </div>

        <DateRangeFilter value={dateRange} onChange={setDateRange} />
      </div>

      <section
        className="fraud-page__kpis"
        aria-label="Simulated fraud and anomaly KPIs"
      >
        <StatCard
          label="Total Creators Analyzed"
          value={summary.totalCreatorsAnalyzed.toLocaleString()}
          growth={8.3}
          icon="users"
          subtitle="Rule-evaluated simulated cohort"
          comparisonText={activeRangeMeta.comparisonText}
          accent="navy"
        />
        <StatCard
          label="High-Risk Creators"
          value={String(summary.highRiskCount)}
          growth={-4.5}
          icon="alertTriangle"
          subtitle={`${summary.mediumRiskCount} medium-risk also flagged`}
          comparisonText={activeRangeMeta.comparisonText}
          accent="indigo"
        />
        <StatCard
          label="Suspicious Activities"
          value={trendBucket.totalActivities.toLocaleString()}
          growth={dateRange === '7d' ? 12.0 : -6.0}
          icon="activity"
          subtitle={trendBucket.comparisonLabel}
          comparisonText={activeRangeMeta.comparisonText}
          accent="blue"
        />
        <StatCard
          label="Average Risk Score"
          value={`${summary.avgRiskScore}/100`}
          growth={-2.8}
          icon="target"
          subtitle="Composite rule-based mean"
          comparisonText={activeRangeMeta.comparisonText}
          accent="teal"
        />
        <StatCard
          label="Flagged Campaigns"
          value={String(summary.flaggedCampaigns)}
          growth={-3.1}
          icon="megaphone"
          subtitle="Linked to unverified anomaly flags"
          comparisonText={activeRangeMeta.comparisonText}
          accent="navy"
        />
      </section>

      <AnomalyVisualizations
        riskDistribution={riskDistribution}
        trendData={trendBucket.series}
        trendWindowLabel={activeRangeMeta.label}
        riskByNiche={riskByNiche}
        engagementAnomalies={engagementAnomalies}
        selectedNiche={selectedNiche}
        onSelectNiche={handleNicheToggle}
        onSelectCreator={(id) => handleInspectCreator(id, true)}
      />

      <FlaggedActivityPanel
        events={FLAGGED_ANOMALY_EVENTS}
        onInspectCreator={(id) => handleInspectCreator(id, true)}
      />

      <CreatorRiskTable
        creators={evaluatedCreators}
        selectedCreatorId={selectedCreatorId}
        onSelectCreator={(id) => handleInspectCreator(id, false)}
        selectedNiche={selectedNiche}
        onNicheChange={setSelectedNiche}
        selectedRiskLevel={selectedRiskLevel}
        onRiskLevelChange={setSelectedRiskLevel}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
      />

      <div ref={detailRef}>
        <CreatorRiskDetailPanel creator={selectedCreator} />
      </div>
    </div>
  );
}
