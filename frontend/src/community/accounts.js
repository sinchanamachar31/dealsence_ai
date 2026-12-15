
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { apiUrl } from '../api';
import { Link } from './navigation';
import { platformMode } from '../platformMode';

const Accounts = createContext({ available: false, ready: false, sessions: {} });
const renewals = new Map();
const withAudienceLock = (platform, action) => navigator.locks
  ? navigator.locks.request('dealsense-refresh-' + platform, action) : action();

export async function accountRequest(path, { method = 'GET', body, csrf, signal, expectedAccount } = {}) {
  const headers = { 'X-DealSense-Intent': 'account-action' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (csrf) headers['X-CSRF-Token'] = csrf;
  if (expectedAccount) headers['X-DealSense-Account'] = expectedAccount;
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

export function AccountProvider({ children, audience }) {
  const [available, setAvailable] = useState(false);
  const [ready, setReady] = useState(false);
  const [sessions, setSessions] = useState({});
  const [linkDraft, setLinkDraft] = useState(null);
  const current = useRef({});
  const channel = useRef(null);

  const publishSession = useCallback((platform, session) => {
    if (current.current[platform] === session) return;
    current.current = { ...current.current, [platform]: session };
    setSessions(current.current);
  }, []);

  useEffect(() => {
    let mounted = true;
    const platforms = ['social', 'core'].filter((platform) => !audience || audience === 'combined' || audience === platform);
    async function restore(platform) {
      const previous = current.current[platform];
      const session = await sessionFor(platform, true);
      if (mounted && current.current[platform] === previous) {
        if (previous?.id !== session?.id) setLinkDraft(null);
        publishSession(platform, session);
      }
    }
    accountRequest('/api/accounts/available').then(async (result) => {
      if (!mounted || !result?.available) return;
      await Promise.all(platforms.map(restore));
      if (mounted) setAvailable(true);
    }).catch(() => {}).finally(() => { if (mounted) setReady(true); });

    const listener = typeof BroadcastChannel === 'function' ? new BroadcastChannel('dealsense-account-change') : null;
    channel.current = listener;
    if (listener) listener.onmessage = ({ data }) => {
      if (platforms.includes(data)) restore(data);
    };
    return () => { mounted = false; listener?.close(); channel.current = null; };
  }, [audience, publishSession]);

  const request = useCallback(async (platform, path, options = {}) => {
    const previous = current.current[platform];
    const expectedAccount = platformMode === 'combined' ? undefined : previous?.id;
    try {
      return await accountRequest(path, { ...options, csrf: previous?.csrf, expectedAccount });
    } catch (error) {
      if (![401, 409].includes(error.status) || !previous || current.current[platform] !== previous || options.signal?.aborted) throw error;
      const session = await sessionFor(platform, true);
      if (current.current[platform] !== previous) throw error;
      publishSession(platform, session);
      if (session?.id !== previous.id) setLinkDraft(null);
      // A state-changing request must never be retried with another identity.
      if (error.status !== 401 || session?.id !== previous.id || options.signal?.aborted) throw error;
      return accountRequest(path, { ...options, csrf: session.csrf, expectedAccount });
    }
  }, [publishSession]);

  async function signIn(platform, action, body) {
    await withAudienceLock(platform, async () => {
      const session = await accountRequest('/api/accounts/' + platform + '/' + action, { method: 'POST', body });
      setLinkDraft(null);
      publishSession(platform, session);
      channel.current?.postMessage(platform);
    });
  }

  async function signOut(platform) {
    await withAudienceLock(platform, async () => {
      const session = current.current[platform];
      if (!session) return;
      try {
        await accountRequest('/api/accounts/' + platform + '/logout', { method: 'POST', csrf: session.csrf });
      } catch (error) {
        if (error.status !== 401) throw error;
      }
      setLinkDraft(null);
      publishSession(platform, null);
      channel.current?.postMessage(platform);
    });
  }

  return <Accounts.Provider value={{ available, ready, sessions, signIn, signOut, request, linkDraft, setLinkDraft }}>{children}</Accounts.Provider>;
}

export function useAccounts() {
  return useContext(Accounts);
}

export function useAccountResource(path, platform = 'social') {
  const { available, request, sessions } = useAccounts();
  const accountId = sessions[platform]?.id;
  const [resource, setResource] = useState(null);
  const [failure, setFailure] = useState(null);
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision((value) => value + 1), []);

  useEffect(() => {
    if (!available || !path) return undefined;
    const controller = new AbortController();
    request(platform, path, { signal: controller.signal }).then((value) => {
      if (!controller.signal.aborted) {
        setResource({ path, accountId, value });
        setFailure(null);
      }
    }).catch((error) => {
      if (!controller.signal.aborted) setFailure({ path, accountId, message: error.message });
    });
    return () => controller.abort();
  }, [available, path, platform, request, revision, accountId]);

  const current = (entry) => entry?.path === path && entry?.accountId === accountId;
  return { data: current(resource) ? resource.value : null, error: current(failure) ? failure.message : '', reload };
}

export function ConnectedAccounts() {
  const { sessions, request, linkDraft, setLinkDraft } = useAccounts();
  const { core, social } = sessions;
  const canLink = core?.role === 'creator' && social?.role === 'creator';
  const profiles = useAccountResource(canLink ? '/api/accounts/social/profiles/owned' : null);
  const links = useAccountResource(core?.role === 'creator' ? '/api/accounts/core/creator-links' : null, 'core');
  const [selected, setSelected] = useState('');
  const [password, setPassword] = useState('');
  const [notice, setNotice] = useState('');
  const [pending, setPending] = useState(false);
  const eligible = (profiles.data || []).filter(({ id }) => !links.data?.some((item) => item.creator_id === id));
  const profile = eligible.find(({ id }) => String(id) === selected) || eligible[0];
  const waiting = linkDraft?.coreId === core?.id && linkDraft?.socialId === social?.id && linkDraft;
  if (core?.role !== 'creator') return null;

  async function start(event) {
    event.preventDefault();
    if (!profile || pending) return;
    setPending(true);
    setNotice('');
    try {
      const proof = await request('core', '/api/accounts/link/start', {
        method: 'POST', body: { creator_id: profile.id, password },
      });
      setLinkDraft({ proof: proof.challenge, expiresAt: Date.now() + proof.expires_in * 1000,
        coreId: core.id, socialId: social.id, handle: profile.handle });
    } catch (error) {
      setNotice(error.message);
    } finally {
      setPassword('');
      setPending(false);
    }
  }

  return <section className="community-account-panel" aria-label="Linked social profiles">
    <h2>Connected accounts</h2>
    {links.data?.length > 0 ? <ul>{links.data.map((item) => <li key={item.creator_id}>{item.handle} · Linked</li>)}</ul>
      : links.data && <p>No linked social profiles.</p>}
    <p>Linking verifies ownership. Monitoring requires separate permission in the Community.</p>
    {!canLink ? <p><Link to="/profile">Sign in to your social creator account</Link> to link a profile.</p>
      : waiting ? <p><Link to="/profile">Review the link in your Community account</Link> in this tab.</p>
      : profile ? <form onSubmit={start}>
        <label>Social profile<select value={profile.id} onChange={(event) => setSelected(event.target.value)} required>
          {eligible.map((item) => <option key={item.id} value={item.id}>{item.handle}</option>)}
        </select></label>
        <label>DealSense password<input type="password" value={password}
          onChange={(event) => setPassword(event.target.value)} required autoComplete="current-password" /></label>
        <div><button className="community-secondary" disabled={pending}>{pending ? 'Starting…' : 'Start creator link'}</button></div>
      </form> : profiles.data && <p>No additional profiles are available to link.</p>}
    {(notice || profiles.error || links.error) && <p role="alert">{notice || profiles.error || links.error}</p>}
  </section>;
}

export function SocialLinkApproval() {
  const { sessions, request, linkDraft, setLinkDraft } = useAccounts();
  const [notice, setNotice] = useState('');
  const [pending, setPending] = useState(false);
  const { core, social } = sessions;
  if (social?.role !== 'creator' || core?.role !== 'creator') return null;
  if (!linkDraft || linkDraft.coreId !== core.id || linkDraft.socialId !== social.id) {
    return notice ? <p role="status">{notice} <Link to="/dealsense/creator/connected">Return to DealSense</Link></p> : null;
  }

  async function confirm() {
    if (pending) return;
    setNotice('');
    if (Date.now() >= linkDraft.expiresAt) {
      setLinkDraft(null);
      setNotice('The link request expired. Start a new request in DealSense.');
      return;
    }
    setPending(true);
    try {
      await request('social', '/api/accounts/link/confirm', { method: 'POST', body: { challenge: linkDraft.proof } });
      setLinkDraft(null);
      setNotice('Creator profile linked. Approve monitoring separately when a request arrives.');
    } catch (failure) {
      setNotice(failure.message);
    } finally {
      setPending(false);
    }
  }

  return <section className="community-account-panel" aria-label="Verify creator ownership">
    <h2>Verify creator ownership</h2>
    <p>Link {linkDraft.handle} to DealSense account @{core.username}. This grants no monitoring permission.</p>
    <div className="community-account-actions">
      <button className="community-secondary" type="button" disabled={pending} onClick={confirm}>Approve link as social creator</button>
      <button className="community-secondary" type="button" disabled={pending} onClick={() => setLinkDraft(null)}>Cancel link</button>
    </div>
    {notice && <p role="alert">{notice}</p>}
  </section>;
}

export function AccountPanel({ platform, mode, initialRole = 'creator' }) {
  const { available, sessions, signIn, signOut } = useAccounts();
  const [localAction, setAction] = useState('login');
  const action = mode || localAction;
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState(initialRole);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  if (!available) return null;
  const session = sessions[platform];
  const core = platform === 'core';
  const title = core ? 'DealSense account' : platformMode === 'combined' ? 'Community account' : 'Instagram account';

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
        {!session && !mode && <button type="button" className="community-secondary" onClick={() => {
          setAction(action === 'login' ? 'register' : 'login');
          setError('');
        }}>{action === 'login' ? 'Create an account' : 'Use an existing account'}</button>}
      </div>
    </form>
    {error && <p role="alert">{error}</p>}
    {core && !mode && <ConnectedAccounts />}
  </section>;
}
