import ChartCard from '../ui/ChartCard';
import './CampaignRoiDetailPanel.css';

export default function CampaignRoiDetailPanel({ campaign }) {
  if (!campaign) {
    return null;
  }

  const utilizationPct =
    campaign.budget > 0
      ? Math.round((campaign.actualSpend / campaign.budget) * 100)
      : 0;

  return (
    <ChartCard
      title={`Campaign Detail: ${campaign.campaignName} (${campaign.campaignId})`}
      subtitle={`${campaign.seller} · ${campaign.category} · Status: ${campaign.status}`}
      action={
        <span className="roi-detail__sim-badge">SIMULATED ESTIMATE</span>
      }
    >
      <div className="roi-detail">
        <dl className="roi-detail__grid">
          <div className="roi-detail__metric">
            <dt>Allocated Budget</dt>
            <dd>${campaign.budget.toLocaleString()}</dd>
          </div>
          <div className="roi-detail__metric">
            <dt>Actual Spend (Sim.)</dt>
            <dd>
              ${campaign.actualSpend.toLocaleString()} ({utilizationPct}% used)
            </dd>
          </div>
          <div className="roi-detail__metric">
            <dt>Estimated Revenue (Sim.)</dt>
            <dd>${campaign.estimatedRevenue.toLocaleString()}</dd>
          </div>
          <div className="roi-detail__metric">
            <dt>Engagements</dt>
            <dd>{campaign.engagements.toLocaleString()}</dd>
          </div>
          <div className="roi-detail__metric">
            <dt>Conversions (Sim.)</dt>
            <dd>{campaign.conversions.toLocaleString()}</dd>
          </div>
          <div className="roi-detail__metric">
            <dt>Estimated ROI (Sim.)</dt>
            <dd>
              {campaign.estimatedRoi !== null
                ? `${campaign.estimatedRoi.toFixed(1)}%`
                : 'N/A (Zero Spend)'}
            </dd>
          </div>
          <div className="roi-detail__metric">
            <dt>Cost Per Engagement (CPE)</dt>
            <dd>
              {campaign.cpe !== null
                ? `$${campaign.cpe.toFixed(2)}`
                : 'N/A (Zero Engagements)'}
            </dd>
          </div>
        </dl>

        <div className="roi-detail__formula-box" role="note">
          <div>
            <strong>Applied Formulas (Simulated Estimates):</strong>
          </div>
          <p>
            <code>
              ROI (%) = ((Estimated Revenue − Actual Spend) / Actual Spend) ×
              100
            </code>
            {' · '}
            <code>CPE = Actual Spend / Engagements</code>
          </p>
        </div>
      </div>
    </ChartCard>
  );
}
