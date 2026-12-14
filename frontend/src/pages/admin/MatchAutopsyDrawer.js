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

const points = (value) => Number.isFinite(value) ? value.toFixed(2) : 'Unavailable';
const similarity = (value) => Number.isFinite(value) ? value.toFixed(4) : 'Unavailable';
const amount = (value) => Number.isFinite(value)
  ? value.toLocaleString(undefined, { style: 'currency', currency: 'USD' }) : 'Unavailable';

function MatchDetails({ creator, diagnostics, request }) {
  const fit = creator.audience_fit;
  const budget = creator.budget_fit;
  const fallback = diagnostics.fallback_used || diagnostics.matching_mode === 'tfidf_fallback';
  const hybrid = !fallback && diagnostics.matching_mode === 'hybrid'
    && Number.isFinite(creator.semantic_similarity);
  const targets = {
    age: request?.target_age_range, gender: request?.target_gender,
    interests: request?.target_interests?.join(', '), location: request?.target_location,
  };
  const affordability = { exact: 'Exactly on budget', over: 'Over budget', within: 'Within budget' };
  return (
    <Stack spacing={1.25} sx={{ mb: 2, overflowWrap: 'anywhere' }}>
      <Typography variant="h6">Product similarity</Typography>
      <Alert severity={fallback ? 'warning' : 'info'}>
        {fallback ? 'TF-IDF fallback · Semantic inference unavailable'
          : hybrid ? `Hybrid inference · ${diagnostics.model_name || 'Sentence transformer'} + TF-IDF`
            : diagnostics.embedding_engine === 'tfidf_cosine' ? 'TF-IDF only' : 'Inference mode unavailable'}
      </Alert>
      <Typography variant="body2">
        Semantic similarity {fallback ? 'Unavailable' : similarity(creator.semantic_similarity)}
        {' · '}TF-IDF {similarity(creator.tfidf_similarity)}
      </Typography>
      {hybrid && <Typography variant="body2">
        Hybrid similarity {similarity(creator.compatibility_similarity)} (60% semantic, 40% TF-IDF)
      </Typography>}
      <Typography variant="caption">Similarity ranges from 0 to 1. It sets the creator-product compatibility factor.</Typography>
      <Divider />
      <Typography variant="h6">Audience fit</Typography>
      {fit?.mode === 'category_reach' && <Typography variant="body2">
        Using category and reach because no targeted audience data could be scored.
      </Typography>}
      {Object.entries(targets).map(([field, target]) => {
        const score = fit?.dimension_scores?.[field];
        const status = fit?.missing_fields?.includes(field) ? 'Missing evidence'
          : Number.isFinite(score) ? `${points(score)}/100`
            : target || fit?.used_fields?.includes(field) ? 'Score unavailable' : 'Not targeted';
        return (
          <Typography variant="body2" key={field}>
            <strong>{field[0].toUpperCase() + field.slice(1)}</strong>
            {target && ` · ${target}`} — {status}
          </Typography>
        );
      })}
      {fit?.interest_source === 'high_intent_categories' && (
        <Typography variant="caption">Interest fit uses high-intent comment categories as a proxy.</Typography>
      )}
      <Divider />
      <Typography variant="h6">Budget fit</Typography>
      <Typography variant="body2">
        Estimated fee {amount(creator.recommended_fee)} · Budget {amount(budget?.budget ?? request?.budget)}
      </Typography>
      <Typography variant="body2">
        {affordability[budget?.status] || 'Affordability unavailable'}
        {Number.isFinite(budget?.remaining) && budget.remaining !== 0
          && ` · ${amount(Math.abs(budget.remaining))} ${budget.remaining < 0 ? 'over' : 'remaining'}`}
        {Number.isFinite(budget?.score) && ` · ${points(budget.score)}/100`}
      </Typography>
    </Stack>
  );
}

export default function MatchAutopsyDrawer({
  creator,
  diagnostics = {},
  request,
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
      PaperProps={{ sx: { width: { xs: '100%', sm: 620 }, p: 3, overflowY: 'auto',
        boxSizing: 'border-box', '& > *': { flexShrink: 0 } } }}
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
      <Stack direction="row" flexWrap="wrap" gap={1} alignItems="center" sx={{ mt: 2 }}>
        <Chip label={`Weighted compatibility ${points(creator.match_score)}/100`} color="primary" />
        {rankDelta !== undefined && rankDelta !== null && (
          <Chip
            variant="outlined"
            color={rankDelta > 0 ? 'success' : rankDelta < 0 ? 'warning' : 'default'}
            label={`Rank change ${rankDelta > 0 ? '+' : ''}${rankDelta}`}
          />
        )}
      </Stack>

      <Typography variant="body2" sx={{ my: 1.5 }}>
        This score measures fit for your objective. It is not a probability of campaign success.
      </Typography>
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
      {!!creator.breakdown?.length && (
        <Box sx={{ overflowX: 'auto', flexShrink: 0, mb: 2, '& table': { width: '100%', fontSize: 14,
          fontVariantNumeric: 'tabular-nums' }, '& th, & td': { p: 0.75, textAlign: 'right' },
          '& tr > :first-child': { textAlign: 'left', textTransform: 'capitalize' } }}>
          <table aria-label="Weighted score contributions">
            <thead><tr><th>Factor</th><th>Score</th><th>Weight</th><th>Points</th></tr></thead>
            <tbody>{creator.breakdown.map((factor) => (
              <tr key={factor.factor}>
                <th scope="row">{factorLabel(factor.factor)}</th>
                <td>{points(factor.score)}</td>
                <td>{factor.weight.toLocaleString('en-US', { style: 'percent', maximumFractionDigits: 12 })}</td>
                <td>{points(factor.contribution)}</td>
              </tr>
            ))}</tbody>
            <tfoot><tr><th colSpan={3}>Weighted compatibility</th><td>{points(creator.match_score)}</td></tr></tfoot>
          </table>
        </Box>
      )}
      <Alert severity="info" sx={{ mb: 2 }}>{creator.explanation}</Alert>
      <MatchDetails creator={creator} diagnostics={diagnostics} request={request} />
      <Divider sx={{ my: 2 }} />
      <Typography variant="h6">Trust Radar</Typography>
      <Box sx={{ my: 1 }}>
        {creator.evidence?.evidence_confidence
          ? <EvidenceConfidenceBadge confidence={creator.evidence.evidence_confidence} />
          : 'Evidence confidence unavailable'}
        <Typography variant="body2" sx={{ mt: 1 }}>
          Confidence reflects the quality of listing and activity evidence. It adds no ranking points.
        </Typography>
      </Box>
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
