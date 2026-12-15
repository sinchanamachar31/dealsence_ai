import { TrustPlot } from '../TrustPanel';
import React, { useEffect, useState } from 'react';
import { fetchCreatorTrustAnalysis } from '../../api';
import { Avatar } from '../../community/media';
import {
  creatorReference,
  formatCompactCount,
  formatCurrencyInr,
  formatScore,
  getDataOriginMeta,
  getRiskTone,
  resolveAiCreatorAvatar,
} from './dsFormatters';

function TrustRadarView({
  creators = [],
  initialHandleOrId = '',
  initialRecommendationItem = null,
  onOpenProfile,
  onInspectPerformance,
}) {
  const [handleOrId, setHandleOrId] = useState(
    initialHandleOrId || creatorReference(creators[0]) || ''
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [analysis, setAnalysis] = useState(null);
  const [fallbackItem, setFallbackItem] = useState(initialRecommendationItem);

  const runAnalysis = async (target) => {
    const clean = String(target || '').trim();
    if (!clean) {
      setError('Select or enter an Instagram creator handle or ID.');
      return;
    }

    setLoading(true);
    setError('');
    try {
      const data = await fetchCreatorTrustAnalysis(clean, null, 'combined');
      setAnalysis(data);
      setFallbackItem(null);
    } catch (err) {
      if (initialRecommendationItem && initialRecommendationItem.trust_radar) {
        setAnalysis(null);
        setFallbackItem(initialRecommendationItem);
        setError('');
      } else {
        setAnalysis(null);
        setError(
          err.message ||
            'Trust Radar deep analysis evaluates Simulated Instagram and Synthetic creators (@handle or ID).'
        );
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialHandleOrId) {
      setHandleOrId(initialHandleOrId);
      runAnalysis(initialHandleOrId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialHandleOrId, initialRecommendationItem]);

  const handleSubmit = (e) => {
    e.preventDefault();
    runAnalysis(handleOrId);
  };

  const creator = analysis?.creator || fallbackItem || null;
  const profile = analysis?.profile_analysis || null;
  const radar = profile?.trust_radar || fallbackItem?.trust_radar || null;
  const anomaly = profile?.anomaly_analysis || null;
  const audQuality = analysis?.audience_quality || profile?.audience_quality_analysis || null;
  const audScores = audQuality?.scores || {};
  const breakdown = audQuality?.signal_breakdown || {};
  const origin = creator ? getDataOriginMeta(creator) : null;
  const riskTone = radar ? getRiskTone(radar.risk_level) : 'neutral';
  const avatarCreator = origin?.tone === 'simulated' ? resolveAiCreatorAvatar(creators, creator) : null;

  return (
    <div className="ds-list">
      <form className="ds-card" onSubmit={handleSubmit}>
        <div className="ds-card-header">
          <div>
            <span className="sim-eyebrow">EVIDENCE COMPLETENESS &amp; ANOMALY RADAR</span>
            <h2>Trust Radar &amp; Audience Authenticity</h2>
            <p className="ds-muted">
              Audits profile telemetry completeness, ER formula divergence, comment-to-like balance,
              and robust peer z-scores without mislabeling missing metrics as fraud.
            </p>
          </div>
        </div>

        <div className="ds-form-grid ds-form-grid--2">
          <div className="ds-field">
            <label htmlFor="tr-creator">Creator Handle or ID (Instagram or Synthetic) *</label>
            <input
              id="tr-creator"
              list="tr-creator-list"
              type="text"
              value={handleOrId}
              onChange={(e) => setHandleOrId(e.target.value)}
              placeholder="e.g. @kiara.in.daylight or inf_2113"
            />
            <datalist id="tr-creator-list">
              {creators.slice(0, 60).map((c) => (
                <option key={creatorReference(c)} value={creatorReference(c)}>
                  {c.display_name} ({c.niche})
                </option>
              ))}
            </datalist>
          </div>

          <div className="ds-field" style={{ alignContent: 'end' }}>
            <button type="submit" className="sim-button sim-button--primary" disabled={loading}>
              {loading ? 'Auditing Signals...' : 'Run Trust Radar Audit'}
            </button>
          </div>
        </div>

        <div className="ds-actions-row">
          <span className="ds-muted">
            Endpoint: <code>POST /api/instagram/creators/{'{handle_or_id}'}/analyze</code>
          </span>
          {creators.length > 0 && (
            <div className="ds-preset-row">
              <span className="ds-muted">Quick pick:</span>
              {creators.slice(0, 4).map((c) => (
                <button
                  key={c.handle}
                  type="button"
                  className="ds-chip-btn"
                  onClick={() => {
                    setHandleOrId(c.handle);
                    runAnalysis(c.handle);
                  }}
                >
                  {c.handle}
                </button>
              ))}
            </div>
          )}
        </div>
      </form>

      {error && <div className="ds-banner-error" role="alert">{error}</div>}

      {analysis && <TrustPlot reports={[analysis]}/>}
      {radar && creator && (
        <>
          <article className="ds-card">
            <div className="ds-creator-header">
              <div>
                <div className="ds-creator-title">
                  {avatarCreator?.avatar_url && <Avatar creator={avatarCreator} size={34} />}
                  <h3>{creator.instagram_handle || handleOrId}</h3>
                  {creator.name && <span className="ds-muted">({creator.name})</span>}
                  {origin && <span className={`ds-badge ds-badge--${origin.tone}`}>{origin.label}</span>}
                  <span className={`ds-badge ds-badge--${riskTone}`}>
                    {radar.risk_level || 'N/A'}
                  </span>
                </div>
                <p className="ds-muted" style={{ marginTop: 6 }}>
                  {creator.content_niche || 'N/A'} · Followers:{' '}
                  <strong>{formatCompactCount(creator.followers)}</strong> · Freshness:{' '}
                  <strong>{radar.data_freshness || 'N/A'}</strong> · Rate Card:{' '}
                  <strong>
                    {profile?.estimated_collaboration_price != null
                      ? formatCurrencyInr(profile.estimated_collaboration_price)
                      : formatCurrencyInr(creator.estimated_collaboration_cost)}
                  </strong>{' '}
                  ({radar.price_is_estimated ? 'Estimated' : 'Verified'})
                </p>
              </div>

              <div className="ds-score-box">
                <span>Evidence Confidence</span>
                <strong>{formatScore(radar.evidence_confidence_score, 1, '%')}</strong>
              </div>
            </div>

            <div className="ds-summary-strip" style={{ marginTop: 16 }}>
              <div className="ds-kpi">
                <span>Anomaly Risk Score</span>
                <strong>{formatScore(radar.anomaly_risk_score, 1)} / 100</strong>
                <small>Status: {radar.anomaly_status || 'N/A'}</small>
              </div>
              <div className="ds-kpi">
                <span>Quality / Predicted Score</span>
                <strong>
                  {profile
                    ? `${formatScore(profile.influencer_quality_score, 1)} / ${formatScore(analysis?.predicted_performance_score, 1)}`
                    : 'N/A'}
                </strong>
                <small>{profile?.engagement_status || 'From recommendation cache'}</small>
              </div>
              <div className="ds-kpi">
                <span>Calculated vs Benchmark ER</span>
                <strong>
                  {profile
                    ? `${formatScore(profile.calculated_er, 2, '%')} vs ${formatScore(profile.tier_benchmark_er, 2, '%')}`
                    : `${formatScore(creator.engagement_rate, 2, '%')} ER`}
                </strong>
                <small>Verified Badge: {radar.is_verified ? 'Yes' : 'No'}</small>
              </div>
              <div className="ds-kpi">
                <span>Missing Fields</span>
                <strong>{(radar.missing_fields || []).length}</strong>
                <small>
                  {(radar.missing_fields || []).length > 0
                    ? radar.missing_fields.join(', ')
                    : 'None missing'}
                </small>
              </div>
            </div>

            <div className="ds-grid-2" style={{ marginTop: 16 }}>
              <div className="ds-autopsy" style={{ marginTop: 0 }}>
                <h4>Anomaly &amp; Statistical Signals</h4>
                {(radar.anomaly_flags || []).length > 0 ? (
                  <ul className="ds-bullet-list">
                    {radar.anomaly_flags.map((flag, i) => (
                      <li key={i}>{flag}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="ds-muted" style={{ margin: 0 }}>
                    No statistical anomaly flags triggered.
                  </p>
                )}
                {anomaly?.statistical_signals?.tier_robust_z && (
                  <div className="ds-muted" style={{ fontSize: 11 }}>
                    Tier Robust Z-Scores — ER:{' '}
                    <strong>{formatScore(anomaly.statistical_signals.tier_robust_z.engagement_rate, 2)}</strong> ·
                    C2L:{' '}
                    <strong>{formatScore(anomaly.statistical_signals.tier_robust_z.comment_to_like_ratio, 2)}</strong> ·
                    V2F:{' '}
                    <strong>{formatScore(anomaly.statistical_signals.tier_robust_z.view_to_follower_ratio, 2)}</strong> ·
                    IsolationForest Outlier:{' '}
                    <strong>
                      {anomaly.statistical_signals.isolation_forest_outlier === null ||
                      anomaly.statistical_signals.isolation_forest_outlier === undefined
                        ? 'N/A'
                        : anomaly.statistical_signals.isolation_forest_outlier
                        ? 'Yes'
                        : 'No'}
                    </strong>
                  </div>
                )}
              </div>

              <div className="ds-autopsy" style={{ marginTop: 0 }}>
                <h4>Discovery Tags &amp; Verification Notes</h4>
                {Array.isArray(profile?.discovery_tags) && profile.discovery_tags.length > 0 ? (
                  <div className="ds-tags">
                    {profile.discovery_tags.map((tag) => (
                      <span className="ds-tag" key={tag}>{tag}</span>
                    ))}
                  </div>
                ) : (
                  <p className="ds-muted" style={{ margin: 0 }}>No discovery tags reported.</p>
                )}
                <div className="ds-banner-note" style={{ marginTop: 4 }}>
                  {radar.anomaly_disclaimer ||
                    'Statistical anomaly signals highlight unusual metric patterns for manual review and do not prove fake followers.'}
                </div>
              </div>
            </div>
          </article>

          {audQuality && (
            <article className="ds-card">
              <div className="ds-card-header">
                <div>
                  <span className="sim-eyebrow">AUDIENCE AUTHENTICITY &amp; QUALITY</span>
                  <h3>{audQuality.quality_band || 'Audience Quality Breakdown'}</h3>
                  <p className="ds-muted">
                    Observed Signals: <strong>{formatScore(audQuality.observed_signals_count, 0)}</strong> ·
                    Unknown Signals: <strong>{formatScore(audQuality.unknown_signals_count, 0)}</strong>{' '}
                    {(audQuality.unknown_signals || []).length > 0
                      ? `(${audQuality.unknown_signals.join(', ')})`
                      : ''}
                  </p>
                </div>

                <div className="ds-score-box">
                  <span>Audience Quality</span>
                  <strong>{formatScore(audScores.overall_audience_quality, 1)}</strong>
                </div>
              </div>

              <div className="ds-bar-grid" style={{ gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' }}>
                {[
                  ['Authenticity', audScores.audience_authenticity],
                  ['Engagement Quality', audScores.audience_engagement_quality],
                  ['Consistency', audScores.audience_consistency],
                  ['Demographic Completeness', audScores.audience_demographic_completeness],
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

              <div className="ds-grid-3" style={{ marginTop: 14 }}>
                <div className="ds-kpi">
                  <span>Like-to-Comment Ratio</span>
                  <strong>
                    {breakdown.like_to_comment_ratio?.likes_per_comment != null
                      ? `${formatScore(breakdown.like_to_comment_ratio.likes_per_comment, 1)} : 1`
                      : 'N/A'}
                  </strong>
                  <small>Status: {breakdown.like_to_comment_ratio?.status || 'N/A'}</small>
                </div>
                <div className="ds-kpi">
                  <span>Non-Organic Follower Est.</span>
                  <strong>
                    {breakdown.fake_followers_pct?.value != null
                      ? `${formatScore(breakdown.fake_followers_pct.value, 1)}%`
                      : 'N/A (Unknown)'}
                  </strong>
                  <small>Status: {breakdown.fake_followers_pct?.status || 'unknown'}</small>
                </div>
                <div className="ds-kpi">
                  <span>Audience Location</span>
                  <strong>{breakdown.audience_location?.value || 'N/A'}</strong>
                  <small>
                    Age: {breakdown.audience_age?.status || 'unknown'} · Gender:{' '}
                    {breakdown.audience_gender?.status || 'unknown'}
                  </small>
                </div>
              </div>

              <div className="ds-autopsy">
                <div className="ds-grid-2">
                  <div>
                    <h4>Strengths</h4>
                    <ul className="ds-bullet-list">
                      {(audQuality.explanations?.strengths || []).length > 0 ? (
                        audQuality.explanations.strengths.map((s, i) => <li key={i}>{s}</li>)
                      ) : (
                        <li>No specific strengths recorded.</li>
                      )}
                    </ul>
                  </div>
                  <div>
                    <h4>Observations &amp; Unknown Signals</h4>
                    <ul className="ds-bullet-list">
                      {(audQuality.explanations?.observations || []).map((o, i) => (
                        <li key={`o-${i}`}>{o}</li>
                      ))}
                      {(audQuality.explanations?.unknown_notes || []).map((u, i) => (
                        <li key={`u-${i}`}>{u}</li>
                      ))}
                    </ul>
                  </div>
                </div>
                <div className="ds-banner-note">{audQuality.disclaimer}</div>
              </div>

              <div className="ds-actions-row">
                <span className="ds-muted">Missing telemetry is labeled unknown and never treated as fraud.</span>
                <div className="ds-btn-group">
                  {creator.candidate_source === 'instagram_backend' && (
                    <button
                      type="button"
                      className="sim-button sim-button--quiet"
                      onClick={() => onOpenProfile(creator.instagram_handle)}
                    >
                      Open IG Profile
                    </button>
                  )}
                  <button
                    type="button"
                    className="sim-button sim-button--primary"
                    onClick={() => onInspectPerformance(creator.influencer_id || creator.instagram_handle, creator.candidate_source)}
                  >
                    Open Performance Intel
                  </button>
                </div>
              </div>
            </article>
          )}
        </>
      )}
    </div>
  );
}

export default TrustRadarView;
