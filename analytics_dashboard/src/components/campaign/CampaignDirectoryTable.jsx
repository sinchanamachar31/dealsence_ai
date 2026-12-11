import { useMemo, useState } from 'react';
import {
  CAMPAIGN_CATEGORIES,
  CAMPAIGN_STATUSES,
} from '../../data/mockCampaignData';
import ChartCard from '../ui/ChartCard';
import Icon from '../ui/Icon';
import './CampaignDirectoryTable.css';

const COLUMNS = [
  { key: 'campaignName', label: 'Campaign Name', type: 'string' },
  { key: 'sellerName', label: 'Seller / Business', type: 'string' },
  { key: 'category', label: 'Category', type: 'string' },
  { key: 'budget', label: 'Budget', type: 'number' },
  { key: 'creatorCount', label: 'Creators', type: 'number' },
  { key: 'engagementRate', label: 'Engagement', type: 'number' },
  { key: 'startDate', label: 'Start Date', type: 'date' },
  { key: 'status', label: 'Status', type: 'string' },
];

export default function CampaignDirectoryTable({
  campaigns,
  selectedCategory,
  onCategoryChange,
}) {
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [sortConfig, setSortConfig] = useState({
    key: 'startDate',
    direction: 'desc',
  });

  const filteredAndSorted = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();

    const filtered = campaigns.filter((campaign) => {
      const matchesCategory =
        selectedCategory === 'All' || campaign.category === selectedCategory;
      const matchesStatus =
        statusFilter === 'All' || campaign.status === statusFilter;

      if (!matchesCategory || !matchesStatus) {
        return false;
      }

      if (!query) {
        return true;
      }

      return (
        campaign.campaignName.toLowerCase().includes(query) ||
        campaign.sellerName.toLowerCase().includes(query) ||
        campaign.category.toLowerCase().includes(query)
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
  }, [campaigns, searchTerm, selectedCategory, statusFilter, sortConfig]);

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
        key === 'creatorCount' ||
        key === 'engagementRate' ||
        key === 'startDate';
      return { key, direction: isDescDefault ? 'desc' : 'asc' };
    });
  };

  const hasActiveFilters =
    searchTerm.trim() !== '' ||
    selectedCategory !== 'All' ||
    statusFilter !== 'All';

  const resetFilters = () => {
    setSearchTerm('');
    setStatusFilter('All');
    onCategoryChange('All');
  };

  return (
    <ChartCard
      title="Campaign Directory"
      subtitle="Search, filter by status or category, and sort campaign records"
      action={
        <span className="cmp-table__count">
          Showing {filteredAndSorted.length} of {campaigns.length} campaigns
        </span>
      }
    >
      <div className="cmp-table__controls">
        <label className="cmp-table__search" aria-label="Search campaigns">
          <span className="cmp-table__search-icon">
            <Icon name="search" size={16} />
          </span>
          <input
            type="search"
            className="cmp-table__search-input"
            placeholder="Search campaign, seller, or category..."
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
          />
        </label>

        <div className="cmp-table__filters">
          <label className="cmp-table__select-wrap">
            <span className="cmp-table__select-label">Category</span>
            <select
              className="cmp-table__select"
              value={selectedCategory}
              onChange={(event) => onCategoryChange(event.target.value)}
              aria-label="Filter campaigns by category"
            >
              <option value="All">All Categories</option>
              {CAMPAIGN_CATEGORIES.map((category) => (
                <option key={category} value={category}>
                  {category}
                </option>
              ))}
            </select>
          </label>

          <label className="cmp-table__select-wrap">
            <span className="cmp-table__select-label">Status</span>
            <select
              className="cmp-table__select"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              aria-label="Filter campaigns by status"
            >
              <option value="All">All Statuses</option>
              {CAMPAIGN_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {status}
                </option>
              ))}
            </select>
          </label>

          {hasActiveFilters && (
            <button
              type="button"
              className="cmp-table__reset-btn"
              onClick={resetFilters}
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div className="cmp-table__empty">
          <p>No campaigns match your current search or filter criteria.</p>
          <button
            type="button"
            className="cmp-table__reset-btn"
            onClick={resetFilters}
          >
            Clear all filters
          </button>
        </div>
      ) : (
        <div className="cmp-table__scroll">
          <table className="cmp-table">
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
                        col.type === 'number' ? 'cmp-table__th--numeric' : ''
                      }
                    >
                      <button
                        type="button"
                        className={`cmp-table__sort-btn ${
                          isSorted ? 'cmp-table__sort-btn--active' : ''
                        }`}
                        onClick={() => handleSort(col.key)}
                      >
                        <span>{col.label}</span>
                        <span className="cmp-table__sort-icon">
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
              {filteredAndSorted.map((campaign) => (
                <tr key={campaign.id}>
                  <td className="cmp-table__name">{campaign.campaignName}</td>
                  <td className="cmp-table__seller">{campaign.sellerName}</td>
                  <td>
                    <span className="cmp-table__category-pill">
                      {campaign.category}
                    </span>
                  </td>
                  <td className="cmp-table__numeric cmp-table__budget">
                    ${campaign.budget.toLocaleString()}
                  </td>
                  <td className="cmp-table__numeric">{campaign.creatorCount}</td>
                  <td className="cmp-table__numeric cmp-table__engagement">
                    {campaign.engagementRate.toFixed(1)}%
                  </td>
                  <td className="cmp-table__date">
                    {formatDisplayDate(campaign.startDate)}
                  </td>
                  <td>
                    <span
                      className={`cmp-badge cmp-badge--${campaign.status.toLowerCase()}`}
                    >
                      {campaign.status}
                    </span>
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
