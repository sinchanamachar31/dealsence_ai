import { useEffect, useState } from 'react';
import { AccountPanel, accountRequest, useAccounts } from './community/accounts';

const PERMISSIONS = [
  'View your creator profile',
  'Read simulated posts and reels',
  'Analyze content categories',
  'Access follower and audience metrics',
  'Monitor engagement metrics',
  'Analyze simulated audience interactions and response patterns',
  'Generate creator performance analytics',
  'Recommend your profile for relevant campaigns',
];

function callbackUrl(state, code, error) {
  const url = new URL('http://localhost:3001/oauth/callback');
  url.searchParams.set('state', state);
  if (code) url.searchParams.set('code', code);
  if (error) url.searchParams.set('error', error);
  return url.toString();
}

export default function SocialAuthorizationPage() {
  const { available, sessions, request } = useAccounts();
  const state = new URLSearchParams(window.location.search).get('state') || '';
  const [details, setDetails] = useState(null);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const session = sessions.social;

  useEffect(() => {
    if (!available || !session || session.role !== 'creator' || !state) return undefined;
    let active = true;
    accountRequest('/api/oauth/authorization?state=' + encodeURIComponent(state))
      .then((value) => {
        if (active) setDetails(value);
      })
      .catch((failure) => {
        if (active) setError(failure.message);
      });
    return () => { active = false; };
  }, [available, session, state]);

  async function decide(approve) {
    setPending(true);
    setError('');
    try {
      const result = await request('social', '/api/oauth/authorization/decision', {
        method: 'POST',
        body: { state, approve },
      });
      window.location.assign(callbackUrl(state, result.code, approve ? '' : 'access_denied'));
    } catch (failure) {
      setError(failure.message);
      setPending(false);
    }
  }

  return <div className="community-app">
    <main className="community-main" style={{ maxWidth: 760, margin: '0 auto', padding: 32 }}>
      <section className="community-account-panel">
        <h1>DealSense AI wants permission to access your Instagram account</h1>
        <p>This is a simulated Instagram authorization. Your password is validated only by this website.</p>
        {!available ? <p>Loading authorization…</p> : !session ? <>
          <p>Sign in with your simulated Instagram creator account to continue.</p>
          <AccountPanel platform="social" />
        </> : session.role !== 'creator' ? <p role="alert">
          This authorization requires a simulated Instagram creator account.
        </p> : details ? <>
          <p>Authorize <strong>{details.handle}</strong> for the following permissions:</p>
          <ul>{PERMISSIONS.map((permission) => <li key={permission}>{permission}</li>)}</ul>
          <div className="community-account-actions">
            <button type="button" className="community-secondary" disabled={pending}
              onClick={() => decide(true)}>Allow DealSense AI</button>
            <button type="button" className="community-secondary" disabled={pending}
              onClick={() => decide(false)}>Deny</button>
          </div>
        </> : <p>{error || 'Loading authorization…'}</p>}
        {error && <p role="alert">{error}</p>}
      </section>
    </main>
  </div>;
}
