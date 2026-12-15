import {recordActivity} from '../Activity';
import { Autopsy, Ranking } from '../MatchInsights';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { fetchCreatorRecommendations } from '../../api';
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

const SOURCE_FILTER_OPTIONS = [
  { value: 'combined', label: 'All Sources' },
  { value: 'instagram_backend', label: 'Simulated Instagram' },
  { value: 'synthetic_dataset', label: 'Synthetic' },
];

function RecommendationsView({
  creators = [],
  brief,
  onBriefChange,
  onOpenProfile,
  onInspectPerformance,
  onInspectTrust,
  onSelectForCompare,
}) {
  const [candidateSource, setCandidateSource] = useState('combined');
  const [matchingMode, setMatchingMode] = useState('hybrid');
  const [preferredTier, setPreferredTier] = useState('any');
  const [nicheFilter, setNicheFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [minConfidence, setMinConfidence] = useState('');
  const [strictBudget, setStrictBudget] = useState(false);

  const [weights, setWeights] = useState({
    niche_weight: 0.30,
    audience_weight: 0.25,
    engagement_weight: 0.20,
    budget_weight: 0.15,
    location_weight: 0.10,
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [expandedAutopsy, setExpandedAutopsy] = useState({});
  const requestSeqRef = useRef(0);
  const didMountRef = useRef(false);

  const runRecommendations = useCallback(
    async ({
      sourceOverride = candidateSource,
      modeOverride = matchingMode,
      tierOverride = preferredTier,
      nicheOverride = nicheFilter,
      searchOverride = searchQuery,
      pageOverride = page,
      pageSizeOverride = pageSize,
      minConfOverride = minConfidence,
      strictBudgetOverride = strictBudget,
      weightsOverride = weights,
      briefOverride = brief,
    } = {}) => {
      const product = toProductPayload(briefOverride);
      if (!product.product_name || !product.product_category || !product.product_description) {
        setError('Product Name, Category, and Description are required.');
        return;
      }

      const seq = ++requestSeqRef.current;
      setLoading(true);
      setError('');
      try {
        const parsedConf = minConfOverride === '' ? null : Number(minConfOverride);
        const data = await fetchCreatorRecommendations({
          product,
          weights: weightsOverride,
          page: Math.max(1, Number(pageOverride) || 1),
          page_size: Math.max(1, Number(pageSizeOverride) || 20),
          strict_budget: strictBudgetOverride,
          preferred_influencer_type: tierOverride,
          min_confidence: Number.isFinite(parsedConf) ? parsedConf : null,
          matching_mode: modeOverride,
          candidate_source: sourceOverride,
          niche: nicheOverride ? nicheOverride : null,
          search: searchOverride && searchOverride.trim() ? searchOverride.trim() : null,
        });
        if (seq !== requestSeqRef.current) {
          return;
        }
        recordActivity();
        setResult(data);
        setExpandedAutopsy({});
      } catch (err) {
        if (seq !== requestSeqRef.current) {
          return;
        }
        setError(err.message || 'Could not compute creator recommendations.');
      } finally {
        if (seq === requestSeqRef.current) {
          setLoading(false);
        }
      }
    },
    [
      brief,
      candidateSource,
      matchingMode,
      minConfidence,
      nicheFilter,
      page,
      pageSize,
      preferredTier,
      searchQuery,
      strictBudget,
      weights,
    ]
  );

  // Load the unified combined creator pool immediately on first render.
  useEffect(() => {
    if (didMountRef.current) {
      return;
    }
    didMountRef.current = true;
    runRecommendations({ pageOverride: 1 });
  }, [runRecommendations]);

  const previousSearch = useRef(searchQuery);
  const latestRecommendations = useRef(runRecommendations);
  useEffect(() => {
    latestRecommendations.current = runRecommendations;
  }, [runRecommendations]);

  useEffect(() => {
    if (previousSearch.current === searchQuery) {
      return undefined;
    }
    previousSearch.current = searchQuery;
    const timer = window.setTimeout(() => {
      setPage(1);
      latestRecommendations.current({ searchOverride: searchQuery, pageOverride: 1 });
    }, 260);
    return () => window.clearTimeout(timer);
  }, [searchQuery]);

  const handleSubmit = (e) => {
    e.preventDefault();
    setPage(1);
    runRecommendations({ pageOverride: 1 });
  };

  const handleSourceChange = (nextSource) => {
    setCandidateSource(nextSource);
    setPage(1);
    runRecommendations({ sourceOverride: nextSource, pageOverride: 1 });
  };

  const handleNicheChange = (nextNiche) => {
    setNicheFilter(nextNiche);
    setPage(1);
    runRecommendations({ nicheOverride: nextNiche, pageOverride: 1 });
  };

  const handlePageSizeChange = (nextSize) => {
    const size = Math.max(1, Number(nextSize) || 20);
    setPageSize(size);
    setPage(1);
    runRecommendations({ pageSizeOverride: size, pageOverride: 1 });
  };

  const handlePageChange = (nextPage) => {
    const clamped = Math.max(1, Math.min(totalPages || 1, nextPage));
    setPage(clamped);
    runRecommendations({ pageOverride: clamped });
  };

  const toggleAutopsy = (id) => {
    setExpandedAutopsy((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const nlp = result?.product_nlp_summary || null;
  const recommendations = Array.isArray(result?.recommendations) ? result.recommendations : [];
  const poolSummary = result?.pool_summary || {};
  const availableNiches = useMemo(
    () => (Array.isArray(result?.available_niches) ? result.available_niches : []),
    [result]
  );

  const totalEligible =
    typeof result?.total_eligible === 'number'
      ? result.total_eligible
      : recommendations.length;
  const currentPage = Number(result?.page) || page;
  const currentPageSize = Number(result?.page_size) || pageSize;
  const totalPages =
    typeof result?.total_pages === 'number'
      ? result.total_pages
      : totalEligible > 0
      ? Math.ceil(totalEligible / currentPageSize)
      : 0;
  const startRank = totalEligible > 0 ? (currentPage - 1) * currentPageSize + 1 : 0;
  const endRank = totalEligible > 0 ? startRank + recommendations.length - 1 : 0;

  const sourceCounts = poolSummary.source_counts || {
    simulated_instagram: result?.instagram_candidates_evaluated ?? 0,
    synthetic: result?.synthetic_candidates_evaluated ?? 0,
  };
  const eligibleSourceCounts = poolSummary.eligible_source_counts || {};
  const duplicateCount = poolSummary.duplicate_count ?? 0;

  return (
    <div className={recommendations.length ? "studio-layout" : "ds-list"}>
      <form className="ds-card" onSubmit={handleSubmit}>
        <ProductBriefForm brief={brief} onChange={onBriefChange} />

        <div style={{ marginTop: 18, paddingTop: 16, borderTop: '1px solid #f0ecf3' }}>
          <span className="sim-eyebrow">MATCHING ENGINE &amp; POOL FILTERS</span>
          <div className="ds-form-grid ds-form-grid--4" style={{ marginTop: 10 }}>
            <div className="ds-field">
              <label htmlFor="rec-source">Source Filter</label>
              <select
                id="rec-source"
                value={candidateSource}
                onChange={(e) => handleSourceChange(e.target.value)}
              >
                {SOURCE_FILTER_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="ds-field">
              <label htmlFor="rec-niche">Niche Filter</label>
              <select
                id="rec-niche"
                value={nicheFilter}
                onChange={(e) => handleNicheChange(e.target.value)}
              >
                <option value="">All Niches</option>
                {availableNiches.map((nicheOption) => (
                  <option key={nicheOption} value={nicheOption}>
                    {nicheOption}
                  </option>
                ))}
              </select>
            </div>

            <div className="ds-field">
              <label htmlFor="rec-search">Search Creators</label>
              <input
                id="rec-search"
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Handle, name, niche, bio, or ID"
              />
            </div>

            <div className="ds-field">
              <label htmlFor="rec-page-size">Creators Per Page</label>
              <select
                id="rec-page-size"
                value={pageSize}
                onChange={(e) => handlePageSizeChange(e.target.value)}
              >
                <option value={20}>20 per page</option>
                <option value={50}>50 per page</option>
                <option value={100}>100 per page</option>
              </select>
            </div>

            <div className="ds-field">
              <label htmlFor="rec-mode">Matching Mode</label>
              <select
                id="rec-mode"
                value={matchingMode}
                onChange={(e) => setMatchingMode(e.target.value)}
              >
                <option value="hybrid">Hybrid (MiniLM + TF-IDF)</option>
                <option value="sentence">Semantic Embeddings</option>
                <option value="tfidf">TF-IDF Lexical</option>
              </select>
            </div>

            <div className="ds-field">
              <label htmlFor="rec-tier">Preferred Creator Tier</label>
              <select
                id="rec-tier"
                value={preferredTier}
                onChange={(e) => setPreferredTier(e.target.value)}
              >
                <option value="any">Any Tier</option>
                <option value="nano">Nano (&lt; 10K)</option>
                <option value="micro">Micro (10K–100K)</option>
                <option value="macro">Macro (100K–1M)</option>
                <option value="mega">Mega (&gt; 1M)</option>
              </select>
            </div>

            <div className="ds-field">
              <label htmlFor="rec-min-conf">Min Confidence (0–100)</label>
              <input
                id="rec-min-conf"
                type="number"
                min="0"
                max="100"
                value={minConfidence}
                onChange={(e) => setMinConfidence(e.target.value)}
                placeholder="Optional"
              />
            </div>

            <div className="ds-field" style={{ justifyContent: 'end' }}>
              <label className="ds-checkbox">
                <input
                  type="checkbox"
                  checked={strictBudget}
                  onChange={(e) => setStrictBudget(e.target.checked)}
                />
                <span>Strict budget cap</span>
              </label>
            </div>
          </div>

          <div style={{ marginTop: 14 }}>
            <span className="ds-muted" style={{ fontWeight: 700 }}>
              Scoring Weights (Niche / Audience / Engagement / Budget / Location):
            </span>
            <div
              className="ds-form-grid ds-form-grid--4"
              style={{ marginTop: 8, gridTemplateColumns: 'repeat(5, minmax(0, 1fr))' }}
            >
              {[
                ['niche_weight', 'Niche'],
                ['audience_weight', 'Audience'],
                ['engagement_weight', 'Engagement'],
                ['budget_weight', 'Budget'],
                ['location_weight', 'Location'],
              ].map(([key, label]) => (
                <div className="ds-field" key={key}>
                  <label htmlFor={`rec-${key}`}>{label}</label>
                  <input
                    id={`rec-${key}`}
                    type="number"
                    min="0"
                    max="1"
                    step="any"
                    value={weights[key]}
                    onChange={(e) => setWeights({ ...weights, [key]: Number(e.target.value) || 0 })}
                  />
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="ds-actions-row">
          <div className="ds-preset-row" role="group" aria-label="Quick source filter">
            <span className="ds-muted">Pool:</span>
            {SOURCE_FILTER_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                className={`ds-chip-btn${candidateSource === opt.value ? ' is-active' : ''}`}
                onClick={() => handleSourceChange(opt.value)}
              >
                {opt.label}
              </button>
            ))}
          </div>
          <button type="submit" className="sim-button sim-button--primary" disabled={loading}>
            {loading ? 'Running Hybrid Matcher...' : 'Find Recommended Creators'}
          </button>
        </div>
      </form>

      {loading && <div role="status" className="engine-progress">Evaluating creator profiles…</div>}
      {error && (
        <div className="ds-banner-error" role="alert">
          {error}
        </div>
      )}

      {result && (
        <div className="ds-list studio-results">
          <div className="ds-card">
            <div className="ds-card-header">
              <div>
                <span className="sim-eyebrow">UNIFIED CREATOR POOL &amp; PRODUCT NLP SUMMARY</span>
                <h2>{result.product}</h2>
                <p className="ds-muted">
                  Evaluated {formatNumber(result.total_candidates_evaluated)} deduplicated creators (
                  {formatNumber(sourceCounts.simulated_instagram)} Simulated Instagram ·{' '}
                  {formatNumber(sourceCounts.synthetic)} Synthetic ·{' '}
                  {formatNumber(duplicateCount)} duplicates merged) · Mode:{' '}
                  <strong>{nlp?.active_matching_mode || matchingMode}</strong>
                </p>
              </div>
              {nlp?.recommended_influencer_tier && (
                <span className="ds-badge ds-badge--simulated">
                  Recommended Tier: {String(nlp.recommended_influencer_tier).toUpperCase()}
                </span>
              )}
            </div>

            <div className="ds-summary-strip">
              <div className="ds-kpi">
                <span>Primary Niche</span>
                <strong>{nlp?.primary_influencer_niche || result.category || 'N/A'}</strong>
                <small>Related: {(nlp?.related_niches || []).join(', ') || 'N/A'}</small>
              </div>
              <div className="ds-kpi">
                <span>Campaign Objective</span>
                <strong>{nlp?.campaign_objective || 'N/A'}</strong>
                <small>Semantic Status: {nlp?.semantic_model_status || 'N/A'}</small>
              </div>
              <div className="ds-kpi">
                <span>Target Demographics</span>
                <strong>{nlp?.target_demographics?.age_group || 'N/A'}</strong>
                <small>
                  Gender: {nlp?.target_demographics?.gender || 'N/A'} ·{' '}
                  {nlp?.target_demographics?.location || 'N/A'}
                </small>
              </div>
              <div className="ds-kpi">
                <span>Eligible Creators</span>
                <strong>{formatNumber(totalEligible)}</strong>
                <small>
                  Instagram: {formatNumber(eligibleSourceCounts.simulated_instagram ?? sourceCounts.simulated_instagram)} ·
                  Synthetic: {formatNumber(eligibleSourceCounts.synthetic ?? sourceCounts.synthetic)}
                </small>
              </div>
            </div>

            {result.recommendation_basis === 'discovery_only' && result.authorized_demand_evidence === false && (
              <p className="ds-banner-note">
                <strong>Discovery only.</strong> These recommendations have no authorized demand evidence.
              </p>
            )}
            <div className="ds-banner-note" style={{ marginTop: 12 }}>
              <strong>Source Transparency:</strong> Creators labeled{' '}
              <code>Simulated Instagram</code> come from the local Instagram simulation database;
              creators labeled <code>Synthetic</code> come from the 1,200-record synthetic dataset (
              <code>unified_influencers.json</code>) and do not represent real Instagram accounts.
              Missing telemetry fields remain <code>N/A</code>.
            </div>

            {Array.isArray(nlp?.extracted_keywords) && nlp.extracted_keywords.length > 0 && (
              <div style={{ marginTop: 12 }}>
                <span className="sim-eyebrow" style={{ display: 'block', marginBottom: 6 }}>
                  EXTRACTED KEYWORDS
                </span>
                <div className="ds-tags">
                  {nlp.extracted_keywords.map((kw) => (
                    <span className="ds-tag" key={kw}>
                      {kw}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          {recommendations.length === 0 ? (
            <div className="sim-empty-state">
              <h3>No matching creators found</h3>
              <p>
                Try clearing the search query, selecting All Sources or All Niches, or relaxing
                tier, confidence, or strict budget filters.
              </p>
            </div>
          ) : (
            <div className="ds-list">
              <div className="ds-pagination-bar">
                <span className="ds-muted">
                  Showing <strong>{formatNumber(startRank)}</strong>–
                  <strong>{formatNumber(endRank)}</strong> of{' '}
                  <strong>{formatNumber(totalEligible)}</strong> eligible creators
                </span>
                {totalPages > 1 && (
                  <div className="ds-btn-group" aria-label="Pagination controls">
                    <button
                      type="button"
                      className="sim-button sim-button--outline"
                      disabled={loading || currentPage <= 1}
                      onClick={() => handlePageChange(currentPage - 1)}
                    >
                      Previous
                    </button>
                    <span className="ds-page-indicator">
                      Page {currentPage} of {totalPages}
                    </span>
                    <button
                      type="button"
                      className="sim-button sim-button--outline"
                      disabled={loading || currentPage >= totalPages}
                      onClick={() => handlePageChange(currentPage + 1)}
                    >
                      Next
                    </button>
                  </div>
                )}
              </div>

              {recommendations.map((rec, idx) => {
                const origin = getDataOriginMeta(rec);
                const radar = rec.trust_radar || {};
                const riskTone = getRiskTone(radar.risk_level);
                const autopsy = rec.match_autopsy || {};
                const isExpanded = Boolean(expandedAutopsy[rec.influencer_id]);
                const displayRank = rec.rank || (currentPage - 1) * currentPageSize + idx + 1;
                const audienceLocation = rec.audience_information?.location || 'N/A';
                const avatarCreator = origin.tone === 'simulated' ? resolveAiCreatorAvatar(creators, rec) : null;

                return (
                  <article className="ds-card" style={{animationDelay:Math.min(idx,8)*55+"ms"}} key={rec.influencer_id || rec.instagram_handle}>
                    <div className="ds-creator-header">
                      <div>
                        <div className="ds-creator-title">
                          <span className="ds-rank-pill">#{displayRank}</span>
                          {avatarCreator?.avatar_url && <Avatar creator={avatarCreator} size={34} />}
                          <h3>{rec.instagram_handle}</h3>
                          {rec.name && <span className="ds-muted">({rec.name})</span>}
                          <span className={`ds-badge ds-badge--${origin.tone}`}>{origin.label}</span>
                          {rec.follower_tier && (
                            <span className="ds-badge ds-badge--neutral">
                              {String(rec.follower_tier).toUpperCase()}
                            </span>
                          )}
                          <span className={`ds-badge ds-badge--${riskTone}`}>
                            {radar.risk_level || 'Trust: N/A'}
                          </span>
                        </div>
                        <p className="ds-muted" style={{ marginTop: 6 }}>
                          {rec.content_niche || 'N/A'} · Followers:{' '}
                          <strong>{formatCompactCount(rec.followers)}</strong> · ER:{' '}
                          <strong>{formatScore(rec.engagement_rate, 2, '%')}</strong> · Avg Views:{' '}
                          <strong>{formatCompactCount(rec.average_views)}</strong> · Location:{' '}
                          <strong>{audienceLocation}</strong> · Est. Cost:{' '}
                          <strong>{formatCurrencyInr(rec.estimated_collaboration_cost)}</strong> (
                          {rec.price_is_estimated
                            ? 'Estimated'
                            : rec.cost_estimation_basis || 'Verified'}
                          ) · Confidence:{' '}
                          <strong>{formatScore(rec.evidence_confidence_score, 1, '%')}</strong>
                        </p>
                      </div>

                      <div className="ds-score-box">
                        <span>Match Score</span>
                        <strong>{formatScore(rec.match_score, 1)}</strong>
                      </div>
                    </div>

                    <p style={{ margin: '10px 0 0', fontSize: 12, color: '#453e4b', lineHeight: 1.55 }}>
                      {rec.reason}
                    </p>

                    <div className="ds-bar-grid">
                      {[
                        ['Niche', rec.niche_score],
                        ['Audience', rec.audience_score],
                        ['Engagement', rec.engagement_score],
                        ['Budget', rec.budget_score],
                        ['Location', rec.location_score],
                      ].map(([label, score]) => {
                        const val = Number(score);
                        const pct = Number.isFinite(val) ? Math.min(100, Math.max(0, val)) : 0;
                        return (
                          <div className="ds-bar-item" key={label}>
                            <div className="ds-bar-label">
                              <span>{label}</span>
                              <strong>{formatScore(score, 1)}</strong>
                            </div>
                            <div className="ds-bar-track">
                              <div className="ds-bar-fill" style={{ width: `${pct}%` }} />
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {isExpanded && (
                      <div className="ds-autopsy">
                        <Autopsy item={rec}/>
                        <div className="ds-grid-2">
                          <div>
                            <h4>Match Autopsy — Primary Drivers</h4>
                            <ul className="ds-bullet-list">
                              {(autopsy.primary_drivers || []).map((item, i) => (
                                <li key={i}>{item}</li>
                              ))}
                              {(rec.strengths || []).map((item, i) => (
                                <li key={`s-${i}`}>{item}</li>
                              ))}
                            </ul>
                          </div>
                          <div>
                            <h4>Penalties, Limitations &amp; Counterfactual</h4>
                            <ul className="ds-bullet-list">
                              {(autopsy.score_penalties || []).map((item, i) => (
                                <li key={i}>{item}</li>
                              ))}
                              {(rec.possible_limitations || []).map((item, i) => (
                                <li key={`l-${i}`}>{item}</li>
                              ))}
                            </ul>
                          </div>
                        </div>

                        <div className="ds-banner-note">
                          <strong>Similarity &amp; Completeness:</strong> Semantic:{' '}
                          {formatScore(rec.semantic_similarity, 3)} · TF-IDF:{' '}
                          {formatScore(rec.tfidf_similarity, 3)} ·{' '}
                          {autopsy.missing_information_summary || 'N/A'}
                          <br />
                          <strong>What-If Insight:</strong> {autopsy.counterfactual_insight || 'N/A'}
                        </div>
                      </div>
                    )}

                    <div className="ds-actions-row">
                      <button
                        type="button"
                        className="sim-button sim-button--outline"
                        onClick={() => toggleAutopsy(rec.influencer_id)}
                      >
                        {isExpanded ? 'Hide Match Autopsy' : 'View Match Autopsy'}
                      </button>

                      <div className="ds-btn-group">
                        {rec.candidate_source === 'instagram_backend' && (
                          <button
                            type="button"
                            className="sim-button sim-button--quiet"
                            onClick={() => onOpenProfile(rec.instagram_handle)}
                          >
                            IG Profile
                          </button>
                        )}
                        <button
                          type="button"
                          className="sim-button sim-button--outline"
                          onClick={() => onInspectPerformance(rec.influencer_id, rec.candidate_source)}
                        >
                          Performance Intel
                        </button>
                        <button
                          type="button"
                          className="sim-button sim-button--outline"
                          onClick={() => onInspectTrust(rec.influencer_id || rec.instagram_handle, rec)}
                        >
                          Trust Radar
                        </button>
                        <button
                          type="button"
                          className="sim-button sim-button--primary"
                          onClick={() => onSelectForCompare(rec.influencer_id || rec.instagram_handle)}
                        >
                          Compare
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}

              {totalPages > 1 && (
                <div className="ds-pagination-bar">
                  <span className="ds-muted">
                    Page {currentPage} of {totalPages} · {formatNumber(totalEligible)} eligible creators
                  </span>
                  <div className="ds-btn-group">
                    <button
                      type="button"
                      className="sim-button sim-button--outline"
                      disabled={loading || currentPage <= 1}
                      onClick={() => handlePageChange(currentPage - 1)}
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      className="sim-button sim-button--outline"
                      disabled={loading || currentPage >= totalPages}
                      onClick={() => handlePageChange(currentPage + 1)}
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
      {!!recommendations.length && <Ranking items={recommendations}/>}
    </div>
  );
}

export default RecommendationsView;
