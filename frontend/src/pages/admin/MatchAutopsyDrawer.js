import React, { useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Chip,
  Divider,
  Drawer,
  MenuItem,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiPost } from '../../api/client';
import EmptyState from '../../components/EmptyState';
import EvidenceConfidenceBadge from './EvidenceConfidenceBadge';

const factorColors = {
  audience_relevance: '#0e7490',
  creator_product_compatibility: '#4063a5',
  deal_quality: '#4b8c70',
  historical_performance: '#8a6bb8',
  budget_compatibility: '#d08a31',
};

function factorLabel(value) {
  return value.replaceAll('_', ' ');
}

export default function MatchAutopsyDrawer({
  creator,
  productName,
  enterpriseId,
  objective,
  objectives,
  rankDelta,
  onObjectiveChange,
  onClose,
}) {
  const [reason, setReason] = useState('');
  const [feedbackError, setFeedbackError] = useState('');
  const [feedbackSaved, setFeedbackSaved] = useState('');
  const [savingDecision, setSavingDecision] = useState('');

  if (!creator) return null;

  const chartData = creator.breakdown?.length
    ? [creator.breakdown.reduce((result, factor) => ({
      ...result,
      [factor.factor]: factor.contribution,
    }), { name: 'Match contribution' })]
    : [];
  const submitFeedback = async (decision) => {
    const trimmedReason = reason.trim();
    if (!trimmedReason) {
      setFeedbackError('Add a short reason before recording feedback.');
      return;
    }
    if (!enterpriseId) {
      setFeedbackError('Select an enterprise before recording match feedback.');
      return;
    }
    setSavingDecision(decision);
    setFeedbackError('');
    setFeedbackSaved('');
    try {
      await apiPost('/api/match/feedback', {
        enterprise_id: Number(enterpriseId),
        sim_creator_id: creator.sim_creator_id,
        product_name: productName,
        decision,
        reason: trimmedReason,
      });
      setFeedbackSaved(`Feedback recorded: ${decision}.`);
      setReason('');
    } catch (requestError) {
      setFeedbackError(requestError.message);
    } finally {
      setSavingDecision('');
    }
  };

  return (
    <Drawer
      anchor="right"
      open={Boolean(creator)}
      onClose={onClose}
      PaperProps={{ sx: { width: { xs: '100%', sm: 620 }, p: 3, overflowY: 'auto' } }}
    >
      <Stack direction="row" justifyContent="space-between" alignItems="flex-start" spacing={2}>
        <div>
          <Typography variant="h5">{creator.creator_name}</Typography>
          <Typography color="text.secondary">
            {creator.creator_handle} · {creator.niche}
          </Typography>
        </div>
        <Button onClick={onClose}>Close</Button>
      </Stack>
      <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 2, mb: 2 }}>
        <Chip label={`Match score ${Number(creator.match_score).toFixed(1)}`} color="primary" />
        <EvidenceConfidenceBadge confidence={creator.evidence?.evidence_confidence} />
        {rankDelta !== undefined && rankDelta !== null && (
          <Chip
            variant="outlined"
            color={rankDelta > 0 ? 'success' : rankDelta < 0 ? 'warning' : 'default'}
            label={`Rank change ${rankDelta > 0 ? '+' : ''}${rankDelta}`}
          />
        )}
      </Stack>

      <TextField
        select
        label="What-if objective"
        size="small"
        value={objective}
        onChange={(event) => onObjectiveChange(event.target.value)}
        sx={{ mb: 2 }}
      >
        {objectives.map((item) => (
          <MenuItem key={item.value} value={item.value}>{item.label}</MenuItem>
        ))}
      </TextField>

      <Typography variant="h6" sx={{ mb: 1 }}>Match Autopsy</Typography>
      {chartData.length ? (
        <Box sx={{ width: '100%', height: 110, mb: 1 }}>
          <ResponsiveContainer width="100%" height={110}>
            <BarChart data={chartData} layout="vertical" margin={{ left: 8, right: 12 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis type="number" domain={[0, 100]} />
              <YAxis type="category" dataKey="name" width={115} />
              <Tooltip formatter={(value, key) => [Number(value).toFixed(2), factorLabel(key)]} />
              {creator.breakdown.map((factor) => (
                <Bar
                  key={factor.factor}
                  dataKey={factor.factor}
                  stackId="contribution"
                  fill={factorColors[factor.factor] || '#78909c'}
                  name={factorLabel(factor.factor)}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </Box>
      ) : (
        <EmptyState title="No score breakdown" description="This result has no factor contributions to chart." />
      )}
      <Stack spacing={1} sx={{ mb: 2 }}>
        {creator.breakdown?.map((factor) => (
          <Typography key={factor.factor} variant="body2">
            <strong>{factorLabel(factor.factor)}</strong>
            {` — ${Number(factor.score).toFixed(1)} × ${(factor.weight * 100).toFixed(0)}% = `}
            {Number(factor.contribution).toFixed(2)}
          </Typography>
        ))}
      </Stack>
      <Alert severity="info" sx={{ mb: 2 }}>{creator.explanation}</Alert>
      <Typography variant="subtitle1" fontWeight={700}>Missing evidence</Typography>
      {creator.missing_evidence?.length ? (
        <ul className="admin-evidence-list">
          {creator.missing_evidence.map((item) => <li key={item}>{item}</li>)}
        </ul>
      ) : (
        <Typography color="text.secondary" variant="body2" sx={{ my: 1 }}>
          No missing evidence was detected.
        </Typography>
      )}

      <Divider sx={{ my: 2 }} />
      <Typography variant="h6">Trust Radar</Typography>
      <Stack spacing={1} sx={{ mt: 1.5 }}>
        <Typography variant="body2">
          <strong>Data source:</strong> {creator.evidence?.data_source || 'Not reported'}
        </Typography>
        <Typography variant="body2">
          <strong>Last updated:</strong> {creator.evidence?.last_updated || 'Not available'}
        </Typography>
        <Typography variant="body2">
          <strong>Missing fields:</strong>{' '}
          {creator.evidence?.missing_fields?.length
            ? creator.evidence.missing_fields.join(', ')
            : 'None'}
        </Typography>
        {creator.evidence?.anomaly_flags?.length ? (
          creator.evidence.anomaly_flags.map((flag, index) => (
            <Alert key={`${flag.type}-${index}`} severity="warning">
              {flag.message}
              {flag.z_score !== undefined && ` (z-score ${flag.z_score})`}
            </Alert>
          ))
        ) : (
          <Alert severity="success">No engagement or freshness anomaly flags.</Alert>
        )}
      </Stack>

      <Divider sx={{ my: 2 }} />
      <Typography variant="h6">Record decision</Typography>
      <TextField
        multiline
        minRows={2}
        label="Feedback reason"
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        sx={{ mt: 1.5, mb: 1 }}
      />
      {feedbackError && <Alert severity="error" sx={{ mb: 1 }}>{feedbackError}</Alert>}
      {feedbackSaved && <Alert severity="success" sx={{ mb: 1 }}>{feedbackSaved}</Alert>}
      <Stack direction="row" spacing={1}>
        <Button
          variant="contained"
          disabled={Boolean(savingDecision)}
          onClick={() => submitFeedback('accept')}
        >
          {savingDecision === 'accept' ? 'Saving…' : 'Accept match'}
        </Button>
        <Button
          variant="outlined"
          color="error"
          disabled={Boolean(savingDecision)}
          onClick={() => submitFeedback('reject')}
        >
          {savingDecision === 'reject' ? 'Saving…' : 'Reject match'}
        </Button>
      </Stack>
    </Drawer>
  );
}
