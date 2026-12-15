import React, { useCallback, useEffect, useState } from 'react';
import {
  Button,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
} from '@mui/material';
import { useNavigate } from 'react-router-dom';
import EnterpriseAccess, { logoutCore } from './enterprise/EnterpriseAccess';
import { apiGet } from '../api/client';
import EmptyState from '../components/EmptyState';
import ErrorBanner from '../components/ErrorBanner';
import LoadingSkeleton from '../components/LoadingSkeleton';
import { useSession } from '../context/SessionContext';

const roles = [
  {
    id: 'enterprise',
    title: 'Enterprise',
    detail: 'Discover the right creators with explainable AI.',
    icon: 'M3 21V7L14 3V21M14 10H21V21H2M7 10H10M7 14H10M7 18H10',
  },
  {
    id: 'creator',
    title: 'Creator',
    detail: 'Understand your audience and unlock opportunities.',
    icon: 'M3 20L5 14L17 2L22 7L10 19ZM14 5L19 10M14 21H22',
  },
  {
    id: 'admin',
    title: 'Admin',
    detail: 'Monitor intelligence across the entire platform.',
    icon: 'M12 2L21 6V12Q20 18 12 22Q4 18 3 12V6ZM8 11L11 14L16 9',
  },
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

  const [authorized, setAuthorized] = useState(false);
  const [account,setAccount]=useState(null);
  const [notice,setNotice]=useState('');

  const loadOptions = useCallback(() => {
    setLoading(true);
    setAccount(null);
    setAuthorized(false);
    setEnterprises([]);
    setEnterpriseId('');
    setError('');
    Promise.all([
      apiGet('/api/enterprise/enterprises',{quiet:true}).then(async rows=>{
          if (!rows.length) setAccount(await apiGet('/api/enterprise/access-request',{quiet:true}));
          setAuthorized(true);
          return rows;
        })
        .catch(failure=>{setAuthorized(false); if([401,403,501].includes(failure.status)) return []; throw failure;}),
      apiGet('/api/sim/creators?limit=200'),
    ])
      .then(([enterpriseRows, creatorRows]) => {
        setEnterprises(enterpriseRows);
        setCreators(creatorRows);
        setEnterpriseId(String(enterpriseRows[0]?.id || ''));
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
          <span className="premium-eyebrow">Creator Intelligence Platform</span>
          <h1>Choose your workspace</h1>
          <p>Select a role to get started.</p>
        </div>
        <ErrorBanner error={error} onRetry={loadOptions} />
        {loading ? (
          <LoadingSkeleton rows={3} />
        ) : (
          <div className="role-picker-form">
            <div className="role-card-grid" role="group" aria-label="Choose a role">
              {roles.map((item, index) => (
                <button
                  type="button"
                  className="role-card"
                  key={item.id}
                  aria-label={item.title}
                  aria-pressed={role === item.id}
                  onClick={() => {setRole(item.id); setNotice('');}}
                >
                  <span className="role-card__step">0{index + 1}</span>
                  <span className="role-card__icon" aria-hidden="true"><svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round"><path d={item.icon}/></svg></span>
                  <strong>{item.title}</strong>
                  <p>{item.detail}</p>
                </button>
              ))}
            </div>
            {role === 'enterprise' && enterprises.length > 0 && (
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
            {role==='enterprise' && authorized && <Button type="button" onClick={async()=>{
              try { await logoutCore(); setNotice('Signed out.'); loadOptions(); }
              catch(failure) {setError(failure.message);}
            }}>Sign out of enterprise account</Button>}
            {role==='creator' && <Button href="/creator/collaborations">Creator collaboration inbox</Button>}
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
            {role==='enterprise' && notice && <p role="status">{notice}</p>}
            {role==='enterprise' && !enterprises.length && !error &&
              <EnterpriseAccess account={account} reload={loadOptions} confirm={setNotice}/>}
            {!(role==='enterprise' && !enterprises.length) && <Button
              variant="contained"
              size="large"
              type="button" onClick={submit}
              disabled={role==='creator' && !creators.length}
            >
              Continue to {roles.find((item) => item.id === role)?.title}
            </Button>}
          </div>
        )}
      </section>
    </div>
  );
}
