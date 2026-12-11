import { useEffect, useMemo, useRef, useState } from 'react';
import { DATE_RANGES } from '../data/mockOverviewData';
import {
  computeCampaignRoiSummary,
  computeRoiByCategory,
  ENRICHED_CAMPAIGN_ROI_RECORDS,
} from '../data/mockCampaignROIData';
import StatCard from '../components/ui/StatCard';
import DateRangeFilter from '../components/dashboard/DateRangeFilter';
import RoiVisualizations from '../components/roi/RoiVisualizations';
import CampaignRoiTable from '../components/roi/CampaignRoiTable';
import CampaignRoiDetailPanel from '../components/roi/CampaignRoiDetailPanel';
import './CampaignRoiPage.css';

export default function CampaignRoiPage({ defaultDateRange = '30d' }) {
  const [dateRange, setDateRange] = useState(defaultDateRange);
  const [selectedCategory, setSelectedCategory] = useState('All');
  const [selectedStatus, setSelectedStatus] = useState('All');
  const [selectedRoiRange, setSelectedRoiRange] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCampaignId, setSelectedCampaignId] = useState(
    () => ENRICHED_CAMPAIGN_ROI_RECORDS[0]?.campaignId || null
  );
  const detailRef = useRef(null);

  useEffect(() => {
    setDateRange(defaultDateRange);
  }, [defaultDateRange]);

  const activeRangeMeta =
    DATE_RANGES.find((item) => item.id === dateRange) || DATE_RANGES[1];

  const summary = useMemo(
    () => computeCampaignRoiSummary(ENRICHED_CAMPAIGN_ROI_RECORDS, dateRange),
    [dateRange]
  );

  const categoryBreakdown = useMemo(
    () => computeRoiByCategory(ENRICHED_CAMPAIGN_ROI_RECORDS),
    []
  );

  const selectedCampaign = useMemo(
    () =>
      ENRICHED_CAMPAIGN_ROI_RECORDS.find(
        (c) => c.campaignId === selectedCampaignId
      ) || ENRICHED_CAMPAIGN_ROI_RECORDS[0],
    [selectedCampaignId]
  );

  const handleCategoryToggle = (category) => {
    setSelectedCategory((prev) => (prev === category ? 'All' : category));
  };

  const handleInspectCampaign = (campaignId, shouldScroll = false) => {
    setSelectedCampaignId(campaignId);
    if (shouldScroll && detailRef.current) {
      detailRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  };

  return (
    <div className="roi-page">
      <div className="roi-page__demo-banner" role="note">
        <span className="roi-page__demo-badge">DEMO / SIMULATED DATA</span>
        <p className="roi-page__demo-text">
          All revenue, ROI, and cost-per-engagement (CPE) figures are{' '}
          <strong>SIMULATED ESTIMATES</strong> computed locally from mock
          campaign records. They do not represent actual financial results or
          live DealSense AI accounting data.
        </p>
      </div>

      <div className="roi-page__toolbar">
        <div className="roi-page__intro">
          <h2 className="roi-page__heading">Campaign ROI Analytics</h2>
          <p className="roi-page__subheading">
            Track simulated budget utilization, estimated revenue, ROI trends,
            and cost per engagement across campaigns.
          </p>
        </div>

        <DateRangeFilter value={dateRange} onChange={setDateRange} />
      </div>

      <section
        className="roi-page__kpis"
        aria-label="Simulated campaign ROI KPIs"
      >
        <StatCard
          label="Total Campaign Budget"
          value={formatCurrency(summary.totalBudget)}
          growth={12.4}
          icon="layers"
          subtitle="Allocated simulated budget"
          comparisonText={activeRangeMeta.comparisonText}
          accent="navy"
        />
        <StatCard
          label="Total Campaign Spend"
          value={formatCurrency(summary.totalSpend)}
          growth={9.8}
          icon="dollar"
          subtitle={`${
            summary.totalBudget > 0
              ? Math.round((summary.totalSpend / summary.totalBudget) * 100)
              : 0
          }% budget utilization`}
          comparisonText={activeRangeMeta.comparisonText}
          accent="blue"
        />
        <StatCard
          label="Estimated Revenue (Sim.)"
          value={formatCurrency(summary.totalEstimatedRevenue)}
          growth={18.6}
          icon="trendUp"
          subtitle="Simulated estimate only"
          comparisonText={activeRangeMeta.comparisonText}
          accent="teal"
        />
        <StatCard
          label="Average ROI (Sim.)"
          value={
            summary.avgRoi !== null ? `${summary.avgRoi.toFixed(1)}%` : 'N/A'
          }
          growth={6.2}
          icon="award"
          subtitle="((Est. Revenue − Spend) / Spend)"
          comparisonText={activeRangeMeta.comparisonText}
          accent="indigo"
        />
        <StatCard
          label="Avg Cost Per Engagement"
          value={summary.avgCpe !== null ? `$${summary.avgCpe.toFixed(2)}` : 'N/A'}
          growth={-5.1}
          icon="target"
          subtitle="Actual Spend / Engagements"
          comparisonText={activeRangeMeta.comparisonText}
          accent="blue"
        />
      </section>

      <RoiVisualizations
        trendSeries={summary.trendSeries}
        trendWindowLabel={activeRangeMeta.label}
        categoryBreakdown={categoryBreakdown}
        records={ENRICHED_CAMPAIGN_ROI_RECORDS}
        selectedCategory={selectedCategory}
        onSelectCategory={handleCategoryToggle}
        onSelectCampaign={(id) => handleInspectCampaign(id, true)}
      />

      <CampaignRoiTable
        records={ENRICHED_CAMPAIGN_ROI_RECORDS}
        selectedCampaignId={selectedCampaignId}
        onSelectCampaign={(id) => handleInspectCampaign(id, false)}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
        selectedStatus={selectedStatus}
        onStatusChange={setSelectedStatus}
        selectedRoiRange={selectedRoiRange}
        onRoiRangeChange={setSelectedRoiRange}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
      />

      <div ref={detailRef}>
        <CampaignRoiDetailPanel campaign={selectedCampaign} />
      </div>
    </div>
  );
}

function formatCurrency(amount) {
  if (amount >= 1000000) {
    return `$${(amount / 1000000).toFixed(2).replace(/\.00$/, '')}M`;
  }
  return `$${amount.toLocaleString()}`;
}
