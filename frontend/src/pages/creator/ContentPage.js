import React from 'react';
import { Card, CardContent, CardMedia, Typography } from '@mui/material';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import useApiData from '../../hooks/useApiData';
import { useSession } from '../../context/SessionContext';
import { resolveMediaUrl } from '../../api/client';

export default function ContentPage() {
  const { session } = useSession();
  const { data: creator, loading, error, retry } = useApiData(
    `/api/sim/creators/${encodeURIComponent(session.creatorHandle)}`,
  );

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Your content</h1>
          <p>Posts and their audience activity from the creator simulation.</p>
        </div>
      </div>
      <ErrorBanner error={error} onRetry={retry} />
      {loading ? (
        <LoadingSkeleton rows={5} />
      ) : creator?.contents?.length ? (
        <div className="content-grid">
          {creator.contents.map((content) => (
            <Card className="panel" variant="outlined" key={content.id}>
              {content.thumbnail_path && (
                <CardMedia
                  component="img"
                  height="220"
                  image={resolveMediaUrl(content.thumbnail_path)}
                  alt={content.caption || content.content_slug}
                />
              )}
              <CardContent>
                <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>
                  {content.caption || content.content_slug}
                </Typography>
                <Typography color="text.secondary" variant="body2" sx={{ mt: 1 }}>
                  {Number(content.likes || 0).toLocaleString()} likes · {Number(content.comments_count || 0).toLocaleString()} comments · {Number(content.views || 0).toLocaleString()} views
                </Typography>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <EmptyState title="No content yet" description="Content from your simulated profile will appear here." />
      )}
    </>
  );
}
