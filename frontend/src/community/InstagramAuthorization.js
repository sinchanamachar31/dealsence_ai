import { useCallback, useState } from 'react';
import { fetchCreatorProfile } from '../api';
import { followPlatformUrl } from '../platformMode';
import { AccountPanel, useAccountResource, useAccounts } from './accounts';
import { useRequest } from './browsing';
import { Avatar } from './media';
import { Link } from './navigation';

const scopeLabels = {
  'profile.read': 'Read your public creator profile',
  'content.read': 'Read your posts and reels',
  'comments.read': 'Read new comments on your content',
  'engagement.aggregate.read': 'Read aggregate engagement totals',
  'engagement.actor.read': 'Read permitted engagement actor details',
  'audience.public.read': 'Read permitted public audience information',
};

export function InstagramAuthorization() {
  const { available, ready, sessions, request, signOut } = useAccounts();
  const social = sessions.social;
  const preview = useAccountResource('/api/onboarding/social');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const profile = preview.data?.expected;
  const current = preview.data?.current;
  const canDecide = Boolean(preview.data?.can_decide && social?.role === 'creator');
  const handle = profile?.handle;
  const loadProfile = useCallback((signal) => fetchCreatorProfile(handle, signal), [handle]);
  const details = useRequest(loadProfile, 0, Boolean(handle));
  const identity = details.data?.id === profile?.id ? details.data : null;

  async function decide(approve) {
    if (!profile || saving || !canDecide || (approve && !identity)) return;
    setSaving(true);
    setError('');
    try {
      const { callback_url } = await request('social', '/api/onboarding/social/decision', {
        method: 'POST', body: { creator_id: profile.id, approve },
      });
      followPlatformUrl(callback_url, 'core', ['/dealsense/creator/onboarding', '/dealsense/creator/connected']);
    } catch (failure) {
      setError(failure.message);
      setSaving(false);
    }
  }

  async function switchAccount() {
    setError('');
    setSaving(true);
    try {
      await signOut('social');
    } catch (failure) {
      setError(failure.message);
    } finally {
      setSaving(false);
    }
  }

  return <section className="community-narrow">
    <header className="community-page-header"><h1>Authorize DealSense AI</h1>
      <p>Sign in to Instagram as the creator who owns the profile, then decide what to share.</p></header>
    {!ready ? <p role="status">Checking your Instagram session…</p>
      : !available ? <p role="alert">Instagram sign-in is unavailable.</p>
      : preview.error ? <p role="alert">{preview.error}</p>
      : !preview.data ? <p role="status">Loading the authorization request…</p>
      : !canDecide ? <>
        <p>Expected Instagram creator <strong>{profile.display_name} ({profile.handle})</strong></p>
        {current && <p role="alert">Account mismatch. You are signed in as <strong>{current.display_name} ({current.handle})</strong>. Switch to the expected Instagram account to continue.</p>}
        {!social && <AccountPanel platform="social" mode="login" />}
        <button className="community-secondary" type="button" disabled>Approve permissions</button>
      </>
      : <section className="community-account-panel" aria-label="Instagram creator authorization">
        <h2>Review permissions</h2>
        {identity ? <div className="instagram-authorization-identity">
          <Avatar creator={identity} size={48} />
          <div><strong>{identity.display_name}</strong><div>{profile.handle}</div></div>
        </div> : details.error ? <p role="alert">The verified profile could not be loaded. <button type="button" onClick={details.retry}>Try again</button></p>
          : <p role="status">Loading your verified Instagram profile…</p>}
        <p><strong>Requesting application</strong> {preview.data.application} · @{preview.data.requester}</p>
        <p><strong>Purpose</strong> {preview.data.purpose === 'comment_observation' ? 'Monitor creator comments' : preview.data.purpose}</p>
        <ul>{preview.data.scopes.map((scope) => <li key={scope}>
          {scopeLabels[scope] || scope} <small><code>{scope}</code></small>
        </li>)}</ul>
        <p>{preview.data.history_days ? 'Requested lookback: ' + preview.data.history_days + ' days.' : 'New activity only. No historical access.'}
          {' '}Access expires {preview.data.duration_days} days after approval. This request expires at {new Date(preview.data.expires_at * 1000).toLocaleTimeString()}.</p>
        <div className="community-account-actions">
          <button type="button" className="community-secondary" disabled={!identity || saving} onClick={() => decide(true)}>Approve permissions</button>
          <button type="button" className="community-secondary" disabled={saving} onClick={() => decide(false)}>Decline</button>
        </div>
      </section>}
    {social && <p><button type="button" className="community-secondary" onClick={switchAccount} disabled={saving}>Switch Instagram account</button></p>}
    {error && <p role="alert">{error}</p>}
    <p><Link to="/dealsense/creator/cancel-authorization">Cancel and return to DealSense</Link></p>
  </section>;
}
