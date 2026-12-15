import {Pair} from '../Comparisons';
import React, { useEffect, useState } from 'react';
import { compareCreators } from '../../api';
import { Avatar } from '../../community/media';
import ProductBriefForm from './ProductBriefForm';
import {
  creatorReference,
  formatCurrencyInr,
  formatScore,
  getDataOriginMeta,
  getRiskTone,
  resolveAiCreatorAvatar,
  toProductPayload,
} from './dsFormatters';

function CreatorComparisonView({
  creators = [],
  brief,
  onBriefChange,
  initialCreatorA = '',
  initialCreatorB = '',
  onInspectTrust,
  onInspectPerformance,
}) {
  const [creatorA, setCreatorA] = useState(initialCreatorA || creatorReference(creators[0]) || '@kiara.in.daylight');
  const [creatorB, setCreatorB] = useState(initialCreatorB || creatorReference(creators[1]) || '@vihaan.oneport');
  const [candidateSource, setCandidateSource] = useState('combined');
  const [matchingMode, setMatchingMode] = useState('hybrid');

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (initialCreatorA) setCreatorA(initialCreatorA);
  }, [initialCreatorA]);

  useEffect(() => {
    if (initialCreatorB) setCreatorB(initialCreatorB);
  }, [initialCreatorB]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const a = String(creatorA || '').trim();
    const b = String(creatorB || '').trim();
    if (!a || !b) {
      setError('Both Creator A and Creator B handles or IDs are required.');
      return;
    }
    if (a.toLowerCase() === b.toLowerCase()) {
      setError('Please choose two distinct creators to compare.');
      return;
    }
    const product = toProductPayload(brief);
    if (!product.product_name || !product.product_category || !product.product_description) {
      setError('Product Name, Category, and Description are required.');
      return;
    }

    setLoading(true);
    setError('');
    try {
      const data = await compareCreators({
        creator_a: a,
        creator_b: b,
        product,
        candidate_source: candidateSource,
        matching_mode: matchingMode,
      });
      setResult(data);
    } catch (err) {
      setError(err.message || 'Creator comparison failed.');
    } finally {
      setLoading(false);
    }
  };

  const infA = result?.influencer_a || null;
  const infB = result?.influencer_b || null;
  const deltas = result?.component_differences || {};

  const deltaRows = [
    ['Niche Alignment', deltas.niche_diff],
    ['Audience Fit', deltas.audience_diff],
    ['Engagement Quality', deltas.engagement_diff],
    ['Budget Compatibility', deltas.budget_diff],
    ['Location Alignment', deltas.location_diff],
  ];

  return (
    <div className="ds-list">
      <form className="ds-card" onSubmit={handleSubmit}>
        <div className="ds-card-header">
          <div>
            <span className="sim-eyebrow">HEAD-TO-HEAD CAMPAIGN COMPARISON</span>
            <h2>Creator Comparison</h2>
            <p className="ds-muted">
              Evaluates two creators side-by-side for the same product brief, showing score
              deltas, collaboration cost, and Trust Radar risk level.
            </p>
          </div>
        </div>

        <div className="ds-form-grid ds-form-grid--4" style={{ marginBottom: 16 }}>
          <div className="ds-field">
            <label htmlFor="cmp-creator-a">Creator A (Handle or ID) *</label>
            <input
              id="cmp-creator-a"
              list="cmp-creator-list"
              type="text"
              value={creatorA}
              onChange={(e) => setCreatorA(e.target.value)}
              placeholder="e.g. @kiara.in.daylight or inf_2113"
            />
          </div>

          <div className="ds-field">
            <label htmlFor="cmp-creator-b">Creator B (Handle or ID) *</label>
            <input
              id="cmp-creator-b"
              list="cmp-creator-list"
              type="text"
              value={creatorB}
              onChange={(e) => setCreatorB(e.target.value)}
              placeholder="e.g. @mayaspoonful"
            />
          </div>

          <div className="ds-field">
            <label htmlFor="cmp-source">Candidate Source</label>
            <select
              id="cmp-source"
              value={candidateSource}
              onChange={(e) => setCandidateSource(e.target.value)}
            >
              <option value="combined">All Sources (Combined)</option>
              <option value="instagram_backend">Simulated Instagram</option>
              <option value="synthetic_dataset">Synthetic</option>
            </select>
          </div>

          <div className="ds-field">
            <label htmlFor="cmp-mode">Matching Mode</label>
            <select
              id="cmp-mode"
              value={matchingMode}
              onChange={(e) => setMatchingMode(e.target.value)}
            >
              <option value="hybrid">Hybrid</option>
              <option value="sentence">Semantic</option>
              <option value="tfidf">TF-IDF</option>
            </select>
          </div>
        </div>

        <datalist id="cmp-creator-list">
          {creators.slice(0, 60).map((c) => (
            <option key={creatorReference(c)} value={creatorReference(c)}>
              {c.display_name} ({c.niche})
            </option>
          ))}
        </datalist>

        <ProductBriefForm brief={brief} onChange={onBriefChange} compact />

        <div className="ds-actions-row">
          <span className="ds-muted">
            Endpoint: <code>POST /api/instagram/compare</code>
          </span>
          <div className="ds-btn-group">
            <button
              type="button"
              className="sim-button sim-button--outline"
              onClick={() => {
                setCreatorA(creatorB);
                setCreatorB(creatorA);
              }}
            >
              Swap A / B
            </button>
            <button type="submit" className="sim-button sim-button--primary" disabled={loading}>
              {loading ? 'Comparing Creators...' : 'Compare Creators'}
            </button>
          </div>
        </div>
      </form>

      {error && <div className="ds-banner-error" role="alert">{error}</div>}

      {result && infA && infB && (
        <>
          <Pair a={infA} b={infB} deltas={deltaRows}/>
          <div className="ds-card">
            <div className="ds-card-header">
              <div>
                <span className="sim-eyebrow">HEAD-TO-HEAD VERDICT</span>
                <h2>{result.comparison_verdict}</h2>
                <p className="ds-muted">
                  Product Evaluated: <strong>{result.product_evaluated || 'N/A'}</strong> ·
                  Candidate Source: <strong>{result.candidate_source || candidateSource}</strong>
                </p>
              </div>
            </div>

            <div className="ds-grid-2">
              {[
                ['Creator A', infA],
                ['Creator B', infB],
              ].map(([slotLabel, inf]) => {
                const riskTone = getRiskTone(inf.trust_risk_level);
                const origin = inf.candidate_source || inf.data_source_type ? getDataOriginMeta(inf) : null;
                const avatarCreator = origin?.tone === 'simulated' ? resolveAiCreatorAvatar(creators, inf) : null;
                return (
                  <div className="ds-kpi" key={slotLabel} style={{ padding: 18 }}>
                    <div className="ds-creator-header">
                      <div>
                        <span>{slotLabel}</span>
                        <div className="ds-creator-title" style={{ marginTop: 4 }}>
                          {avatarCreator?.avatar_url && <Avatar creator={avatarCreator} size={34} />}
                          <strong style={{ fontSize: 19, marginTop: 0 }}>{inf.handle}</strong>
                        </div>
                        <div className="ds-tags" style={{ marginTop: 8 }}>
                          {origin && (
                            <span className={`ds-badge ds-badge--${origin.tone}`}>
                              {origin.label}
                            </span>
                          )}
                          <span className="ds-badge ds-badge--neutral">
                            {inf.tier ? String(inf.tier).toUpperCase() : 'N/A'}
                          </span>
                          <span className={`ds-badge ds-badge--${riskTone}`}>
                            {inf.trust_risk_level || 'N/A'}
                          </span>
                        </div>
                      </div>
                      <div className="ds-score-box">
                        <span>Match Score</span>
                        <strong>{formatScore(inf.match_score, 1)}</strong>
                      </div>
                    </div>

                    <p className="ds-muted" style={{ margin: '12px 0 10px' }}>
                      Est. Cost: <strong>{formatCurrencyInr(inf.cost)}</strong> (
                      {inf.price_is_estimated ? 'Estimated' : 'Verified rate card'})
                    </p>

                    <div className="ds-btn-group">
                      <button
                        type="button"
                        className="sim-button sim-button--outline"
                        onClick={() => onInspectPerformance(inf.handle, inf.candidate_source || candidateSource)}
                      >
                        Performance Intel
                      </button>
                      <button
                        type="button"
                        className="sim-button sim-button--outline"
                        onClick={() => onInspectTrust(inf.handle)}
                      >
                        Trust Radar
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="ds-card">
            <div className="ds-card-header">
              <div>
                <span className="sim-eyebrow">DIMENSION DELTAS ({infA.handle} MINUS {infB.handle})</span>
                <h3>Component Score Differences</h3>
              </div>
            </div>

            <div>
              {deltaRows.map(([label, rawDelta]) => {
                const val = Number(rawDelta);
                const valid = rawDelta !== null && rawDelta !== undefined && Number.isFinite(val);
                const widthPct = valid ? Math.min(100, Math.abs(val)) : 0;
                const isNeg = valid && val < 0;
                const formatted = valid
                  ? `${val > 0 ? '+' : ''}${val.toFixed(1).replace(/\.0$/, '')} pts`
                  : 'N/A';

                return (
                  <div className="ds-delta-row" key={label}>
                    <strong>{label}</strong>
                    <div className="ds-delta-track">
                      <div
                        className={isNeg ? 'ds-delta-fill--neg' : 'ds-delta-fill--pos'}
                        style={{ width: `${widthPct}%` }}
                      />
                    </div>
                    <strong style={{ textAlign: 'right', color: isNeg ? '#bd315c' : '#7136aa' }}>
                      {formatted}
                    </strong>
                  </div>
                );
              })}
            </div>

            <div className="ds-autopsy">
              <h4>Differentiating Factors</h4>
              <ul className="ds-bullet-list">
                {(result.differentiating_factors || []).map((factor, i) => (
                  <li key={i}>{factor}</li>
                ))}
              </ul>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

export default CreatorComparisonView;
