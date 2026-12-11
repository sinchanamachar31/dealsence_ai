import './BreakdownBarList.css';

export default function BreakdownBarList({
  items,
  tone = 'blue',
  onSelect,
  activeLabel = null,
}) {
  if (!items || items.length === 0) {
    return null;
  }

  const maxShare = Math.max(...items.map((item) => item.share), 1);

  return (
    <ul className="bar-breakdown">
      {items.map((item) => {
        const isActive = activeLabel && activeLabel === item.label;
        const isInteractive = typeof onSelect === 'function';

        return (
          <li key={item.label} className="bar-breakdown__item">
            <div className="bar-breakdown__row">
              {isInteractive ? (
                <button
                  type="button"
                  className={`bar-breakdown__label-btn ${
                    isActive ? 'bar-breakdown__label-btn--active' : ''
                  }`}
                  onClick={() => onSelect(item.label)}
                  title={`Filter table by ${item.label}`}
                >
                  {item.label}
                </button>
              ) : (
                <span className="bar-breakdown__label">{item.label}</span>
              )}

              <div className="bar-breakdown__stats">
                <span className="bar-breakdown__count">
                  {item.count.toLocaleString()}
                </span>
                <span className="bar-breakdown__share">{item.share}%</span>
                {item.badge && (
                  <span
                    className={`bar-breakdown__badge bar-breakdown__badge--${tone}`}
                  >
                    {item.badge}
                  </span>
                )}
              </div>
            </div>

            <div
              className="bar-breakdown__track"
              role="progressbar"
              aria-valuenow={item.share}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label={`${item.label}: ${item.share}%`}
            >
              <div
                className={`bar-breakdown__fill bar-breakdown__fill--${tone}`}
                style={{ width: `${Math.round((item.share / maxShare) * 100)}%` }}
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
