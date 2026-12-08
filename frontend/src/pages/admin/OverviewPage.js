import React, { useCallback, useEffect, useState } from 'react';
import { Alert, Button, Card, CardContent, Stack, Typography } from '@mui/material';
import { apiGet, apiRequest } from '../../api/client';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import StatCard from '../../components/StatCard';

const systemTools = [
  { key: 'sync', label: 'Sync audience comments', path: '/api/internal/comments/sync' },
  { key: 'recompute', label: 'Recompute creator scores', path: '/api/internal/creators/recompute-scores' },
];

export default function OverviewPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [activeTool, setActiveTool] = useState('');
  const [toolResults, setToolResults] = useState({});
  const [toolError, setToolError] = useState('');

  const loadOverview = useCallback(async () => {
    const [enterprises, promotions, creators, feedback] = await Promise.all([
      apiGet('/api/enterprise/enterprises'),
      apiGet('/api/enterprise/promotions'),
      apiGet('/api/enterprise/creators?limit=200'),
      apiGet('/api/match/feedback/summary'),
    ]);
    setData({ enterprises, promotions, creators, feedback });
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    loadOverview()
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [loadOverview, reloadKey]);

  const runTool = async (tool) => {
    setActiveTool(tool.key);
    setToolError('');
    try {
      const result = await apiRequest(tool.path, { method: 'POST' });
      setToolResults((current) => ({ ...current, [tool.key]: result }));
      setReloadKey((current) => current + 1);
    } catch (requestError) {
      setToolError(requestError.message);
    } finally {
      setActiveTool('');
    }
  };

  const hasData = data && (
    data.enterprises.length
    || data.promotions.length
    || data.creators.length
    || data.feedback.total
  );

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Matchmaker overview</h1>
          <p>Platform health, match activity, and data refresh tools.</p>
        </div>
      </div>
      <ErrorBanner error={error} onRetry={() => setReloadKey((current) => current + 1)} />
      {loading ? <LoadingSkeleton rows={5} /> : (
        <>
          {!error && data && !hasData && (
            <EmptyState
              title="No platform data yet"
              description="Add demo enterprises, promotions, and creators before running matches."
            />
          )}
          {data && (
            <div className="metric-grid">
              <StatCard label="Enterprises" value={data.enterprises.length} />
              <StatCard label="Creators" value={data.creators.length} />
              <StatCard label="Promotions" value={data.promotions.length} />
              <StatCard
                label="Assignments"
                value={data.creators.filter((item) => item.promotion_id !== null).length}
              />
              <StatCard label="Feedback accepted" value={data.feedback.accepted} />
              <StatCard label="Feedback rejected" value={data.feedback.rejected} />
            </div>
          )}
        </>
      )}

      <Card className="panel" variant="outlined">
        <CardContent>
          <Typography variant="h6">System tools</Typography>
          <Typography color="text.secondary" variant="body2" sx={{ mb: 2 }}>
            Rebuild audience signals before refreshing creator scores.
          </Typography>
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1.5}>
            {systemTools.map((tool) => (
              <Button
                key={tool.key}
                variant="outlined"
                disabled={Boolean(activeTool)}
                onClick={() => runTool(tool)}
              >
                {activeTool === tool.key ? 'Running…' : tool.label}
              </Button>
            ))}
          </Stack>
          {toolError && <Alert severity="error" sx={{ mt: 2 }}>{toolError}</Alert>}
          {systemTools.map((tool) => (
            toolResults[tool.key] && (
              <Alert key={tool.key} severity="success" sx={{ mt: 2 }}>
                <strong>{tool.label}</strong>
                {' — '}
                {Object.entries(toolResults[tool.key])
                  .map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value}`)
                  .join(' · ')}
              </Alert>
            )
          ))}
        </CardContent>
      </Card>
    </>
  );
}
