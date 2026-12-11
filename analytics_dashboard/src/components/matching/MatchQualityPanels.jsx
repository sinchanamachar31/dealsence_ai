import ChartCard from '../ui/ChartCard';
import './MatchQualityPanels.css';

export default function MatchQualityPanels({
  scoreDistribution,
  qualitySubscores,
  selectedQuality,
  onSelectQuality,
}) {
  return (
    <section className="quality-panels" aria-label="Match quality analytics">
      <ChartCard
        title="Match Score Distribution"
        subtitle="Click a quality tier to filter the matching records table"
        action={
          selectedQuality !== 'All' ? (
            <button
              type="button"
              className="quality-panels__clear-chip"
              onClick={() => onSelectQuality('All')}
            >
              {selectedQuality} &times;
            </button>
          ) : null
        }
      >
        <ul className="score-dist">
          {scoreDistribution.map((tier) => {
            const isActive = selectedQuality === tier.id;
            return (
              <li key={tier.id} className="score-dist__item">
                <div className="score-dist__row">
                  <button
                    type="button"
                    className={`score-dist__label-btn ${
                      isActive ? 'score-dist__label-btn--active' : ''
                    }`}
                    onClick={() => onSelectQuality(tier.id)}
                  >
                    {tier.label}
                  </button>

                  <div className="score-dist__stats">
                    <span className="score-dist__count">
                      {tier.count.toLocaleString()}
                    </span>
                    <span className="score-dist__share">{tier.share}%</span>
                  </div>
                </div>

                <div
                  className="score-dist__track"
                  role="progressbar"
                  aria-valuenow={tier.share}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label={`${tier.label}: ${tier.share}%`}
                >
                  <div
                    className={`score-dist__fill score-dist__fill--${tier.tone}`}
                    style={{ width: `${Math.min(tier.share * 2, 100)}%` }}
                  />
                </div>
              </li>
            );
          })}
        </ul>
      </ChartCard>

      <ChartCard
        title="Match Quality Sub-Scores"
        subtitle="Core scoring dimensions powering DealSense recommendations"
      >
        <ul className="subscores">
          {qualitySubscores.map((metric) => (
            <li key={metric.id} className="subscores__item">
              <div className="subscores__header">
                <div className="subscores__titles">
                  <span className="subscores__label">{metric.label}</span>
                  <span className="subscores__benchmark">
                    {metric.benchmark}
                  </span>
                </div>
                <div className="subscores__right">
                  <span className="subscores__score">{metric.score}</span>
                  <span className="subscores__delta">{metric.delta}</span>
                </div>
              </div>

              <div
                className="subscores__track"
                role="progressbar"
                aria-valuenow={metric.score}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label={`${metric.label}: ${metric.score} out of 100`}
              >
                <div
                  className="subscores__fill"
                  style={{ width: `${metric.score}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      </ChartCard>
    </section>
  );
}
