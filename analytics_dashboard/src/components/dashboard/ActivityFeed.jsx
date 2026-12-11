import { useState } from 'react';
import Icon from '../ui/Icon';
import './ActivityFeed.css';

const FILTER_TABS = [
  { id: 'all', label: 'All' },
  { id: 'match', label: 'Matches' },
  { id: 'campaign', label: 'Campaigns' },
  { id: 'seller', label: 'Sellers' },
  { id: 'creator', label: 'Creators' },
];

const TYPE_ICON_MAP = {
  match: 'sparkles',
  campaign: 'megaphone',
  seller: 'store',
  creator: 'users',
};

const STATUS_STYLE_MAP = {
  Completed: 'success',
  Active: 'info',
  Verified: 'success',
  Updated: 'neutral',
  Attention: 'warning',
};

export default function ActivityFeed({ activities, searchQuery = '' }) {
  const [typeFilter, setTypeFilter] = useState('all');

  const normalizedQuery = searchQuery.trim().toLowerCase();

  const filteredActivities = activities.filter((item) => {
    const matchesType = typeFilter === 'all' || item.type === typeFilter;
    if (!matchesType) {
      return false;
    }

    if (!normalizedQuery) {
      return true;
    }

    return (
      item.title.toLowerCase().includes(normalizedQuery) ||
      item.detail.toLowerCase().includes(normalizedQuery) ||
      item.actor.toLowerCase().includes(normalizedQuery) ||
      item.status.toLowerCase().includes(normalizedQuery)
    );
  });

  return (
    <div className="activity-feed">
      <div className="activity-feed__toolbar">
        <div
          className="activity-feed__tabs"
          role="tablist"
          aria-label="Filter recent platform activity"
        >
          {FILTER_TABS.map((tab) => {
            const isActive = tab.id === typeFilter;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                className={`activity-feed__tab ${
                  isActive ? 'activity-feed__tab--active' : ''
                }`}
                onClick={() => setTypeFilter(tab.id)}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <span className="activity-feed__count">
          {filteredActivities.length} event
          {filteredActivities.length === 1 ? '' : 's'}
        </span>
      </div>

      {filteredActivities.length === 0 ? (
        <div className="activity-feed__empty">
          No activity matches your current filter.
        </div>
      ) : (
        <ul className="activity-feed__list">
          {filteredActivities.map((item) => {
            const statusTone = STATUS_STYLE_MAP[item.status] || 'neutral';
            return (
              <li key={item.id} className="activity-feed__item">
                <span
                  className={`activity-feed__icon activity-feed__icon--${item.type}`}
                >
                  <Icon name={TYPE_ICON_MAP[item.type] || 'sparkles'} size={16} />
                </span>

                <div className="activity-feed__content">
                  <div className="activity-feed__title-row">
                    <span className="activity-feed__title">{item.title}</span>
                    <span
                      className={`activity-feed__status activity-feed__status--${statusTone}`}
                    >
                      {item.status}
                    </span>
                  </div>
                  <p className="activity-feed__detail">{item.detail}</p>
                </div>

                <div className="activity-feed__meta">
                  <span className="activity-feed__actor">{item.actor}</span>
                  <span className="activity-feed__time">{item.timestamp}</span>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
