import React, { useCallback, useEffect, useState } from 'react';
import { Button, Card, CardContent, Stack, Typography } from '@mui/material';
import { Link } from 'react-router-dom';
import { apiGet } from '../../api/client';
import DataTable from '../../components/DataTable';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import ScoreBadge from '../../components/ScoreBadge';
import StatCard from '../../components/StatCard';
import { useSession } from '../../context/SessionContext';
import { formatCurrency, formatPercent } from '../../utils/format';

export default function DashboardPage() {
  const { session } = useSession();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  const loadDashboard = useCallback(async () => {
    const [enterprises, promotions, listings] = await Promise.all([
      apiGet('/api/enterprise/enterprises'),
      apiGet(`/api/enterprise/promotions?enterprise_id=${session.enterpriseId}`),
      apiGet('/api/enterprise/creators?available_only=true&limit=200'),
    ]);
    const enterprise = enterprises.find((item) => item.id === session.enterpriseId);
    const assigned = listings.filter((item) => item.enterprise_id === session.enterpriseId);
    return {
      enterprise,
      promotions,
      assigned,
      recommendations: listings.slice(0, 5),
    };
  }, [session.enterpriseId]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    loadDashboard()
      .then((result) => {
        if (active) {
          setData(result);
        }
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message);
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [loadDashboard, reloadKey]);

  if (loading) {
    return <LoadingSkeleton rows={5} />;
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Enterprise dashboard</h1>
          <p>Campaign budget and creator recommendations for your team.</p>
        </div>
        <Button component={Link} to="/enterprise/promotions" variant="contained">Create promotion</Button>
      </div>
      <ErrorBanner error={error} onRetry={() => setReloadKey((current) => current + 1)} />
      {data && (
        <>
          <div className="metric-grid">
            <StatCard label="Monthly budget" value={formatCurrency(data.enterprise?.monthly_budget)} />
            <StatCard
              label="Active promotions"
              value={data.promotions.filter((item) => item.status.toLowerCase() === 'active').length}
            />
            <StatCard label="Assigned creators" value={data.assigned.length} />
          </div>
          <Card className="panel" variant="outlined">
            <CardContent>
              <Stack direction="row" justifyContent="space-between" alignItems="center" sx={{ mb: 1.5 }}>
                <div>
                  <Typography variant="h6">Top recommended creators</Typography>
                  <Typography color="text.secondary" variant="body2">
                    Available profiles ranked by their current promotion fit.
                  </Typography>
                </div>
                <Button component={Link} to="/enterprise/creators">Browse creators</Button>
              </Stack>
              {data.recommendations.length === 0 ? (
                <EmptyState title="No recommendations yet" description="Refresh creator scores after adding creator comments." />
              ) : (
                <DataTable
                  rows={data.recommendations}
                  columns={[
                    { key: 'creator_name', label: 'Creator' },
                    { key: 'niche', label: 'Niche' },
                    { key: 'followers', label: 'Followers' },
                    { key: 'engagement_rate', label: 'Engagement', render: (row) => formatPercent(row.engagement_rate) },
                    { key: 'promotion_fit_score', label: 'Fit score', render: (row) => <ScoreBadge score={row.promotion_fit_score} label="Fit score" /> },
                    { key: 'recommended_fee', label: 'Recommended fee', render: (row) => formatCurrency(row.recommended_fee) },
                  ]}
                />
              )}
            </CardContent>
          </Card>
        </>
      )}
    </>
  );
}
