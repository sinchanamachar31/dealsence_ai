import React, { useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  CardContent,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiGet, apiPost } from '../../api/client';
import DataTable from '../../components/DataTable';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import useApiData from '../../hooks/useApiData';

const EVALUATION_K = 10;

function isRelevant(creator, category) {
  return String(creator.niche || '').trim().toLowerCase()
    === String(category || '').trim().toLowerCase();
}

function precisionAtK(results, category, denominator) {
  if (!denominator) return 0;
  return results.slice(0, EVALUATION_K).filter((item) => isRelevant(item, category)).length / denominator;
}

function ndcgAtK(results, category, relevantCount) {
  const dcg = results.slice(0, EVALUATION_K).reduce(
    (score, item, index) => score + (isRelevant(item, category) ? 1 / Math.log2(index + 2) : 0),
    0,
  );
  const idealCount = Math.min(EVALUATION_K, relevantCount);
  const idealDcg = Array.from({ length: idealCount }, (_, index) => 1 / Math.log2(index + 2))
    .reduce((sum, score) => sum + score, 0);
  return idealDcg ? dcg / idealDcg : 0;
}

export default function EvaluationPage() {
  const { data: promotions, loading: promotionsLoading, error: promotionsError } = useApiData(
    '/api/enterprise/promotions',
  );
  const { data: enterprises, loading: enterprisesLoading, error: enterprisesError } = useApiData(
    '/api/enterprise/enterprises',
  );
  const { data: creators, loading: creatorsLoading, error: creatorsError } = useApiData(
    '/api/enterprise/creators?limit=200',
  );
  const [promotionId, setPromotionId] = useState('');
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!promotionId && promotions?.length) setPromotionId(String(promotions[0].id));
  }, [promotionId, promotions]);

  const selectedPromotion = useMemo(
    () => (promotions || []).find((item) => item.id === Number(promotionId)),
    [promotions, promotionId],
  );
  const selectedEnterprise = useMemo(
    () => (enterprises || []).find((item) => item.id === selectedPromotion?.enterprise_id),
    [enterprises, selectedPromotion],
  );

  const evaluate = async (event) => {
    event.preventDefault();
    if (!selectedPromotion) {
      setError('Choose a promotion to evaluate.');
      return;
    }
    setLoading(true);
    setError('');
    try {
      const request = {
        product_name: selectedPromotion.product_name,
        category: selectedPromotion.category,
        description: `${selectedPromotion.product_name}. Category: ${selectedPromotion.category}.`,
        budget: Number(selectedPromotion.flat_fee || selectedEnterprise?.monthly_budget || 0),
        objective: 'max_reach',
        top_k: EVALUATION_K,
      };
      const [match, baseline] = await Promise.all([
        apiPost('/api/match', request),
        apiGet(
          `/api/match/baseline?category=${encodeURIComponent(selectedPromotion.category)}&top_k=${EVALUATION_K}`,
        ),
      ]);
      const availableCreators = (creators || []).filter((item) => item.available_for_promo);
      const denominator = Math.min(EVALUATION_K, availableCreators.length);
      const relevantCount = availableCreators.filter(
        (item) => isRelevant(item, selectedPromotion.category),
      ).length;
      setResult({
        category: selectedPromotion.category,
        dealSense: {
          precision: precisionAtK(match.results || [], selectedPromotion.category, denominator),
          ndcg: ndcgAtK(match.results || [], selectedPromotion.category, relevantCount),
          results: match.results || [],
        },
        baseline: {
          precision: precisionAtK(baseline.results || [], selectedPromotion.category, denominator),
          ndcg: ndcgAtK(baseline.results || [], selectedPromotion.category, relevantCount),
          results: baseline.results || [],
        },
        creatorCount: availableCreators.length,
        relevantCount,
        embeddingEngine: match.embedding_engine,
      });
    } catch (requestError) {
      setError(requestError.message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  };

  const sourceLoading = promotionsLoading || enterprisesLoading || creatorsLoading;
  const sourceError = promotionsError || enterprisesError || creatorsError;
  const chartData = result ? [
    {
      system: 'DealSense AI',
      'Precision@10': result.dealSense.precision,
      NDCG: result.dealSense.ndcg,
    },
    {
      system: 'Category-only baseline',
      'Precision@10': result.baseline.precision,
      NDCG: result.baseline.ndcg,
    },
  ] : [];
  const metricRows = result ? [
    {
      system: 'DealSense AI',
      precision: result.dealSense.precision,
      ndcg: result.dealSense.ndcg,
      creators: result.dealSense.results.length,
    },
    {
      system: 'Category-only baseline',
      precision: result.baseline.precision,
      ndcg: result.baseline.ndcg,
      creators: result.baseline.results.length,
    },
  ] : [];

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Match evaluation</h1>
          <p>Compare the weighted matcher with a category-only baseline on seeded niche labels.</p>
        </div>
      </div>
      <ErrorBanner error={sourceError || error} />
      {sourceLoading ? <LoadingSkeleton rows={3} /> : (
        <Card className="panel" variant="outlined">
          <CardContent>
            <form className="admin-evaluation-form" onSubmit={evaluate}>
              <TextField
                select
                required
                label="Seeded promotion"
                value={promotionId}
                onChange={(event) => setPromotionId(event.target.value)}
                sx={{ minWidth: 280 }}
              >
                {(promotions || []).map((item) => (
                  <MenuItem key={item.id} value={String(item.id)}>
                    {item.title} · {item.product_name}
                  </MenuItem>
                ))}
              </TextField>
              <Stack>
                <Typography variant="body2">Evaluation objective</Typography>
                <Typography color="text.secondary" variant="body2">
                  Maximize reach · top {EVALUATION_K}
                </Typography>
              </Stack>
              <Button type="submit" variant="contained" disabled={loading || !selectedPromotion}>
                {loading ? 'Evaluating…' : 'Run evaluation'}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {loading && <LoadingSkeleton rows={4} />}
      {!loading && !sourceError && !promotionsLoading && !promotions?.length && (
        <EmptyState
          title="No promotions to evaluate"
          description="Create a promotion or seed the demo data before evaluating matching quality."
        />
      )}
      {!loading && result && (
        <>
          <Alert severity="info" sx={{ my: 2 }}>
            This heuristic counts exact matches between seeded creator niches and the promotion category.
            It measures category agreement only. Independent reviewers have not judged these results.
            {` ${result.relevantCount} of ${result.creatorCount} available creators are relevant.`}
            {` Semantic engine: ${result.embeddingEngine}.`}
          </Alert>
          {result.dealSense.results.length === 0 && result.baseline.results.length === 0 ? (
            <EmptyState title="No candidates to evaluate" description="Refresh creator scores and check creator availability." />
          ) : (
            <>
              <Card className="panel" variant="outlined" sx={{ mb: 2 }}>
                <CardContent>
                  <Typography variant="h6" sx={{ mb: 1 }}>Precision and ranking quality</Typography>
                  <div className="admin-evaluation-chart">
                    <ResponsiveContainer>
                      <BarChart data={chartData}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey="system" />
                        <YAxis domain={[0, 1]} />
                        <Tooltip formatter={(value) => Number(value).toFixed(3)} />
                        <Legend />
                        <Bar dataKey="Precision@10" fill="#0e7490" />
                        <Bar dataKey="NDCG" fill="#4b8c70" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </CardContent>
              </Card>
              <DataTable
                rows={metricRows}
                getRowId={(row) => row.system}
                columns={[
                  { key: 'system', label: 'Ranking system' },
                  { key: 'precision', label: 'Precision@10', render: (row) => row.precision.toFixed(3) },
                  { key: 'ndcg', label: 'NDCG', render: (row) => row.ndcg.toFixed(3) },
                  { key: 'creators', label: 'Returned creators' },
                ]}
              />
            </>
          )}
        </>
      )}
    </>
  );
}
