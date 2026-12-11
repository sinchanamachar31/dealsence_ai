import ChartCard from '../ui/ChartCard';
import './MatchingPerformancePanels.css';

function MatchPairList({ items, tone = 'blue' }) {
  return (
    <ul className="match-perf__list">
      {items.map((item, idx) => (
        <li key={item.id} className="match-perf__row">
          <div className="match-perf__left">
            <span className={`match-perf__rank match-perf__rank--${tone}`}>
              {idx + 1}
            </span>
            <div className="match-perf__identity">
              <span className="match-perf__pair">{item.pair}</span>
              <span className="match-perf__sub">{item.category}</span>
            </div>
          </div>

          <div className="match-perf__right">
            <span className={`match-perf__score match-perf__score--${tone}`}>
              Score {item.score}
            </span>
            <span className="match-perf__outcome">{item.outcome}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function MatchingPerformancePanels({
  topSuccessful,
  highestScoring,
  outcomesByCategory,
  conversionFunnel,
}) {
  return (
    <section
      className="match-perf"
      aria-label="Matching performance insights"
    >
      <ChartCard
        title="Top Successful Seller–Creator Matches"
        subtitle="Highest realized campaign ROAS from matched pairs"
      >
        <MatchPairList items={topSuccessful} tone="teal" />
      </ChartCard>

      <ChartCard
        title="Highest-Scoring Matches"
        subtitle="Top composite alignment scores across active pairings"
      >
        <MatchPairList items={highestScoring} tone="navy" />
      </ChartCard>

      <ChartCard
        title="Match Outcomes by Campaign Category"
        subtitle="Successful vs. unsuccessful match split across verticals"
      >
        <ul className="outcome-bars">
          {outcomesByCategory.map((item) => {
            const failRate = 100 - item.successRate;
            return (
              <li key={item.category} className="outcome-bars__item">
                <div className="outcome-bars__row">
                  <span className="outcome-bars__name">{item.category}</span>
                  <div className="outcome-bars__stats">
                    <span className="outcome-bars__won">
                      {item.successRate}% won
                    </span>
                    <span className="outcome-bars__lost">{failRate}% lost</span>
                  </div>
                </div>
                <div
                  className="outcome-bars__track"
                  role="img"
                  aria-label={`${item.category}: ${item.successRate}% successful, ${failRate}% unsuccessful`}
                >
                  <div
                    className="outcome-bars__fill-won"
                    style={{ width: `${item.successRate}%` }}
                  />
                  <div
                    className="outcome-bars__fill-lost"
                    style={{ width: `${failRate}%` }}
                  />
                </div>
              </li>
            );
          })}
        </ul>
      </ChartCard>

      <ChartCard
        title="Match Conversion Rate"
        subtitle="End-to-end funnel from generated match to active campaign"
        action={
          <span className="conversion-pill">
            {conversionFunnel.overallRate}% Overall Conversion
          </span>
        }
      >
        <ul className="funnel-list">
          {conversionFunnel.stages.map((stage, idx) => (
            <li key={stage.label} className="funnel-list__item">
              <div className="funnel-list__row">
                <span className="funnel-list__stage">{stage.label}</span>
                <span className="funnel-list__counts">
                  <strong>{stage.count.toLocaleString()}</strong> ({stage.pct}%)
                </span>
              </div>
              <div className="funnel-list__track">
                <div
                  className={`funnel-list__fill funnel-list__fill--${idx}`}
                  style={{ width: `${stage.pct}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      </ChartCard>
    </section>
  );
}
