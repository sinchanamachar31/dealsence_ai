import ChartCard from '../ui/ChartCard';
import './CreatorRiskDetailPanel.css';

export default function CreatorRiskDetailPanel({ creator }) {
  if (!creator) {
    return null;
  }

  return (
    <ChartCard
      title={`Risk Explanation: ${creator.creatorName} (${creator.creatorId})`}
      subtitle={`Niche: ${creator.niche} · Rule-based anomaly score breakdown`}
      action={
        <div className="risk-detail__badges">
          <span
            className={`risk-sev risk-sev--${creator.riskLevel.toLowerCase()}`}
          >
            {creator.riskLevel} Risk ({creator.riskScore}/100)
          </span>
        </div>
      }
    >
      <div className="risk-detail">
        <div className="risk-detail__disclaimer" role="note">
          <strong>Status: {creator.verificationStatus}.</strong> Anomaly flags
          highlight statistical outliers for manual analyst review and do not
          confirm fraudulent intent.
        </div>

        <dl className="risk-detail__telemetry">
          <div className="risk-detail__metric">
            <dt>Observed vs. Baseline Eng.</dt>
            <dd>
              {creator.engagementRate.toFixed(1)}% vs{' '}
              {creator.baselineEngagementRate.toFixed(1)}% (
              {creator.engagementSpikeRatio}&times;)
            </dd>
          </div>
          <div className="risk-detail__metric">
            <dt>Est. Inorganic Followers</dt>
            <dd>{creator.fakeFollowerPct}%</dd>
          </div>
          <div className="risk-detail__metric">
            <dt>7-Day Follower Growth</dt>
            <dd>+{creator.followerGrowthPct7d}%</dd>
          </div>
          <div className="risk-detail__metric">
            <dt>Audience Consistency</dt>
            <dd>{creator.audienceConsistencyScore}/100</dd>
          </div>
          <div className="risk-detail__metric">
            <dt>Comment-to-Like Ratio</dt>
            <dd>{(creator.commentLikeRatio * 100).toFixed(2)}%</dd>
          </div>
          <div className="risk-detail__metric">
            <dt>Flagged Campaigns</dt>
            <dd>{creator.flaggedCampaigns}</dd>
          </div>
        </dl>

        <div className="risk-detail__rules">
          <h4 className="risk-detail__rules-heading">
            Triggered Detection Rules ({creator.triggeredRules.length})
          </h4>

          {creator.triggeredRules.length === 0 ? (
            <p className="risk-detail__none">
              No anomaly thresholds were exceeded. Creator telemetry sits within
              expected organic baselines.
            </p>
          ) : (
            <ul className="risk-detail__rule-list">
              {creator.triggeredRules.map((rule) => (
                <li key={rule.id} className="risk-detail__rule-item">
                  <div className="risk-detail__rule-top">
                    <span className="risk-detail__rule-label">
                      {rule.label}
                    </span>
                    <span className="risk-detail__rule-pts">
                      +{rule.points} pts
                    </span>
                  </div>
                  <p className="risk-detail__rule-exp">{rule.explanation}</p>
                  <span className="risk-detail__rule-meta">
                    Measured: <strong>{rule.measured}</strong> &middot; Rule
                    Threshold: {rule.threshold}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </ChartCard>
  );
}
