import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ALERT_TREND_SERIES,
  computeAlertKpis,
  computeSeverityDistribution,
  INITIAL_SIMULATED_ALERTS,
  loadAdminAlerts,
  saveAdminAlertsState,
} from '../data/mockAdminAlertsData';
import StatCard from '../components/ui/StatCard';
import ChartCard from '../components/ui/ChartCard';
import LineTrendChart from '../components/charts/LineTrendChart';
import DonutStatusChart from '../components/charts/DonutStatusChart';
import AdminAlertsTable from '../components/alerts/AdminAlertsTable';
import AlertDetailPanel from '../components/alerts/AlertDetailPanel';
import './SmartAlertsPage.css';

export default function SmartAlertsPage() {
  const [alerts, setAlerts] = useState(() =>
    loadAdminAlerts(INITIAL_SIMULATED_ALERTS)
  );
  const [selectedAlertId, setSelectedAlertId] = useState(
    () => alerts[0]?.id || null
  );
  const detailRef = useRef(null);

  useEffect(() => {
    saveAdminAlertsState(alerts);
  }, [alerts]);

  const kpis = useMemo(() => computeAlertKpis(alerts), [alerts]);
  const severityDistribution = useMemo(
    () => computeSeverityDistribution(alerts),
    [alerts]
  );

  const selectedAlert = useMemo(
    () => alerts.find((item) => item.id === selectedAlertId) || alerts[0],
    [alerts, selectedAlertId]
  );

  const handleToggleStatus = (alertId) => {
    setAlerts((prev) =>
      prev.map((item) =>
        item.id === alertId
          ? {
              ...item,
              status: item.status === 'Resolved' ? 'Unresolved' : 'Resolved',
            }
          : item
      )
    );
  };

  const handleToggleRead = (alertId) => {
    setAlerts((prev) =>
      prev.map((item) =>
        item.id === alertId ? { ...item, isRead: !item.isRead } : item
      )
    );
  };

  const handleSelectAlert = (alertId) => {
    setSelectedAlertId(alertId);
    if (detailRef.current) {
      detailRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  };

  return (
    <div className="alerts-page">
      <div className="alerts-page__demo-banner" role="note">
        <span className="alerts-page__demo-badge">DEMO / SIMULATED DATA</span>
        <p className="alerts-page__demo-text">
          All alerts on this page are <strong>simulated examples</strong> stored
          locally in your browser and are <strong>not</strong> actual platform
          incidents or live DealSense AI notifications. Read and resolved
          statuses persist in <code>localStorage</code> for demo testing.
        </p>
      </div>

      <div className="alerts-page__toolbar">
        <div>
          <h2 className="alerts-page__heading">Smart Admin Alerts</h2>
          <p className="alerts-page__subheading">
            Triage simulated platform alerts across seller, creator, campaign,
            matching, fraud, and infrastructure monitoring.
          </p>
        </div>

        <span className="alerts-page__unread-pill">
          {kpis.unread} unread simulated alert{kpis.unread === 1 ? '' : 's'}
        </span>
      </div>

      <section
        className="alerts-page__kpis"
        aria-label="Simulated admin alert KPIs"
      >
        <StatCard
          label="Total Alerts"
          value={String(kpis.total)}
          growth={5.0}
          icon="bell"
          subtitle="Across all 6 alert categories"
          comparisonText="Simulated 7-day log"
          accent="navy"
        />
        <StatCard
          label="Critical Alerts"
          value={String(kpis.critical)}
          growth={-10.0}
          icon="alertTriangle"
          subtitle="High-priority simulated triggers"
          comparisonText="Simulated 7-day log"
          accent="indigo"
        />
        <StatCard
          label="Unresolved Alerts"
          value={String(kpis.unresolved)}
          growth={-8.0}
          icon="activity"
          subtitle={`${kpis.unread} unread in queue`}
          comparisonText="Awaiting triage"
          accent="blue"
        />
        <StatCard
          label="Resolved Alerts"
          value={String(kpis.resolved)}
          growth={14.2}
          icon="checkCircle"
          subtitle="Can be reopened anytime"
          comparisonText="Persisted locally"
          accent="teal"
        />
      </section>

      <section
        className="alerts-page__charts"
        aria-label="Simulated alert trends and severity distribution"
      >
        <ChartCard
          title="Simulated Alert Trend"
          subtitle="Daily simulated alerts generated over the last 7 days"
          action={
            <span className="alerts-page__sim-pill">Simulated Trend</span>
          }
        >
          <LineTrendChart
            data={ALERT_TREND_SERIES}
            seriesLabel="Simulated Alerts"
            unitLabel="alerts"
          />
        </ChartCard>

        <ChartCard
          title="Severity Distribution"
          subtitle="Breakdown across Critical, High, Medium, and Low alerts"
        >
          <DonutStatusChart
            items={severityDistribution}
            totalLabel="Total Alerts"
            ariaLabel="Simulated alert severity distribution donut chart"
          />
        </ChartCard>
      </section>

      <AdminAlertsTable
        alerts={alerts}
        selectedAlertId={selectedAlertId}
        onSelectAlert={handleSelectAlert}
        onToggleStatus={handleToggleStatus}
        onToggleRead={handleToggleRead}
      />

      <div ref={detailRef}>
        <AlertDetailPanel
          alert={selectedAlert}
          onToggleStatus={handleToggleStatus}
          onToggleRead={handleToggleRead}
        />
      </div>
    </div>
  );
}
