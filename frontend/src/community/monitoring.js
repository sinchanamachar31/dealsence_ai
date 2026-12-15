
import { useCallback, useEffect, useRef, useState } from 'react';
import { apiUrl } from '../api';
import { accountRequest, useAccounts } from './accounts';

const minimum = ['profile.read', 'content.read', 'comments.read'];
const optional = ['engagement.aggregate.read', 'engagement.actor.read', 'audience.public.read'];
const date = (timestamp) => new Date(timestamp * 1000).toLocaleString();
const purpose = (value) => value === 'comment_observation' ? 'Observe comments' : value;
const statusText = {
  pending: 'Pending request', rejected: 'Rejected request', active: 'Active consent',
  expired: 'Expired consent', revoked: 'Revoked consent', inactive: 'Linked without consent',
  approved: 'Approved request', scheduled: 'Consent scheduled',
};

function useMonitoring(platform) {
  const { sessions, request } = useAccounts();
  const creator = sessions[platform]?.role === 'creator' ? sessions[platform].id : null;
  const [available, setAvailable] = useState(false);
  const [snapshot, setSnapshot] = useState(null);
  const [error, setError] = useState('');
  const refresh = useCallback(async (signal) => {
    if (!creator) return;
    try {
      const data = await request(platform, '/api/monitoring/' + platform, { signal });
      if (!signal?.aborted) {
        setSnapshot({ creator, data });
        setError('');
      }
    } catch (failure) {
      if (!signal?.aborted) {
        setSnapshot({ creator, data: [] });
        setError(failure.message);
      }
    }
  }, [creator, platform, request]);

  useEffect(() => {
    const controller = new AbortController();
    setAvailable(false);
    setSnapshot(null);
    if (creator) accountRequest('/api/monitoring/available', { signal: controller.signal })
      .then((data) => { if (!controller.signal.aborted) setAvailable(Boolean(data?.available)); })
      .catch(() => {});
    return () => controller.abort();
  }, [creator]);

  useEffect(() => {
    if (!creator || !available) return undefined;
    const controller = new AbortController();
    let lastRefresh = 0;
    let live = false;
    function reload() {
      lastRefresh = Date.now();
      refresh(controller.signal);
    }
    reload();
    let stream;
    if (platform === 'core' && typeof EventSource === 'function') {
      stream = new EventSource(apiUrl('/api/monitoring/core/events'), { withCredentials: true });
      stream.addEventListener('reset', reload);
      stream.addEventListener('update', reload);
      stream.onopen = () => { live = true; };
      stream.onerror = () => {
        live = false;
        reload();
      };
    }
    const timer = setInterval(() => {
      if (Date.now() - lastRefresh >= (live ? 12000 : 4000)) reload();
    }, 1000);
    return () => {
      controller.abort();
      stream?.close();
      clearInterval(timer);
    };
  }, [creator, available, platform, refresh]);
  const links = snapshot?.creator === creator ? snapshot.data : null;
  return { available: available && Boolean(creator), links, error, refresh, request };
}

function RequestForm({ onSubmit, pending }) {
  const [history, setHistory] = useState(0);
  const [scopes, setScopes] = useState(minimum);
  function toggle(scope, enabled) {
    const index = optional.indexOf(scope);
    const selected = enabled ? optional.slice(0, index + 1) : optional.slice(0, index).filter((item) => scopes.includes(item));
    setScopes([...minimum, ...selected]);
  }
  return <form onSubmit={(event) => {
    event.preventDefault();
    onSubmit({ scopes, history_days: history });
  }}>
    <p>Purpose: observe comments. Permission lasts 30 days after approval.</p>
    <fieldset>
      <legend>Permissions</legend>
      {minimum.map((scope) => <label key={scope}><input type="checkbox" checked disabled /> {scope}</label>)}
      {optional.map((scope) => <label key={scope}><input type="checkbox" checked={scopes.includes(scope)}
        onChange={(event) => toggle(scope, event.target.checked)} /> {scope}</label>)}
    </fieldset>
    <label>History<select value={history} onChange={(event) => setHistory(Number(event.target.value))}>
      <option value={0}>New activity only</option>
      {[7, 30, 90].map((days) => <option key={days} value={days}>{days} days before approval</option>)}
    </select></label>
    <div><button className="community-secondary" disabled={pending}>Request monitoring</button></div>
  </form>;
}

function DecisionForm({ item, onSubmit, pending }) {
  const [historyConfirmed, setHistoryConfirmed] = useState(false);
  return <form onSubmit={(event) => {
    event.preventDefault();
    onSubmit({ approve: true, history_days: item.history_days });
  }}>
    <p>Expires {date(item.expires_at)}. Approval grants 30 days of monitoring.</p>
    <p>Purpose: {purpose(item.purpose)}. Scopes: {item.scopes.join(', ')}</p>
    {item.history_days ? <label><input type="checkbox" checked={historyConfirmed}
      onChange={(event) => setHistoryConfirmed(event.target.checked)} />
      Allow access to comments from the {item.history_days} days before approval.</label>
      : <p>New activity only.</p>}
    <div className="community-account-actions">
      <button className="community-secondary" disabled={pending || Boolean(item.history_days && !historyConfirmed)}>
        Approve monitoring
      </button>
      <button type="button" className="community-secondary" disabled={pending}
        onClick={() => onSubmit({ approve: false })}>Reject monitoring</button>
    </div>
  </form>;
}

function History({ link }) {
  return <details>
    <summary>Consent history</summary>
    <ul>{link.requests.map((entry) => <li key={entry.id}>Request {entry.status} on {date(entry.created_at)}</li>)}
      {link.grants.map((entry) => <li key={entry.id}>Grant {entry.version} · {entry.status} · Expires {date(entry.ends_at)}</li>)}</ul>
  </details>;
}

function Activity({ grant, request }) {
  const [items, setItems] = useState([]);
  const [unavailable, setUnavailable] = useState(false);
  const sequence = useRef(0);
  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      const stamp = ++sequence.current;
      try {
        const rows = await request('core', '/api/monitoring/core/grants/' + grant.id + '/observations', { signal: controller.signal });
        if (!controller.signal.aborted && stamp === sequence.current) {
          setItems(rows);
          setUnavailable(false);
        }
      } catch {
        if (!controller.signal.aborted && stamp === sequence.current) {
          setItems([]);
          setUnavailable(true);
        }
      }
    };
    load();
    const timer = setInterval(load, 4000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [grant, request]);
  return <section aria-label="Authorized recent activity">
    <h4>Authorized recent activity</h4>
    {unavailable ? <p>Evidence unavailable.</p> : !items.length ? <p>No authorized comments yet.</p>
      : <ol>{items.map((item) => <li key={item.id} data-observation-id={item.id}>
        <p>{item.body}</p>
        <small>{date(item.source_at)} · Revision {item.revision} · {item.provenance === 'legacy_unverified' ? 'Unverified historical author' : 'Native comment'}</small>
      </li>)}</ol>}
  </section>;
}

function ConsentLink({ link, platform, request, refresh, summary }) {
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const prefix = '/api/monitoring/' + platform + '/links/' + link.id;
  const pending = link.requests.find((item) => item.status === 'pending');
  const grant = link.grants[0];
  const status = pending ? 'pending' : grant?.status === 'active' ? 'active'
    : link.requests[0]?.status === 'rejected' ? 'rejected' : grant?.status || link.requests[0]?.status || 'inactive';

  async function send(path, body) {
    setSaving(true);
    setError('');
    try {
      await request(platform, prefix + path, { method: 'POST', body });
      await refresh();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setSaving(false);
    }
  }

  return <article className="community-account-panel" aria-label={'Monitoring ' + link.handle}>
    <h3>{link.handle}</h3>
    {platform === 'social' && link.requester_username && <p>DealSense requester <strong>@{link.requester_username}</strong></p>}
    <p role="status">{statusText[status] || status}</p>
    {pending && platform === 'core' && <p>Purpose: {purpose(pending.purpose)}. Expires {date(pending.expires_at)}. Scopes: {pending.scopes.join(', ')}.</p>}
    {grant && <p>Grant {grant.status}. Ends {date(grant.ends_at)}. Purpose: {purpose(grant.purpose)}. Scopes: {grant.scopes.join(', ')}
      {grant.history_since ? ' · History from ' + date(grant.history_since) + ' until ' + date(grant.history_until) : ' · New activity only'}
    </p>}
    {!summary && platform === 'core' && !pending && !['active', 'scheduled'].includes(grant?.status) && <RequestForm pending={saving} onSubmit={(data) => send('/requests', data)} />}
    {platform === 'social' && pending && <DecisionForm key={pending.id} item={pending} pending={saving}
      onSubmit={(data) => send('/requests/' + pending.id + '/decision', data)} />}
    {platform === 'social' && ['active', 'scheduled'].includes(grant?.status) &&
      <div><button type="button" className="community-secondary" disabled={saving}
        onClick={() => send('/grants/' + grant.id + '/revoke')}>Revoke monitoring</button></div>}
    {!summary && platform === 'core' && grant?.status === 'active' && <Activity key={grant.id} grant={grant} request={request} />}
    {!summary && <History link={link} />}
    {error && <p role="alert">{error}</p>}
  </article>;
}

export function MonitoringPanel({ platform, summary = false, showUnavailable = false }) {
  const { available, links, error, refresh, request } = useMonitoring(platform);
  if (!available && !showUnavailable) return null;
  return <section className="community-account-panel community-monitoring" aria-label="Creator monitoring">
    <h2>{summary ? 'Connection and permission status' : 'Permissions and monitoring'}</h2>
    {!available ? <p>Monitoring status is unavailable for the current session or runtime.</p>
      : links === null && !error ? <p role="status">Loading permissions…</p>
      : !links?.length && !error ? <p>Not linked. Connect a creator profile before requesting monitoring.</p>
      : links?.map((link) => <ConsentLink key={link.id} link={link} platform={platform} request={request} refresh={refresh} summary={summary} />)}
    {error && <p role="alert">{error}</p>}
  </section>;
}
