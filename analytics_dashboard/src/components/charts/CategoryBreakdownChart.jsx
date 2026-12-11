import './CategoryBreakdownChart.css';

export default function CategoryBreakdownChart({ items }) {
  if (!items || items.length === 0) {
    return null;
  }

  return (
    <div className="breakdown-chart">
      <ul className="breakdown-chart__list">
        {items.map((item, idx) => (
          <li key={item.label} className="breakdown-chart__item">
            <div className="breakdown-chart__row">
              <span className="breakdown-chart__name">{item.label}</span>
              <div className="breakdown-chart__stats">
                <span className="breakdown-chart__count">
                  {item.count.toLocaleString()}
                </span>
                <span className="breakdown-chart__share">{item.share}%</span>
                <span className="breakdown-chart__growth">{item.growth}</span>
              </div>
            </div>

            <div
              className="breakdown-chart__track"
              role="progressbar"
              aria-valuenow={item.share}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label={`${item.label}: ${item.share}% of matches`}
            >
              <div
                className={`breakdown-chart__fill breakdown-chart__fill--${
                  idx % 3
                }`}
                style={{ width: `${item.share}%` }}
              />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
