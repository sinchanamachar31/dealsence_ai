import ChartCard from '../ui/ChartCard';
import './CampaignPerformancePanels.css';

function CampaignLeaderboard({ items, tone = 'blue' }) {
  return (
    <ul className="cmp-perf__list">
      {items.map((item, idx) => (
        <li key={item.id} className="cmp-perf__row">
          <div className="cmp-perf__left">
            <span className={`cmp-perf__rank cmp-perf__rank--${tone}`}>
              {idx + 1}
            </span>
            <div className="cmp-perf__identity">
              <span className="cmp-perf__name">{item.name}</span>
              <span className="cmp-perf__sub">
                {item.seller} &middot; {item.secondary}
              </span>
            </div>
          </div>

          <span className={`cmp-perf__pill cmp-perf__pill--${tone}`}>
            {item.metric}
          </span>
        </li>
      ))}
    </ul>
  );
}

export default function CampaignPerformancePanels({
  topPerforming,
  highestEngagement,
  completionSummary,
  nichePerformance,
}) {
  return (
    <section
      className="cmp-perf"
      aria-label="Campaign performance insights"
    >
      <ChartCard
        title="Top-Performing Campaigns"
        subtitle="Highest return on campaign spend across active & completed runs"
      >
        <CampaignLeaderboard items={topPerforming} tone="navy" />
      </ChartCard>

      <ChartCard
        title="Highest Creator Engagement"
        subtitle="Campaigns generating the strongest audience interaction"
      >
        <CampaignLeaderboard items={highestEngagement} tone="teal" />
      </ChartCard>

      <ChartCard
        title="Campaign Completion Rate"
        subtitle="Delivery reliability and milestone completion health"
      >
        <div className="completion-card">
          <div className="completion-card__metrics">
            <div className="completion-card__stat">
              <span className="completion-card__stat-value">
                {completionSummary.completionRate}%
              </span>
              <span className="completion-card__stat-label">
                Overall Completion
              </span>
            </div>
            <div className="completion-card__stat">
              <span className="completion-card__stat-value">
                {completionSummary.onTimeRate}%
              </span>
              <span className="completion-card__stat-label">
                On-Time Delivery
              </span>
            </div>
            <div className="completion-card__stat">
              <span className="completion-card__stat-value">
                {completionSummary.avgDurationDays}d
              </span>
              <span className="completion-card__stat-label">Avg Duration</span>
            </div>
          </div>

          <ul className="completion-card__milestones">
            {completionSummary.milestones.map((item) => (
              <li key={item.label} className="completion-card__milestone">
                <div className="completion-card__milestone-row">
                  <span>{item.label}</span>
                  <span>
                    <strong>{item.value.toLocaleString()}</strong> ({item.share}%)
                  </span>
                </div>
                <div className="completion-card__track">
                  <div
                    className={`completion-card__fill completion-card__fill--${item.tone}`}
                    style={{ width: `${item.share}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        </div>
      </ChartCard>

      <ChartCard
        title="Campaign Performance by Niche"
        subtitle="Average engagement rate and completion benchmark per vertical"
      >
        <ul className="niche-perf">
          {nichePerformance.map((item) => (
            <li key={item.niche} className="niche-perf__item">
              <div className="niche-perf__row">
                <span className="niche-perf__name">{item.niche}</span>
                <div className="niche-perf__badges">
                  <span className="niche-perf__eng">
                    {item.engagement.toFixed(1)}% eng.
                  </span>
                  <span className="niche-perf__comp">
                    {item.completion}% done
                  </span>
                </div>
              </div>
              <div className="niche-perf__track">
                <div
                  className="niche-perf__fill"
                  style={{ width: `${item.completion}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      </ChartCard>
    </section>
  );
}
