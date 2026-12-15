import TrustPanel from '../../components/TrustPanel';
import React from 'react';
import { Avatar, Chip, Stack, Typography } from '@mui/material';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import useApiData from '../../hooks/useApiData';
import { useSession } from '../../context/SessionContext';
import { resolveMediaUrl } from '../../api/client';
import ContentInsights from '../../components/ContentInsights';
import { InsightCard, MetricCard, PageIntro } from '../../components/PremiumUI';

export default function ProfilePage() {
  const { session } = useSession();
  const path = `/api/sim/creators/${encodeURIComponent(session.creatorHandle)}`;
  const { data: creator, loading, error, retry } = useApiData(path);
  if (loading) return <LoadingSkeleton rows={4} />;

  return (
    <>
      <PageIntro
        eyebrow="Creator intelligence"
        title="Your performance workspace"
        description="Profile, audience, content, and engagement values are read from the existing simulated Instagram records."
      />
      <ErrorBanner error={error} onRetry={retry} />
      {creator && (
        <InsightCard>
          <div style={{ padding: '8px 4px 20px' }}>
            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={3} alignItems={{ sm: 'center' }}>
              <Avatar
                src={resolveMediaUrl(creator.avatar_url) || undefined}
                alt={creator.display_name}
                sx={{ width: 96, height: 96, bgcolor: 'primary.main', fontSize: 32 }}
              >
                {creator.display_name?.slice(0, 1)}
              </Avatar>
              <div>
                <Typography variant="h4" component="h2" sx={{ fontWeight: 750 }}>
                  {creator.display_name}
                </Typography>
                <Typography color="text.secondary" sx={{ mt: 0.4 }}>
                  {creator.handle}
                </Typography>
                <Chip label={creator.niche} size="small" sx={{ mt: 1.5 }} />
              </div>
            </Stack>
            <div className="premium-metric-grid" style={{ marginTop: 28 }}>
              <MetricCard label="Followers" value={creator.follower_count} format={(value) => Math.round(value).toLocaleString()} />
              <MetricCard label="Engagement rate" value={creator.engagement_rate == null ? null : creator.engagement_rate * 100} format={(value) => `${value.toFixed(2)}%`} accent="cyan" />
              <MetricCard label="Published content" value={creator.contents?.length || 0} accent="green" />
              <MetricCard label="Account status" value={creator.is_active ? 1 : 0} format={() => creator.is_active ? 'Active' : 'Archived'} accent="amber" />
            </div>
            {creator.bio && <p style={{ color: '#94a3b8', lineHeight: 1.7 }}>{creator.bio}</p>}
          </div>
        </InsightCard>
      )}
      {creator && <TrustPanel handles={[creator.handle]}/>}
      {creator && <ContentInsights creator={creator} />}
    </>
  );
}
