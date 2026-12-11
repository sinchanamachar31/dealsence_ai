import ChartCard from '../ui/ChartCard';
import BreakdownBarList from '../charts/BreakdownBarList';
import './BudgetAnalyticsPanels.css';

export default function BudgetAnalyticsPanels({
  budgetByCategory,
  budgetDistribution,
  avgBudgetByCategory,
  selectedCategory,
  onSelectCategory,
}) {
  const maxCategoryBudget = Math.max(
    ...budgetByCategory.map((item) => item.amount),
    1
  );
  const maxAvgBudget = Math.max(
    ...avgBudgetByCategory.map((item) => item.avgBudget),
    1
  );

  return (
    <section
      className="budget-panels"
      aria-label="Campaign budget analytics"
    >
      <ChartCard
        title="Total Budget by Business Category"
        subtitle="Click a category to filter the campaign directory"
        action={
          selectedCategory !== 'All' ? (
            <button
              type="button"
              className="budget-panels__clear-chip"
              onClick={() => onSelectCategory('All')}
            >
              {selectedCategory} &times;
            </button>
          ) : null
        }
      >
        <ul className="budget-bars">
          {budgetByCategory.map((item) => {
            const widthPct = Math.round(
              (item.amount / maxCategoryBudget) * 100
            );
            const isActive = selectedCategory === item.label;

            return (
              <li key={item.label} className="budget-bars__item">
                <div className="budget-bars__row">
                  <button
                    type="button"
                    className={`budget-bars__label-btn ${
                      isActive ? 'budget-bars__label-btn--active' : ''
                    }`}
                    onClick={() => onSelectCategory(item.label)}
                    title={`Filter campaigns by ${item.label}`}
                  >
                    {item.label}
                  </button>

                  <div className="budget-bars__stats">
                    <span className="budget-bars__amount">
                      {formatCompactCurrency(item.amount)}
                    </span>
                    <span className="budget-bars__share">{item.share}%</span>
                    <span className="budget-bars__growth">{item.growth}</span>
                  </div>
                </div>

                <div
                  className="budget-bars__track"
                  role="progressbar"
                  aria-valuenow={item.share}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label={`${item.label}: ${item.share}% of total budget`}
                >
                  <div
                    className="budget-bars__fill"
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
              </li>
            );
          })}
        </ul>
      </ChartCard>

      <ChartCard
        title="Campaign Budget Distribution"
        subtitle="Share of campaigns across budget brackets"
      >
        <BreakdownBarList items={budgetDistribution} tone="navy" />
      </ChartCard>

      <ChartCard
        title="Average Budget by Category"
        subtitle="Mean committed spend per campaign vertical"
      >
        <ul className="avg-budget-list">
          {avgBudgetByCategory.map((item) => {
            const widthPct = Math.round((item.avgBudget / maxAvgBudget) * 100);
            return (
              <li key={item.category} className="avg-budget-list__item">
                <div className="avg-budget-list__row">
                  <span className="avg-budget-list__label">
                    {item.category}
                  </span>
                  <span className="avg-budget-list__value">
                    ${item.avgBudget.toLocaleString()}
                  </span>
                </div>
                <div
                  className="avg-budget-list__track"
                  role="progressbar"
                  aria-valuenow={item.avgBudget}
                  aria-valuemin={0}
                  aria-valuemax={maxAvgBudget}
                  aria-label={`${item.category} average budget: $${item.avgBudget.toLocaleString()}`}
                >
                  <div
                    className="avg-budget-list__fill"
                    style={{ width: `${widthPct}%` }}
                  />
                </div>
              </li>
            );
          })}
        </ul>
      </ChartCard>
    </section>
  );
}

function formatCompactCurrency(amount) {
  if (amount >= 1000000) {
    return `$${(amount / 1000000).toFixed(2).replace(/\.00$/, '')}M`;
  }
  if (amount >= 1000) {
    return `$${Math.round(amount / 1000)}K`;
  }
  return `$${amount.toLocaleString()}`;
}
