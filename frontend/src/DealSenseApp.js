import { useEffect, useState } from 'react';
import { AccountPanel, AccountProvider, useAccounts } from './community/accounts';
import CommunityApp from './CommunityApp';
import Studio from './Studio';
import ConsoleApp from './ConsoleApp';

function Callback() {
  const { available, sessions, request } = useAccounts();
  const params = new URLSearchParams(window.location.search);
  const state = params.get('state') || '';
  const code = params.get('code') || '';
  const error = params.get('error') || '';
  const [message, setMessage] = useState(error === 'access_denied'
    ? 'Instagram authorization was denied. No account was connected.'
    : '');

  useEffect(() => {
    if (!available || !sessions.core || error || !state || !code) return;
    let active = true;
    request('core', '/api/oauth/token', {
      method: 'POST',
      body: { state, code },
    }).then(() => {
      if (active) window.location.replace('/?connected=1');
    }).catch((failure) => {
      if (active) setMessage(failure.message);
    });
    return () => { active = false; };
  }, [available, sessions.core, request, state, code, error]);

  if (!available) return <p>Loading account connection…</p>;
  if (!sessions.core) return <section className="community-account-panel">
    <h1>Complete your Instagram connection</h1>
    <p>Sign in to your DealSense creator account to exchange the authorization code.</p>
    <AccountPanel platform="core" />
  </section>;
  return <section className="community-account-panel">
    <h1>{message ? 'Connection not completed' : 'Connecting Instagram account…'}</h1>
    {message && <p role="alert">{message}</p>}
    {!message && <p>Validating the single-use authorization code.</p>}
  </section>;
}

export default function DealSenseApp() {
  if (window.location.pathname === "/studio") return <Studio />;
  if ((window.location.pathname === "/" && !window.location.search) || /^\/(login|enterprise|admin|creator)(?:\/|$)/.test(window.location.pathname)) {
    return <ConsoleApp />;
  }
  if (window.location.pathname === '/oauth/callback') return <AccountProvider><Callback /></AccountProvider>;
  return <CommunityApp mode="dealsense" />;
}
