import ChartCard from '../ui/ChartCard';
import LineTrendChart from '../charts/LineTrendChart';
import './RoiVisualizations.css';

export default function RoiVisualizations({
  trendSeries,
  trendWindowLabel,
  categoryBreakdown,
  records,
  selectedCategory,
  onSelectCategory,
  onSelectCampaign,
}) {
  const maxBudget = Math.max(...categoryBreakdown.map((c) => c.budget), 1);
  const maxRoi = Math.max(
    ...categoryBreakdown.map((c) => Math.max(c.roiPct ?? 0, 0)),
    1
  );

  const topCampaigns = [...records]
    .filter((r) => r.estimatedRoi !== null)
    .sort((a, b) => b.estimatedRoi - a.estimatedRoi)
    .slice(0, 5);

  const cpeList = [...records]
    .filter((r) => r.cpe !== null)
    .sort((a, b) => a.cpe - b.cpe)
    .slice(0, 6);
  const maxCpe = Math.max(...cpeList.map((r) => r.cpe), 0.01);

  return (
    <div className="roi-viz">
      <div className="roi-viz__top-row">
        <ChartCard
          title="ROI Trends Over Time (Simulated)"
          subtitle={`Average estimated ROI % across ${trendWindowLabel.toLowerCase()}`}
          action={
            <span className="roi-viz__sim-pill">Simulated Estimates</span>
          }
        >
          <LineTrendChart
            data={trendSeries}
            seriesLabel="Avg Estimated ROI (%)"
            unitLabel="% ROI"
          />
        </ChartCard>

        <ChartCard
          title="Budget vs. Actual Spend"
          subtitle="Category budget allocation vs. simulated actual spend"
          action={
            <div className="roi-viz__legend">
              <span className="roi-viz__legend-item">
                <span className="roi-viz__dot roi-viz__dot--budget" />
                Budget
              </span>
              <span className="roi-viz__legend-item">
                <span className="roi-viz__dot roi-viz__dot--spend" />
                Spend
              </span>
            </div>
          }
        >
          <ul className="budget-spend-list">
            {categoryBreakdown.map((item) => {
              const budgetPct = Math.round((item.budget / maxBudget) * 100);
              const spendPct = Math.round((item.actualSpend / maxBudget) * 100);
              const utilPct =
                item.budget > 0
                  ? Math.round((item.actualSpend / item.budget) * 100)
                  : 0;

              return (
                <li key={item.category} className="budget-spend-list__item">
                  <div className="budget-spend-list__row">
                    <span className="budget-spend-list__cat">
                      {item.category}
                    </span>
                    <span className="budget-spend-list__vals">
                      ${item.actualSpend.toLocaleString()} / $
                      {item.budget.toLocaleString()} ({utilPct}%)
                    </span>
                  </div>
                  <div className="budget-spend-list__bars">
                    <div className="budget-spend-list__track">
                      <div
                        className="budget-spend-list__fill-budget"
                        style={{ width: `${budgetPct}%` }}
                      />
                    </div>
                    <div className="budget-spend-list__track">
                      <div
                        className="budget-spend-list__fill-spend"
                        style={{ width: `${spendPct}%` }}
                      />
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        </ChartCard>
      </div>

      <div className="roi-viz__bottom-row">
        <ChartCard
          title="ROI by Campaign Category"
          subtitle="Click a category to filter the campaign table"
          action={
            selectedCategory !== 'All' ? (
              <button
                type="button"
                className="roi-viz__clear-chip"
                onClick={() => onSelectCategory('All')}
              >
                {selectedCategory} &times;
              </button>
            ) : null
          }
        >
          <ul className="cat-roi-list">
            {categoryBreakdown.map((item) => {
              const isActive = selectedCategory === item.category;
              const roiVal = item.roiPct ?? 0;
              const barPct = Math.max(0, Math.round((roiVal / maxRoi) * 100));

              return (
                <li key={item.category} className="cat-roi-list__item">
                  <div className="cat-roi-list__row">
                    <button
                      type="button"
                      className={`cat-roi-list__btn ${
                        isActive ? 'cat-roi-list__btn--active' : ''
                      }`}
                      onClick={() => onSelectCategory(item.category)}
                    >
                      {item.category}
                    </button>
                    <span className="cat-roi-list__val">
                      {item.roiPct !== null ? `${item.roiPct.toFixed(1)}%` : 'N/A'}
                    </span>
                  </div>
                  <div className="cat-roi-list__track">
                    <div
                      className="cat-roi-list__fill"
                      style={{ width: `${barPct}%` }}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        </ChartCard>

        <ChartCard
          title="Top Performing Campaigns"
          subtitle="Highest simulated estimated ROI % (click to inspect)"
        >
          <ul className="top-roi-list">
            {topCampaigns.map((camp, idx) => (
              <li key={camp.campaignId} className="top-roi-list__item">
                <div className="top-roi-list__left">
                  <span className="top-roi-list__rank">{idx + 1}</span>
                  <div className="top-roi-list__meta">
                    <button
                      type="button"
                      className="top-roi-list__btn"
                      onClick={() => onSelectCampaign(camp.campaignId)}
                    >
                      {camp.campaignName}
                    </button>
                    <span className="top-roi-list__sub">
                      {camp.seller} &middot; Spend $
                      {camp.actualSpend.toLocaleString()}
                    </span>
                  </div>
                </div>
                <span className="top-roi-list__badge">
                  {camp.estimatedRoi.toFixed(1)}% ROI
                </span>
              </li>
            ))}
          </ul>
        </ChartCard>

        <ChartCard
          title="Cost Per Engagement (CPE)"
          subtitle="Lower CPE indicates more efficient simulated engagement cost"
        >
          <ul className="cpe-list">
            {cpeList.map((camp) => {
              const barPct = Math.round((camp.cpe / maxCpe) * 100);
              return (
                <li key={camp.campaignId} className="cpe-list__item">
                  <div className="cpe-list__row">
                    <button
                      type="button"
                      className="cpe-list__btn"
                      onClick={() => onSelectCampaign(camp.campaignId)}
                    >
                      {camp.campaignName}
                    </button>
                    <span className="cpe-list__val">
                      ${camp.cpe.toFixed(2)}
                    </span>
                  </div>
                  <div className="cpe-list__track">
                    <div
                      className="cpe-list__fill"
                      style={{ width: `${barPct}%` }}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        </ChartCard>
      </div>
    </div>
  );
}
