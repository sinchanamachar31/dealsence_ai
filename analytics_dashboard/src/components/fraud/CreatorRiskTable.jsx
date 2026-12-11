import { useMemo, useState } from 'react';
import ChartCard from '../ui/ChartCard';
import Icon from '../ui/Icon';
import './CreatorRiskTable.css';

const COLUMNS = [
  { key: 'creatorId', label: 'Creator ID', type: 'string' },
  { key: 'creatorName', label: 'Creator Name', type: 'string' },
  { key: 'niche', label: 'Niche', type: 'string' },
  { key: 'engagementRate', label: 'Engagement', type: 'number' },
  { key: 'fakeFollowerPct', label: 'Fake Followers', type: 'number' },
  { key: 'riskScore', label: 'Risk Score', type: 'number' },
  { key: 'riskLevel', label: 'Risk Level', type: 'string' },
  { key: 'detectionReason', label: 'Detection Reason', type: 'string' },
];

export default function CreatorRiskTable({
  creators,
  selectedCreatorId,
  onSelectCreator,
  selectedNiche,
  onNicheChange,
  selectedRiskLevel,
  onRiskLevelChange,
  searchQuery,
  onSearchChange,
}) {
  const [sortConfig, setSortConfig] = useState({
    key: 'riskScore',
    direction: 'desc',
  });

  const niches = useMemo(() => {
    const unique = Array.from(new Set(creators.map((c) => c.niche))).sort();
    return ['All', ...unique];
  }, [creators]);

  const filteredAndSorted = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();

    const filtered = creators.filter((creator) => {
      const matchesNiche =
        selectedNiche === 'All' || creator.niche === selectedNiche;
      const matchesRisk =
        selectedRiskLevel === 'All' || creator.riskLevel === selectedRiskLevel;

      if (!matchesNiche || !matchesRisk) {
        return false;
      }

      if (!query) {
        return true;
      }

      return (
        creator.creatorId.toLowerCase().includes(query) ||
        creator.creatorName.toLowerCase().includes(query) ||
        creator.niche.toLowerCase().includes(query) ||
        creator.detectionReason.toLowerCase().includes(query)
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
  }, [creators, searchQuery, selectedNiche, selectedRiskLevel, sortConfig]);

  const handleSort = (key) => {
    setSortConfig((prev) => {
      if (prev.key === key) {
        return {
          key,
          direction: prev.direction === 'asc' ? 'desc' : 'asc',
        };
      }
      const isNumeric =
        key === 'riskScore' ||
        key === 'fakeFollowerPct' ||
        key === 'engagementRate';
      return { key, direction: isNumeric ? 'desc' : 'asc' };
    });
  };

  const hasActiveFilters =
    searchQuery.trim() !== '' ||
    selectedNiche !== 'All' ||
    selectedRiskLevel !== 'All';

  const resetFilters = () => {
    onSearchChange('');
    onNicheChange('All');
    onRiskLevelChange('All');
  };

  return (
    <ChartCard
      title="Creator Risk Analysis"
      subtitle="Select any creator row to view the full rule-based risk explanation"
      action={
        <span className="risk-table__count">
          Showing {filteredAndSorted.length} of {creators.length} creators
        </span>
      }
    >
      <div className="risk-table__controls">
        <label className="risk-table__search" aria-label="Search creators">
          <span className="risk-table__search-icon">
            <Icon name="search" size={16} />
          </span>
          <input
            type="search"
            className="risk-table__search-input"
            placeholder="Search creator ID, name, niche, or reason..."
            value={searchQuery}
            onChange={(event) => onSearchChange(event.target.value)}
          />
        </label>

        <div className="risk-table__filters">
          <label className="risk-table__select-wrap">
            <span className="risk-table__select-label">Risk Level</span>
            <select
              className="risk-table__select"
              value={selectedRiskLevel}
              onChange={(event) => onRiskLevelChange(event.target.value)}
              aria-label="Filter creators by risk level"
            >
              <option value="All">All Risk Levels</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
          </label>

          <label className="risk-table__select-wrap">
            <span className="risk-table__select-label">Niche</span>
            <select
              className="risk-table__select"
              value={selectedNiche}
              onChange={(event) => onNicheChange(event.target.value)}
              aria-label="Filter creators by niche"
            >
              {niches.map((niche) => (
                <option key={niche} value={niche}>
                  {niche === 'All' ? 'All Niches' : niche}
                </option>
              ))}
            </select>
          </label>

          {hasActiveFilters && (
            <button
              type="button"
              className="risk-table__reset-btn"
              onClick={resetFilters}
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div className="risk-table__empty">
          <p>No creator records match your current filters.</p>
          <button
            type="button"
            className="risk-table__reset-btn"
            onClick={resetFilters}
          >
            Clear all filters
          </button>
        </div>
      ) : (
        <div className="risk-table__scroll">
          <table className="risk-table">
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
                        col.type === 'number' ? 'risk-table__th--numeric' : ''
                      }
                    >
                      <button
                        type="button"
                        className={`risk-table__sort-btn ${
                          isSorted ? 'risk-table__sort-btn--active' : ''
                        }`}
                        onClick={() => handleSort(col.key)}
                      >
                        <span>{col.label}</span>
                        <span className="risk-table__sort-icon">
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
                const isSelected = creator.creatorId === selectedCreatorId;
                return (
                  <tr
                    key={creator.creatorId}
                    className={isSelected ? 'risk-table__row--selected' : ''}
                    onClick={() => onSelectCreator(creator.creatorId)}
                  >
                    <td className="risk-table__id">{creator.creatorId}</td>
                    <td>
                      <button
                        type="button"
                        className="risk-table__name-btn"
                        onClick={(event) => {
                          event.stopPropagation();
                          onSelectCreator(creator.creatorId);
                        }}
                        aria-pressed={isSelected}
                      >
                        {creator.creatorName}
                      </button>
                    </td>
                    <td>
                      <span className="risk-table__niche-pill">
                        {creator.niche}
                      </span>
                    </td>
                    <td className="risk-table__numeric">
                      {creator.engagementRate.toFixed(1)}%
                    </td>
                    <td className="risk-table__numeric">
                      {creator.fakeFollowerPct}%
                    </td>
                    <td className="risk-table__numeric">
                      <span
                        className={`risk-score-pill risk-score-pill--${creator.riskLevel.toLowerCase()}`}
                      >
                        {creator.riskScore}
                      </span>
                    </td>
                    <td>
                      <span
                        className={`risk-sev risk-sev--${creator.riskLevel.toLowerCase()}`}
                      >
                        {creator.riskLevel}
                      </span>
                    </td>
                    <td className="risk-table__reason">
                      {creator.detectionReason}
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
