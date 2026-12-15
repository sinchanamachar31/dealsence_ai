import Activity from '../../components/Activity';
import TrustPanel from '../../components/TrustPanel';
import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Button } from '@mui/material';
import { Link } from 'react-router-dom';
import { apiGet } from '../../api/client';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import Lens from '../../components/Lens';
import { InsightCard, MetricCard, PageIntro } from '../../components/PremiumUI';
import { useSession } from '../../context/SessionContext';
import { formatCurrency, formatPercent } from '../../utils/format';

export default function DashboardPage() {
  const { session } = useSession();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);

  const loadDashboard = useCallback(async () => {
    const [enterprises, promotions, listings, creators] = await Promise.all([
      apiGet('/api/enterprise/enterprises'),
      apiGet(`/api/enterprise/promotions?enterprise_id=${session.enterpriseId}`),
      apiGet('/api/enterprise/creators?available_only=true&limit=200'),
      apiGet('/api/sim/creators?limit=200'),
    ]);
    const enterprise = enterprises.find((item) => item.id === session.enterpriseId);

    return {
      enterprise,
      promotions,
      available:listings.length,
      recommendations: listings.slice(0, 5),
      creators: creators.filter(x=>x.is_active!==false),
    };
  }, [session.enterpriseId]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    loadDashboard()
      .then((result) => {
        if (active) {
          setData(result);
        }
      })
      .catch((requestError) => {
        if (active) {
          setError(requestError.message);
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [loadDashboard, reloadKey]);

  const categoryData = useMemo(() => {
    if (!data) return [];
    const counts = {};
    data.creators.forEach((creator) => {
      counts[creator.niche] = (counts[creator.niche] || 0) + 1;
    });
    return Object.entries(counts).map(([label, count]) => ({ label, count }));
  }, [data]);

  const engagementData = useMemo(() => {
    if (!data) return [];
    return data.recommendations.map((item) => ({
      note: [item.creator_name,item.niche,item.updated_at].filter(Boolean).join(" · "),
      label: item.creator_handle?.replace(/^@/, '') || item.creator_name,
      engagement: item.engagement_rate == null ? null : item.engagement_rate * 100,
      fit: item.promotion_fit_score,
    }));
  }, [data]);

  const activePromotions = data?.promotions.filter((item) => String(item.status || '').toLowerCase() === 'active') || [];
  const totalBudget = activePromotions.reduce((sum, item) => sum + Number(item.flat_fee || 0), 0);
  const rates=data?.creators.map(x=>x.engagement_rate).filter(Number.isFinite) || [];
  const averageEngagement=rates.length ? rates.reduce((sum,value)=>sum+value,0)/rates.length : null;
  const totalFollowers=data?.creators.every(x=>Number.isFinite(x.follower_count)) ?
    data.creators.reduce((sum,x)=>sum+x.follower_count,0) : null;

  if (loading) {
    return <LoadingSkeleton rows={5} />;
  }

  return (
    <>
      <PageIntro
        eyebrow="Enterprise intelligence"
        title="Campaign command center"
        description="Explore available creators and compare their engagement with promotion fit."
        actions={<><Button component={Link} to="/enterprise/analytics">Enterprise Analytics</Button><Button component={Link} to="/enterprise/studio">AI Match Studio ↗</Button><Button component={Link} to="/enterprise/promotions" variant="contained">Create promotion</Button></>}
      />
      <ErrorBanner error={error} onRetry={() => setReloadKey((current) => current + 1)} />
      {data && (
        <>
          <div className="premium-metric-grid">
            <Activity/>
            <MetricCard label="Available creators" value={data.available} detail={data.creators.length+" active directory profiles"} icon="◉" />
            <MetricCard label="Active campaigns" value={activePromotions.length} detail={`${data.promotions.length} total promotions`} accent="cyan" icon="↗" />
            <MetricCard label="Combined followers" value={totalFollowers} format={(value) => Math.round(value).toLocaleString()} detail="Sum of creator follower counts" accent="green" icon="◎" />
            <MetricCard label="Average engagement" value={averageEngagement == null ? null : averageEngagement * 100} format={(value) => `${value.toFixed(2)}%`} detail="Across current creator inventory" accent="amber" icon="⌁" />
            <MetricCard label="Monthly budget" value={data.enterprise?.monthly_budget} format={(value) => formatCurrency(value)} detail={`${formatCurrency(totalBudget)} active fee pool`} icon="₹" />
          </div>
          <div className="premium-grid-2">
            <InsightCard title="Creator category inventory" subtitle="Existing creator records grouped by their source niche.">
              <Lens title="Active profiles" data={categoryData.map(x=>({...x,records:data.creators.filter(c=>c.niche===x.label).map(c=>c.display_name)}))} series={{count:"Creators"}}/>
            </InsightCard>
            <InsightCard title="Top recommendation signals" subtitle="Current engagement and promotion-fit scores returned by the existing model.">
              {engagementData.length ? <Lens title="Creator comparison" data={engagementData} series={{engagement:"Engagement %", fit:"Promotion fit / 100"}} /> : <EmptyState title="No recommendation signals" description="Refresh creator scores after adding audience evidence." />}
            </InsightCard>
          </div>
          <TrustPanel handles={data.creators.map(x=>x.handle).filter(Boolean)}/>
          <InsightCard title="Campaign fees" subtitle="Listed flat fee per promotion. Performance and spend are unavailable.">
            <Lens title="Campaigns" data={data.promotions.map(p=>({label:p.title,fee:p.flat_fee,note:p.status}))} series={{fee:"Flat fee · INR"}}/>
          </InsightCard>
          <InsightCard title="Top creator recommendations" subtitle="Ranked by the existing promotion-fit model; no projected ROI is inferred.">
            {data.recommendations.length === 0 ? (
              <EmptyState title="No recommendations yet" description="Refresh creator scores after adding creator comments." />
            ) : (
              <div className="premium-data-list">
                {data.recommendations.map((item, index) => (
                  <div className="premium-data-row" key={`${item.sim_creator_id || item.creator_handle || index}-${index}`}>
                    <div>
                      <strong>{item.creator_name}</strong>
                      <span> · {item.creator_handle} · {item.niche}</span>
                    </div>
                    <div>
                      <strong>{item.promotion_fit_score?.toFixed(1) ?? "Unavailable"}</strong>
                      <span> fit · {formatPercent(item.engagement_rate)} ER · {formatCurrency(item.recommended_fee)}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </InsightCard>
        </>
      )}
    </>
  );
}
