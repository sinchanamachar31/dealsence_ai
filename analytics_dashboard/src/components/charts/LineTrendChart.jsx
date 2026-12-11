import { useState } from 'react';
import './LineTrendChart.css';

const SVG_WIDTH = 680;
const SVG_HEIGHT = 240;
const PADDING = { top: 20, right: 24, bottom: 36, left: 46 };

export default function LineTrendChart({
  data,
  seriesLabel = 'New Registrations',
  unitLabel = 'sellers',
}) {
  const [hoveredIndex, setHoveredIndex] = useState(null);

  if (!data || data.length === 0) {
    return null;
  }

  const plotWidth = SVG_WIDTH - PADDING.left - PADDING.right;
  const plotHeight = SVG_HEIGHT - PADDING.top - PADDING.bottom;

  const maxVal = Math.max(...data.map((d) => d.value), 1);
  const yMax = Math.max(10, Math.ceil(maxVal / 10) * 10);
  const stepX = data.length > 1 ? plotWidth / (data.length - 1) : plotWidth / 2;

  const points = data.map((item, index) => {
    const x =
      data.length > 1
        ? PADDING.left + index * stepX
        : PADDING.left + plotWidth / 2;
    const y = PADDING.top + plotHeight - (item.value / yMax) * plotHeight;
    return { ...item, x, y, index };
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
  const totalInPeriod = data.reduce((sum, item) => sum + item.value, 0);

  return (
    <div className="line-trend">
      <div className="line-trend__topbar">
        <span className="line-trend__legend">
          <span className="line-trend__swatch" aria-hidden="true" />
          <span>{seriesLabel}</span>
          <span className="line-trend__total">
            ({totalInPeriod.toLocaleString()} total in window)
          </span>
        </span>

        {activePoint ? (
          <span className="line-trend__readout">
            <strong>{activePoint.label}:</strong>{' '}
            {activePoint.value.toLocaleString()} {unitLabel}
          </span>
        ) : (
          <span className="line-trend__hint">Hover points to inspect</span>
        )}
      </div>

      <div className="line-trend__canvas">
        <svg
          viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
          className="line-trend__svg"
          role="img"
          aria-label={`${seriesLabel} line chart`}
        >
          <defs>
            <linearGradient id="sellerGrowthArea" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#0f294a" stopOpacity="0.2" />
              <stop offset="100%" stopColor="#2563eb" stopOpacity="0.02" />
            </linearGradient>
          </defs>

          {yTicks.map((tick) => (
            <g key={tick.value}>
              <line
                x1={PADDING.left}
                x2={SVG_WIDTH - PADDING.right}
                y1={tick.y}
                y2={tick.y}
                className="line-trend__gridline"
              />
              <text
                x={PADDING.left - 10}
                y={tick.y + 4}
                textAnchor="end"
                className="line-trend__axis-label"
              >
                {tick.value}
              </text>
            </g>
          ))}

          <path d={areaPath} fill="url(#sellerGrowthArea)" />
          <path d={linePath} className="line-trend__path" />

          {activePoint && (
            <line
              x1={activePoint.x}
              x2={activePoint.x}
              y1={PADDING.top}
              y2={PADDING.top + plotHeight}
              className="line-trend__guide"
            />
          )}

          {points.map((pt) => {
            const isHovered = hoveredIndex === pt.index;
            return (
              <g
                key={pt.label}
                className="line-trend__point-group"
                tabIndex={0}
                aria-label={`${pt.label}: ${pt.value.toLocaleString()} ${unitLabel}`}
                onMouseEnter={() => setHoveredIndex(pt.index)}
                onMouseLeave={() => setHoveredIndex(null)}
                onFocus={() => setHoveredIndex(pt.index)}
                onBlur={() => setHoveredIndex(null)}
              >
                <rect
                  x={pt.x - Math.max(stepX / 2, 18)}
                  y={PADDING.top}
                  width={Math.max(stepX, 36)}
                  height={plotHeight}
                  fill="transparent"
                />
                <circle
                  cx={pt.x}
                  cy={pt.y}
                  r={isHovered ? 6 : 4}
                  className={`line-trend__dot ${
                    isHovered ? 'line-trend__dot--active' : ''
                  }`}
                />
                <text
                  x={pt.x}
                  y={SVG_HEIGHT - 10}
                  textAnchor="middle"
                  className="line-trend__axis-label"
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
