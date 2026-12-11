import { useState } from 'react';
import ChartCard from '../ui/ChartCard';
import './FlaggedActivityPanel.css';

const ACTIVITY_CATEGORIES = [
  'All',
  'Sudden Engagement Spikes',
  'Unusual Follower Growth',
  'Suspicious Engagement Patterns',
  'Inconsistent Audience Metrics',
];

export default function FlaggedActivityPanel({ events, onInspectCreator }) {
  const [categoryFilter, setCategoryFilter] = useState('All');

  const filtered = events.filter(
    (item) => categoryFilter === 'All' || item.category === categoryFilter
  );

  return (
    <ChartCard
      title="Flagged Activity Panel"
      subtitle="Rule-flagged anomalies requiring analyst review (never auto-classified as verified fraud)"
      action={
        <span className="flagged-panel__tag">
          Simulated Flags · Pending Review
        </span>
      }
    >
      <div
        className="flagged-panel__tabs"
        role="tablist"
        aria-label="Filter flagged anomaly categories"
      >
        {ACTIVITY_CATEGORIES.map((category) => {
          const isActive = category === categoryFilter;
          return (
            <button
              key={category}
              type="button"
              role="tab"
              aria-selected={isActive}
              className={`flagged-panel__tab ${
                isActive ? 'flagged-panel__tab--active' : ''
              }`}
              onClick={() => setCategoryFilter(category)}
            >
              {category}
            </button>
          );
        })}
      </div>

      {filtered.length === 0 ? (
        <div className="flagged-panel__empty">
          No flagged anomaly events in this category.
        </div>
      ) : (
        <ul className="flagged-panel__list">
          {filtered.map((item) => (
            <li key={item.id} className="flagged-panel__item">
              <div className="flagged-panel__main">
                <div className="flagged-panel__badges">
                  <span
                    className={`risk-sev risk-sev--${item.severity.toLowerCase()}`}
                  >
                    {item.severity} Flag
                  </span>
                  <span className="flagged-panel__category">
                    {item.category}
                  </span>
                  <span className="flagged-panel__creator">
                    {item.creatorId} &middot; {item.creatorName}
                  </span>
                </div>
                <p className="flagged-panel__title">{item.title}</p>
                <p className="flagged-panel__detail">{item.detail}</p>
              </div>

              <div className="flagged-panel__actions">
                <span className="flagged-panel__time">{item.timestamp}</span>
                <button
                  type="button"
                  className="flagged-panel__inspect-btn"
                  onClick={() => onInspectCreator(item.creatorId)}
                >
                  Explain Risk
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </ChartCard>
  );
}
