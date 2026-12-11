import { useMemo, useState } from 'react';
import { REPORT_CATEGORIES } from '../../data/mockReportsData';
import ChartCard from '../ui/ChartCard';
import Icon from '../ui/Icon';
import './ReportHistoryTable.css';

const COLUMNS = [
  { key: 'reportName', label: 'Report Name', type: 'string' },
  { key: 'categoryLabel', label: 'Category', type: 'string' },
  { key: 'generatedDate', label: 'Generated Date', type: 'date' },
  { key: 'format', label: 'Format', type: 'string' },
  { key: 'status', label: 'Status', type: 'string' },
];

export default function ReportHistoryTable({ history, onDownloadReport }) {
  const [searchTerm, setSearchTerm] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('All');
  const [sortConfig, setSortConfig] = useState({
    key: 'generatedDate',
    direction: 'desc',
  });

  const filteredAndSorted = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();

    const filtered = history.filter((item) => {
      const matchesCategory =
        categoryFilter === 'All' || item.categoryId === categoryFilter;
      if (!matchesCategory) {
        return false;
      }

      if (!query) {
        return true;
      }

      return (
        item.reportName.toLowerCase().includes(query) ||
        item.categoryLabel.toLowerCase().includes(query) ||
        item.format.toLowerCase().includes(query)
      );
    });

    const dir = sortConfig.direction === 'asc' ? 1 : -1;
    return [...filtered].sort((a, b) => {
      return (
        String(a[sortConfig.key]).localeCompare(String(b[sortConfig.key])) * dir
      );
    });
  }, [history, searchTerm, categoryFilter, sortConfig]);

  const handleSort = (key) => {
    setSortConfig((prev) => {
      if (prev.key === key) {
        return {
          key,
          direction: prev.direction === 'asc' ? 'desc' : 'asc',
        };
      }
      return { key, direction: key === 'generatedDate' ? 'desc' : 'asc' };
    });
  };

  const hasActiveFilters = searchTerm.trim() !== '' || categoryFilter !== 'All';

  const resetFilters = () => {
    setSearchTerm('');
    setCategoryFilter('All');
  };

  return (
    <ChartCard
      title="Report History"
      subtitle="Search, filter by category, sort, and re-download generated reports"
      action={
        <span className="report-history__count">
          Showing {filteredAndSorted.length} of {history.length} reports
        </span>
      }
    >
      <div className="report-history__controls">
        <label
          className="report-history__search"
          aria-label="Search report history"
        >
          <span className="report-history__search-icon">
            <Icon name="search" size={16} />
          </span>
          <input
            type="search"
            className="report-history__search-input"
            placeholder="Search report name, category, or format..."
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
          />
        </label>

        <div className="report-history__filters">
          <label className="report-history__select-wrap">
            <span className="report-history__select-label">Category</span>
            <select
              className="report-history__select"
              value={categoryFilter}
              onChange={(event) => setCategoryFilter(event.target.value)}
              aria-label="Filter report history by category"
            >
              <option value="All">All Categories</option>
              {REPORT_CATEGORIES.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.title}
                </option>
              ))}
            </select>
          </label>

          {hasActiveFilters && (
            <button
              type="button"
              className="report-history__reset-btn"
              onClick={resetFilters}
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div className="report-history__empty">
          <p>No reports match your current search or category filter.</p>
          <button
            type="button"
            className="report-history__reset-btn"
            onClick={resetFilters}
          >
            Clear all filters
          </button>
        </div>
      ) : (
        <div className="report-history__scroll">
          <table className="report-history__table">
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
                        className={`report-history__sort-btn ${
                          isSorted ? 'report-history__sort-btn--active' : ''
                        }`}
                        onClick={() => handleSort(col.key)}
                      >
                        <span>{col.label}</span>
                        <span className="report-history__sort-icon">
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
                <th scope="col" className="report-history__th-action">
                  Action
                </th>
              </tr>
            </thead>

            <tbody>
              {filteredAndSorted.map((item) => (
                <tr key={item.id}>
                  <td className="report-history__name">{item.reportName}</td>
                  <td>
                    <span className="report-history__category-pill">
                      {item.categoryLabel}
                    </span>
                  </td>
                  <td className="report-history__date">
                    {formatDisplayDate(item.generatedDate)}
                  </td>
                  <td>
                    <span
                      className={`report-format-pill report-format-pill--${item.format.toLowerCase()}`}
                    >
                      {item.format}
                    </span>
                  </td>
                  <td>
                    <span className="report-status-pill">{item.status}</span>
                  </td>
                  <td className="report-history__td-action">
                    <button
                      type="button"
                      className="report-history__download-btn"
                      onClick={() => onDownloadReport(item)}
                      aria-label={`Download ${item.reportName} as ${item.format}`}
                    >
                      <Icon name="download" size={14} />
                      <span>Download</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </ChartCard>
  );
}

function formatDisplayDate(isoDate) {
  const [year, month, day] = isoDate.split('-').map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  });
}
