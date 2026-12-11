import { useMemo, useState } from 'react';
import {
  matchesRoiRange,
  ROI_CATEGORIES,
  ROI_RANGE_OPTIONS,
  ROI_STATUSES,
} from '../../data/mockCampaignROIData';
import ChartCard from '../ui/ChartCard';
import Icon from '../ui/Icon';
import './CampaignRoiTable.css';

const COLUMNS = [
  { key: 'campaignId', label: 'Campaign ID', type: 'string' },
  { key: 'campaignName', label: 'Campaign Name', type: 'string' },
  { key: 'seller', label: 'Seller', type: 'string' },
  { key: 'category', label: 'Category', type: 'string' },
  { key: 'budget', label: 'Budget', type: 'number' },
  { key: 'actualSpend', label: 'Actual Spend', type: 'number' },
  { key: 'estimatedRevenue', label: 'Est. Revenue (Sim.)', type: 'number' },
  { key: 'engagements', label: 'Engagement', type: 'number' },
  { key: 'conversions', label: 'Conversions', type: 'number' },
  { key: 'estimatedRoi', label: 'Est. ROI (Sim.)', type: 'nullableNumber' },
  { key: 'status', label: 'Status', type: 'string' },
];

export default function CampaignRoiTable({
  records,
  selectedCampaignId,
  onSelectCampaign,
  selectedCategory,
  onCategoryChange,
  selectedStatus,
  onStatusChange,
  selectedRoiRange,
  onRoiRangeChange,
  searchQuery,
  onSearchChange,
}) {
  const [sortConfig, setSortConfig] = useState({
    key: 'estimatedRoi',
    direction: 'desc',
  });

  const filteredAndSorted = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();

    const filtered = records.filter((record) => {
      const matchesCat =
        selectedCategory === 'All' || record.category === selectedCategory;
      const matchesStat =
        selectedStatus === 'All' || record.status === selectedStatus;
      const matchesRoi = matchesRoiRange(record.estimatedRoi, selectedRoiRange);

      if (!matchesCat || !matchesStat || !matchesRoi) {
        return false;
      }

      if (!query) {
        return true;
      }

      return (
        record.campaignId.toLowerCase().includes(query) ||
        record.campaignName.toLowerCase().includes(query) ||
        record.seller.toLowerCase().includes(query) ||
        record.category.toLowerCase().includes(query)
      );
    });

    const column = COLUMNS.find((col) => col.key === sortConfig.key);
    const dir = sortConfig.direction === 'asc' ? 1 : -1;

    return [...filtered].sort((a, b) => {
      if (column?.type === 'nullableNumber') {
        const av = a[sortConfig.key];
        const bv = b[sortConfig.key];
        if (av === null && bv === null) return 0;
        if (av === null) return 1;
        if (bv === null) return -1;
        return (av - bv) * dir;
      }
      if (column?.type === 'number') {
        return (a[sortConfig.key] - b[sortConfig.key]) * dir;
      }
      return (
        String(a[sortConfig.key]).localeCompare(String(b[sortConfig.key])) * dir
      );
    });
  }, [
    records,
    searchQuery,
    selectedCategory,
    selectedStatus,
    selectedRoiRange,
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
      const isDescDefault =
        key === 'budget' ||
        key === 'actualSpend' ||
        key === 'estimatedRevenue' ||
        key === 'engagements' ||
        key === 'conversions' ||
        key === 'estimatedRoi';
      return { key, direction: isDescDefault ? 'desc' : 'asc' };
    });
  };

  const hasActiveFilters =
    searchQuery.trim() !== '' ||
    selectedCategory !== 'All' ||
    selectedStatus !== 'All' ||
    selectedRoiRange !== 'all';

  const resetFilters = () => {
    onSearchChange('');
    onCategoryChange('All');
    onStatusChange('All');
    onRoiRangeChange('all');
  };

  return (
    <ChartCard
      title="Campaign ROI Performance"
      subtitle="All revenue and ROI figures are simulated estimates — select any row for detail breakdown"
      action={
        <span className="roi-table__count">
          Showing {filteredAndSorted.length} of {records.length} campaigns
        </span>
      }
    >
      <div className="roi-table__controls">
        <label className="roi-table__search" aria-label="Search campaigns">
          <span className="roi-table__search-icon">
            <Icon name="search" size={16} />
          </span>
          <input
            type="search"
            className="roi-table__search-input"
            placeholder="Search campaign ID, name, or seller..."
            value={searchQuery}
            onChange={(event) => onSearchChange(event.target.value)}
          />
        </label>

        <div className="roi-table__filters">
          <label className="roi-table__select-wrap">
            <span className="roi-table__select-label">Category</span>
            <select
              className="roi-table__select"
              value={selectedCategory}
              onChange={(event) => onCategoryChange(event.target.value)}
              aria-label="Filter campaigns by category"
            >
              <option value="All">All Categories</option>
              {ROI_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </label>

          <label className="roi-table__select-wrap">
            <span className="roi-table__select-label">Status</span>
            <select
              className="roi-table__select"
              value={selectedStatus}
              onChange={(event) => onStatusChange(event.target.value)}
              aria-label="Filter campaigns by status"
            >
              <option value="All">All Statuses</option>
              {ROI_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {status}
                </option>
              ))}
            </select>
          </label>

          <label className="roi-table__select-wrap">
            <span className="roi-table__select-label">ROI Range</span>
            <select
              className="roi-table__select"
              value={selectedRoiRange}
              onChange={(event) => onRoiRangeChange(event.target.value)}
              aria-label="Filter campaigns by ROI range"
            >
              {ROI_RANGE_OPTIONS.map((opt) => (
                <option key={opt.id} value={opt.id}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          {hasActiveFilters && (
            <button
              type="button"
              className="roi-table__reset-btn"
              onClick={resetFilters}
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div className="roi-table__empty">
          <p>No campaigns match your current search or filter settings.</p>
          <button
            type="button"
            className="roi-table__reset-btn"
            onClick={resetFilters}
          >
            Clear all filters
          </button>
        </div>
      ) : (
        <div className="roi-table__scroll">
          <table className="roi-table">
            <thead>
              <tr>
                {COLUMNS.map((col) => {
                  const isSorted = sortConfig.key === col.key;
                  const ariaSort = isSorted
                    ? sortConfig.direction === 'asc'
                      ? 'ascending'
                      : 'descending'
                    : 'none';
                  const isNum =
                    col.type === 'number' || col.type === 'nullableNumber';

                  return (
                    <th
                      key={col.key}
                      scope="col"
                      aria-sort={ariaSort}
                      className={isNum ? 'roi-table__th--numeric' : ''}
                    >
                      <button
                        type="button"
                        className={`roi-table__sort-btn ${
                          isSorted ? 'roi-table__sort-btn--active' : ''
                        }`}
                        onClick={() => handleSort(col.key)}
                      >
                        <span>{col.label}</span>
                        <span className="roi-table__sort-icon">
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
              {filteredAndSorted.map((row) => {
                const isSelected = row.campaignId === selectedCampaignId;
                const roiTone =
                  row.estimatedRoi === null
                    ? 'na'
                    : row.estimatedRoi >= 100
                      ? 'high'
                      : row.estimatedRoi >= 0
                        ? 'positive'
                        : 'negative';

                return (
                  <tr
                    key={row.campaignId}
                    className={isSelected ? 'roi-table__row--selected' : ''}
                    onClick={() => onSelectCampaign(row.campaignId)}
                  >
                    <td className="roi-table__id">{row.campaignId}</td>
                    <td>
                      <button
                        type="button"
                        className="roi-table__name-btn"
                        onClick={(event) => {
                          event.stopPropagation();
                          onSelectCampaign(row.campaignId);
                        }}
                        aria-pressed={isSelected}
                      >
                        {row.campaignName}
                      </button>
                    </td>
                    <td className="roi-table__seller">{row.seller}</td>
                    <td>
                      <span className="roi-table__category-pill">
                        {row.category}
                      </span>
                    </td>
                    <td className="roi-table__numeric">
                      ${row.budget.toLocaleString()}
                    </td>
                    <td className="roi-table__numeric">
                      ${row.actualSpend.toLocaleString()}
                    </td>
                    <td className="roi-table__numeric roi-table__rev">
                      ${row.estimatedRevenue.toLocaleString()}
                    </td>
                    <td className="roi-table__numeric">
                      {row.engagements.toLocaleString()}
                    </td>
                    <td className="roi-table__numeric">
                      {row.conversions.toLocaleString()}
                    </td>
                    <td className="roi-table__numeric">
                      <span className={`roi-pill roi-pill--${roiTone}`}>
                        {row.estimatedRoi !== null
                          ? `${row.estimatedRoi.toFixed(1)}%`
                          : 'N/A'}
                      </span>
                    </td>
                    <td>
                      <span
                        className={`roi-status-badge roi-status-badge--${row.status.toLowerCase()}`}
                      >
                        {row.status}
                      </span>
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
