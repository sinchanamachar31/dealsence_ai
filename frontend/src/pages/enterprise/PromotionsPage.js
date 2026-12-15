import {useNavigate} from 'react-router-dom';
import React, { useState } from 'react';
import {
  Alert,
  Button,
  Card,
  CardContent,
  Grid,
  TextField,
  Typography,
} from '@mui/material';
import { apiGet, apiRequest, notifyToast } from '../../api/client';
import DataTable from '../../components/DataTable';
import EmptyState from '../../components/EmptyState';
import ErrorBanner from '../../components/ErrorBanner';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import useApiData from '../../hooks/useApiData';
import { useSession } from '../../context/SessionContext';
import { formatCurrency } from '../../utils/format';

const initialForm = {
  title: '',
  product_name: '',
  product_description: '',
  campaign_budget: '',
  campaign_objective: '',
  product_keywords: '',
  target_locations: '',
  preferred_creator_niches: '',
  category: '',
  compensation_model: 'hybrid',
  flat_fee: '2500',
  commission_pct: '12',
  min_demand_score: '0',
  status: 'active',
};

function validatePromotion(form) {
  const errors = {};
  const textRules = [
    ['title', 180],
    ['product_name', 180],
    ['category', 80],
  ];
  textRules.forEach(([field, maxLength]) => {
    const value = form[field].trim();
    if (!value) {
      errors[field] = 'This field is required.';
    } else if (value.length > maxLength) {
      errors[field] = `Must be ${maxLength} characters or fewer.`;
    }
  });
  const numericRules = [
    ['flat_fee', 0, Number.POSITIVE_INFINITY],
    ['commission_pct', 0, 100],
    ['min_demand_score', 0, 100],
  ];
  numericRules.forEach(([field, min, max]) => {
    const value = Number(form[field]);
    if (form[field].trim() === '' || !Number.isFinite(value) || value < min || value > max) {
      errors[field] = `Enter a number from ${min} to ${Number.isFinite(max) ? max : 'above'}.`;
    }
  });
  return errors;
}

export default function PromotionsPage() {
  const { session } = useSession();
  const path = `/api/enterprise/promotions?enterprise_id=${session.enterpriseId}`;
  const { data: promotions, loading, error, retry } = useApiData(path);
  const [form, setForm] = useState(initialForm);
  const [formErrors, setFormErrors] = useState({});
  const [submitError, setSubmitError] = useState('');
  const [saving, setSaving] = useState(false);

  const [brief,setBrief]=useState(null);
  const navigate=useNavigate();
  const lists=['product_keywords','target_locations','preferred_creator_niches'];
  const editBrief=async row=>{
    try {
      const item=await apiGet('/api/enterprise/promotions/'+row.id+'?version='+row.brief_version);
      setBrief(item);
      setForm(Object.fromEntries(Object.keys(initialForm).map(key=>[key,
        lists.includes(key)?(item[key]||[]).join(', '):String(item[key]??'')])));
      setFormErrors({});
      setSubmitError('');
    } catch(failure){setSubmitError(failure.message);}
  };
  const match=row=>navigate('/enterprise/studio?promotion='+row.id+'&version='+row.brief_version);

  const updateForm = (event) => {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }));
  };

  const submit = async (event) => {
    event.preventDefault();
    const errors = validatePromotion(form);
    setFormErrors(errors);
    setSubmitError('');
    if (Object.keys(errors).length > 0) {
      return;
    }
    setSaving(true);
    try {
      const payload={
        product_description:form.product_description.trim()||null,
        campaign_budget:form.campaign_budget.trim()===''?null:Number(form.campaign_budget),
        campaign_objective:form.campaign_objective.trim()||null,
        ...Object.fromEntries(lists.map(key=>[key,form[key].trim()?form[key].split(',').map(x=>x.trim()).filter(Boolean):null])),
        target_audience:brief?.target_audience??null,
        starts_at:brief?.starts_at??null,
        ends_at:brief?.ends_at??null,
        enterprise_id: session.enterpriseId,
        title: form.title.trim(),
        product_name: form.product_name.trim(),
        category: form.category.trim(),
        compensation_model: form.compensation_model.trim(),
        flat_fee: Number(form.flat_fee),
        commission_pct: Number(form.commission_pct),
        min_demand_score: Number(form.min_demand_score),
        status: form.status.trim(),
      };
      await apiRequest('/api/enterprise/promotions'+(brief?'/'+brief.promotion_id+'?expected_version='+brief.version:''),
        {method:brief?'PUT':'POST',body:JSON.stringify(payload)});
      notifyToast(brief?'Brief updated.':'Promotion created.', 'success');
      setBrief(null);
      setForm(initialForm);
      retry();
    } catch (requestError) {
      setSubmitError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Products and promotions</h1>
          <p>Create and manage offers for your creator campaigns.</p>
        </div>
      </div>
      <Card className="panel" variant="outlined" sx={{ mb: 3 }}>
        <CardContent>
          <Typography variant="h6" sx={{ mb: 2 }}>{brief?'Edit brief v'+brief.version:'Create promotion'}</Typography>
          <form onSubmit={submit} noValidate>
            <Grid container spacing={2}>
              {[
                ['title', 'Promotion title', 180],
                ['product_name', 'Product name', 180],
                ['category', 'Category', 80],
                ['compensation_model', 'Compensation model', 40],
              ].map(([name, label, maxLength]) => (
                <Grid size={{ xs: 12, sm: 6, md: 3 }} key={name}>
                  <TextField
                    fullWidth
                    required
                    name={name}
                    label={label}
                    value={form[name]}
                    onChange={updateForm}
                    inputProps={{ maxLength }}
                    error={Boolean(formErrors[name])}
                    helperText={formErrors[name]}
                  />
                </Grid>
              ))}
              <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                <TextField
                  fullWidth
                  required
                  type="number"
                  name="flat_fee"
                  label="Flat fee"
                  value={form.flat_fee}
                  onChange={updateForm}
                  inputProps={{ min: 0, step: '0.01' }}
                  error={Boolean(formErrors.flat_fee)}
                  helperText={formErrors.flat_fee}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                <TextField
                  fullWidth
                  required
                  type="number"
                  name="commission_pct"
                  label="Commission (%)"
                  value={form.commission_pct}
                  onChange={updateForm}
                  inputProps={{ min: 0, max: 100, step: '0.1' }}
                  error={Boolean(formErrors.commission_pct)}
                  helperText={formErrors.commission_pct}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                <TextField
                  fullWidth
                  required
                  type="number"
                  name="min_demand_score"
                  label="Minimum demand score"
                  value={form.min_demand_score}
                  onChange={updateForm}
                  inputProps={{ min: 0, max: 100, step: '0.1' }}
                  error={Boolean(formErrors.min_demand_score)}
                  helperText={formErrors.min_demand_score}
                />
              </Grid>
              <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                <TextField
                  fullWidth
                  name="status"
                  label="Status"
                  value={form.status}
                  onChange={updateForm}
                  inputProps={{ maxLength: 30 }}
                />
              </Grid>
              {Object.entries({product_description:'Product description',campaign_objective:'Campaign objective',
                campaign_budget:'Campaign budget',target_locations:'Target locations',preferred_creator_niches:'Preferred creator niches',
                product_keywords:'Product keywords'}).map(([name,label])=>
                <Grid key={name} size={{xs:12,md:6}}><TextField fullWidth name={name} label={label}
                  type={name==='campaign_budget'?'number':'text'} value={form[name]} onChange={updateForm}
                  helperText={lists.includes(name)?'Separate entries with commas':undefined}/></Grid>)}
              <Grid size={12}>
                {submitError && <Alert severity="error" sx={{ mb: 2 }}>{submitError}</Alert>}
                <Button type="submit" variant="contained" disabled={saving}>
                  {saving ? 'Creating…' : brief?'Save new version':'Create promotion'}
                </Button>
                {brief && <Button type="button" onClick={()=>{setBrief(null);setForm(initialForm);}}>Cancel edit</Button>}
              </Grid>
            </Grid>
          </form>
        </CardContent>
      </Card>
      <div className="page-heading">
        <div>
          <Typography component="h2" variant="h6">Your promotions</Typography>
        </div>
      </div>
      <ErrorBanner error={error} onRetry={retry} />
      {loading ? (
        <LoadingSkeleton />
      ) : promotions?.length ? (
        <DataTable
          rows={promotions}
          columns={[
            { key: 'title', label: 'Promotion' },
            { key: 'product_name', label: 'Product' },
            { key: 'category', label: 'Category' },
            { key: 'compensation_model', label: 'Compensation' },
            { key: 'flat_fee', label: 'Flat fee', render: (row) => formatCurrency(row.flat_fee) },
            { key: 'commission_pct', label: 'Commission', render: (row) => `${row.commission_pct}%` },
            { key: 'min_demand_score', label: 'Minimum demand' },
            { key: 'status', label: 'Status' },
            { key:'brief_version',label:'Brief',render:row=><>
              <Button disabled={saving} onClick={()=>editBrief(row)}>Edit v{row.brief_version}</Button>
              <Button disabled={saving} onClick={()=>match(row)}>Match v{row.brief_version}</Button></> },
          ]}
        />
      ) : (
        <EmptyState title="No promotions yet" description="Create your first promotion above." />
      )}
    </>
  );
}
