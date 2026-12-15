import React, { useState } from 'react';
import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  MenuItem,
  TextField,
} from '@mui/material';
import { apiPost, notifyToast } from '../../api/client';
import EmptyState from '../../components/EmptyState';
import { useSession } from '../../context/SessionContext';

export default function AssignPromotionDialog({
  creator,
  promotions,
  enterpriseId,
  onClose,
  onAssigned,
}) {
  const { session } = useSession();
  const targetEnterpriseId = enterpriseId || session.enterpriseId;
  const [promotionId, setPromotionId] = useState(String(promotions[0]?.id || ''));
  const [agreedFee, setAgreedFee] = useState(String(creator.recommended_fee || 0));
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    if (!promotionId) {
      setError('Choose a promotion.');
      return;
    }
    const fee = Number(agreedFee);
    if (!Number.isFinite(fee) || fee < 0) {
      setError('Proposed fee must be a non-negative number.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      await apiPost(`/api/enterprise/creators/${creator.sim_creator_id}/assign-promotion`, {
        enterprise_id: targetEnterpriseId,
        promotion_id: Number(promotionId),
        proposed_fee: fee,
        promotion_status: 'proposed',
      });
      notifyToast('Proposal sent for creator review.', 'success');
      onAssigned();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Assign {creator.creator_name}</DialogTitle>
      <form onSubmit={submit}>
        <DialogContent sx={{ display: 'grid', gap: 2, pt: '10px !important' }}>
          {promotions.length === 0 ? (
            <EmptyState title="No promotions available" description="Create a promotion before assigning a creator." />
          ) : (
            <>
              <TextField
                select
                required
                label="Promotion"
                value={promotionId}
                onChange={(event) => setPromotionId(event.target.value)}
              >
                {promotions.map((promotion) => (
                  <MenuItem key={promotion.id} value={String(promotion.id)}>
                    {promotion.title} · {promotion.product_name}
                  </MenuItem>
                ))}
              </TextField>
              <TextField
                required
                type="number"
                label="Proposed fee"
                value={agreedFee}
                onChange={(event) => setAgreedFee(event.target.value)}
                inputProps={{ min: 0, step: '0.01' }}
              />
            </>
          )}
          {error && <Alert severity="error">{error}</Alert>}
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button
            type="submit"
            variant="contained"
            disabled={saving || promotions.length === 0}
          >
            {saving ? 'Assigning…' : 'Assign promotion'}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
