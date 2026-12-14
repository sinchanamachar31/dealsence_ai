import React, { useEffect, useMemo, useState } from 'react';
import {
  Button,
  Checkbox,
  FormControlLabel,
  MenuItem,
  Stack,
  TextField,
} from '@mui/material';
import { apiPost } from '../../api/client';
import AssignPromotionDialog from '../enterprise/AssignPromotionDialog';
import DataTable from '../../components/DataTable';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import ScoreBadge from '../../components/ScoreBadge';
import useApiData from '../../hooks/useApiData';
import { formatCurrency } from '../../utils/format';
import EvidenceConfidenceBadge from './EvidenceConfidenceBadge';
import MatchAutopsyDrawer from './MatchAutopsyDrawer';

const objectives = [
  { value: 'max_reach', label: 'Maximize reach' },
  { value: 'min_cost_per_click', label: 'Minimize cost per click' },
  { value: 'max_engagement', label: 'Maximize engagement' },
];

export default function MatchWorkbenchPage() {
  const { data: enterprises, loading: enterprisesLoading, error: enterprisesError } = useApiData(
    '/api/enterprise/enterprises',
  );
  const { data: allPromotions, loading: promotionsLoading, error: promotionsError } = useApiData(
    '/api/enterprise/promotions',
  );
  const [enterpriseId, setEnterpriseId] = useState('');
  const [promotionId, setPromotionId] = useState('');
  const [form, setForm] = useState({
    product_name: '',
    category: '',
    description: '',
    budget: '',
    objective: 'max_reach',
    target_age_range: '',
    target_gender: '',
    target_interests: '',
    target_location: '',
    strict_budget: false,
  });
  const [results, setResults] = useState([]);
  const [diagnostics, setDiagnostics] = useState({});
  const showRanking = ({ results: rows, matching_mode, model_name, fallback_used, embedding_engine }) => {
    setResults(rows || []);
    setDiagnostics({ matching_mode, model_name, fallback_used, embedding_engine });
  };
  const interests = form.target_interests.split(',').map((value) => value.trim()).filter(Boolean);
  const [activeObjective, setActiveObjective] = useState('max_reach');
  const [lastInput, setLastInput] = useState(null);
  const [rankChanges, setRankChanges] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [selectedCreatorId, setSelectedCreatorId] = useState(null);
  const [creatorToAssign, setCreatorToAssign] = useState(null);

  useEffect(() => {
    if (enterpriseId || !enterprises?.length) return;
    const first = enterprises[0];
    setEnterpriseId(String(first.id));
    setForm((current) => ({ ...current, budget: String(first.monthly_budget) }));
  }, [enterpriseId, enterprises]);

  const enterprisePromotions = useMemo(
    () => (allPromotions || []).filter(
      (item) => item.enterprise_id === Number(enterpriseId)
        && item.status.toLowerCase() === 'active',
    ),
    [allPromotions, enterpriseId],
  );

  useEffect(() => {
    if (!promotionId || enterprisePromotions.some((item) => item.id === Number(promotionId))) return;
    setPromotionId('');
  }, [enterprisePromotions, promotionId]);

  const selectedCreator = results.find((item) => item.sim_creator_id === selectedCreatorId) || null;

  const updateForm = (field) => (event) => {
    setForm((current) => ({ ...current, [field]: event.target.value }));
  };

  const changeEnterprise = (event) => {
    const value = event.target.value;
    const enterprise = (enterprises || []).find((item) => item.id === Number(value));
    setEnterpriseId(value);
    setPromotionId('');
    setForm((current) => ({
      ...current,
      budget: enterprise ? String(enterprise.monthly_budget) : current.budget,
    }));
  };

  const changePromotion = (event) => {
    const value = event.target.value;
    const promotion = enterprisePromotions.find((item) => item.id === Number(value));
    setPromotionId(value);
    if (promotion) {
      setForm((current) => ({
        ...current,
        product_name: promotion.product_name,
        category: promotion.category,
        description: `${promotion.product_name}. Category: ${promotion.category}.`,
        budget: String(promotion.flat_fee),
      }));
    }
  };

  const validate = () => {
    if (!enterpriseId) return 'Choose an enterprise.';
    if (!form.product_name.trim() || !form.category.trim() || !form.description.trim()) {
      return 'Product name, category, and description are required.';
    }
    const budget = Number(form.budget);
    const age = form.target_age_range.trim();
    if (age) {
      const range = age.match(/^(\d{1,3})(?:-(\d{1,3})|\+)$/);
      if (!range || +range[1] < 13 || +range[1] > +(range[2] || 100) || +range[2] > 100) {
        return 'Enter ages from 13 to 100 in ascending order, for example 18-34 or 45+.';
      }
    }
    if (interests.length > 50 || interests.some((value) => value.length > 100)) {
      return 'Enter up to 50 interests, each at most 100 characters.';
    }
    if (!Number.isFinite(budget) || budget < 0) return 'Budget must be a non-negative number.';
    return '';
  };

  const runMatch = async (input = null) => {
    const validationError = input ? '' : validate();
    if (validationError) {
      setError(validationError);
      return;
    }
    const request = input || {
      product_name: form.product_name.trim(),
      category: form.category.trim(),
      description: form.description.trim(),
      budget: Number(form.budget),
      objective: form.objective,
      top_k: 10,
      ...(form.target_age_range.trim() && { target_age_range: form.target_age_range.trim() }),
      ...(form.target_gender && { target_gender: form.target_gender }),
      ...(interests.length && { target_interests: interests }),
      ...(form.target_location.trim() && { target_location: form.target_location.trim() }),
      ...(form.strict_budget && { strict_budget: true }),
    };
    setLoading(true);
    setError('');
    try {
      const response = await apiPost('/api/match', request);
      showRanking(response);
      setRankChanges({});
      setActiveObjective(request.objective);
      setForm((current) => ({ ...current, objective: request.objective }));
      setLastInput(request);
      setSelectedCreatorId(null);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  };

  const runWhatIf = async (objective) => {
    if (!lastInput || objective === activeObjective) return;
    setLoading(true);
    setError('');
    try {
      const response = await apiPost('/api/match/whatif', {
        ...lastInput,
        comparison_objective: activeObjective,
        objective,
      });
      showRanking(response);
      setRankChanges(Object.fromEntries(
        (response.changes || []).map((item) => [item.sim_creator_id, item]),
      ));
      setActiveObjective(objective);
      setLastInput((current) => ({ ...current, objective }));
      setForm((current) => ({ ...current, objective }));
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  };

  const columns = [
    { key: 'rank', label: 'Rank' },
    {
      key: 'creator_name',
      label: 'Creator',
      sortValue: (row) => row.creator_name,
      render: (row) => (
        <div>
          <strong>{row.creator_name}</strong>
          <div className="admin-table-subtitle">{row.creator_handle}</div>
        </div>
      ),
    },
    { key: 'niche', label: 'Niche' },
    { key: 'followers', label: 'Followers' },
    {
      key: 'match_score',
      label: 'Weighted compatibility',
      render: (row) => <ScoreBadge score={row.match_score} label="Weighted compatibility" />,
    },
    {
      key: 'evidence_confidence',
      label: 'Evidence',
      sortable: false,
      render: (row) => (
        <EvidenceConfidenceBadge confidence={row.evidence?.evidence_confidence} />
      ),
    },
    {
      key: 'recommended_fee',
      label: 'Recommended fee',
      render: (row) => formatCurrency(row.recommended_fee),
    },
    {
      key: 'rank_change',
      label: 'Rank change',
      sortable: false,
      render: (row) => {
        const change = rankChanges[row.sim_creator_id];
        if (!change || change.rank_delta === null) return '—';
        return (
          <span className={`rank-change${change.rank_delta > 0 ? ' rank-change--up' : change.rank_delta < 0 ? ' rank-change--down' : ''}`}>
            {change.rank_delta > 0
              ? `↑ ${change.rank_delta}`
              : change.rank_delta < 0 ? `↓ ${Math.abs(change.rank_delta)}` : 'No change'}
          </span>
        );
      },
    },
    {
      key: 'actions',
      label: 'Actions',
      sortable: false,
      render: (row) => (
        <Stack direction="row" spacing={1}>
          <Button size="small" onClick={() => setSelectedCreatorId(row.sim_creator_id)}>
            Autopsy
          </Button>
          <Button
            size="small"
            variant="outlined"
            disabled={!enterpriseId || enterprisePromotions.length === 0}
            onClick={() => setCreatorToAssign(row)}
          >
            Assign
          </Button>
        </Stack>
      ),
    },
  ];

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Match workbench</h1>
          <p>Rank creators by objective, inspect evidence, and take action.</p>
        </div>
      </div>
      <ErrorBanner error={enterprisesError || promotionsError || error} />
      {(enterprisesLoading || promotionsLoading) ? <LoadingSkeleton rows={3} /> : (
        <form
          className="admin-match-form panel"
          onSubmit={(event) => {
            event.preventDefault();
            runMatch();
          }}
        >
          <TextField
            select
            required
            label="Enterprise"
            value={enterpriseId}
            onChange={changeEnterprise}
          >
            {(enterprises || []).map((item) => (
              <MenuItem key={item.id} value={String(item.id)}>{item.company_name}</MenuItem>
            ))}
          </TextField>
          <TextField
            select
            label="Promotion (optional)"
            value={promotionId}
            onChange={changePromotion}
          >
            <MenuItem value="">Enter a product manually</MenuItem>
            {enterprisePromotions.map((item) => (
              <MenuItem key={item.id} value={String(item.id)}>
                {item.title} · {item.product_name}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            required
            label="Product name"
            value={form.product_name}
            onChange={updateForm('product_name')}
          />
          <TextField
            required
            label="Category"
            value={form.category}
            onChange={updateForm('category')}
          />
          <TextField
            required
            multiline
            minRows={2}
            label="Product description"
            value={form.description}
            onChange={updateForm('description')}
          />
          <TextField
            required
            type="number"
            label="Budget"
            value={form.budget}
            onChange={updateForm('budget')}
            inputProps={{ min: 0, step: '0.01' }}
          />
          <TextField
            select
            label="Objective"
            value={form.objective}
            onChange={updateForm('objective')}
          >
            {objectives.map((item) => (
              <MenuItem key={item.value} value={item.value}>{item.label}</MenuItem>
            ))}
          </TextField>
          <FormControlLabel label="Only show creators within budget" control={(
            <Checkbox checked={form.strict_budget} onChange={(_, checked) => (
              setForm((current) => ({ ...current, strict_budget: checked }))
            )} />
          )} />
          <details style={{ gridColumn: '1 / -1' }}>
            <summary style={{ cursor: 'pointer' }}>Audience targeting (optional)</summary>
            <Stack direction={{ xs: 'column', md: 'row' }} spacing={2} sx={{ mt: 2 }}>
              <TextField fullWidth label="Age range" placeholder="18-34 or 45+"
                value={form.target_age_range} onChange={updateForm('target_age_range')} />
              <TextField fullWidth select label="Target gender"
                value={form.target_gender} onChange={updateForm('target_gender')}>
                <MenuItem value="">Any gender</MenuItem>
                <MenuItem value="female">Female</MenuItem>
                <MenuItem value="male">Male</MenuItem>
              </TextField>
              <TextField fullWidth label="Audience interests" helperText="Separate with commas"
                value={form.target_interests} onChange={updateForm('target_interests')} />
              <TextField fullWidth label="Target location" inputProps={{ maxLength: 100 }}
                value={form.target_location} onChange={updateForm('target_location')} />
            </Stack>
          </details>
          <Button type="submit" variant="contained" disabled={loading || !enterprises?.length}>
            {loading ? 'Matching…' : 'Run match'}
          </Button>
        </form>
      )}

      {loading && <LoadingSkeleton rows={5} />}
      {!loading && results.length > 0 && (
        <>
          <div className="admin-results-heading">
            <div>
              <h2>Ranked creators</h2>
              <p>Weighted compatibility is scored out of 100. It does not predict campaign success.</p>
              <p>Active objective: {objectives.find((item) => item.value === activeObjective)?.label}</p>
            </div>
            {lastInput && (
              <TextField
                select
                size="small"
                label="What-if objective"
                value={activeObjective}
                onChange={(event) => runWhatIf(event.target.value)}
                sx={{ minWidth: 230 }}
              >
                {objectives.map((item) => (
                  <MenuItem key={item.value} value={item.value}>{item.label}</MenuItem>
                ))}
              </TextField>
            )}
          </div>
          <DataTable
            rows={results}
            columns={columns}
            getRowId={(row) => row.sim_creator_id}
            filterPlaceholder="Filter ranked creators"
            emptyTitle="No creators matched"
            emptyDescription="Adjust the product details or matching objective and try again."
          />
        </>
      )}
      {!loading && lastInput && results.length === 0 && (
        <EmptyState title="No creators matched" description={lastInput.strict_budget
          ? 'No available creators fit this budget. Increase it or turn off the budget filter.'
          : 'No available creator listings were found for this match.'} />
      )}
      {!loading && !lastInput && !enterprisesLoading && !enterprisesError && !enterprises?.length && (
        <EmptyState title="No enterprises are available" description="Create an enterprise before running a match." />
      )}

      <MatchAutopsyDrawer
        diagnostics={diagnostics}
        request={lastInput}
        creator={selectedCreator}
        productName={lastInput?.product_name || ''}
        enterpriseId={enterpriseId}
        objective={activeObjective}
        objectives={objectives}
        rankDelta={rankChanges[selectedCreatorId]?.rank_delta}
        onObjectiveChange={runWhatIf}
        onClose={() => setSelectedCreatorId(null)}
      />
      {creatorToAssign && (
        <AssignPromotionDialog
          creator={creatorToAssign}
          promotions={enterprisePromotions}
          enterpriseId={Number(enterpriseId)}
          onClose={() => setCreatorToAssign(null)}
          onAssigned={() => {
            setResults((current) => current.filter(
              (item) => item.sim_creator_id !== creatorToAssign.sim_creator_id,
            ));
            setCreatorToAssign(null);
          }}
        />
      )}
    </>
  );
}
