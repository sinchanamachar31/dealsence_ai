import { useEffect, useState } from 'react';
import { DATE_RANGES } from '../data/mockOverviewData';
import {
  MOST_ACTIVE_SELLERS,
  RECENT_SELLER_REGISTRATIONS,
  SELLER_CATEGORY_DISTRIBUTION,
  SELLER_KPIS_BY_RANGE,
  SELLER_LOCATION_DISTRIBUTION,
  SELLER_STATUS_DISTRIBUTION,
  SELLERS_TABLE_DATA,
  TOP_CAMPAIGN_SELLERS,
} from '../data/mockSellerData';
import StatCard from '../components/ui/StatCard';
import ChartCard from '../components/ui/ChartCard';
import DateRangeFilter from '../components/dashboard/DateRangeFilter';
import LineTrendChart from '../components/charts/LineTrendChart';
import BreakdownBarList from '../components/charts/BreakdownBarList';
import DonutStatusChart from '../components/charts/DonutStatusChart';
import SellerActivityPanels from '../components/seller/SellerActivityPanels';
import SellerDataTable from '../components/seller/SellerDataTable';
import './SellerAnalyticsPage.css';

export default function SellerAnalyticsPage({ defaultDateRange = '30d' }) {
  const [dateRange, setDateRange] = useState(defaultDateRange);
  const [selectedCategory, setSelectedCategory] = useState('All');

  useEffect(() => {
    setDateRange(defaultDateRange);
  }, [defaultDateRange]);

  const activeRangeMeta =
    DATE_RANGES.find((item) => item.id === dateRange) || DATE_RANGES[1];
  const rangeData =
    SELLER_KPIS_BY_RANGE[dateRange] || SELLER_KPIS_BY_RANGE['30d'];

  const handleCategorySelect = (category) => {
    setSelectedCategory((prev) => (prev === category ? 'All' : category));
  };

  return (
    <div className="seller-page">
      <div className="seller-page__toolbar">
        <div className="seller-page__intro">
          <h2 className="seller-page__heading">Seller Analytics</h2>
          <p className="seller-page__subheading">
            Monitor seller onboarding velocity, category footprint, campaign
            budgets, and storefront activity.
          </p>
        </div>

        <DateRangeFilter value={dateRange} onChange={setDateRange} />
      </div>

      <section
        className="seller-page__kpis"
        aria-label="Seller key performance indicators"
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
        title="Seller Growth"
        subtitle={`New seller registrations across ${activeRangeMeta.label.toLowerCase()}`}
        action={
          <span className="seller-page__window-pill">
            {activeRangeMeta.shortLabel} Registration Trend
          </span>
        }
      >
        <LineTrendChart
          data={rangeData.growthSeries}
          seriesLabel="Seller Registrations"
          unitLabel="registrations"
        />
      </ChartCard>

      <section
        className="seller-page__distribution"
        aria-label="Seller distribution breakdowns"
      >
        <ChartCard
          title="Sellers by Business Category"
          subtitle="Click a category to filter the directory below"
          action={
            selectedCategory !== 'All' ? (
              <button
                type="button"
                className="seller-page__clear-chip"
                onClick={() => setSelectedCategory('All')}
              >
                {selectedCategory} &times;
              </button>
            ) : null
          }
        >
          <BreakdownBarList
            items={SELLER_CATEGORY_DISTRIBUTION}
            tone="blue"
            onSelect={handleCategorySelect}
            activeLabel={selectedCategory !== 'All' ? selectedCategory : null}
          />
        </ChartCard>

        <ChartCard
          title="Sellers by Location"
          subtitle="Top metropolitan markets (city / state)"
        >
          <BreakdownBarList items={SELLER_LOCATION_DISTRIBUTION} tone="navy" />
        </ChartCard>

        <ChartCard
          title="Sellers by Account Status"
          subtitle="Verification and standing across 1,482 accounts"
        >
          <DonutStatusChart
            items={SELLER_STATUS_DISTRIBUTION}
            totalLabel="Total Sellers"
            ariaLabel="Sellers by account status donut chart"
          />
        </ChartCard>
      </section>

      <SellerActivityPanels
        recentRegistrations={RECENT_SELLER_REGISTRATIONS}
        mostActiveSellers={MOST_ACTIVE_SELLERS}
        topCampaignSellers={TOP_CAMPAIGN_SELLERS}
      />

      <SellerDataTable
        sellers={SELLERS_TABLE_DATA}
        selectedCategory={selectedCategory}
        onCategoryChange={setSelectedCategory}
      />
    </div>
  );
}
