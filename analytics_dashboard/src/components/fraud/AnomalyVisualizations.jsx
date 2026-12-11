import ChartCard from '../ui/ChartCard';
import DonutStatusChart from '../charts/DonutStatusChart';
import LineTrendChart from '../charts/LineTrendChart';
import './AnomalyVisualizations.css';

export default function AnomalyVisualizations({
  riskDistribution,
  trendData,
  trendWindowLabel,
  riskByNiche,
  engagementAnomalies,
  selectedNiche,
  onSelectNiche,
  onSelectCreator,
}) {
  return (
    <section
      className="anomaly-viz"
      aria-label="Fraud and anomaly visualizations"
    >
      <ChartCard
        title="Risk Score Distribution"
        subtitle="Simulated creator breakdown across Low, Medium, and High risk tiers"
      >
        <DonutStatusChart
          items={riskDistribution}
          totalLabel="Analyzed"
          ariaLabel="Creator risk score distribution donut chart"
        />
      </ChartCard>

      <ChartCard
        title="Suspicious Activity Trends"
        subtitle={`Simulated anomaly events flagged (${trendWindowLabel.toLowerCase()})`}
      >
        <LineTrendChart
          data={trendData}
          seriesLabel="Flagged Anomaly Events"
          unitLabel="flags"
        />
      </ChartCard>

      <ChartCard
        title="Risk by Creator Niche"
        subtitle="Average simulated risk score per niche (click to filter table)"
        action={
          selectedNiche !== 'All' ? (
            <button
              type="button"
              className="anomaly-viz__clear-chip"
              onClick={() => onSelectNiche('All')}
            >
              {selectedNiche} &times;
            </button>
          ) : null
        }
      >
        <ul className="niche-risk">
          {riskByNiche.map((item) => {
            const isActive = selectedNiche === item.label;
            const tone =
              item.avgScore >= 70
                ? 'high'
                : item.avgScore >= 40
                  ? 'medium'
                  : 'low';
            return (
              <li key={item.label} className="niche-risk__item">
                <div className="niche-risk__row">
                  <button
                    type="button"
                    className={`niche-risk__btn ${
                      isActive ? 'niche-risk__btn--active' : ''
                    }`}
                    onClick={() => onSelectNiche(item.label)}
                  >
                    {item.label}
                  </button>

                  <div className="niche-risk__stats">
                    {item.highRisk > 0 && (
                      <span className="niche-risk__high-badge">
                        {item.highRisk} high-risk
                      </span>
                    )}
                    <span className="niche-risk__score">
                      {item.avgScore}/100
                    </span>
                  </div>
                </div>

                <div
                  className="niche-risk__track"
                  role="progressbar"
                  aria-valuenow={item.avgScore}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label={`${item.label} average risk score: ${item.avgScore} out of 100`}
                >
                  <div
                    className={`niche-risk__fill niche-risk__fill--${tone}`}
                    style={{ width: `${item.avgScore}%` }}
                  />
                </div>
              </li>
            );
          })}
        </ul>
      </ChartCard>

      <ChartCard
        title="Engagement Anomaly Detection"
        subtitle="Observed engagement rate vs. creator baseline (click creator to inspect)"
      >
        <ul className="eng-anomaly">
          {engagementAnomalies.map((item) => {
            const maxVal = Math.max(item.observed, 12);
            const baselinePct = Math.round((item.baseline / maxVal) * 100);
            const observedPct = Math.round((item.observed / maxVal) * 100);

            return (
              <li key={item.creatorId} className="eng-anomaly__item">
                <div className="eng-anomaly__header">
                  <button
                    type="button"
                    className="eng-anomaly__creator-btn"
                    onClick={() => onSelectCreator(item.creatorId)}
                  >
                    {item.creatorName}
                  </button>
                  <span className="eng-anomaly__spike">
                    {item.spikeRatio}&times; baseline ({item.observed.toFixed(1)}
                    % vs {item.baseline.toFixed(1)}%)
                  </span>
                </div>

                <div className="eng-anomaly__bars">
                  <div className="eng-anomaly__bar-track">
                    <div
                      className="eng-anomaly__bar-base"
                      style={{ width: `${baselinePct}%` }}
                      title={`Baseline: ${item.baseline.toFixed(1)}%`}
                    />
                  </div>
                  <div className="eng-anomaly__bar-track">
                    <div
                      className={`eng-anomaly__bar-obs eng-anomaly__bar-obs--${item.riskLevel.toLowerCase()}`}
                      style={{ width: `${observedPct}%` }}
                      title={`Observed: ${item.observed.toFixed(1)}%`}
                    />
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      </ChartCard>
    </section>
  );
}
