import React from 'react';
import Chip from '@mui/material/Chip';

const confidenceColors = {
  high: 'success',
  medium: 'warning',
  low: 'error',
};

export default function EvidenceConfidenceBadge({ confidence }) {
  const value = confidence || 'low';
  return (
    <Chip
      size="small"
      color={confidenceColors[value] || 'default'}
      variant="outlined"
      label={`Evidence: ${value}`}
      aria-label={`Evidence confidence: ${value}`}
    />
  );
}
