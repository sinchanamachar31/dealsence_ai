import { useState } from 'react';
import {
  HEALTH_TIME_FILTERS,
  PLATFORM_HEALTH_DATA_BY_RANGE,
} from '../data/mockPlatformHealthData';
import StatCard from '../components/ui/StatCard';
import ChartCard from '../components/ui/ChartCard';
import LineTrendChart from '../components/charts/LineTrendChart';
import DonutStatusChart from '../components/charts/DonutStatusChart';
import HealthTimeFilter from '../components/health/HealthTimeFilter';
import ServiceHealthCards from '../components/health/ServiceHealthCards';
import ServiceBreakdownCard from '../components/health/ServiceBreakdownCard';
import HealthAlertsPanel from '../components/health/HealthAlertsPanel';
import ErrorMonitoringTable from '../components/health/ErrorMonitoringTable';
import './PlatformHealthPage.css';

export default function PlatformHealthPage() {
  const [timeWindow, setTimeWindow] = useState('24h');

  const activeWindowMeta =
    HEALTH_TIME_FILTERS.find((item) => item.id === timeWindow) ||
    HEALTH_TIME_FILTERS[0];
  const dataset =
    PLATFORM_HEALTH_DATA_BY_RANGE[timeWindow] ||
    PLATFORM_HEALTH_DATA_BY_RANGE['24h'];

  return (
    <div className="health-page">
      <div className="health-page__demo-banner" role="note">
        <span className="health-page__demo-badge">DEMO / SIMULATED DATA</span>
        <p className="health-page__demo-text">
          All system statuses, API uptime metrics, response times, alerts, and
          error logs on this page use local simulated data. No live DealSense AI
          backend or production telemetry is connected.
        </p>
      </div>

      <div className="health-page__toolbar">
        <div className="health-page__intro">
          <h2 className="health-page__heading">Platform Health Monitor</h2>
          <p className="health-page__subheading">
            Simulated infrastructure availability, API latency, request
            outcomes, and error diagnostics.
          </p>
        </div>

        <HealthTimeFilter value={timeWindow} onChange={setTimeWindow} />
      </div>

      <section
        className="health-page__kpis"
        aria-label="Simulated platform health KPIs"
      >
        {dataset.kpis.map((kpi) => (
          <StatCard
            key={kpi.id}
            label={kpi.label}
            value={kpi.value}
            growth={kpi.growth}
            icon={kpi.icon}
            subtitle={kpi.subtitle}
            comparisonText={activeWindowMeta.comparisonText}
            accent={kpi.accent}
          />
        ))}
      </section>

      <ServiceHealthCards services={dataset.services} />

      <section
        className="health-page__charts-row"
        aria-label="API latency and request volume trends"
      >
        <ChartCard
          title="API Response Time Trend"
          subtitle={`Simulated average latency across ${activeWindowMeta.label.toLowerCase()}`}
          action={
            <span className="health-page__pill">
              {activeWindowMeta.shortLabel} · Simulated
            </span>
          }
        >
          <LineTrendChart
            data={dataset.responseTimeSeries}
            seriesLabel="Avg API Response Time"
            unitLabel="ms"
          />
        </ChartCard>

        <ChartCard
          title="API Request Volume Over Time"
          subtitle={`Simulated request throughput across ${activeWindowMeta.label.toLowerCase()}`}
          action={
            <span className="health-page__pill">
              {activeWindowMeta.shortLabel} · Simulated
            </span>
          }
        >
          <LineTrendChart
            data={dataset.requestVolumeSeries}
            seriesLabel="API Requests"
            unitLabel="requests"
          />
        </ChartCard>
      </section>

      <section
        className="health-page__charts-split"
        aria-label="Request outcomes and service health breakdown"
      >
        <ChartCard
          title="Successful vs. Failed Requests"
          subtitle={`Simulated HTTP outcome split (${activeWindowMeta.label.toLowerCase()})`}
        >
          <DonutStatusChart
            items={dataset.requestOutcomeBreakdown}
            totalLabel="Total Requests"
            ariaLabel="Successful versus failed API requests donut chart"
          />
        </ChartCard>

        <ChartCard
          title="Service Health Breakdown"
          subtitle="Simulated uptime, latency, and error rate by service"
        >
          <ServiceBreakdownCard items={dataset.serviceHealthBreakdown} />
        </ChartCard>
      </section>

      <HealthAlertsPanel alerts={dataset.alerts} />

      <ErrorMonitoringTable errors={dataset.errors} />
    </div>
  );
}
