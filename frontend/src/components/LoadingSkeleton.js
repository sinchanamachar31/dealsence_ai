import React from 'react';
import { Skeleton, Stack } from '@mui/material';

export default function LoadingSkeleton({ rows = 4 }) {
  return (
    <Stack spacing={1.2} aria-label="Loading content" role="status">
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} variant="rounded" height={48} />
      ))}
    </Stack>
  );
}
