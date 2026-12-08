import React, { useMemo, useState } from 'react';
import { Button, FormControlLabel, MenuItem, Switch, TextField } from '@mui/material';
import DataTable from '../../components/DataTable';
import { Alert } from '@mui/material';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import ScoreBadge from '../../components/ScoreBadge';
import useApiData from '../../hooks/useApiData';
import { useSession } from '../../context/SessionContext';
import { formatCurrency, formatPercent } from '../../utils/format';
import AssignPromotionDialog from './AssignPromotionDialog';

export default function CreatorsPage() {
  const { session } = useSession();
  const [niche, setNiche] = useState('');
  const [minDemandScore, setMinDemandScore] = useState('');
  const [availableOnly, setAvailableOnly] = useState(true);
  const [sortBy, setSortBy] = useState('promotion_fit_score');
  const [filterError, setFilterError] = useState('');
  const [filters, setFilters] = useState({
    niche: '',
    min_demand_score: '',
    available_only: true,
    sort_by: 'promotion_fit_score',
  });
  const query = new URLSearchParams({
    available_only: String(filters.available_only),
    sort_by: filters.sort_by,
    limit: '200',
  });
  if (filters.niche) query.set('niche', filters.niche);
  if (filters.min_demand_score !== '') query.set('min_demand_score', filters.min_demand_score);

  const { data: creators, loading, error, retry } = useApiData(`/api/enterprise/creators?${query}`);
  const { data: allPromotions, loading: promotionsLoading, error: promotionsError } = useApiData(
    `/api/enterprise/promotions?enterprise_id=${session.enterpriseId}`,
  );
  const [selectedCreator, setSelectedCreator] = useState(null);

  const promotions = useMemo(
    () => (allPromotions || []).filter((item) => item.status.toLowerCase() === 'active'),
    [allPromotions],
  );

  const applyFilters = (event) => {
    event.preventDefault();
    const minValue = minDemandScore === '' ? '' : Number(minDemandScore);
    if (minDemandScore !== '' && (!Number.isFinite(minValue) || minValue < 0)) {
      setFilterError('Minimum demand score must be a non-negative number.');
      return;
    }
    setFilterError('');
    setFilters({
      niche: niche.trim(),
      min_demand_score: minValue === '' ? '' : String(minValue),
      available_only: availableOnly,
      sort_by: sortBy,
    });
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Find creators</h1>
          <p>Filter available profiles and review audience-fit evidence.</p>
        </div>
      </div>
      <form className="filter-row" onSubmit={applyFilters}>
        <TextField
          size="small"
          label="Niche"
          value={niche}
          onChange={(event) => setNiche(event.target.value)}
        />
        <TextField
          size="small"
          type="number"
          label="Minimum demand score"
          value={minDemandScore}
          onChange={(event) => setMinDemandScore(event.target.value)}
          inputProps={{ min: 0, step: '0.1' }}
        />
        <TextField
          size="small"
          select
          label="Sort by"
          value={sortBy}
          onChange={(event) => setSortBy(event.target.value)}
          sx={{ minWidth: 190 }}
        >
          <MenuItem value="promotion_fit_score">Promotion fit</MenuItem>
          <MenuItem value="audience_demand_score">Demand score</MenuItem>
          <MenuItem value="follower_count">Followers</MenuItem>
          <MenuItem value="engagement_rate">Engagement rate</MenuItem>
        </TextField>
        <FormControlLabel
          control={<Switch checked={availableOnly} onChange={(event) => setAvailableOnly(event.target.checked)} />}
          label="Available only"
        />
        <Button type="submit" variant="contained">Apply filters</Button>
      </form>
      {filterError && <Alert severity="error" sx={{ mb: 2 }}>{filterError}</Alert>}
      <ErrorBanner error={error || promotionsError} onRetry={retry} />
      {(loading || promotionsLoading) ? (
        <LoadingSkeleton rows={6} />
      ) : creators?.length ? (
        <DataTable
          rows={creators}
          columns={[
            { key: 'creator_name', label: 'Creator' },
            { key: 'creator_handle', label: 'Handle' },
            { key: 'niche', label: 'Niche' },
            { key: 'followers', label: 'Followers' },
            { key: 'engagement_rate', label: 'Engagement', render: (row) => formatPercent(row.engagement_rate) },
            { key: 'audience_demand_score', label: 'Demand', render: (row) => <ScoreBadge score={row.audience_demand_score} label="Demand score" /> },
            { key: 'promotion_fit_score', label: 'Fit', render: (row) => <ScoreBadge score={row.promotion_fit_score} label="Fit score" /> },
            { key: 'recommended_fee', label: 'Recommended fee', render: (row) => formatCurrency(row.recommended_fee) },
            {
              key: 'assign',
              label: 'Action',
              sortable: false,
              render: (row) => (
                <Button
                  size="small"
                  variant="outlined"
                  disabled={!row.available_for_promo || promotions.length === 0}
                  onClick={() => setSelectedCreator(row)}
                >
                  Assign promotion
                </Button>
              ),
            },
          ]}
        />
      ) : (
        <EmptyState title="No creators match these filters" description="Adjust the niche, demand score, or availability filters." />
      )}
      {selectedCreator && (
        <AssignPromotionDialog
          creator={selectedCreator}
          promotions={promotions}
          onClose={() => setSelectedCreator(null)}
          onAssigned={() => {
            setSelectedCreator(null);
            retry();
          }}
        />
      )}
    </>
  );
}
