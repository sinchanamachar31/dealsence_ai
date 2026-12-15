import React, { useState } from 'react';
import { Card, CardContent, CardMedia, Dialog, DialogContent, DialogTitle, Typography } from '@mui/material';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import useApiData from '../../hooks/useApiData';
import { useSession } from '../../context/SessionContext';
import { resolveMediaUrl } from '../../api/client';
import ContentInsights from '../../components/ContentInsights';
import { PageIntro } from '../../components/PremiumUI';

export default function ContentPage() {
  const { session } = useSession();
  const { data: creator, loading, error, retry } = useApiData(
    `/api/sim/creators/${encodeURIComponent(session.creatorHandle)}`,
  );
  const [selected, setSelected] = useState(null);


  return (
    <>
      <PageIntro
        eyebrow="Content intelligence"
        title="Posts and reels analytics"
        description="Hover over actual content metrics to inspect the source post, reel, date, views, and interactions."
      />
      <ErrorBanner error={error} onRetry={retry} />
      {loading ? (
        <LoadingSkeleton rows={5} />
      ) : creator?.contents?.length ? (
        <>
          <ContentInsights creator={creator} />
          <div className="content-grid" style={{ marginTop: 16 }}>
          {creator.contents.map((content) => (
            <Card component="button" type="button" className="panel" variant="outlined" key={content.id} onClick={() => setSelected(content)} style={{ cursor: 'pointer' }}>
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
                  {content.likes?.toLocaleString() ?? "Unavailable"} likes · {content.comments_count?.toLocaleString() ?? "Unavailable"} comments · {content.views?.toLocaleString() ?? "Unavailable"} views
                </Typography>
              </CardContent>
            </Card>
          ))}
          </div>
          <Dialog open={Boolean(selected)} onClose={() => setSelected(null)} maxWidth="sm" fullWidth>
            <DialogTitle>{selected?.caption || selected?.content_slug || 'Content detail'}</DialogTitle>
            <DialogContent><button onClick={()=>setSelected(null)}>Close</button>
              {selected && <>
                <p>{selected.media_type} · {selected.posted_at ? new Date(selected.posted_at).toLocaleString() : 'Date unavailable'}</p>
                <p>{selected.likes?.toLocaleString() ?? "Unavailable"} likes · {selected.comments_count?.toLocaleString() ?? "Unavailable"} comments · {selected.views?.toLocaleString() ?? "Unavailable"} views</p>
                <p>Content ID: {selected.id}</p>
              </>}
            </DialogContent>
          </Dialog>
        </>
      ) : (
        <EmptyState title="No content yet" description="Content from your simulated profile will appear here." />
      )}
    </>
  );
}
