import Lens from '../Lens';
import React, { useEffect, useState } from 'react';
import {
  fetchCreatorPerformanceIntelligence,
  fetchPerformanceIntelligencePool,
} from '../../api';
import { Avatar } from '../../community/media';
import ProductBriefForm from './ProductBriefForm';
import {
  creatorReference,
  formatCompactCount,
  formatCurrencyInr,
  formatNumber,
  formatScore,
  getDataOriginMeta,
  resolveAiCreatorAvatar,
  toProductPayload,
} from './dsFormatters';

function PerformanceDetailCard({
  creators = [],
  item,
  onOpenProfile,
  onInspectTrust,
}) {
  if (!item) return null;

  const origin = getDataOriginMeta(item);
  const comp = item.component_scores || {};
  const metrics = item.metrics || {};
  const hist = metrics.historical_engagement || {};
  const aud = metrics.audience_quality || {};
  const rel = metrics.content_relevance || {};
  const cons = metrics.consistency || {};
  const reach = metrics.estimated_reach || {};
  const inter = metrics.expected_interactions || {};
  const roi = metrics.estimated_campaign_roi || {};
  const dq = metrics.confidence_and_data_quality || {};
  const trustCtx = item.trust_radar_context || {};
  const excluded = item.excluded_components || {};
  const avatarCreator = origin.tone === 'simulated' ? resolveAiCreatorAvatar(creators, item) : null;

  const componentRows = [
    ['Historical Engagement', comp.historical_engagement_score, 'historical_engagement'],
    ['Audience Quality', comp.audience_quality_score, 'audience_quality'],
    ['Content Relevance', comp.content_relevance_score, 'content_relevance'],
    ['Consistency', comp.consistency_score, 'consistency'],
    ['Estimated Reach', comp.estimated_reach_score, 'estimated_reach'],
    ['Data Quality', comp.data_quality_score, 'data_quality'],
  ];

  return (
    <article className="ds-card">
      <Lens title="Performance profile" kind="radar" data={componentRows.map(([label,score,key])=>({label:label.split(" ")[0],score,note:label+" · weight "+(item.weights_used?.[key] ?? "unavailable")}))} series={{score:"Model score / 100"}}/>
        <div className="ds-creator-header">
        <div>
          <div className="ds-creator-title">
            {item.rank != null && <span className="ds-rank-pill">#{item.rank}</span>}
            {avatarCreator?.avatar_url && <Avatar creator={avatarCreator} size={34} />}
            <h3>{item.instagram_handle || item.influencer_id}</h3>
            {item.name && <span className="ds-muted">({item.name})</span>}
            <span className={`ds-badge ds-badge--${origin.tone}`}>{origin.label}</span>
            {item.follower_tier && (
              <span className="ds-badge ds-badge--neutral">
                {String(item.follower_tier).toUpperCase()}
              </span>
            )}
          </div>
          <p className="ds-muted" style={{ marginTop: 6 }}>
            {item.content_niche || 'N/A'} · Followers: <strong>{formatCompactCount(item.followers)}</strong> ·
            Band: <strong>{item.performance_band || 'N/A'}</strong> · Confidence:{' '}
            <strong>{formatScore(dq.confidence_score, 1, '%')}</strong> ({dq.confidence_level || 'N/A'}) ·
            Trust Status: <strong>{trustCtx.anomaly_status || 'N/A'}</strong>
          </p>
        </div>

        <div className="ds-score-box">
          <span>Overall Performance</span>
          <strong>{formatScore(item.overall_performance_score, 1)}</strong>
        </div>
      </div>

      {/* 6 Governed Score Components */}
      <div className="ds-bar-grid" style={{ gridTemplateColumns: 'repeat(3, minmax(0, 1fr))' }}>
        {componentRows.map(([label, score, key]) => {
          const isExcluded = score === null || score === undefined;
          const pct = !isExcluded && Number.isFinite(Number(score))
            ? Math.min(100, Math.max(0, Number(score)))
            : 0;
          const weightPct = item.weights_used?.[key] != null
            ? `${Math.round(item.weights_used[key] * 100)}% wt`
            : (excluded[key] ? `Excluded (${excluded[key]})` : 'Excluded');
          return (
            <div className="ds-bar-item" key={key}>
              <div className="ds-bar-label">
                <span>{label}</span>
                <strong>{isExcluded ? 'N/A' : formatScore(score, 1)}</strong>
              </div>
              <div className="ds-bar-track">
                <div className="ds-bar-fill" style={{ width: `${pct}%` }} />
              </div>
              <span className="ds-muted" style={{ fontSize: 10, display: 'block', marginTop: 4 }}>
                {weightPct}
              </span>
            </div>
          );
        })}
      </div>

      {/* 8-Metric Breakdown Grid */}
      <div className="ds-grid-2" style={{ marginTop: 16 }}>
        <div className="ds-kpi">
          <span>1. Historical Engagement ({hist.provenance || 'N/A'})</span>
          <strong>{formatScore(hist.effective_engagement_rate, 2, '%')} ER</strong>
          <small>
            Calculated: {formatScore(hist.calculated_engagement_rate, 2, '%')} · Reported:{' '}
            {formatScore(hist.reported_engagement_rate, 2, '%')} · Tier Benchmark:{' '}
            {formatScore(hist.tier_benchmark_er, 2, '%')} · Cohort Percentile:{' '}
            {formatScore(hist.cohort_percentile, 1, '%')}
          </small>
        </div>

        <div className="ds-kpi">
          <span>2. Audience Quality ({aud.provenance || 'N/A'})</span>
          <strong>{aud.quality_band || 'N/A'}</strong>
          <small>
            Observed Signals: {formatScore(aud.observed_signals_count, 0)} · Unknown:{' '}
            {formatScore(aud.unknown_signals_count, 0)} · Target Align:{' '}
            {formatScore(aud.target_audience_alignment_score, 1)}
          </small>
        </div>

        <div className="ds-kpi">
          <span>3. Content Relevance ({rel.provenance || 'N/A'})</span>
          <strong>{rel.score == null ? 'N/A' : `${formatScore(rel.score, 1)} / 100`}</strong>
          <small>
            Mode: {rel.matching_mode || 'N/A'} · Semantic: {formatScore(rel.semantic_similarity, 3)} ·
            TF-IDF: {formatScore(rel.tfidf_similarity, 3)} · Status: {rel.status || 'N/A'}
          </small>
        </div>

        <div className="ds-kpi">
          <span>4. Post-Level Consistency ({cons.provenance || 'N/A'})</span>
          <strong>{cons.score == null ? 'N/A' : `${formatScore(cons.score, 1)} / 100`}</strong>
          <small>
            Posts Evaluated: {formatScore(cons.post_count_evaluated, 0)} · CV:{' '}
            {formatScore(cons.coefficient_of_variation, 3)} · Source: {cons.post_history_source || 'N/A'}
          </small>
        </div>

        <div className="ds-kpi">
          <span>5. Estimated Reach ({reach.provenance || 'N/A'})</span>
          <strong>
            {reach.estimated_reach_midpoint == null
              ? 'N/A'
              : `${formatNumber(reach.estimated_reach_midpoint)} mid`}
          </strong>
          <small>
            Range:{' '}
            {reach.estimated_reach_range
              ? `${formatNumber(reach.estimated_reach_range.min)} – ${formatNumber(reach.estimated_reach_range.max)}`
              : 'N/A'}{' '}
            · Method: {reach.reach_method || 'N/A'}
          </small>
        </div>

        <div className="ds-kpi">
          <span>6. Expected Interactions ({inter.provenance || 'N/A'})</span>
          <strong>
            {inter.expected_total_interactions == null
              ? 'N/A'
              : `${formatNumber(inter.expected_total_interactions)} est.`}
          </strong>
          <small>
            Likes: {formatNumber(inter.expected_likes)} · Comments: {formatNumber(inter.expected_comments)} ·
            Observed Avg Likes/Comments: {formatNumber(inter.observed_average_likes)} /{' '}
            {formatNumber(inter.observed_average_comments)}
          </small>
        </div>

        <div className="ds-kpi">
          <span>7. Scenario-Based Campaign ROI (Excluded from Score)</span>
          <strong>
            {roi.status === 'scenario_estimated'
              ? `${formatScore(roi.estimated_roi_pct, 1, '%')} (${formatScore(roi.estimated_roas, 2, 'x')} ROAS)`
              : 'N/A (Missing Scenario Inputs)'}
          </strong>
          <small>
            {roi.status === 'scenario_estimated'
              ? `Est. Revenue: ${formatCurrencyInr(roi.estimated_revenue)} · Est. Orders: ${formatScore(roi.estimated_orders, 1)} · Cost: ${formatCurrencyInr(roi.assumptions?.campaign_cost)}`
              : `Missing: ${(roi.missing_inputs || []).join(', ') || 'average_order_value'}`}
          </small>
        </div>

        <div className="ds-kpi">
          <span>8. Confidence &amp; Data Quality</span>
          <strong>
            {formatScore(dq.data_quality_score, 1)} DQ · {formatScore(dq.confidence_score, 1)}% Conf
          </strong>
          <small>
            Completeness: {dq.profile_completeness || 'N/A'} · Freshness: {dq.data_freshness || 'N/A'} ·
            Missing Core: {(dq.missing_core_fields || []).length}
          </small>
        </div>
      </div>

      {/* Highlights, Caveats & Governance Disclaimers */}
      <div className="ds-autopsy">
        {Array.isArray(item.summary?.highlights) && item.summary.highlights.length > 0 && (
          <div>
            <h4>Highlights</h4>
            <ul className="ds-bullet-list">
              {item.summary.highlights.map((h, i) => <li key={i}>{h}</li>)}
            </ul>
          </div>
        )}
        {Array.isArray(item.summary?.caveats) && item.summary.caveats.length > 0 && (
          <div>
            <h4>Governance &amp; Telemetry Caveats</h4>
            <ul className="ds-bullet-list">
              {item.summary.caveats.map((c, i) => <li key={i}>{c}</li>)}
            </ul>
          </div>
        )}
        <div className="ds-banner-note">
          <strong>Scenario ROI Notice:</strong> {roi.disclaimer || item.disclaimer}
        </div>
      </div>

      <div className="ds-actions-row">
        <span className="ds-muted">
          Provenance: ER={dq.metric_provenance?.engagement_rate || 'N/A'}, Reach=
          {dq.metric_provenance?.estimated_reach || 'N/A'}, Consistency=
          {dq.metric_provenance?.consistency || 'N/A'}
        </span>
        <div className="ds-btn-group">
          {item.candidate_source === 'instagram_backend' && (
            <button
              type="button"
              className="sim-button sim-button--quiet"
              onClick={() => onOpenProfile(item.instagram_handle)}
            >
              IG Profile
            </button>
          )}
          <button
            type="button"
            className="sim-button sim-button--outline"
            onClick={() => onInspectTrust(item.influencer_id || item.instagram_handle)}
          >
            Inspect Trust Radar
          </button>
        </div>
      </div>
    </article>
  );
}

function PerformanceIntelligenceView({
  creators = [],
  brief,
  onBriefChange,
  initialHandleOrId = '',
  initialCandidateSource = 'combined',
  onOpenProfile,
  onInspectTrust,
}) {
  const [evaluationMode, setEvaluationMode] = useState(initialHandleOrId ? 'single' : 'pool');
  const [handleOrId, setHandleOrId] = useState(initialHandleOrId || creatorReference(creators[0]) || '');
  const [candidateSource, setCandidateSource] = useState(initialCandidateSource || 'combined');
  const [matchingMode, setMatchingMode] = useState('hybrid');
  const [includeProductContext, setIncludeProductContext] = useState(true);
  const [topN, setTopN] = useState(6);
  const [nicheFilter, setNicheFilter] = useState('');

  // Scenario ROI configurable assumptions (never enters Overall Performance Score)
  const [campaignCost, setCampaignCost] = useState('');
  const [aov, setAov] = useState('1200');
  const [ctr, setCtr] = useState('0.013');
  const [cvr, setCvr] = useState('0.02');
  const [margin, setMargin] = useState('0.30');

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [singleResult, setSingleResult] = useState(null);
  const [poolResult, setPoolResult] = useState(null);

  useEffect(() => {
    if (initialHandleOrId) {
      setHandleOrId(initialHandleOrId);
      setEvaluationMode('single');
    }
  }, [initialHandleOrId]);

  useEffect(() => {
    if (initialCandidateSource) {
      setCandidateSource(initialCandidateSource);
    }
  }, [initialCandidateSource]);

  const buildPayload = () => {
    const parsedAov = aov === '' ? null : Number(aov);
    const parsedCost = campaignCost === '' ? null : Number(campaignCost);
    return {
      product: includeProductContext ? toProductPayload(brief) : null,
      candidate_source: candidateSource,
      matching_mode: matchingMode,
      roi_assumptions: {
        ctr: Number(ctr) || 0.013,
        conversion_rate: Number(cvr) >= 0 ? Number(cvr) : 0.02,
        average_order_value: Number.isFinite(parsedAov) && parsedAov >= 0 ? parsedAov : null,
        profit_margin: Number(margin) || 0.30,
      },
      campaign_cost: Number.isFinite(parsedCost) && parsedCost >= 0 ? parsedCost : null,
    };
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      const payload = buildPayload();
      if (evaluationMode === 'single') {
        if (!String(handleOrId || '').trim()) {
          setError('Please select or enter a creator handle or ID.');
          setLoading(false);
          return;
        }
        const data = await fetchCreatorPerformanceIntelligence(handleOrId, payload);
        setSingleResult(data);
        setPoolResult(null);
      } else {
        const data = await fetchPerformanceIntelligencePool({
          ...payload,
          top_n: Number(topN) || 6,
          niche: nicheFilter.trim() || null,
        });
        setPoolResult(data);
        setSingleResult(null);
      }
    } catch (err) {
      setError(err.message || 'Performance intelligence evaluation failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="ds-list">
      <form className="ds-card" onSubmit={handleSubmit}>
        <div className="ds-card-header">
          <div>
            <span className="sim-eyebrow">8-METRIC GOVERNED EVALUATION</span>
            <h2>Performance Intelligence</h2>
            <p className="ds-muted">
              Evaluates historical engagement, audience quality, content relevance, post consistency,
              reach, interactions, scenario ROI (excluded from score), and data confidence.
            </p>
          </div>

          <div className="ds-btn-group">
            <button
              type="button"
              className={`ds-subtab${evaluationMode === 'single' ? ' is-active' : ''}`}
              onClick={() => setEvaluationMode('single')}
            >
              Single Creator
            </button>
            <button
              type="button"
              className={`ds-subtab${evaluationMode === 'pool' ? ' is-active' : ''}`}
              onClick={() => setEvaluationMode('pool')}
            >
              Ranked Pool
            </button>
          </div>
        </div>

        <div className="ds-form-grid ds-form-grid--4">
          {evaluationMode === 'single' ? (
            <div className="ds-field" style={{ gridColumn: 'span 2' }}>
              <label htmlFor="pi-creator">Creator Handle or ID *</label>
              <input
                id="pi-creator"
                list="pi-creator-list"
                type="text"
                value={handleOrId}
                onChange={(e) => setHandleOrId(e.target.value)}
                placeholder="e.g. @kiara.in.daylight or inf_2113"
              />
              <datalist id="pi-creator-list">
                {creators.slice(0, 60).map((c) => (
                  <option key={creatorReference(c)} value={creatorReference(c)}>
                    {c.display_name} ({c.niche})
                  </option>
                ))}
              </datalist>
            </div>
          ) : (
            <>
              <div className="ds-field">
                <label htmlFor="pi-topn">Top N Creators</label>
                <input
                  id="pi-topn"
                  type="number"
                  min="1"
                  max="50"
                  value={topN}
                  onChange={(e) => setTopN(e.target.value)}
                />
              </div>
              <div className="ds-field">
                <label htmlFor="pi-niche">Niche Filter (Optional)</label>
                <input
                  id="pi-niche"
                  type="text"
                  value={nicheFilter}
                  onChange={(e) => setNicheFilter(e.target.value)}
                  placeholder="e.g. Beauty & Skincare"
                />
              </div>
            </>
          )}

          <div className="ds-field">
            <label htmlFor="pi-source">Candidate Source</label>
            <select
              id="pi-source"
              value={candidateSource}
              onChange={(e) => setCandidateSource(e.target.value)}
            >
              <option value="combined">All Sources (Combined Pool)</option>
              <option value="instagram_backend">Simulated Instagram</option>
              <option value="synthetic_dataset">Synthetic</option>
            </select>
          </div>

          <div className="ds-field">
            <label htmlFor="pi-mode">Matching Mode</label>
            <select
              id="pi-mode"
              value={matchingMode}
              onChange={(e) => setMatchingMode(e.target.value)}
            >
              <option value="hybrid">Hybrid</option>
              <option value="sentence">Semantic</option>
              <option value="tfidf">TF-IDF</option>
            </select>
          </div>
        </div>

        {/* Scenario ROI Inputs */}
        <div style={{ marginTop: 16, paddingTop: 14, borderTop: '1px solid #f0ecf3' }}>
          <span className="sim-eyebrow">
            SCENARIO ROI ASSUMPTIONS (FINANCIAL SENSITIVITY ONLY — NEVER ENTERS SCORE)
          </span>
          <div className="ds-form-grid ds-form-grid--4" style={{ marginTop: 8, gridTemplateColumns: 'repeat(5, minmax(0, 1fr))' }}>
            <div className="ds-field">
              <label htmlFor="pi-aov">Avg Order Value (₹)</label>
              <input id="pi-aov" type="number" min="0" step="any" value={aov} onChange={(e) => setAov(e.target.value)} placeholder="e.g. 1200" />
            </div>
            <div className="ds-field">
              <label htmlFor="pi-cost">Campaign Cost (₹)</label>
              <input id="pi-cost" type="number" min="0" step="any" value={campaignCost} onChange={(e) => setCampaignCost(e.target.value)} placeholder="Auto rate if blank" />
            </div>
            <div className="ds-field">
              <label htmlFor="pi-ctr">CTR (0–1)</label>
              <input id="pi-ctr" type="number" min="0.0001" max="1" step="any" value={ctr} onChange={(e) => setCtr(e.target.value)} />
            </div>
            <div className="ds-field">
              <label htmlFor="pi-cvr">Conv Rate (0–1)</label>
              <input id="pi-cvr" type="number" min="0" max="1" step="any" value={cvr} onChange={(e) => setCvr(e.target.value)} />
            </div>
            <div className="ds-field">
              <label htmlFor="pi-margin">Profit Margin (0–1)</label>
              <input id="pi-margin" type="number" min="0.001" max="1" step="any" value={margin} onChange={(e) => setMargin(e.target.value)} />
            </div>
          </div>
        </div>

        <div style={{ marginTop: 14 }}>
          <label className="ds-checkbox">
            <input
              type="checkbox"
              checked={includeProductContext}
              onChange={(e) => setIncludeProductContext(e.target.checked)}
            />
            <span>Include Product Brief context (needed to compute Content Relevance; otherwise excluded cleanly)</span>
          </label>
        </div>

        {includeProductContext && (
          <div style={{ marginTop: 14, paddingTop: 14, borderTop: '1px solid #f0ecf3' }}>
            <ProductBriefForm brief={brief} onChange={onBriefChange} showBudget={false} compact />
          </div>
        )}

        <div className="ds-actions-row">
          <span className="ds-muted">
            Endpoint:{' '}
            <code>
              {evaluationMode === 'single'
                ? 'POST /api/instagram/creators/{handle_or_id}/performance-intelligence'
                : 'POST /api/instagram/performance-intelligence'}
            </code>
          </span>
          <button type="submit" className="sim-button sim-button--primary" disabled={loading}>
            {loading ? 'Analyzing Performance...' : 'Run Performance Intelligence'}
          </button>
        </div>
      </form>

      {error && <div className="ds-banner-error" role="alert">{error}</div>}

      {singleResult && (
        <PerformanceDetailCard
          creators={creators}
          item={singleResult}
          onOpenProfile={onOpenProfile}
          onInspectTrust={onInspectTrust}
        />
      )}

      {poolResult && (
        <div className="ds-list">
          <div className="ds-card">
            <div className="ds-summary-strip">
              <div className="ds-kpi">
                <span>Evaluated Pool</span>
                <strong>{formatNumber(poolResult.total_candidates_evaluated)}</strong>
                <small>Source: {poolResult.candidate_source}</small>
              </div>
              <div className="ds-kpi">
                <span>Returned Top N</span>
                <strong>{formatNumber(poolResult.returned_count)}</strong>
                <small>Sorted by Performance Score</small>
              </div>
              <div className="ds-kpi">
                <span>Simulated Instagram</span>
                <strong>{formatNumber(poolResult.instagram_candidates_count)}</strong>
                <small>From Instagram backend DB</small>
              </div>
              <div className="ds-kpi">
                <span>Synthetic Dataset</span>
                <strong>{formatNumber(poolResult.synthetic_candidates_count)}</strong>
                <small>From unified synthetic pool</small>
              </div>
            </div>
          </div>

          {(poolResult.results || []).map((entry) => (
            <PerformanceDetailCard
              key={entry.influencer_id || entry.instagram_handle}
              creators={creators}
              item={entry}
              onOpenProfile={onOpenProfile}
              onInspectTrust={onInspectTrust}
            />
          ))}
        </div>
      )}
    </div>
  );
}

export default PerformanceIntelligenceView;
