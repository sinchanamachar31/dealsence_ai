import ChartCard from '../ui/ChartCard';
import './CreatorPerformancePanels.css';

function CreatorLeaderboard({ items, pillTone = 'blue' }) {
  return (
    <ul className="creator-perf__list">
      {items.map((item, idx) => (
        <li key={item.id} className="creator-perf__row">
          <div className="creator-perf__left">
            <span
              className={`creator-perf__rank creator-perf__rank--${pillTone}`}
            >
              {idx + 1}
            </span>
            <div className="creator-perf__identity">
              <span className="creator-perf__name">{item.name}</span>
              <span className="creator-perf__sub">
                {item.username} &middot; {item.niche}
              </span>
            </div>
          </div>

          <div className="creator-perf__right">
            <span
              className={`creator-perf__metric creator-perf__metric--${pillTone}`}
            >
              {item.metric}
            </span>
            <span className="creator-perf__secondary">{item.secondary}</span>
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function CreatorPerformancePanels({
  topByEngagement,
  topByFollowers,
  mostActive,
  avgEngagementByNiche,
}) {
  const maxRate = Math.max(...avgEngagementByNiche.map((d) => d.rate), 1);

  return (
    <section
      className="creator-perf"
      aria-label="Creator performance insights"
    >
      <ChartCard
        title="Top Creators by Engagement Rate"
        subtitle="Highest audience interaction across recent campaigns"
      >
        <CreatorLeaderboard items={topByEngagement} pillTone="teal" />
      </ChartCard>

      <ChartCard
        title="Top Creators by Followers"
        subtitle="Largest verified creator audiences on DealSense"
      >
        <CreatorLeaderboard items={topByFollowers} pillTone="navy" />
      </ChartCard>

      <ChartCard
        title="Most Active Creators"
        subtitle="Highest collaboration velocity & completion rate"
      >
        <CreatorLeaderboard items={mostActive} pillTone="blue" />
      </ChartCard>

      <ChartCard
        title="Average Engagement by Niche"
        subtitle="Mean engagement rate across the 8 creator verticals"
      >
        <ul className="niche-eng">
          {avgEngagementByNiche.map((item) => {
            const widthPct = Math.round((item.rate / maxRate) * 100);
            return (
              <li key={item.niche} className="niche-eng__item">
                <span className="niche-eng__label">{item.niche}</span>
                <div
                  className="niche-eng__track"
                  role="progressbar"
                  aria-valuenow={item.rate}
                  aria-valuemin={0}
                  aria-valuemax={10}
                  aria-label={`${item.niche}: ${item.rate}% average engagement`}
                >
                  <div
                    className="niche-eng__fill"
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
                <span className="niche-eng__value">{item.rate.toFixed(1)}%</span>
              </li>
            );
          })}
        </ul>
      </ChartCard>
    </section>
  );
}
