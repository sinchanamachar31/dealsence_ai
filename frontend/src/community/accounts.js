
import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiUrl } from '../api';
import { Link } from './navigation';

const Accounts = createContext({ available: false, sessions: {} });
const renewals = new Map();

export async function accountRequest(path, { method = 'GET', body, csrf, signal } = {}) {
  const headers = { 'X-DealSense-Intent': 'account-action' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (csrf) headers['X-CSRF-Token'] = csrf;
  const response = await fetch(apiUrl(path), {
    method, credentials: 'include', headers, signal,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = new Error(typeof data?.detail === 'string' ? data.detail : 'The request could not be completed.');
    error.status = response.status;
    throw error;
  }
  return data;
}

async function sessionFor(platform, renew = false) {
  const base = '/api/accounts/' + platform;
  try {
    return await accountRequest(base + '/session');
  } catch (error) {
    if (error.status !== 401 || !renew) return null;
  }
  if (!renewals.has(platform)) {
    const refresh = async () => {
      const session = await accountRequest(base + '/session').catch(() => null);
      if (session) return session;
      const proof = await accountRequest(base + '/csrf', { method: 'POST' });
      return accountRequest(base + '/refresh', { method: 'POST', csrf: proof.csrf });
    };
    const pending = (navigator.locks
      ? navigator.locks.request('dealsense-refresh-' + platform, refresh) : refresh()
    ).catch(() => null).finally(() => renewals.delete(platform));
    renewals.set(platform, pending);
  }
  return renewals.get(platform);
}

export function AccountProvider({ children }) {
  const [available, setAvailable] = useState(false);
  const [sessions, setSessions] = useState({});
  useEffect(() => {
    let mounted = true;
    accountRequest('/api/accounts/available').then(async (result) => {
      if (!result?.available) return;
      const [social, core] = await Promise.all([sessionFor('social', true), sessionFor('core', true)]);
      if (mounted) {
        setSessions({ social, core });
        setAvailable(true);
      }
    }).catch(() => {});
    return () => { mounted = false; };
  }, []);

  const request = useCallback(async (platform, path, options = {}) => {
    try {
      return await accountRequest(path, { ...options, csrf: sessions[platform]?.csrf });
    } catch (error) {
      if (error.status !== 401 || !sessions[platform]) throw error;
      const session = await sessionFor(platform, true);
      setSessions((current) => ({ ...current, [platform]: session }));
      if (!session) throw error;
      return accountRequest(path, { ...options, csrf: session.csrf });
    }
  }, [sessions]);

  async function signIn(platform, action, body) {
    const session = await accountRequest('/api/accounts/' + platform + '/' + action, { method: 'POST', body });
    setSessions((current) => ({ ...current, [platform]: session }));
  }

  async function signOut(platform) {
    await request(platform, '/api/accounts/' + platform + '/logout', { method: 'POST' });
    setSessions((current) => ({ ...current, [platform]: null }));
  }

  return <Accounts.Provider value={{ available, sessions, signIn, signOut, request }}>{children}</Accounts.Provider>;
}

export function useAccounts() {
  return useContext(Accounts);
}

export function useAccountResource(path, platform = 'social') {
  const { available, request } = useAccounts();
  const [resource, setResource] = useState(null);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision((value) => value + 1), []);

  useEffect(() => {
    if (!available || !path) return undefined;
    const controller = new AbortController();
    request(platform, path, { signal: controller.signal }).then((value) => {
      if (!controller.signal.aborted) {
        setResource({ path, value });
        setError('');
      }
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [available, path, platform, request, revision]);

  return { data: resource?.path === path ? resource.value : null, error, reload };
}

function LinkCreator({ core, social }) {
  const canLink = core?.role === 'creator' && social?.role === 'creator';
  const { request } = useAccounts();
  const profiles = useAccountResource(canLink ? '/api/accounts/social/profiles/owned' : null);
  const links = useAccountResource(core?.role === 'creator' ? '/api/accounts/core/creator-links' : null, 'core');
  const [selected, setSelected] = useState('');
  const [password, setPassword] = useState('');
  const [challenge, setChallenge] = useState(null);
  const [notice, setNotice] = useState('');
  const [pending, setPending] = useState(false);
  useEffect(() => {
    setChallenge(null);
    setPassword('');
  }, [social?.id, core?.id]);

  async function link(event) {
    event.preventDefault();
    setPending(true);
    setNotice('');
    try {
      if (!challenge) {
        const id = Number(selected || profiles.data?.[0]?.id);
        const proof = await request('core', '/api/accounts/link/start', {
          method: 'POST', body: { creator_id: id, password },
        });
        setChallenge(proof);
      } else {
        await request('social', '/api/accounts/link/confirm', {
          method: 'POST', body: { challenge: challenge.challenge },
        });
        setChallenge(null);
        setNotice('Creator profile linked. Monitoring is disabled.');
        links.reload();
      }
    } catch (error) {
      setNotice(error.message);
    } finally {
      setPassword('');
      setPending(false);
    }
  }

  if (core?.role !== 'creator') return null;
  return <section className="community-account-panel" aria-labelledby="linked-profiles">
    <h3 id="linked-profiles">Linked social profiles</h3>
    {!!links.data?.length && <ul>{links.data.map((item) => <li key={item.creator_id}>{item.handle} · Monitoring disabled</li>)}</ul>}
    {!canLink ? <p><Link to="/profile">Sign in to your social creator account</Link> to link a profile.</p>
      : <form onSubmit={link}>
        {challenge ? <p>Approve linking {profiles.data?.find((profile) => profile.id === challenge.creator_id)?.handle}
          {' '}to the DealSense account @{core.username}. Monitoring remains disabled.</p>
          : <>
            <label>Social profile<select value={selected || profiles.data?.[0]?.id || ''}
              onChange={(event) => setSelected(event.target.value)} required>
              {(profiles.data || []).map((profile) => <option key={profile.id} value={profile.id}>{profile.handle}</option>)}
            </select></label>
            <label>DealSense password<input type="password" value={password}
              onChange={(event) => setPassword(event.target.value)} required autoComplete="current-password" /></label>
          </>}
        <div className="community-account-actions">
          <button className="community-secondary" disabled={pending || !profiles.data?.length}>
            {challenge ? 'Approve link as social creator' : 'Start creator link'}
          </button>
          {challenge && <button type="button" className="community-secondary" onClick={() => setChallenge(null)}>Cancel</button>}
        </div>
      </form>}
    {(notice || profiles.error || links.error) && <p role="status">{notice || profiles.error || links.error}</p>}
  </section>;
}

export function AccountPanel({ platform }) {
  const { available, sessions, signIn, signOut } = useAccounts();
  const [action, setAction] = useState('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState('creator');
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  if (!available) return null;
  const session = sessions[platform];
  const core = platform === 'core';
  const title = core ? 'DealSense account' : 'Community account';

  async function submit(event) {
    event.preventDefault();
    setError('');
    setPending(true);
    try {
      if (session) await signOut(platform);
      else await signIn(platform, action, {
        username, password, ...(action === 'register' ? { role: core ? role : 'audience' } : {}),
      });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setPassword('');
      setPending(false);
    }
  }

  return <section className="community-account-panel" aria-label={title}>
    <h2>{title}</h2>
    <form onSubmit={submit}>
      {session ? <p>Signed in as <strong>@{session.username}</strong> ({session.role})</p> : <>
        <label>Username<input value={username} onChange={(event) => setUsername(event.target.value)}
          autoComplete="username" maxLength={32} required /></label>
        <label>Password<input type="password" value={password} onChange={(event) => setPassword(event.target.value)}
          autoComplete={action === 'login' ? 'current-password' : 'new-password'} maxLength={128} required /></label>
        {core && action === 'register' && <label>Account type<select value={role} onChange={(event) => setRole(event.target.value)}>
          <option value="creator">Creator</option><option value="enterprise">Enterprise</option>
        </select></label>}
      </>}
      <div className="community-account-actions">
        <button className="community-secondary" disabled={pending}>{session ? 'Sign out'
          : action === 'login' ? 'Sign in' : 'Register'}</button>
        {!session && <button type="button" className="community-secondary" onClick={() => {
          setAction(action === 'login' ? 'register' : 'login');
          setError('');
        }}>{action === 'login' ? 'Create an account' : 'Use an existing account'}</button>}
      </div>
    </form>
    {error && <p role="alert">{error}</p>}
    {core && <LinkCreator core={session} social={sessions.social} />}
  </section>;
}
