import { useMemo, useState } from 'react';
import ChartCard from '../ui/ChartCard';
import Icon from '../ui/Icon';
import './ErrorMonitoringTable.css';

const COLUMNS = [
  { key: 'errorType', label: 'Error Type', type: 'string' },
  { key: 'endpoint', label: 'Endpoint', type: 'string' },
  { key: 'occurrenceCount', label: 'Occurrences', type: 'number' },
  { key: 'severity', label: 'Severity', type: 'string' },
  { key: 'lastOccurrence', label: 'Last Occurrence', type: 'string' },
];

const SEVERITIES = ['All', 'Critical', 'High', 'Medium', 'Low'];

export default function ErrorMonitoringTable({ errors }) {
  const [searchTerm, setSearchTerm] = useState('');
  const [severityFilter, setSeverityFilter] = useState('All');
  const [sortConfig, setSortConfig] = useState({
    key: 'occurrenceCount',
    direction: 'desc',
  });

  const filteredAndSorted = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();

    const filtered = errors.filter((item) => {
      const matchesSeverity =
        severityFilter === 'All' || item.severity === severityFilter;
      if (!matchesSeverity) {
        return false;
      }
      if (!query) {
        return true;
      }
      return (
        item.errorType.toLowerCase().includes(query) ||
        item.endpoint.toLowerCase().includes(query) ||
        item.severity.toLowerCase().includes(query)
      );
    });

    const column = COLUMNS.find((col) => col.key === sortConfig.key);
    const dir = sortConfig.direction === 'asc' ? 1 : -1;

    return [...filtered].sort((a, b) => {
      if (column?.type === 'number') {
        return (a[sortConfig.key] - b[sortConfig.key]) * dir;
      }
      return (
        String(a[sortConfig.key]).localeCompare(String(b[sortConfig.key])) * dir
      );
    });
  }, [errors, searchTerm, severityFilter, sortConfig]);

  const handleSort = (key) => {
    setSortConfig((prev) => {
      if (prev.key === key) {
        return {
          key,
          direction: prev.direction === 'asc' ? 'desc' : 'asc',
        };
      }
      return { key, direction: key === 'occurrenceCount' ? 'desc' : 'asc' };
    });
  };

  const hasActiveFilters = searchTerm.trim() !== '' || severityFilter !== 'All';

  const resetFilters = () => {
    setSearchTerm('');
    setSeverityFilter('All');
  };

  return (
    <ChartCard
      title="Error Monitoring"
      subtitle="Simulated API error types, affected endpoints, severity, and counts"
      action={
        <span className="error-table__count">
          Showing {filteredAndSorted.length} of {errors.length} error classes
        </span>
      }
    >
      <div className="error-table__controls">
        <label className="error-table__search" aria-label="Search errors">
          <span className="error-table__search-icon">
            <Icon name="search" size={16} />
          </span>
          <input
            type="search"
            className="error-table__search-input"
            placeholder="Search error type or endpoint..."
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
          />
        </label>

        <div className="error-table__filters">
          <label className="error-table__select-wrap">
            <span className="error-table__select-label">Severity</span>
            <select
              className="error-table__select"
              value={severityFilter}
              onChange={(event) => setSeverityFilter(event.target.value)}
              aria-label="Filter errors by severity"
            >
              {SEVERITIES.map((sev) => (
                <option key={sev} value={sev}>
                  {sev === 'All' ? 'All Severities' : sev}
                </option>
              ))}
            </select>
          </label>

          {hasActiveFilters && (
            <button
              type="button"
              className="error-table__reset-btn"
              onClick={resetFilters}
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div className="error-table__empty">
          <p>No simulated errors match your current filter.</p>
          <button
            type="button"
            className="error-table__reset-btn"
            onClick={resetFilters}
          >
            Clear all filters
          </button>
        </div>
      ) : (
        <div className="error-table__scroll">
          <table className="error-table">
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
                    <th
                      key={col.key}
                      scope="col"
                      aria-sort={ariaSort}
                      className={
                        col.type === 'number' ? 'error-table__th--numeric' : ''
                      }
                    >
                      <button
                        type="button"
                        className={`error-table__sort-btn ${
                          isSorted ? 'error-table__sort-btn--active' : ''
                        }`}
                        onClick={() => handleSort(col.key)}
                      >
                        <span>{col.label}</span>
                        <span className="error-table__sort-icon">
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
              </tr>
            </thead>

            <tbody>
              {filteredAndSorted.map((err) => (
                <tr key={err.id}>
                  <td className="error-table__type">{err.errorType}</td>
                  <td>
                    <code className="error-table__endpoint">
                      {err.endpoint}
                    </code>
                  </td>
                  <td className="error-table__numeric">
                    {err.occurrenceCount.toLocaleString()}
                  </td>
                  <td>
                    <span
                      className={`error-sev-badge error-sev-badge--${err.severity.toLowerCase()}`}
                    >
                      {err.severity}
                    </span>
                  </td>
                  <td className="error-table__time">{err.lastOccurrence}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </ChartCard>
  );
}
