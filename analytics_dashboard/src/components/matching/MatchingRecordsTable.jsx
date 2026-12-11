import { useMemo, useState } from 'react';
import {
  getMatchQualityTier,
  MATCH_QUALITY_TIERS,
} from '../../data/mockMatchingData';
import ChartCard from '../ui/ChartCard';
import Icon from '../ui/Icon';
import './MatchingRecordsTable.css';

const COLUMNS = [
  { key: 'sellerName', label: 'Seller / Business', type: 'string' },
  { key: 'productCategory', label: 'Product Category', type: 'string' },
  { key: 'creatorName', label: 'Creator Name', type: 'string' },
  { key: 'creatorNiche', label: 'Creator Niche', type: 'string' },
  { key: 'matchScore', label: 'Match Score', type: 'number' },
  { key: 'engagementScore', label: 'Engagement', type: 'number' },
  { key: 'audienceScore', label: 'Audience', type: 'number' },
  { key: 'brandFitScore', label: 'Brand Fit', type: 'number' },
  { key: 'status', label: 'Match Status', type: 'string' },
];

export default function MatchingRecordsTable({
  records,
  selectedNiche,
  onNicheChange,
  selectedQuality,
  onQualityChange,
}) {
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [sortConfig, setSortConfig] = useState({
    key: 'matchScore',
    direction: 'desc',
  });

  const niches = useMemo(() => {
    const unique = Array.from(
      new Set(records.map((record) => record.creatorNiche))
    ).sort();
    return ['All', ...unique];
  }, [records]);

  const filteredAndSorted = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();

    const filtered = records.filter((record) => {
      const qualityTier = getMatchQualityTier(record.matchScore);
      const matchesNiche =
        selectedNiche === 'All' || record.creatorNiche === selectedNiche;
      const matchesQuality =
        selectedQuality === 'All' || qualityTier === selectedQuality;
      const matchesStatus =
        statusFilter === 'All' || record.status === statusFilter;

      if (!matchesNiche || !matchesQuality || !matchesStatus) {
        return false;
      }

      if (!query) {
        return true;
      }

      return (
        record.sellerName.toLowerCase().includes(query) ||
        record.productCategory.toLowerCase().includes(query) ||
        record.creatorName.toLowerCase().includes(query) ||
        record.creatorNiche.toLowerCase().includes(query)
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
    records,
    searchTerm,
    selectedNiche,
    selectedQuality,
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
        key === 'matchScore' ||
        key === 'engagementScore' ||
        key === 'audienceScore' ||
        key === 'brandFitScore';
      return { key, direction: isNumeric ? 'desc' : 'asc' };
    });
  };

  const hasActiveFilters =
    searchTerm.trim() !== '' ||
    selectedNiche !== 'All' ||
    selectedQuality !== 'All' ||
    statusFilter !== 'All';

  const resetFilters = () => {
    setSearchTerm('');
    setStatusFilter('All');
    onNicheChange('All');
    onQualityChange('All');
  };

  return (
    <ChartCard
      title="Matching Records"
      subtitle="Inspect seller–creator compatibility scores, filter by niche or quality tier, and sort"
      action={
        <span className="match-table__count">
          Showing {filteredAndSorted.length} of {records.length} matches
        </span>
      }
    >
      <div className="match-table__controls">
        <label className="match-table__search" aria-label="Search matches">
          <span className="match-table__search-icon">
            <Icon name="search" size={16} />
          </span>
          <input
            type="search"
            className="match-table__search-input"
            placeholder="Search seller, creator, category, or niche..."
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
          />
        </label>

        <div className="match-table__filters">
          <label className="match-table__select-wrap">
            <span className="match-table__select-label">Niche</span>
            <select
              className="match-table__select"
              value={selectedNiche}
              onChange={(event) => onNicheChange(event.target.value)}
              aria-label="Filter matches by creator niche"
            >
              {niches.map((niche) => (
                <option key={niche} value={niche}>
                  {niche === 'All' ? 'All Niches' : niche}
                </option>
              ))}
            </select>
          </label>

          <label className="match-table__select-wrap">
            <span className="match-table__select-label">Quality</span>
            <select
              className="match-table__select"
              value={selectedQuality}
              onChange={(event) => onQualityChange(event.target.value)}
              aria-label="Filter matches by match quality"
            >
              <option value="All">All Quality Tiers</option>
              {MATCH_QUALITY_TIERS.map((tier) => (
                <option key={tier.id} value={tier.id}>
                  {tier.label}
                </option>
              ))}
            </select>
          </label>

          <label className="match-table__select-wrap">
            <span className="match-table__select-label">Status</span>
            <select
              className="match-table__select"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              aria-label="Filter matches by status"
            >
              <option value="All">All Statuses</option>
              <option value="Successful">Successful</option>
              <option value="Pending">Pending</option>
              <option value="Unsuccessful">Unsuccessful</option>
            </select>
          </label>

          {hasActiveFilters && (
            <button
              type="button"
              className="match-table__reset-btn"
              onClick={resetFilters}
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div className="match-table__empty">
          <p>No matching records satisfy your current filters.</p>
          <button
            type="button"
            className="match-table__reset-btn"
            onClick={resetFilters}
          >
            Clear all filters
          </button>
        </div>
      ) : (
        <div className="match-table__scroll">
          <table className="match-table">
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
                        col.type === 'number' ? 'match-table__th--numeric' : ''
                      }
                    >
                      <button
                        type="button"
                        className={`match-table__sort-btn ${
                          isSorted ? 'match-table__sort-btn--active' : ''
                        }`}
                        onClick={() => handleSort(col.key)}
                      >
                        <span>{col.label}</span>
                        <span className="match-table__sort-icon">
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
              {filteredAndSorted.map((record) => {
                const tier = getMatchQualityTier(record.matchScore);
                return (
                  <tr key={record.id}>
                    <td className="match-table__seller">{record.sellerName}</td>
                    <td className="match-table__category">
                      {record.productCategory}
                    </td>
                    <td className="match-table__creator">
                      {record.creatorName}
                    </td>
                    <td>
                      <span className="match-table__niche-pill">
                        {record.creatorNiche}
                      </span>
                    </td>
                    <td className="match-table__numeric">
                      <span
                        className={`match-score-pill match-score-pill--${tier.toLowerCase()}`}
                      >
                        {record.matchScore}
                      </span>
                    </td>
                    <td className="match-table__numeric">
                      {record.engagementScore}
                    </td>
                    <td className="match-table__numeric">
                      {record.audienceScore}
                    </td>
                    <td className="match-table__numeric">
                      {record.brandFitScore}
                    </td>
                    <td>
                      <span
                        className={`match-badge match-badge--${record.status.toLowerCase()}`}
                      >
                        {record.status}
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
