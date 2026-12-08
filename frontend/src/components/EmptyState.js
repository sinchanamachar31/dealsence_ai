import React from 'react';
import { Box, Typography } from '@mui/material';

export default function EmptyState({
  title = 'Nothing here yet',
  description = 'Try changing your filters or check back later.',
  action,
}) {
  return (
    <Box className="empty-state" sx={{ py: 4, textAlign: 'center' }}>
      <Typography variant="h6" component="h2">{title}</Typography>
      <Typography color="text.secondary" sx={{ mt: 0.5 }}>{description}</Typography>
      {action}
    </Box>
  );
}
