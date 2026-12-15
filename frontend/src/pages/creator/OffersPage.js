import React, { useMemo, useState } from 'react';
import { Alert, Button, Card, CardActions, CardContent, Chip, Stack, Typography } from '@mui/material';
import { apiPost, notifyToast } from '../../api/client';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import useApiData from '../../hooks/useApiData';
import { useSession } from '../../context/SessionContext';
import { formatCurrency } from '../../utils/format';

export default function OffersPage({restricted,runtime}) {
  return runtime?.audience_runtime ? <LinkedOffers/> : <LegacyOffers restricted={restricted}/>;
}

function LinkedOffers() {
  const {session}=useSession();
  const {data,error,loading,retry}=useApiData('/api/enterprise/assignments');
  if(loading) return <LoadingSkeleton rows={3}/>;
  const offers=(data||[]).filter(row=>row.sim_creator_id===session.creatorId);
  return <Stack spacing={2}><h1>Promotion offers</h1>
    <ErrorBanner error={error} onRetry={retry}/>
    {!offers.length && <p>No visible offers. Sign in with the linked creator account in the AI workspace.</p>}
    {offers.map(row=><Card key={row.id}><CardContent>
      <h2>{row.company_name} · {row.product_name}</h2>
      <p>{row.status} · {formatCurrency(row.proposed_fee)} · {row.commission_pct}% commission · Brief {row.brief_version}</p>
      {row.status==='proposed' && ['accepted','rejected'].map(status=><Button key={status} onClick={()=>
        apiPost('/api/enterprise/assignments/'+row.id+'/transition',{status}).then(()=>retry()).catch(()=>{})}>
        {status==='accepted'?'Accept':'Reject'}</Button>)}
    </CardContent></Card>)}
  </Stack>;
}

function LegacyOffers({restricted}) {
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
          {restricted ? <p>Offer responses are unavailable in this mode.</p> : <CardActions sx={{ px: 2, pb: 2 }}>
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
          </CardActions>}
        </Card>
      )}
    </>
  );
}
