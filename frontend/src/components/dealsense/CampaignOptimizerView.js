import Lens from '../Lens';
import React, { useState } from 'react';
import { optimizeCampaign } from '../../api';
import { Avatar } from '../../community/media';
import ProductBriefForm from './ProductBriefForm';
import {
  formatCompactCount,
  formatCurrencyInr,
  formatNumber,
  formatScore,
  getDataOriginMeta,
  getRiskTone,
  resolveAiCreatorAvatar,
  toProductPayload,
} from './dsFormatters';

const TIER_OPTIONS = ['nano', 'micro', 'macro', 'mega'];

function CampaignOptimizerView({
  creators = [],
  brief,
  onBriefChange,
  onOpenProfile,
  onInspectPerformance,
  onInspectTrust,
}) {
  const [candidateSource, setCandidateSource] = useState('combined');
  const [matchingMode, setMatchingMode] = useState('hybrid');
  const [objective, setObjective] = useState('balanced_campaign');
  const [budget, setBudget] = useState(brief.marketing_budget || 80000);
  const [creatorCount, setCreatorCount] = useState(3);
  const [minCreators, setMinCreators] = useState(2);
  const [maxCreators, setMaxCreators] = useState(5);
  const [selectedTiers, setSelectedTiers] = useState([]);
  const [tierDiversity, setTierDiversity] = useState(true);
  const [diversityWeight, setDiversityWeight] = useState(0.20);
  const [excludeHighRisk, setExcludeHighRisk] = useState(false);
  const [minConfidence, setMinConfidence] = useState('');
  const [includeAlternatives, setIncludeAlternatives] = useState(true);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [selectedPlanIdx, setSelectedPlanIdx] = useState(-1); // -1 = Primary plan, >=0 = alternative_combinations[i]

  const toggleTier = (tier) => {
    setSelectedTiers((prev) =>
      prev.includes(tier) ? prev.filter((item) => item !== tier) : [...prev, tier]
    );
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const product = toProductPayload(brief);
    if (!product.product_name || !product.product_category || !product.product_description) {
      setError('Product Name, Category, and Description are required.');
      return;
    }

    const totalBudget = Number(budget);
    if (!Number.isFinite(totalBudget) || totalBudget <= 0) {
      setError('Marketing Budget must be a positive number (> ₹0).');
      return;
    }

    const parsedMinConf = minConfidence === '' ? null : Number(minConfidence);
    setLoading(true);
    setError('');
    try {
      const data = await optimizeCampaign({
        product: { ...product, marketing_budget: totalBudget },
        marketing_budget: totalBudget,
        campaign_objective: objective,
        preferred_influencer_count: Number(creatorCount) || 3,
        min_influencers: Number(minCreators) || 1,
        max_influencers: Number(maxCreators) || 5,
        preferred_tiers: selectedTiers.length > 0 ? selectedTiers : null,
        tier_diversity: tierDiversity,
        diversity_weight: Number(diversityWeight) || 0.20,
        exclude_high_risk: excludeHighRisk,
        min_confidence: Number.isFinite(parsedMinConf) ? parsedMinConf : null,
        matching_mode: matchingMode,
        include_alternatives: includeAlternatives,
        candidate_source: candidateSource,
      });
      setResult(data);
      setSelectedPlanIdx(-1);
    } catch (err) {
      setError(err.message || 'Campaign optimization failed.');
    } finally {
      setLoading(false);
    }
  };

  const alternatives = Array.isArray(result?.alternative_combinations)
    ? result.alternative_combinations
    : [];

  const activePlan =
    selectedPlanIdx >= 0 && alternatives[selectedPlanIdx]
      ? alternatives[selectedPlanIdx]
      : result;

  const allocations = Array.isArray(activePlan?.influencer_allocations)
    ? activePlan.influencer_allocations
    : [];
  const estMetrics = activePlan?.estimated_campaign_metrics || {};

  return (
    <div className="ds-list">
      <form className="ds-card" onSubmit={handleSubmit}>
        <div className="ds-card-header">
          <div>
            <span className="sim-eyebrow">CONSTRAINED MULTI-CREATOR ALLOCATION</span>
            <h2>Campaign Optimizer</h2>
            <p className="ds-muted">
              Selects a budget-feasible creator portfolio using marginal-gain optimization, tier
              diversity, and Trust Radar guardrails with alternative roster plans.
            </p>
          </div>
        </div>

        <ProductBriefForm brief={brief} onChange={onBriefChange} showBudget={false} compact />

        <div style={{ marginTop: 18, paddingTop: 16, borderTop: '1px solid #f0ecf3' }}>
          <span className="sim-eyebrow">OPTIMIZATION CONSTRAINTS</span>
          <div className="ds-form-grid ds-form-grid--4" style={{ marginTop: 10 }}>
            <div className="ds-field">
              <label htmlFor="opt-budget">Total Campaign Budget (₹) *</label>
              <input
                id="opt-budget"
                type="number"
                min="1"
                step="any"
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                required
              />
            </div>

            <div className="ds-field">
              <label htmlFor="opt-objective">Optimization Objective</label>
              <select
                id="opt-objective"
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
              >
                <option value="balanced_campaign">Balanced Campaign</option>
                <option value="maximum_reach">Maximum Reach</option>
                <option value="maximum_engagement">Maximum Engagement</option>
                <option value="best_audience_match">Best Audience Match</option>
              </select>
            </div>

            <div className="ds-field">
              <label htmlFor="opt-source">Candidate Source</label>
              <select
                id="opt-source"
                value={candidateSource}
                onChange={(e) => setCandidateSource(e.target.value)}
              >
                <option value="combined">All Sources (Combined)</option>
                <option value="instagram_backend">Simulated Instagram</option>
                <option value="synthetic_dataset">Synthetic</option>
              </select>
            </div>

            <div className="ds-field">
              <label htmlFor="opt-mode">Matching Mode</label>
              <select
                id="opt-mode"
                value={matchingMode}
                onChange={(e) => setMatchingMode(e.target.value)}
              >
                <option value="hybrid">Hybrid</option>
                <option value="sentence">Semantic</option>
                <option value="tfidf">TF-IDF</option>
              </select>
            </div>

            <div className="ds-field">
              <label htmlFor="opt-count">Target Creator Count</label>
              <input
                id="opt-count"
                type="number"
                min="1"
                max="15"
                value={creatorCount}
                onChange={(e) => setCreatorCount(e.target.value)}
              />
            </div>

            <div className="ds-field">
              <label htmlFor="opt-min-count">Min / Max Creators</label>
              <div style={{ display: 'flex', gap: 6 }}>
                <input
                  id="opt-min-count"
                  type="number"
                  min="1"
                  max="15"
                  value={minCreators}
                  onChange={(e) => setMinCreators(e.target.value)}
                  aria-label="Minimum creators"
                />
                <input
                  type="number"
                  min="1"
                  max="15"
                  value={maxCreators}
                  onChange={(e) => setMaxCreators(e.target.value)}
                  aria-label="Maximum creators"
                />
              </div>
            </div>

            <div className="ds-field">
              <label htmlFor="opt-div-wt">Diversity Weight (0–1)</label>
              <input
                id="opt-div-wt"
                type="number"
                min="0"
                max="1"
                step="any"
                value={diversityWeight}
                onChange={(e) => setDiversityWeight(e.target.value)}
              />
            </div>

            <div className="ds-field">
              <label htmlFor="opt-min-conf">Min Confidence (0–100)</label>
              <input
                id="opt-min-conf"
                type="number"
                min="0"
                max="100"
                value={minConfidence}
                onChange={(e) => setMinConfidence(e.target.value)}
                placeholder="Optional"
              />
            </div>
          </div>

          <div style={{ marginTop: 14, display: 'grid', gap: 10 }}>
            <div className="ds-checkbox-row">
              <span className="ds-muted" style={{ fontWeight: 700 }}>Allowed Tiers (blank = any):</span>
              {TIER_OPTIONS.map((tier) => (
                <label className="ds-checkbox" key={tier}>
                  <input
                    type="checkbox"
                    checked={selectedTiers.includes(tier)}
                    onChange={() => toggleTier(tier)}
                  />
                  <span style={{ textTransform: 'capitalize' }}>{tier}</span>
                </label>
              ))}
            </div>

            <div className="ds-checkbox-row">
              <label className="ds-checkbox">
                <input
                  type="checkbox"
                  checked={tierDiversity}
                  onChange={(e) => setTierDiversity(e.target.checked)}
                />
                <span>Enforce tier diversity</span>
              </label>
              <label className="ds-checkbox">
                <input
                  type="checkbox"
                  checked={excludeHighRisk}
                  onChange={(e) => setExcludeHighRisk(e.target.checked)}
                />
                <span>Exclude High Caution Trust Radar profiles</span>
              </label>
              <label className="ds-checkbox">
                <input
                  type="checkbox"
                  checked={includeAlternatives}
                  onChange={(e) => setIncludeAlternatives(e.target.checked)}
                />
                <span>Generate alternative combinations</span>
              </label>
            </div>
          </div>
        </div>

        <div className="ds-actions-row">
          <span className="ds-muted">
            Endpoint: <code>POST /api/instagram/optimize-campaign</code>
          </span>
          <button type="submit" className="sim-button sim-button--primary" disabled={loading}>
            {loading ? 'Optimizing Portfolio...' : 'Optimize Campaign Budget'}
          </button>
        </div>
      </form>

      {error && <div className="ds-banner-error" role="alert">{error}</div>}

      {result && activePlan && (
        <>
          <div className="ds-card">
            <div className="ds-card-header">
              <div>
                <span className="sim-eyebrow">OPTIMIZED CAMPAIGN SUMMARY</span>
                <h2>{activePlan.plan_name || 'Primary Optimized Campaign'}</h2>
                <p className="ds-muted">
                  {selectedPlanIdx === -1
                    ? result.plan_explanation
                    : `Objective: ${activePlan.campaign_objective} · ${activePlan.selected_count} creators selected`}
                </p>
              </div>
              <span className={`ds-badge ${activePlan.selected_count > 0 ? 'ds-badge--low' : 'ds-badge--high'}`}>
                Status: {result.status}
              </span>
            </div>

            {alternatives.length > 0 && (
              <div className="ds-subtabs" style={{ marginBottom: 16 }}>
                <button
                  type="button"
                  className={`ds-subtab${selectedPlanIdx === -1 ? ' is-active' : ''}`}
                  onClick={() => setSelectedPlanIdx(-1)}
                >
                  Primary Plan ({result.selected_count})
                </button>
                {alternatives.map((alt, idx) => (
                  <button
                    key={alt.plan_name || idx}
                    type="button"
                    className={`ds-subtab${selectedPlanIdx === idx ? ' is-active' : ''}`}
                    onClick={() => setSelectedPlanIdx(idx)}
                  >
                    {alt.plan_name || `Alternative ${idx + 1}`} ({alt.selected_count})
                  </button>
                ))}
              </div>
            )}

            <div className="ds-summary-strip">
              <div className="ds-kpi">
                <span>Allocated / Total Budget</span>
                <strong>{formatCurrencyInr(activePlan.total_allocated_budget)}</strong>
                <small>
                  of {formatCurrencyInr(activePlan.total_budget)} (
                  {formatScore(activePlan.budget_utilization_pct, 1, '%')} used ·{' '}
                  {formatCurrencyInr(activePlan.remaining_budget)} left)
                </small>
              </div>

              <div className="ds-kpi">
                <span>Est. Organic Reach</span>
                <strong>
                  {estMetrics.estimated_organic_reach_range
                    ? `${formatCompactCount(estMetrics.estimated_organic_reach_range.min)} – ${formatCompactCount(estMetrics.estimated_organic_reach_range.max)}`
                    : 'N/A'}
                </strong>
                <small>Type: {estMetrics.prediction_type || 'Heuristic'}</small>
              </div>

              <div className="ds-kpi">
                <span>Est. Interactions</span>
                <strong>
                  {estMetrics.estimated_interactions_range
                    ? `${formatCompactCount(estMetrics.estimated_interactions_range.min)} – ${formatCompactCount(estMetrics.estimated_interactions_range.max)}`
                    : 'N/A'}
                </strong>
                <small>Actual ROI: {estMetrics.actual_roi_and_conversions || 'N/A'}</small>
              </div>

              <div className="ds-kpi">
                <span>Objective Score &amp; Tiers</span>
                <strong>{formatScore(activePlan.objective_score, 1)}</strong>
                <small>
                  {Object.entries(activePlan.tier_distribution || {}).length > 0
                    ? Object.entries(activePlan.tier_distribution)
                        .map(([t, cnt]) => `${cnt} ${t}`)
                        .join(', ')
                    : 'N/A'}
                </small>
              </div>
            </div>

            {(result.warnings?.length > 0 || activePlan.trust_warnings?.length > 0) && (
              <div className="ds-autopsy">
                <h4>Optimizer &amp; Trust Warnings</h4>
                <ul className="ds-bullet-list">
                  {(result.warnings || []).map((w, i) => <li key={`w-${i}`}>{w}</li>)}
                  {(activePlan.trust_warnings || []).map((w, i) => <li key={`tw-${i}`}>{w}</li>)}
                </ul>
              </div>
            )}

            {estMetrics.disclaimer && (
              <div className="ds-banner-note" style={{ marginTop: 12 }}>
                <strong>Heuristic Prediction Notice:</strong> {estMetrics.disclaimer}
              </div>
            )}
          </div>

          {!!allocations.length && <Lens title="Budget allocation" data={allocations.map(x=>({label:x.instagram_handle,share:x.budget_share_pct,match:x.recommendation_score,note:x.content_niche}))} series={{share:"Budget %",match:"Match / 100"}}/>}
          {allocations.length === 0 ? (
            <div className="sim-empty-state">
              <h3>No feasible creator combination</h3>
              <p>Try increasing the budget, lowering min creators, or relaxing tier/confidence constraints.</p>
            </div>
          ) : (
            <div className="ds-list">
              {allocations.map((alloc, idx) => {
                const origin = getDataOriginMeta({
                  candidate_source: alloc.candidate_source,
                  data_source_type: alloc.candidate_source === 'instagram_backend' ? 'SIMULATED' : 'SYNTHETIC',
                });
                const trust = alloc.trust_risk || {};
                const riskTone = getRiskTone(trust.risk_level);
                const avatarCreator = origin.tone === 'simulated' ? resolveAiCreatorAvatar(creators, alloc) : null;

                return (
                  <article className="ds-card" key={alloc.influencer_id || alloc.instagram_handle}>
                    <div className="ds-creator-header">
                      <div>
                        <div className="ds-creator-title">
                          <span className="ds-rank-pill">#{idx + 1}</span>
                          {avatarCreator?.avatar_url && <Avatar creator={avatarCreator} size={34} />}
                          <h3>{alloc.instagram_handle}</h3>
                          {alloc.name && <span className="ds-muted">({alloc.name})</span>}
                          <span className={`ds-badge ds-badge--${origin.tone}`}>{origin.label}</span>
                          <span className="ds-badge ds-badge--neutral">
                            {String(alloc.follower_tier || 'N/A').toUpperCase()}
                          </span>
                          <span className={`ds-badge ds-badge--${riskTone}`}>
                            {trust.risk_level || 'N/A'}
                          </span>
                        </div>

                        <p className="ds-muted" style={{ marginTop: 6 }}>
                          {alloc.content_niche || 'N/A'} · Followers:{' '}
                          <strong>{formatCompactCount(alloc.followers)}</strong> · ER:{' '}
                          <strong>{formatScore(alloc.engagement_rate, 2, '%')}</strong> · Match Score:{' '}
                          <strong>{formatScore(alloc.recommendation_score, 1)}</strong> · Confidence:{' '}
                          <strong>{formatScore(trust.evidence_confidence_score, 1, '%')}</strong>
                        </p>
                      </div>

                      <div className="ds-score-box">
                        <span>Allocated ({formatScore(alloc.budget_share_pct, 1, '%')})</span>
                        <strong>{formatCurrencyInr(alloc.allocated_budget)}</strong>
                      </div>
                    </div>

                    <p style={{ margin: '10px 0 0', fontSize: 12, color: '#453e4b', lineHeight: 1.55 }}>
                      <strong>Selection Reason:</strong> {alloc.selection_reason}
                    </p>
                    {alloc.match_reason && (
                      <p className="ds-muted" style={{ margin: '6px 0 0' }}>
                        {alloc.match_reason} ({alloc.price_is_estimated ? 'Estimated price' : alloc.cost_estimation_basis})
                      </p>
                    )}

                    <div className="ds-actions-row">
                      <span className="ds-muted">
                        Semantic: {formatScore(alloc.semantic_similarity, 3)} · TF-IDF:{' '}
                        {formatScore(alloc.tfidf_similarity, 3)} · Anomaly Status:{' '}
                        {trust.anomaly_status || 'N/A'} ({formatNumber(trust.anomaly_risk_score)} risk)
                      </span>
                      <div className="ds-btn-group">
                        {alloc.candidate_source === 'instagram_backend' && (
                          <button
                            type="button"
                            className="sim-button sim-button--quiet"
                            onClick={() => onOpenProfile(alloc.instagram_handle)}
                          >
                            IG Profile
                          </button>
                        )}
                        <button
                          type="button"
                          className="sim-button sim-button--outline"
                          onClick={() => onInspectPerformance(alloc.influencer_id, alloc.candidate_source)}
                        >
                          Performance Intel
                        </button>
                        <button
                          type="button"
                          className="sim-button sim-button--outline"
                          onClick={() => onInspectTrust(alloc.instagram_handle)}
                        >
                          Trust Radar
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}

export default CampaignOptimizerView;
