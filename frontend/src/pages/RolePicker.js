import React, { useCallback, useEffect, useState } from 'react';
import {
  Button,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
} from '@mui/material';
import { useNavigate } from 'react-router-dom';
import { apiGet } from '../api/client';
import EmptyState from '../components/EmptyState';
import ErrorBanner from '../components/ErrorBanner';
import LoadingSkeleton from '../components/LoadingSkeleton';
import { useSession } from '../context/SessionContext';

const roles = [
  { id: 'enterprise', title: 'Enterprise', detail: 'Create promotions and discover creators.' },
  { id: 'creator', title: 'Creator', detail: 'Manage your profile and review offers.' },
  { id: 'admin', title: 'Admin', detail: 'Match products, review evidence, and evaluate.' },
];

const rolePaths = { enterprise: '/enterprise', creator: '/creator', admin: '/admin' };

export default function RolePicker() {
  const navigate = useNavigate();
  const { signIn } = useSession();
  const [role, setRole] = useState('enterprise');
  const [enterprises, setEnterprises] = useState([]);
  const [creators, setCreators] = useState([]);
  const [enterpriseId, setEnterpriseId] = useState('');
  const [creatorId, setCreatorId] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadOptions = useCallback(() => {
    setLoading(true);
    setError('');
    Promise.all([
      apiGet('/api/enterprise/enterprises'),
      apiGet('/api/sim/creators?limit=200'),
    ])
      .then(([enterpriseRows, creatorRows]) => {
        setEnterprises(enterpriseRows);
        setCreators(creatorRows);
        setEnterpriseId((current) => current || String(enterpriseRows[0]?.id || ''));
        setCreatorId((current) => current || String(creatorRows[0]?.id || ''));
      })
      .catch((requestError) => setError(requestError.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(loadOptions, [loadOptions]);

  const submit = (event) => {
    event.preventDefault();
    let nextSession;
    if (role === 'enterprise') {
      const enterprise = enterprises.find((item) => String(item.id) === enterpriseId);
      if (!enterprise) {
        setError('Choose an enterprise before continuing.');
        return;
      }
      nextSession = {
        role,
        enterpriseId: enterprise.id,
        entityName: enterprise.company_name,
      };
    } else if (role === 'creator') {
      const creator = creators.find((item) => String(item.id) === creatorId);
      if (!creator) {
        setError('Choose a creator before continuing.');
        return;
      }
      nextSession = {
        role,
        creatorId: creator.id,
        creatorHandle: creator.handle,
        entityName: creator.display_name,
      };
    } else {
      nextSession = { role, entityName: 'DealSense Operations' };
    }

    signIn(nextSession);
    navigate(rolePaths[role], { replace: true });
  };

  return (
    <div className="role-picker-shell">
      <section className="role-picker-card">
        <div className="brand-lockup">
          <span className="brand-mark">DS</span>
          <span>DealSense AI</span>
        </div>
        <div className="role-picker-intro">
          <h1>Choose your workspace</h1>
          <p>Use a demo role to explore the creator-product matching platform.</p>
        </div>
        <ErrorBanner error={error} onRetry={loadOptions} />
        {loading ? (
          <LoadingSkeleton rows={3} />
        ) : (
          <form className="role-picker-form" onSubmit={submit}>
            <div className="role-card-grid" role="group" aria-label="Choose a role">
              {roles.map((item) => (
                <button
                  type="button"
                  className="role-card"
                  key={item.id}
                  aria-pressed={role === item.id}
                  onClick={() => setRole(item.id)}
                >
                  <strong>{item.title}</strong>
                  <p>{item.detail}</p>
                </button>
              ))}
            </div>
            {role === 'enterprise' && (
              <FormControl fullWidth>
                <InputLabel id="enterprise-choice-label">Enterprise</InputLabel>
                <Select
                  labelId="enterprise-choice-label"
                  label="Enterprise"
                  value={enterpriseId}
                  onChange={(event) => setEnterpriseId(event.target.value)}
                >
                  {enterprises.map((item) => (
                    <MenuItem key={item.id} value={String(item.id)}>{item.company_name}</MenuItem>
                  ))}
                </Select>
              </FormControl>
            )}
            {role === 'creator' && (
              creators.length > 0 ? (
                <FormControl fullWidth>
                  <InputLabel id="creator-choice-label">Creator</InputLabel>
                  <Select
                    labelId="creator-choice-label"
                    label="Creator"
                    value={creatorId}
                    onChange={(event) => setCreatorId(event.target.value)}
                  >
                    {creators.map((item) => (
                      <MenuItem key={item.id} value={String(item.id)}>
                        {item.display_name} · {item.handle}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              ) : (
                <EmptyState title="No creators available" description="Seed the simulation database and retry." />
              )
            )}
            {role === 'enterprise' && enterprises.length === 0 && (
              <EmptyState title="No enterprises available" description="Create an enterprise through the API and retry." />
            )}
            <Button
              variant="contained"
              size="large"
              type="submit"
              disabled={
                (role === 'enterprise' && enterprises.length === 0)
                || (role === 'creator' && creators.length === 0)
              }
            >
              Continue to {roles.find((item) => item.id === role)?.title}
            </Button>
          </form>
        )}
      </section>
    </div>
  );
}
