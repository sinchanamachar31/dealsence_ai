import { useMemo, useState } from 'react';
import ChartCard from '../ui/ChartCard';
import Icon from '../ui/Icon';
import './SellerDataTable.css';

const COLUMNS = [
  { key: 'sellerName', label: 'Seller Name', type: 'string' },
  { key: 'businessName', label: 'Business Name', type: 'string' },
  { key: 'category', label: 'Category', type: 'string' },
  { key: 'location', label: 'Location', type: 'string' },
  { key: 'campaignCount', label: 'Campaigns', type: 'number' },
  { key: 'totalBudget', label: 'Total Budget', type: 'number' },
  { key: 'status', label: 'Account Status', type: 'string' },
];

export default function SellerDataTable({
  sellers,
  selectedCategory,
  onCategoryChange,
}) {
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [sortConfig, setSortConfig] = useState({
    key: 'totalBudget',
    direction: 'desc',
  });

  const categories = useMemo(() => {
    const unique = Array.from(new Set(sellers.map((s) => s.category))).sort();
    return ['All', ...unique];
  }, [sellers]);

  const filteredAndSorted = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();

    const filtered = sellers.filter((seller) => {
      const matchesCategory =
        selectedCategory === 'All' || seller.category === selectedCategory;
      const matchesStatus =
        statusFilter === 'All' || seller.status === statusFilter;

      if (!matchesCategory || !matchesStatus) {
        return false;
      }

      if (!query) {
        return true;
      }

      return (
        seller.sellerName.toLowerCase().includes(query) ||
        seller.businessName.toLowerCase().includes(query) ||
        seller.category.toLowerCase().includes(query) ||
        seller.location.toLowerCase().includes(query)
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
  }, [sellers, searchTerm, selectedCategory, statusFilter, sortConfig]);

  const handleSort = (key) => {
    setSortConfig((prev) => {
      if (prev.key === key) {
        return {
          key,
          direction: prev.direction === 'asc' ? 'desc' : 'asc',
        };
      }
      const isNumeric = key === 'campaignCount' || key === 'totalBudget';
      return { key, direction: isNumeric ? 'desc' : 'asc' };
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
      title="Seller Directory"
      subtitle="Search, filter by category, and sort registered marketplace sellers"
      action={
        <span className="seller-table__count">
          Showing {filteredAndSorted.length} of {sellers.length} sellers
        </span>
      }
    >
      <div className="seller-table__controls">
        <label className="seller-table__search" aria-label="Search sellers">
          <span className="seller-table__search-icon">
            <Icon name="search" size={16} />
          </span>
          <input
            type="search"
            className="seller-table__search-input"
            placeholder="Search seller, business, category, or city..."
            value={searchTerm}
            onChange={(event) => setSearchTerm(event.target.value)}
          />
        </label>

        <div className="seller-table__filters">
          <label className="seller-table__select-wrap">
            <span className="seller-table__select-label">Category</span>
            <select
              className="seller-table__select"
              value={selectedCategory}
              onChange={(event) => onCategoryChange(event.target.value)}
              aria-label="Filter sellers by category"
            >
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat === 'All' ? 'All Categories' : cat}
                </option>
              ))}
            </select>
          </label>

          <label className="seller-table__select-wrap">
            <span className="seller-table__select-label">Status</span>
            <select
              className="seller-table__select"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              aria-label="Filter sellers by account status"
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
              className="seller-table__reset-btn"
              onClick={resetFilters}
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div className="seller-table__empty">
          <p>No sellers match your search or category filter.</p>
          <button
            type="button"
            className="seller-table__reset-btn"
            onClick={resetFilters}
          >
            Clear all filters
          </button>
        </div>
      ) : (
        <div className="seller-table__scroll">
          <table className="seller-table">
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
                        col.type === 'number' ? 'seller-table__th--numeric' : ''
                      }
                    >
                      <button
                        type="button"
                        className={`seller-table__sort-btn ${
                          isSorted ? 'seller-table__sort-btn--active' : ''
                        }`}
                        onClick={() => handleSort(col.key)}
                      >
                        <span>{col.label}</span>
                        <span className="seller-table__sort-icon">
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
              {filteredAndSorted.map((seller) => (
                <tr key={seller.id}>
                  <td className="seller-table__seller-name">
                    {seller.sellerName}
                  </td>
                  <td className="seller-table__business">
                    {seller.businessName}
                  </td>
                  <td>
                    <span className="seller-table__category-pill">
                      {seller.category}
                    </span>
                  </td>
                  <td className="seller-table__location">{seller.location}</td>
                  <td className="seller-table__numeric">
                    {seller.campaignCount}
                  </td>
                  <td className="seller-table__numeric seller-table__budget">
                    ${seller.totalBudget.toLocaleString()}
                  </td>
                  <td>
                    <span
                      className={`seller-badge seller-badge--${seller.status.toLowerCase()}`}
                    >
                      {seller.status}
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
