import { useMemo, useState } from 'react';
import {
  CREATOR_NICHES,
  FOLLOWER_TIERS,
  getFollowerTier,
} from '../../data/mockCreatorData';
import ChartCard from '../ui/ChartCard';
import Icon from '../ui/Icon';
import './CreatorDirectoryTable.css';

const COLUMNS = [
  { key: 'creatorName', label: 'Creator Name', type: 'string' },
  { key: 'username', label: 'Username', type: 'string' },
  { key: 'niche', label: 'Niche', type: 'string' },
  { key: 'followers', label: 'Followers', type: 'number' },
  { key: 'engagementRate', label: 'Engagement', type: 'number' },
  { key: 'location', label: 'Location', type: 'string' },
  { key: 'collaborationCount', label: 'Collaborations', type: 'number' },
  { key: 'status', label: 'Account Status', type: 'string' },
];

export default function CreatorDirectoryTable({
  creators,
  selectedNiche,
  onNicheChange,
  selectedTier,
  onTierChange,
}) {
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [sortConfig, setSortConfig] = useState({
    key: 'followers',
    direction: 'desc',
  });

  const filteredAndSorted = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();

    const filtered = creators.filter((creator) => {
      const tier = getFollowerTier(creator.followers);
      const matchesNiche =
        selectedNiche === 'All' || creator.niche === selectedNiche;
      const matchesTier = selectedTier === 'All' || tier === selectedTier;
      const matchesStatus =
        statusFilter === 'All' || creator.status === statusFilter;

      if (!matchesNiche || !matchesTier || !matchesStatus) {
        return false;
      }

      if (!query) {
        return true;
      }

      return (
        creator.creatorName.toLowerCase().includes(query) ||
        creator.username.toLowerCase().includes(query) ||
        creator.niche.toLowerCase().includes(query) ||
        creator.location.toLowerCase().includes(query)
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
  }, [
    creators,
    searchTerm,
    selectedNiche,
    selectedTier,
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
      const isNumeric =
        key === 'followers' ||
        key === 'engagementRate' ||
        key === 'collaborationCount';
      return { key, direction: isNumeric ? 'desc' : 'asc' };
    });
  };

  const hasActiveFilters =
    searchTerm.trim() !== '' ||
    selectedNiche !== 'All' ||
    selectedTier !== 'All' ||
    statusFilter !== 'All';

  const resetFilters = () => {
    setSearchTerm('');
    setStatusFilter('All');
    onNicheChange('All');
    onTierChange('All');
  };

  return (
    <ChartCard
      title="Creator Directory"
      subtitle="Search, filter by niche or follower tier, and sort registered creators"
      action={
        <span className="creator-table__count">
          Showing {filteredAndSorted.length} of {creators.length} creators
        </span>
      }
    >
      <div className="creator-table__controls">
        <label className="creator-table__search" aria-label="Search creators">
          <span className="creator-table__search-icon">
            <Icon name="search" size={16} />
          </span>
          <input
            type="search"
            className="creator-table__search-input"
            placeholder="Search creator, @username, niche, or city..."
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
          />
        </label>

        <div className="creator-table__filters">
          <label className="creator-table__select-wrap">
            <span className="creator-table__select-label">Niche</span>
            <select
              className="creator-table__select"
              value={selectedNiche}
              onChange={(event) => onNicheChange(event.target.value)}
              aria-label="Filter creators by niche"
            >
              <option value="All">All Niches</option>
              {CREATOR_NICHES.map((niche) => (
                <option key={niche} value={niche}>
                  {niche}
                </option>
              ))}
            </select>
          </label>

          <label className="creator-table__select-wrap">
            <span className="creator-table__select-label">Tier</span>
            <select
              className="creator-table__select"
              value={selectedTier}
              onChange={(event) => onTierChange(event.target.value)}
              aria-label="Filter creators by follower tier"
            >
              <option value="All">All Tiers</option>
              {FOLLOWER_TIERS.map((tier) => (
                <option key={tier.id} value={tier.id}>
                  {tier.label}
                </option>
              ))}
            </select>
          </label>

          <label className="creator-table__select-wrap">
            <span className="creator-table__select-label">Status</span>
            <select
              className="creator-table__select"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              aria-label="Filter creators by account status"
            >
              <option value="All">All Statuses</option>
              <option value="Active">Active</option>
              <option value="Pending">Pending</option>
              <option value="Inactive">Inactive</option>
            </select>
          </label>

          {hasActiveFilters && (
            <button
              type="button"
              className="creator-table__reset-btn"
              onClick={resetFilters}
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div className="creator-table__empty">
          <p>No creators match your current search or filter selection.</p>
          <button
            type="button"
            className="creator-table__reset-btn"
            onClick={resetFilters}
          >
            Clear all filters
          </button>
        </div>
      ) : (
        <div className="creator-table__scroll">
          <table className="creator-table">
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
                        col.type === 'number'
                          ? 'creator-table__th--numeric'
                          : ''
                      }
                    >
                      <button
                        type="button"
                        className={`creator-table__sort-btn ${
                          isSorted ? 'creator-table__sort-btn--active' : ''
                        }`}
                        onClick={() => handleSort(col.key)}
                      >
                        <span>{col.label}</span>
                        <span className="creator-table__sort-icon">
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
              {filteredAndSorted.map((creator) => {
                const tier = getFollowerTier(creator.followers);
                return (
                  <tr key={creator.id}>
                    <td className="creator-table__name">
                      {creator.creatorName}
                    </td>
                    <td className="creator-table__username">
                      {creator.username}
                    </td>
                    <td>
                      <span className="creator-table__niche-pill">
                        {creator.niche}
                      </span>
                    </td>
                    <td className="creator-table__numeric">
                      <span className="creator-table__followers">
                        {formatFollowers(creator.followers)}
                      </span>
                      <span className="creator-table__tier-tag">{tier}</span>
                    </td>
                    <td className="creator-table__numeric creator-table__engagement">
                      {creator.engagementRate.toFixed(1)}%
                    </td>
                    <td className="creator-table__location">
                      {creator.location}
                    </td>
                    <td className="creator-table__numeric">
                      {creator.collaborationCount}
                    </td>
                    <td>
                      <span
                        className={`creator-badge creator-badge--${creator.status.toLowerCase()}`}
                      >
                        {creator.status}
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

function formatFollowers(count) {
  if (count >= 1000000) {
    return `${(count / 1000000).toFixed(2).replace(/\.00$/, '')}M`;
  }
  if (count >= 1000) {
    return `${(count / 1000).toFixed(1).replace(/\.0$/, '')}K`;
  }
  return count.toLocaleString();
}
