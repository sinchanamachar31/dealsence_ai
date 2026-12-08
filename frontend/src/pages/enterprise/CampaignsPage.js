import React, { useMemo } from 'react';
import { useSession } from '../../context/SessionContext';
import DataTable from '../../components/DataTable';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import useApiData from '../../hooks/useApiData';
import { formatCurrency, formatPercent } from '../../utils/format';

export default function CampaignsPage() {
  const { session } = useSession();
  const { data: listings, loading: listingsLoading, error: listingsError, retry } = useApiData(
    '/api/enterprise/creators?limit=200',
  );
  const { data: promotions, loading: promotionsLoading, error: promotionsError } = useApiData(
    `/api/enterprise/promotions?enterprise_id=${session.enterpriseId}`,
  );

  const campaigns = useMemo(() => {
    const promotionById = new Map((promotions || []).map((promotion) => [promotion.id, promotion]));
    return (listings || [])
      .filter((listing) => listing.enterprise_id === session.enterpriseId)
      .map((listing) => ({
        ...listing,
        promotion: promotionById.get(listing.promotion_id),
      }));
  }, [listings, promotions, session.enterpriseId]);
  const loading = listingsLoading || promotionsLoading;
  const error = listingsError || promotionsError;

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>My campaigns</h1>
          <p>Creators assigned to your promotions and their current status.</p>
        </div>
      </div>
      <ErrorBanner error={error} onRetry={retry} />
      {loading ? (
        <LoadingSkeleton rows={5} />
      ) : campaigns.length === 0 ? (
        <EmptyState title="No campaign assignments yet" description="Assign a creator from Find creators to start a campaign." />
      ) : (
        <DataTable
          rows={campaigns}
          columns={[
            { key: 'creator_name', label: 'Creator' },
            { key: 'creator_handle', label: 'Handle' },
            { key: 'promotion_title', label: 'Promotion', render: (row) => row.promotion?.title || '—' },
            { key: 'product_name', label: 'Product', render: (row) => row.promotion?.product_name || '—' },
            { key: 'promotion_status', label: 'Status' },
            { key: 'recommended_fee', label: 'Agreed fee', render: (row) => formatCurrency(row.recommended_fee) },
            { key: 'engagement_rate', label: 'Engagement', render: (row) => formatPercent(row.engagement_rate) },
            { key: 'updated_at', label: 'Updated' },
          ]}
        />
      )}
    </>
  );
}
