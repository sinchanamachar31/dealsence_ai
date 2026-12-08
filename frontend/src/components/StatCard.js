import React from 'react';
import { Card, CardContent, Typography } from '@mui/material';

export default function StatCard({ label, value, caption }) {
  return (
    <Card className="panel" variant="outlined">
      <CardContent>
        <Typography color="text.secondary" variant="body2">{label}</Typography>
        <Typography variant="h4" sx={{ mt: 1, fontWeight: 750 }}>{value}</Typography>
        {caption && (
          <Typography color="text.secondary" variant="caption" sx={{ display: 'block', mt: 1 }}>
            {caption}
          </Typography>
        )}
      </CardContent>
    </Card>
  );
}
