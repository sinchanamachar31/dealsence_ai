import React, { useMemo, useState } from 'react';
import { Alert, Button, Card, CardActions, CardContent, Chip, Stack, Typography } from '@mui/material';
import { apiPost, notifyToast } from '../../api/client';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import useApiData from '../../hooks/useApiData';
import { useSession } from '../../context/SessionContext';
import { formatCurrency } from '../../utils/format';

export default function OffersPage() {
  const { session } = useSession();
  const { data: listings, loading: listingsLoading, error: listingsError, retry } = useApiData(
    '/api/enterprise/creators?limit=200',
  );
  const { data: promotions, loading: promotionsLoading, error: promotionsError } = useApiData(
    '/api/enterprise/promotions',
  );
  const { data: enterprises, loading: enterprisesLoading, error: enterprisesError } = useApiData(
    '/api/enterprise/enterprises',
  );
  const [responseError, setResponseError] = useState('');
  const [responding, setResponding] = useState(false);

  const listing = useMemo(
    () => (listings || []).find((item) => item.sim_creator_id === session.creatorId && item.promotion_id),
    [listings, session.creatorId],
  );
  const promotion = (promotions || []).find((item) => item.id === listing?.promotion_id);
  const enterprise = (enterprises || []).find((item) => item.id === listing?.enterprise_id);
  const loading = listingsLoading || promotionsLoading || enterprisesLoading;
  const error = listingsError || promotionsError || enterprisesError;

  const respond = async (choice) => {
    setResponding(true);
    setResponseError('');
    try {
      await apiPost(`/api/creator/${session.creatorId}/respond`, { response: choice });
      notifyToast(choice === 'accept' ? 'Promotion offer accepted.' : 'Promotion offer declined.', 'success');
      retry();
    } catch (requestError) {
      setResponseError(requestError.message);
    } finally {
      setResponding(false);
    }
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Promotion offers</h1>
          <p>Review promotions assigned to your creator profile.</p>
        </div>
      </div>
      <ErrorBanner error={error} onRetry={retry} />
      {responseError && <Alert severity="error" sx={{ mb: 2 }}>{responseError}</Alert>}
      {loading ? (
        <LoadingSkeleton rows={4} />
      ) : !listing || !promotion ? (
        <EmptyState title="No promotion offers yet" description="An enterprise assignment will appear here." />
      ) : (
        <Card className="panel" variant="outlined">
          <CardContent>
            <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 1 }}>
              <Typography variant="h5" component="h2">{promotion.title}</Typography>
              <Chip
                label={listing.promotion_status}
                size="small"
                aria-label={`Offer status: ${listing.promotion_status}`}
              />
            </Stack>
            <Typography color="text.secondary">
              {promotion.product_name} · {promotion.category}
            </Typography>
            <Typography sx={{ mt: 2 }}>
              From {enterprise?.company_name || 'Enterprise'} · Agreed fee {formatCurrency(listing.recommended_fee)}
            </Typography>
            <Typography color="text.secondary" variant="body2" sx={{ mt: 1 }}>
              {promotion.compensation_model} · {promotion.commission_pct}% commission
            </Typography>
          </CardContent>
          <CardActions sx={{ px: 2, pb: 2 }}>
            <Button
              variant="contained"
              onClick={() => respond('accept')}
              disabled={responding || listing.promotion_status !== 'assigned'}
            >
              Accept
            </Button>
            <Button
              variant="outlined"
              color="inherit"
              onClick={() => respond('decline')}
              disabled={responding || listing.promotion_status !== 'assigned'}
            >
              Decline
            </Button>
          </CardActions>
        </Card>
      )}
    </>
  );
}
