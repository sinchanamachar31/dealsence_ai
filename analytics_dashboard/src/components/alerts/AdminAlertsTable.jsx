import { useMemo, useState } from 'react';
import {
  ALERT_CATEGORIES,
  ALERT_SEVERITIES,
  SEVERITY_WEIGHT,
} from '../../data/mockAdminAlertsData';
import ChartCard from '../ui/ChartCard';
import Icon from '../ui/Icon';
import './AdminAlertsTable.css';

const COLUMNS = [
  { key: 'id', label: 'Alert ID', type: 'string' },
  { key: 'title', label: 'Alert Title', type: 'string' },
  { key: 'category', label: 'Category', type: 'string' },
  { key: 'severity', label: 'Severity', type: 'severity' },
  { key: 'createdAt', label: 'Created At', type: 'string' },
  { key: 'status', label: 'Status', type: 'string' },
  { key: 'relatedEntity', label: 'Related Entity', type: 'string' },
  { key: 'description', label: 'Description', type: 'string' },
];

export default function AdminAlertsTable({
  alerts,
  selectedAlertId,
  onSelectAlert,
  onToggleStatus,
  onToggleRead,
}) {
  const [searchTerm, setSearchTerm] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('All');
  const [severityFilter, setSeverityFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [sortConfig, setSortConfig] = useState({
    key: 'createdAt',
    direction: 'desc',
  });

  const filteredAndSorted = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();

    const filtered = alerts.filter((alert) => {
      const matchesCat =
        categoryFilter === 'All' || alert.category === categoryFilter;
      const matchesSev =
        severityFilter === 'All' || alert.severity === severityFilter;

      let matchesStatus = true;
      if (statusFilter === 'Unresolved' || statusFilter === 'Resolved') {
        matchesStatus = alert.status === statusFilter;
      } else if (statusFilter === 'Unread') {
        matchesStatus = !alert.isRead;
      } else if (statusFilter === 'Read') {
        matchesStatus = alert.isRead;
      }

      if (!matchesCat || !matchesSev || !matchesStatus) {
        return false;
      }

      if (!query) {
        return true;
      }

      return (
        alert.id.toLowerCase().includes(query) ||
        alert.title.toLowerCase().includes(query) ||
        alert.category.toLowerCase().includes(query) ||
        alert.relatedEntity.toLowerCase().includes(query) ||
        alert.description.toLowerCase().includes(query)
      );
    });

    const column = COLUMNS.find((col) => col.key === sortConfig.key);
    const dir = sortConfig.direction === 'asc' ? 1 : -1;

    return [...filtered].sort((a, b) => {
      if (column?.type === 'severity') {
        return (
          ((SEVERITY_WEIGHT[a.severity] || 0) -
            (SEVERITY_WEIGHT[b.severity] || 0)) *
          dir
        );
      }
      return (
        String(a[sortConfig.key]).localeCompare(String(b[sortConfig.key])) * dir
      );
    });
  }, [
    alerts,
    searchTerm,
    categoryFilter,
    severityFilter,
    statusFilter,
    sortConfig,
  ]);

  const handleSort = (key) => {
    setSortConfig((prev) => {
      if (prev.key === key) {
        return {
          key,
          direction: prev.direction === 'asc' ? 'desc' : 'asc',
        };
      }
      const isDescDefault = key === 'createdAt' || key === 'severity';
      return { key, direction: isDescDefault ? 'desc' : 'asc' };
    });
  };

  const hasActiveFilters =
    searchTerm.trim() !== '' ||
    categoryFilter !== 'All' ||
    severityFilter !== 'All' ||
    statusFilter !== 'All';

  const resetFilters = () => {
    setSearchTerm('');
    setCategoryFilter('All');
    setSeverityFilter('All');
    setStatusFilter('All');
  };

  return (
    <ChartCard
      title="Simulated Alert Management Queue"
      subtitle="Select any alert for details, resolve/reopen incidents, or toggle read state (persisted locally)"
      action={
        <span className="alerts-table__count">
          Showing {filteredAndSorted.length} of {alerts.length} alerts
        </span>
      }
    >
      <div className="alerts-table__controls">
        <label className="alerts-table__search" aria-label="Search alerts">
          <span className="alerts-table__search-icon">
            <Icon name="search" size={16} />
          </span>
          <input
            type="search"
            className="alerts-table__search-input"
            placeholder="Search alert ID, title, entity, or description..."
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
          />
        </label>

        <div className="alerts-table__filters">
          <label className="alerts-table__select-wrap">
            <span className="alerts-table__select-label">Category</span>
            <select
              className="alerts-table__select"
              value={categoryFilter}
              onChange={(event) => setCategoryFilter(event.target.value)}
              aria-label="Filter alerts by category"
            >
              <option value="All">All Categories</option>
              {ALERT_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </label>

          <label className="alerts-table__select-wrap">
            <span className="alerts-table__select-label">Severity</span>
            <select
              className="alerts-table__select"
              value={severityFilter}
              onChange={(event) => setSeverityFilter(event.target.value)}
              aria-label="Filter alerts by severity"
            >
              <option value="All">All Severities</option>
              {ALERT_SEVERITIES.map((sev) => (
                <option key={sev} value={sev}>
                  {sev}
                </option>
              ))}
            </select>
          </label>

          <label className="alerts-table__select-wrap">
            <span className="alerts-table__select-label">Status</span>
            <select
              className="alerts-table__select"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              aria-label="Filter alerts by status"
            >
              <option value="All">All Statuses</option>
              <option value="Unresolved">Unresolved</option>
              <option value="Resolved">Resolved</option>
              <option value="Unread">Unread</option>
              <option value="Read">Read</option>
            </select>
          </label>

          {hasActiveFilters && (
            <button
              type="button"
              className="alerts-table__reset-btn"
              onClick={resetFilters}
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div className="alerts-table__empty">
          <p>No simulated alerts match your current filters.</p>
          <button
            type="button"
            className="alerts-table__reset-btn"
            onClick={resetFilters}
          >
            Clear all filters
          </button>
        </div>
      ) : (
        <div className="alerts-table__scroll">
          <table className="alerts-table">
            <thead>
              <tr>
                {COLUMNS.map((col) => {
                  const isSorted = sortConfig.key === col.key;
                  const ariaSort = isSorted
                    ? sortConfig.direction === 'asc'
                      ? 'ascending'
                      : 'descending'
                    : 'none';

                  return (
                    <th key={col.key} scope="col" aria-sort={ariaSort}>
                      <button
                        type="button"
                        className={`alerts-table__sort-btn ${
                          isSorted ? 'alerts-table__sort-btn--active' : ''
                        }`}
                        onClick={() => handleSort(col.key)}
                      >
                        <span>{col.label}</span>
                        <span className="alerts-table__sort-icon">
                          {isSorted
                            ? sortConfig.direction === 'asc'
                              ? '↑'
                              : '↓'
                            : '↕'}
                        </span>
                      </button>
                    </th>
                  );
                })}
                <th scope="col" className="alerts-table__th-actions">
                  Actions
                </th>
              </tr>
            </thead>

            <tbody>
              {filteredAndSorted.map((alert) => {
                const isSelected = alert.id === selectedAlertId;
                return (
                  <tr
                    key={alert.id}
                    className={`${isSelected ? 'alerts-table__row--selected' : ''} ${
                      !alert.isRead ? 'alerts-table__row--unread' : ''
                    }`}
                    onClick={() => onSelectAlert(alert.id)}
                  >
                    <td className="alerts-table__id">
                      {!alert.isRead && (
                        <span
                          className="alerts-table__unread-dot"
                          title="Unread"
                          aria-label="Unread"
                        />
                      )}
                      <span>{alert.id}</span>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="alerts-table__title-btn"
                        onClick={(event) => {
                          event.stopPropagation();
                          onSelectAlert(alert.id);
                        }}
                        aria-pressed={isSelected}
                      >
                        {alert.title}
                      </button>
                    </td>
                    <td>
                      <span className="alerts-table__cat-pill">
                        {alert.category}
                      </span>
                    </td>
                    <td>
                      <span
                        className={`alert-sev-badge alert-sev-badge--${alert.severity.toLowerCase()}`}
                      >
                        {alert.severity}
                      </span>
                    </td>
                    <td className="alerts-table__time">{alert.createdAt}</td>
                    <td>
                      <span
                        className={`alert-status-badge alert-status-badge--${alert.status.toLowerCase()}`}
                      >
                        {alert.status}
                      </span>
                    </td>
                    <td className="alerts-table__entity">
                      {alert.relatedEntity}
                    </td>
                    <td className="alerts-table__desc">
                      {alert.description}
                    </td>
                    <td
                      className="alerts-table__actions"
                      onClick={(event) => event.stopPropagation()}
                    >
                      <button
                        type="button"
                        className="alerts-table__action-btn"
                        onClick={() => onToggleStatus(alert.id)}
                      >
                        {alert.status === 'Resolved' ? 'Reopen' : 'Resolve'}
                      </button>
                      <button
                        type="button"
                        className="alerts-table__action-btn alerts-table__action-btn--ghost"
                        onClick={() => onToggleRead(alert.id)}
                      >
                        {alert.isRead ? 'Unread' : 'Read'}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </ChartCard>
  );
}
