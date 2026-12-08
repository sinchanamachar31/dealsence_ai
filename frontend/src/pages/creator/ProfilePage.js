import React from 'react';
import { Avatar, Card, CardContent, Chip, Stack, Typography } from '@mui/material';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import useApiData from '../../hooks/useApiData';
import { useSession } from '../../context/SessionContext';
import { formatPercent } from '../../utils/format';
import { resolveMediaUrl } from '../../api/client';

export default function ProfilePage() {
  const { session } = useSession();
  const path = `/api/sim/creators/${encodeURIComponent(session.creatorHandle)}`;
  const { data: creator, loading, error, retry } = useApiData(path);

  if (loading) return <LoadingSkeleton rows={4} />;

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Your creator profile</h1>
          <p>Profile details are read from the simulated creator account.</p>
        </div>
      </div>
      <ErrorBanner error={error} onRetry={retry} />
      {creator && (
        <Card className="panel" variant="outlined">
          <CardContent sx={{ p: { xs: 2, sm: 4 } }}>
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
            <div className="metric-grid" style={{ marginTop: 28 }}>
              <Card variant="outlined"><CardContent><Typography color="text.secondary">Followers</Typography><Typography variant="h5">{Number(creator.follower_count || 0).toLocaleString()}</Typography></CardContent></Card>
              <Card variant="outlined"><CardContent><Typography color="text.secondary">Engagement rate</Typography><Typography variant="h5">{formatPercent(creator.engagement_rate)}</Typography></CardContent></Card>
              <Card variant="outlined"><CardContent><Typography color="text.secondary">Platform</Typography><Typography variant="h5">Creator profile</Typography></CardContent></Card>
            </div>
            {creator.bio && <Typography color="text.secondary">{creator.bio}</Typography>}
          </CardContent>
        </Card>
      )}
    </>
  );
}
