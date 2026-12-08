import React from 'react';

export default function ScoreBadge({ score, label = 'Score' }) {
  const value = Number(score);
  const style = value >= 75 ? 'score-badge--high' : value < 40 ? 'score-badge--low' : '';
  return (
    <span className={`score-badge ${style}`} aria-label={`${label}: ${Number.isFinite(value) ? value.toFixed(1) : 'not available'}`}>
      {Number.isFinite(value) ? `${value.toFixed(1)}` : '—'}
    </span>
  );
}
