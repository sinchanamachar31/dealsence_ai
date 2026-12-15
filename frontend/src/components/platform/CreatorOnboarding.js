import { useContext, useEffect, useRef, useState } from 'react';
import { useAccountResource, useAccounts } from '../../community/accounts';
import { Link, Navigation } from '../../community/navigation';
import { followPlatformUrl } from '../../platformMode';

const coreStatus = '/api/onboarding/core';

export function useCreatorOnboarding() {
  return useAccountResource(coreStatus, 'core');
}

export function startAuthorization(request, instagramUsername) {
  return request('core', coreStatus + '/start', { method: 'POST', body: { instagram_username: instagramUsername || null } }).then(({ authorization_url }) => {
    followPlatformUrl(authorization_url, 'social', ['/authorize']);
  });
}

export function AuthorizationStarter({ linkedProfile }) {
  const { request } = useAccounts();
  const [username, setUsername] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  async function connect(event) {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      await startAuthorization(request, linkedProfile?.handle || username.trim());
    } catch (failure) {
      setError(failure.message);
      setSaving(false);
    }
  }

  return <form className="platform-commercial" onSubmit={connect}>
    {linkedProfile ? <p>Continue as <strong>{linkedProfile.display_name} ({linkedProfile.handle})</strong>.</p>
      : <label>Intended Instagram username<input value={username} onChange={(event) => setUsername(event.target.value)}
        placeholder="@username" autoComplete="off" maxLength={96} required /></label>}
    <button className="platform-button" disabled={saving || (!linkedProfile && !username.trim())}>
      {saving ? 'Opening Instagram…' : 'Continue to Instagram'}
    </button>
    {error && <p role="alert">{error}</p>}
  </form>;
}

export function CancelAuthorization() {
  const { request } = useAccounts();
  const { go } = useContext(Navigation);
  const started = useRef(false);
  const [error, setError] = useState('');
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    request('core', coreStatus + '/cancel', { method: 'POST' })
      .then(() => go('/dealsense/creator/connected', { replace: true }))
      .catch((failure) => setError(failure.message));
  }, [go, request]);
  return error ? <p role="alert">{error} <Link to="/dealsense/creator/connected">Connected accounts</Link></p>
    : <p role="status">Cancelling the authorization request…</p>;
}

export function CreatorOnboarding() {
  const { request } = useAccounts();
  const { go } = useContext(Navigation);
  const { data, error: resourceError, reload } = useCreatorOnboarding();
  const [niche, setNiche] = useState('');
  const [compensation, setCompensation] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const linked = Boolean(data?.linked_profile);
  const done = Boolean(data?.commercial);

  useEffect(() => {
    if (done) go('/dealsense/creator', { replace: true });
  }, [done, go]);

  async function save(event) {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      await request('core', coreStatus + '/commercial', {
        method: 'PUT', body: { declared_niche: niche, expected_compensation: compensation },
      });
      reload();
      go('/dealsense/creator', { replace: true });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setSaving(false);
    }
  }

  return <section className="platform-card">
    {resourceError ? <p role="alert">{resourceError}</p>
      : data && !linked ? <><h2>Connect your Instagram profile</h2>
        <p>Choose the Instagram creator you intend to connect before continuing.</p>
        <AuthorizationStarter /></>
      : linked && !done ? <>
        <h2>Commercial profile</h2>
        <p>Verified Instagram profile <strong>{data.linked_profile.handle}</strong></p>
        {['active', 'scheduled'].includes(data.monitoring) ? <form className="platform-commercial" onSubmit={save}>
          <label>Creator-declared niche<input required maxLength={100} value={niche} onChange={(event) => setNiche(event.target.value)} /></label>
          <label>Expected compensation (INR)<input required type="number" min="0" max="1000000" step="0.01"
            value={compensation} onChange={(event) => setCompensation(event.target.value)} /></label>
          <p>This is your stated expectation for a collaboration.</p>
          <button className="platform-button" disabled={saving}>{saving ? 'Saving…' : 'Save commercial profile'}</button>
        </form> : <p>Approve monitoring on Instagram to finish onboarding. <Link to="/dealsense/creator/connected">Manage your connection</Link>.</p>}
      </> : <p role="status">{done ? 'Opening your creator dashboard…' : 'Loading your account…'}</p>}
    {error && <p role="alert">{error} <Link to="/dealsense/creator/connected">Try again from Connected accounts</Link></p>}
  </section>;
}
