import Activity from '../../components/Activity';
import TrustPanel from '../../components/TrustPanel';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Alert, Button, Stack } from '@mui/material';
import { apiGet, apiRequest } from '../../api/client';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import Lens from '../../components/Lens';
import { InsightCard, MetricCard, PageIntro } from '../../components/PremiumUI';

const systemTools = [
  { key: 'sync', label: 'Sync audience comments', path: '/api/internal/comments/sync' },
  { key: 'recompute', label: 'Recompute creator scores', path: '/api/internal/creators/recompute-scores' },
];

export default function OverviewPage({restricted,runtime}) {
  const [query,filter] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [activeTool, setActiveTool] = useState('');
  const [toolResults, setToolResults] = useState({});
  const [toolError, setToolError] = useState('');

  const loadOverview = useCallback(async () => {
    const [counts, creators, feedbackResult, health] = await Promise.all([
      apiGet('/api/enterprise/overview'),
      apiGet('/api/enterprise/creators?limit=200'),
      restricted ? {unavailable:true, reason:'Feedback disabled in this mode'} : apiGet('/api/match/feedback/summary').catch((failure) => ({
        unavailable: true,
        reason: failure.message,
      })),
      apiGet('/api/instagram/health'),
    ]);
    setData({ counts, creators, feedback: feedbackResult, health });
  }, [restricted]);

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
    data.counts.enterprises
    || data.counts.promotions
    || data.creators.length
    ||     data.feedback?.total
  );
  const categoryData = useMemo(() => {
    const counts = {};
    (data?.creators || []).forEach((item) => {
      counts[item.niche] = (counts[item.niche] || 0) + 1;
    });
    return Object.entries(counts).map(([label, count]) => ({ label, count }));
  }, [data]);
  const filtered = (data?.creators || []).filter(c=>[c.creator_name,c.creator_handle,c.niche].join(" ").toLowerCase().includes(query.toLowerCase()));
  const engagementData = filtered.slice(0, 12).map((item) => ({
    label: item.creator_handle?.replace(/^@/, '').slice(0, 13) || item.creator_name,
    engagement: item.engagement_rate == null ? null : item.engagement_rate * 100,
    demand: item.audience_demand_score,
    note: [item.creator_name,item.niche,item.updated_at].join(" · "),
  }));

  return (
    <>
      <PageIntro
        eyebrow="Admin command center"
        title="Platform intelligence overview"
        description="Live platform inventory, recommendation readiness, engagement distribution, and governed system maintenance."
      />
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
            <div className="premium-metric-grid">
            <Activity/>
              <MetricCard label="Enterprises" value={data.counts.enterprises} />
              <MetricCard label="Creator inventory" value={data.health.instagram_creators} accent="cyan" detail={`${data.health.active_instagram_creators || 0} active profiles`} />
              <MetricCard label="Promotions" value={data.counts.promotions} accent="green" />
              <MetricCard label="Assignments" value={data.creators.filter((item) => item.promotion_id != null).length} accent="amber" />
              <MetricCard
                label="Feedback accepted"
                value={data.feedback?.unavailable ? 0 : data.feedback.accepted}
                format={() => data.feedback?.unavailable ? 'Unavailable' : data.feedback.accepted}
                detail={data.feedback?.unavailable ? data.feedback.reason : 'Existing feedback records'}
              />
              <MetricCard label="AI engine" value={data.health.engine_initialized ? 1 : 0} format={() => data.health.engine_initialized ? 'Ready' : 'On demand'} accent="cyan" />
            </div>
          )}
        </>
      )}

      {data && (
        <div className="premium-grid-2">
          <InsightCard title="Creator categories" subtitle="Current inventory grouped by source niche.">
            <Lens title="Listings by niche" data={categoryData.map(x=>({...x,records:data.creators.filter(c=>c.niche===x.label).map(c=>c.creator_name)}))} series={{count:"Listings"}}/>
          </InsightCard>
          <InsightCard title="Engagement and demand" subtitle="Existing creator metrics; this is not a fraud or trust verdict.">
            <input type="search" aria-label="Search creators" className="ds-search" placeholder="Creator or niche" value={query} onChange={e=>filter(e.target.value)}/>
            <Lens title="First 12 matching listings" data={engagementData} series={{engagement:"Engagement %",demand:"Demand / 100"}}/>
            <details><summary>Compare profiles ({filtered.length})</summary>
            {filtered.map(c=><div key={c.id} className="premium-data-row"><strong>{c.creator_name}</strong><span>{c.followers} followers · {c.promotion_fit_score} fit</span></div>)}</details>
          </InsightCard>
        </div>
      )}

      {data && <TrustPanel handles={data.creators.map(x=>x.creator_handle).filter(Boolean)}/>}
      {runtime?.status === 'ok' ? <InsightCard title="System status" subtitle="Legacy ingestion is disabled. Account monitoring requires a signed-in account.">
        <p>Simulation · {runtime.simulation_database} / Core · {runtime.core_database}</p>
        <a href="/ai">Open account monitoring ↗</a>
      </InsightCard> : <InsightCard title="System tools" subtitle="Rebuild audience signals before refreshing creator scores.">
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
      </InsightCard>}
    </>
  );
}
