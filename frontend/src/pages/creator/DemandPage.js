import React, { useMemo } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Card, CardContent, Typography } from '@mui/material';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import ScoreBadge from '../../components/ScoreBadge';
import StatCard from '../../components/StatCard';
import useApiData from '../../hooks/useApiData';
import { useSession } from '../../context/SessionContext';

export default function DemandPage() {
  const { session } = useSession();
  const { data: listings, loading, error, retry } = useApiData('/api/enterprise/creators?limit=200');
  const listing = useMemo(
    () => (listings || []).find((item) => item.sim_creator_id === session.creatorId),
    [listings, session.creatorId],
  );

  const chartData = listing ? [
    { type: 'High intent', comments: listing.high_intent_comments },
    { type: 'Other', comments: Math.max(0, listing.total_comments_tracked - listing.high_intent_comments) },
  ] : [];

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Audience demand</h1>
          <p>Comment intent and demand signals tracked for your profile.</p>
        </div>
      </div>
      <ErrorBanner error={error} onRetry={retry} />
      {loading ? (
        <LoadingSkeleton rows={4} />
      ) : !listing ? (
        <EmptyState title="Demand data is not available" description="Creator scores appear after the internal recompute tool runs." />
      ) : (
        <>
          <div className="metric-grid">
            <StatCard label="Comments tracked" value={listing.total_comments_tracked} />
            <StatCard label="High-intent comments" value={listing.high_intent_comments} />
            <StatCard label="Audience demand score" value={<ScoreBadge score={listing.audience_demand_score} label="Demand score" />} />
          </div>
          <Card className="panel" variant="outlined">
            <CardContent>
              <Typography variant="h6" sx={{ mb: 2 }}>Comment intent breakdown</Typography>
              {chartData.every((item) => item.comments === 0) ? (
                <EmptyState title="No comments to chart" description="Comments will appear here after they are synced." />
              ) : (
                <div style={{ width: '100%', height: 300 }}>
                  <ResponsiveContainer>
                    <BarChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="type" />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Bar dataKey="comments" fill="#0e7490" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </>
  );
}
