import {recordActivity} from './components/Activity';
import { Ranking, Autopsy } from './components/MatchInsights';
import { useEffect, useState } from 'react';
import { apiUrl } from './api';
import { profilePath } from './community/navigation';
import './Studio.css';

const root = '/api/instagram/studio';
const pct = n => n == null ? 'Unavailable' : (100 * n).toFixed(1) + '%';
const fmt = n => n == null ? 'Unavailable' : n.toLocaleString('en-IN');
const mode = { hybrid: 'MiniLM + TF-IDF', tfidf_fallback: 'TF-IDF fallback', tfidf: 'TF-IDF', sentence: 'MiniLM' };
const fields = ['niche', 'audience', 'engagement', 'budget', 'location'];

async function request(path, options) {
  const res = await fetch(apiUrl(root + path), options);
  const data = await res.json();
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the campaign details and try again.');
  return data;
}

function Benchmark({ report }) {
  const [metric, setMetric] = useState('ndcg');
  if (!report) return <p>Offline benchmark unavailable.</p>;
  return <section className="ms-panel">
    <div className="ms-line"><h2>Offline evaluation</h2>
      <select aria-label="Benchmark metric" value={metric} onChange={e => setMetric(e.target.value)}>
        <option value="ndcg">NDCG@10</option><option value="p5">Precision@5</option>
        <option value="r10">Recall@10</option><option value="mrr">MRR</option>
      </select>
    </div>
    <p>Phase 6 · {fmt(report.creator_count)} synthetic profiles · {report.source.replace(/_/g, ' ')} labels.
      These historical scores measure agreement with weak labels. They do not measure campaign outcomes.</p>
    {Object.entries(report.metrics).map(([key, value]) => <div key={key} className="ms-bar">
      <span>{key.replace(/_/g, ' ')}</span><meter min="0" max="1" value={value[metric]} aria-label={key} />
      <b>{value[metric].toFixed(3)}</b></div>)}
  </section>;
}

function Match({ item, budget }) {
  const cost = item.estimated_collaboration_cost;
  const contributions = item.match_autopsy.weighted_contributions;
  return <article className="ms-panel ms-match">
    <div className="ms-line">
      <span className="ms-rank">#{item.rank}</span>
      <div className="ms-person"><h3><a href={process.env.REACT_APP_SITE === "dealsense" ? "/ai?creator="+encodeURIComponent(item.instagram_handle) : profilePath(item.instagram_handle)}>{item.name}</a></h3>
        {item.instagram_handle} · {item.content_niche}</div>
      <strong>{item.match_score}<small> / 100</small></strong>
    </div>
    <p>{item.reason}</p>
    <div className="ms-tags"><span>{fmt(item.followers)} followers</span>
      <span>{item.engagement_rate == null ? 'Engagement unavailable' : item.engagement_rate + '% engagement'}</span>
      <span>{cost == null ? 'Fee unavailable' : 'Est. ₹' + fmt(cost) + (cost <= budget ? ' · within budget' : ' · over budget')}</span>
      <span>{mode[item.matching_mode] || item.matching_mode}</span></div>
    <details><summary>Match Autopsy</summary><Autopsy item={item}/>
      <p>MiniLM similarity {pct(item.semantic_similarity)} · TF-IDF {pct(item.tfidf_similarity)}</p>
      {fields.map(key => <div key={key} className="ms-bar"><span>{key}</span>
        <meter min="0" max="100" aria-label={key} value={item[key + '_score']} />
        <b>{item[key + '_score']}</b></div>)}
      <h4>Weighted points and adjustments</h4>
      {Object.entries(contributions).map(([key, value]) => <div className="ms-line" key={key}>
        <span>{key.replace(/_/g, ' ')}</span><b>{value}</b></div>)}
      <h4>Trust Radar</h4>
      <p>Evidence confidence {item.evidence_confidence_score ?? 'unavailable'} · {item.trust_radar.risk_level}</p>
      <p>Audience evidence unavailable for {Object.keys(item.audience_evidence).filter(k => !item.audience_evidence[k]).join(', ') || 'no fields'}.
        Interests are inferred from profile topics. No comment evidence was used.</p>
      {item.possible_limitations.map((line, i) => <p key={i}>{line}</p>)}
    </details>
  </article>;
}

export default function Studio() {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [run, setRun] = useState(null);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    request('/status', { signal: controller.signal }).then(setInfo).catch(() => {
      if (!controller.signal.aborted) setError('Cannot reach the Studio API.');
    });
    return () => controller.abort();
  }, [retry]);

  async function submit(event) {
    event.preventDefault();
    const { token, strict_budget, target_interests, ...values } = Object.fromEntries(new FormData(event.currentTarget));
    const brief = { ...Object.fromEntries(Object.entries(values).filter(([,v]) => v.trim())),
      budget: Number(values.budget), strict_budget: Boolean(strict_budget),
      target_interests: target_interests.split(',').map(s => s.trim()).filter(Boolean) };
    setBusy(true); setError(''); setRun(null);
    try {
      const data = await request('/recommend', { method: 'POST', headers: {
        'Content-Type': 'application/json', ...(token ? { Authorization: 'Bearer ' + token } : {}),
      }, body: JSON.stringify(brief) });
      recordActivity();
      setRun({ ...data, brief });
    } catch (e) { setError(e.message || 'Recommendation unavailable.'); }
    finally { setBusy(false); }
  }

  return <div className="ms">
    <header><a href="/" className="ms-brand"><span>◈</span> DealSense</a>
      <nav><a href="/">Workspaces</a><a href="/ai">Intelligence</a><a href="/login">Console</a><a href="/enterprise/studio">Campaign Studio</a></nav></header>
    <main><div className="ms-intro"><div><small>DISCOVERY / 01</small><h1>Match Studio</h1>
      <p>Find simulated creators for your next campaign.</p></div>
      <div className="ms-health" role="status">{info ? <>
        <b>{info.database} · {fmt(info.active_creators)} active creators</b>
        <span>{info.local_model ? 'MiniLM files present' : 'Local model unavailable'} · {run?.results.length || info.initialized ? 'Engine loaded' : 'Load on request'}</span>
      </> : error ? 'API offline' : 'Connecting…'}</div></div>
      {error && <div role="alert">{error} {!info && <button onClick={() => { setError(''); setRetry(retry + 1); }}>Reconnect</button>}</div>}
      <div className="ms-grid">
        <form className="ms-panel" onSubmit={submit}>
          <h2>Campaign brief</h2>
          <label>Product<input required name="product_name" maxLength={100} placeholder="Trail GPS watch" /></label>
          <label>Category<input required name="category" maxLength={100} placeholder="Technology & Gadgets" /></label>
          <label>Brief<textarea required name="description" maxLength={2000} rows={3} placeholder="What makes the product useful, and for whom?" /></label>
          <div className="ms-pair"><label>Budget (₹)<input name="budget" type="number" min="1" required placeholder="50000" /></label>
            <label>Creator tier<select name="tier">{['any','nano','micro','macro','mega'].map(v => <option key={v}>{v}</option>)}</select></label></div>
          <label className="ms-check"><input type="checkbox" name="strict_budget" />Exclude over-budget creators</label>
          <details><summary>Audience targeting</summary>
            <div className="ms-pair"><label>Age range<input name="target_age_range" placeholder="18-34" /></label>
              <label>Gender<input name="target_gender" placeholder="All" /></label></div>
            <label>Location<input name="target_location" placeholder="Mumbai" /></label>
            <label>Interests<input name="target_interests" placeholder="Running, travel" /></label>
          </details>
          {info?.token_required && <label>Studio read token<input type="password" name="token" required autoComplete="off" /></label>}
          <button disabled={busy || !info}>{busy ? 'Ranking creators…' : 'Find creators →'}</button>
        </form>
        <div className="ms-stack" aria-live="polite">
          {busy && <p>Comparing profiles with your brief…</p>}
          {run ? <><h2>{run.brief.product_name} · {run.results.length} matches</h2>
            <p>Weighted compatibility out of 100, not a prediction of campaign success.</p>
            {!run.results.length && <p>No eligible creators. Try a broader tier or budget.</p>}
            <Ranking items={run.results}/>{run.results.map(item => <Match key={item.external_creator_id} item={item} budget={run.brief.budget} />)}</> :
            <section className="ms-guide"><small>HOW MATCHING WORKS</small><h2>From a brief to a shortlist</h2>
              <p>MiniLM compares meaning. TF-IDF checks shared terms. Hybrid mode combines them 60/40 before ranking. Each result shows the actual mode used.</p>
              <div className="ms-tags"><span>01 · Profile fit</span><span>02 · Audience</span><span>03 · Budget</span></div></section>}
          {info && <Benchmark report={info.evaluation} />}
        </div>
      </div>
    </main>
  </div>;
}
