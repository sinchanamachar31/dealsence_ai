import { useState } from 'react';
import './MultiSeriesLineChart.css';

const SVG_WIDTH = 660;
const SVG_HEIGHT = 250;
const PADDING = { top: 20, right: 20, bottom: 34, left: 50 };

const SERIES_CONFIG = [
  { key: 'generated', label: 'Generated', color: '#0f294a' },
  { key: 'successful', label: 'Successful', color: '#2563eb' },
  { key: 'unsuccessful', label: 'Unsuccessful', color: '#94a3b8' },
];

export default function MultiSeriesLineChart({ data }) {
  const [hoveredIndex, setHoveredIndex] = useState(null);
  const [visibleSeries, setVisibleSeries] = useState({
    generated: true,
    successful: true,
    unsuccessful: true,
  });

  if (!data || data.length === 0) {
    return null;
  }

  const toggleSeries = (key) => {
    setVisibleSeries((prev) => {
      const next = { ...prev, [key]: !prev[key] };
      if (!next.generated && !next.successful && !next.unsuccessful) {
        return prev;
      }
      return next;
    });
  };

  const plotWidth = SVG_WIDTH - PADDING.left - PADDING.right;
  const plotHeight = SVG_HEIGHT - PADDING.top - PADDING.bottom;

  const activeValues = data.flatMap((d) =>
    SERIES_CONFIG.filter((s) => visibleSeries[s.key]).map((s) => d[s.key])
  );
  const maxVal = Math.max(...activeValues, 10);
  const yMax = Math.ceil(maxVal / 100) * 100;
  const stepX = data.length > 1 ? plotWidth / (data.length - 1) : plotWidth / 2;

  const xFor = (idx) =>
    data.length > 1
      ? PADDING.left + idx * stepX
      : PADDING.left + plotWidth / 2;
  const yFor = (val) => PADDING.top + plotHeight - (val / yMax) * plotHeight;

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((ratio) => ({
    value: Math.round(yMax * ratio),
    y: PADDING.top + plotHeight - ratio * plotHeight,
  }));

  const activeDatum = hoveredIndex !== null ? data[hoveredIndex] : null;

  return (
    <div className="multi-trend">
      <div className="multi-trend__topbar">
        <div className="multi-trend__legend">
          {SERIES_CONFIG.map((series) => {
            const isOn = visibleSeries[series.key];
            return (
              <button
                key={series.key}
                type="button"
                className={`multi-trend__legend-btn ${
                  isOn ? '' : 'multi-trend__legend-btn--muted'
                }`}
                onClick={() => toggleSeries(series.key)}
                aria-pressed={isOn}
              >
                <span
                  className="multi-trend__swatch"
                  style={{ backgroundColor: series.color }}
                  aria-hidden="true"
                />
                <span>{series.label}</span>
              </button>
            );
          })}
        </div>

        {activeDatum ? (
          <span className="multi-trend__readout">
            <strong>{activeDatum.label}:</strong>{' '}
            {activeDatum.generated.toLocaleString()} total &middot;{' '}
            {activeDatum.successful.toLocaleString()} won &middot;{' '}
            {activeDatum.unsuccessful.toLocaleString()} lost
          </span>
        ) : (
          <span className="multi-trend__hint">
            Click legend to toggle &middot; Hover to inspect
          </span>
        )}
      </div>

      <div className="multi-trend__canvas">
        <svg
          viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
          className="multi-trend__svg"
          role="img"
          aria-label="Matches generated, successful, and unsuccessful over time"
        >
          {yTicks.map((tick) => (
            <g key={tick.value}>
              <line
                x1={PADDING.left}
                x2={SVG_WIDTH - PADDING.right}
                y1={tick.y}
                y2={tick.y}
                className="multi-trend__gridline"
              />
              <text
                x={PADDING.left - 10}
                y={tick.y + 4}
                textAnchor="end"
                className="multi-trend__axis-label"
              >
                {formatCompact(tick.value)}
              </text>
            </g>
          ))}

          {hoveredIndex !== null && (
            <line
              x1={xFor(hoveredIndex)}
              x2={xFor(hoveredIndex)}
              y1={PADDING.top}
              y2={PADDING.top + plotHeight}
              className="multi-trend__guide"
            />
          )}

          {SERIES_CONFIG.map((series) => {
            if (!visibleSeries[series.key]) {
              return null;
            }
            const path = data
              .map(
                (item, idx) =>
                  `${idx === 0 ? 'M' : 'L'} ${xFor(idx)} ${yFor(item[series.key])}`
              )
              .join(' ');
            return (
              <path
                key={series.key}
                d={path}
                fill="none"
                stroke={series.color}
                strokeWidth={series.key === 'unsuccessful' ? 2.2 : 2.75}
                strokeDasharray={
                  series.key === 'unsuccessful' ? '5 4' : undefined
                }
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            );
          })}

          {data.map((item, idx) => {
            const cx = xFor(idx);
            const isHovered = hoveredIndex === idx;
            return (
              <g
                key={item.label}
                className="multi-trend__group"
                tabIndex={0}
                aria-label={`${item.label}: ${item.generated.toLocaleString()} generated, ${item.successful.toLocaleString()} successful, ${item.unsuccessful.toLocaleString()} unsuccessful`}
                onMouseEnter={() => setHoveredIndex(idx)}
                onMouseLeave={() => setHoveredIndex(null)}
                onFocus={() => setHoveredIndex(idx)}
                onBlur={() => setHoveredIndex(null)}
              >
                <rect
                  x={cx - Math.max(stepX / 2, 18)}
                  y={PADDING.top}
                  width={Math.max(stepX, 36)}
                  height={plotHeight}
                  fill="transparent"
                />

                {SERIES_CONFIG.map((series) => {
                  if (!visibleSeries[series.key]) {
                    return null;
                  }
                  return (
                    <circle
                      key={series.key}
                      cx={cx}
                      cy={yFor(item[series.key])}
                      r={isHovered ? 5.5 : 3.5}
                      fill={isHovered ? series.color : '#ffffff'}
                      stroke={isHovered ? '#ffffff' : series.color}
                      strokeWidth="2.2"
                    />
                  );
                })}

                <text
                  x={cx}
                  y={SVG_HEIGHT - 10}
                  textAnchor="middle"
                  className="multi-trend__axis-label"
                >
                  {item.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

function formatCompact(num) {
  if (num >= 1000) {
    const k = num / 1000;
    return Number.isInteger(k) ? `${k}k` : `${k.toFixed(1)}k`;
  }
  return String(num);
}
