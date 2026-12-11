import { useState } from 'react';
import './DonutStatusChart.css';

const RADIUS = 52;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

export default function DonutStatusChart({
  items,
  totalLabel = 'Total',
  ariaLabel = 'Distribution breakdown donut chart',
}) {
  const [hoveredLabel, setHoveredLabel] = useState(null);

  if (!items || items.length === 0) {
    return null;
  }

  const total = items.reduce((sum, item) => sum + item.count, 0) || 1;
  let accumulated = 0;

  const segments = items.map((item) => {
    const ratio = item.count / total;
    const dashLength = ratio * CIRCUMFERENCE;
    const dashOffset = -accumulated * CIRCUMFERENCE;
    accumulated += ratio;

    return {
      ...item,
      percentage: Math.round(ratio * 100),
      dashLength,
      dashOffset,
    };
  });

  const activeItem = segments.find((seg) => seg.label === hoveredLabel);

  return (
    <div className="donut-chart">
      <div className="donut-chart__figure">
        <svg
          viewBox="0 0 140 140"
          className="donut-chart__svg"
          role="img"
          aria-label={ariaLabel}
        >
          <circle
            cx="70"
            cy="70"
            r={RADIUS}
            fill="none"
            stroke="var(--color-border)"
            strokeWidth="16"
          />

          {segments.map((seg) => {
            const isDimmed = hoveredLabel && hoveredLabel !== seg.label;
            return (
              <circle
                key={seg.label}
                cx="70"
                cy="70"
                r={RADIUS}
                fill="none"
                stroke={seg.color}
                strokeWidth={hoveredLabel === seg.label ? 19 : 16}
                strokeDasharray={`${seg.dashLength} ${CIRCUMFERENCE}`}
                strokeDashoffset={seg.dashOffset}
                transform="rotate(-90 70 70)"
                className="donut-chart__segment"
                style={{ opacity: isDimmed ? 0.35 : 1 }}
                onMouseEnter={() => setHoveredLabel(seg.label)}
                onMouseLeave={() => setHoveredLabel(null)}
                onFocus={() => setHoveredLabel(seg.label)}
                onBlur={() => setHoveredLabel(null)}
                tabIndex={0}
                aria-label={`${seg.label}: ${seg.count.toLocaleString()} (${seg.percentage}%)`}
              />
            );
          })}
        </svg>

        <div className="donut-chart__center">
          <span className="donut-chart__center-value">
            {activeItem
              ? activeItem.count.toLocaleString()
              : total.toLocaleString()}
          </span>
          <span className="donut-chart__center-label">
            {activeItem ? activeItem.label : totalLabel}
          </span>
        </div>
      </div>

      <ul className="donut-chart__legend">
        {segments.map((seg) => (
          <li
            key={seg.label}
            className={`donut-chart__legend-item ${
              hoveredLabel === seg.label
                ? 'donut-chart__legend-item--active'
                : ''
            }`}
            onMouseEnter={() => setHoveredLabel(seg.label)}
            onMouseLeave={() => setHoveredLabel(null)}
            onFocus={() => setHoveredLabel(seg.label)}
            onBlur={() => setHoveredLabel(null)}
            tabIndex={0}
          >
            <span className="donut-chart__legend-left">
              <span
                className="donut-chart__dot"
                style={{ backgroundColor: seg.color }}
                aria-hidden="true"
              />
              <span className="donut-chart__name">{seg.label}</span>
            </span>

            <span className="donut-chart__legend-right">
              <strong>{seg.count.toLocaleString()}</strong>
              <span className="donut-chart__pct">{seg.percentage}%</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
