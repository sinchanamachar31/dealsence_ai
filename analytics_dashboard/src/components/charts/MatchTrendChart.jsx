import { useState } from 'react';
import './MatchTrendChart.css';

const SVG_WIDTH = 640;
const SVG_HEIGHT = 240;
const PADDING = { top: 20, right: 20, bottom: 34, left: 48 };

export default function MatchTrendChart({ data }) {
  const [hoveredIndex, setHoveredIndex] = useState(null);

  if (!data || data.length === 0) {
    return null;
  }

  const plotWidth = SVG_WIDTH - PADDING.left - PADDING.right;
  const plotHeight = SVG_HEIGHT - PADDING.top - PADDING.bottom;

  const maxMatches = Math.max(...data.map((d) => d.matches), 1);
  const yMax = Math.ceil(maxMatches / 100) * 100;

  const stepX = data.length > 1 ? plotWidth / (data.length - 1) : plotWidth / 2;

  const points = data.map((item, idx) => {
    const x =
      data.length > 1
        ? PADDING.left + idx * stepX
        : PADDING.left + plotWidth / 2;
    const y = PADDING.top + plotHeight - (item.matches / yMax) * plotHeight;
    return { ...item, x, y, index: idx };
  });

  const linePath = points
    .map((pt, idx) => `${idx === 0 ? 'M' : 'L'} ${pt.x} ${pt.y}`)
    .join(' ');

  const areaPath = `${linePath} L ${points[points.length - 1].x} ${
    PADDING.top + plotHeight
  } L ${points[0].x} ${PADDING.top + plotHeight} Z`;

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((ratio) => ({
    value: Math.round(yMax * ratio),
    y: PADDING.top + plotHeight - ratio * plotHeight,
  }));

  const activePoint = hoveredIndex !== null ? points[hoveredIndex] : null;

  return (
    <div className="trend-chart">
      <div className="trend-chart__legend">
        <span className="trend-chart__legend-item">
          <span className="trend-chart__swatch trend-chart__swatch--primary" />
          Matches Completed
        </span>
        {activePoint ? (
          <span className="trend-chart__readout">
            <strong>{activePoint.label}:</strong>{' '}
            {activePoint.matches.toLocaleString()} matches &middot;{' '}
            {activePoint.campaigns} active campaigns
          </span>
        ) : (
          <span className="trend-chart__hint">Hover a point for details</span>
        )}
      </div>

      <div className="trend-chart__canvas">
        <svg
          viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
          className="trend-chart__svg"
          role="img"
          aria-label="Match volume trend chart"
        >
          <defs>
            <linearGradient id="matchAreaGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#2563eb" stopOpacity="0.24" />
              <stop offset="100%" stopColor="#2563eb" stopOpacity="0.01" />
            </linearGradient>
          </defs>

          {yTicks.map((tick) => (
            <g key={tick.value}>
              <line
                x1={PADDING.left}
                x2={SVG_WIDTH - PADDING.right}
                y1={tick.y}
                y2={tick.y}
                className="trend-chart__gridline"
              />
              <text
                x={PADDING.left - 10}
                y={tick.y + 4}
                textAnchor="end"
                className="trend-chart__axis-label"
              >
                {formatCompactNumber(tick.value)}
              </text>
            </g>
          ))}

          <path d={areaPath} fill="url(#matchAreaGradient)" />
          <path d={linePath} className="trend-chart__line" />

          {activePoint && (
            <line
              x1={activePoint.x}
              x2={activePoint.x}
              y1={PADDING.top}
              y2={PADDING.top + plotHeight}
              className="trend-chart__guide"
            />
          )}

          {points.map((pt) => {
            const isHovered = hoveredIndex === pt.index;
            return (
              <g
                key={pt.label}
                className="trend-chart__point-group"
                tabIndex={0}
                aria-label={`${pt.label}: ${pt.matches.toLocaleString()} matches, ${pt.campaigns} active campaigns`}
                onMouseEnter={() => setHoveredIndex(pt.index)}
                onMouseLeave={() => setHoveredIndex(null)}
                onFocus={() => setHoveredIndex(pt.index)}
                onBlur={() => setHoveredIndex(null)}
              >
                <rect
                  x={pt.x - Math.max(stepX / 2, 24)}
                  y={PADDING.top}
                  width={Math.max(stepX, 48)}
                  height={plotHeight}
                  fill="transparent"
                />
                <circle
                  cx={pt.x}
                  cy={pt.y}
                  r={isHovered ? 6 : 4}
                  className={`trend-chart__dot ${
                    isHovered ? 'trend-chart__dot--active' : ''
                  }`}
                />
                <text
                  x={pt.x}
                  y={SVG_HEIGHT - 10}
                  textAnchor="middle"
                  className="trend-chart__axis-label"
                >
                  {pt.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

function formatCompactNumber(num) {
  if (num >= 1000) {
    const k = num / 1000;
    return Number.isInteger(k) ? `${k}k` : `${k.toFixed(1)}k`;
  }
  return String(num);
}
