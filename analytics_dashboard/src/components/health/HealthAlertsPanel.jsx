import { useState } from 'react';
import ChartCard from '../ui/ChartCard';
import './HealthAlertsPanel.css';

const ALERT_TYPES = [
  'All',
  'Downtime',
  'Slow API Response',
  'Increased Failure Rate',
];

export default function HealthAlertsPanel({ alerts }) {
  const [typeFilter, setTypeFilter] = useState('All');

  const filteredAlerts = alerts.filter(
    (alert) => typeFilter === 'All' || alert.type === typeFilter
  );

  return (
    <ChartCard
      title="Simulated Health Alerts"
      subtitle="Demo incident notifications for downtime, latency spikes, and elevated error rates"
      action={
        <span className="health-alerts__demo-pill">Demo Alerts Only</span>
      }
    >
      <div
        className="health-alerts__tabs"
        role="tablist"
        aria-label="Filter simulated health alerts"
      >
        {ALERT_TYPES.map((type) => {
          const isActive = type === typeFilter;
          return (
            <button
              key={type}
              type="button"
              role="tab"
              aria-selected={isActive}
              className={`health-alerts__tab ${
                isActive ? 'health-alerts__tab--active' : ''
              }`}
              onClick={() => setTypeFilter(type)}
            >
              {type}
            </button>
          );
        })}
      </div>

      {filteredAlerts.length === 0 ? (
        <div className="health-alerts__empty">
          No simulated alerts in this category for the selected window.
        </div>
      ) : (
        <ul className="health-alerts__list">
          {filteredAlerts.map((alert) => (
            <li key={alert.id} className="health-alerts__item">
              <div className="health-alerts__main">
                <div className="health-alerts__title-row">
                  <span
                    className={`health-alert-sev health-alert-sev--${alert.severity.toLowerCase()}`}
                  >
                    {alert.severity}
                  </span>
                  <span className="health-alerts__type">{alert.type}</span>
                  <span className="health-alerts__service">
                    {alert.service}
                  </span>
                </div>
                <p className="health-alerts__title">{alert.title}</p>
                <p className="health-alerts__detail">{alert.detail}</p>
              </div>

              <div className="health-alerts__meta">
                <span
                  className={`health-alert-status health-alert-status--${alert.status.toLowerCase()}`}
                >
                  {alert.status}
                </span>
                <span className="health-alerts__time">{alert.timestamp}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </ChartCard>
  );
}
