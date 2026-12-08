import React from 'react';
import { Alert } from '@mui/material';

export default function ErrorBanner({ error, onRetry }) {
  if (!error) {
    return null;
  }
  return (
    <Alert
      severity="error"
      action={onRetry ? <button className="text-action" onClick={onRetry}>Retry</button> : undefined}
    >
      {typeof error === 'string' ? error : error.message}
    </Alert>
  );
}
