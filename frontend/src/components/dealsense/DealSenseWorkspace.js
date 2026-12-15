import React, { useEffect, useState } from 'react';
import { creatorReference } from './dsFormatters';
import './dealsense.css';
import { fetchAiHealth } from '../../api';
import { DEFAULT_PRODUCT_BRIEF, formatNumber } from './dsFormatters';
import RecommendationsView from './RecommendationsView';
import PerformanceIntelligenceView from './PerformanceIntelligenceView';
import TrustRadarView from './TrustRadarView';
import CreatorComparisonView from './CreatorComparisonView';
import CampaignOptimizerView from './CampaignOptimizerView';

const SUB_TABS = [
  { id: 'recommendations', label: '1. Recommendations' },
  { id: 'performance', label: '2. Performance Intelligence' },
  { id: 'trust', label: '3. Trust Radar' },
  { id: 'comparison', label: '4. Creator Comparison' },
  { id: 'optimizer', label: '5. Campaign Optimizer' },
];

function DealSenseWorkspace({
  creators = [],
  onOpenProfile,
  initialSubTab = 'recommendations',
  initialCreatorHandle = '',
  embedded = false,
  onSubTabChange,
}) {
  const [activeSubTab, setActiveSubTab] = useState(initialSubTab);
  const [brief, setBrief] = useState({ ...DEFAULT_PRODUCT_BRIEF });
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState('');

  // Cross-tab context state
  const [selectedCreatorId, setSelectedCreatorId] = useState(
    initialCreatorHandle || (embedded ? '' : creatorReference(creators[0]) || '')
  );
  const [selectedCandidateSource, setSelectedCandidateSource] = useState('combined');
  const [selectedTrustCreator, setSelectedTrustCreator] = useState(null);
  const [compareCreatorA, setCompareCreatorA] = useState(creatorReference(creators[0]) || '');
  const [compareCreatorB, setCompareCreatorB] = useState(creatorReference(creators[1]) || '');

  useEffect(() => {
    if (initialSubTab) {
      setActiveSubTab(initialSubTab);
    }
  }, [initialSubTab]);

  useEffect(() => {
    if (initialCreatorHandle) {
      setSelectedCreatorId(initialCreatorHandle);
      setCompareCreatorA(initialCreatorHandle);
    }
  }, [initialCreatorHandle]);

  useEffect(() => {
    if (embedded) return undefined;
    let active = true;
    fetchAiHealth(false)
      .then((data) => {
        if (active) {
          setHealth(data);
          setHealthError('');
        }
      })
      .catch((err) => {
        if (active) {
          setHealthError(err.message || 'DealSense AI status unavailable.');
        }
      });
    return () => {
      active = false;
    };
  }, [embedded]);

  function selectView(value) {
    setActiveSubTab(value);
    onSubTabChange?.(value);
  }

  const handleInspectPerformance = (creatorIdOrHandle, source = 'combined') => {
    setSelectedCreatorId(creatorIdOrHandle);
    setSelectedCandidateSource(source || 'combined');
    selectView('performance');
  };

  const handleInspectTrust = (handleOrId, recommendationItem = null) => {
    setSelectedCreatorId(handleOrId);
    setSelectedTrustCreator(recommendationItem);
    selectView('trust');
  };

  const handleSelectForCompare = (handleOrId) => {
    if (!compareCreatorA || compareCreatorA === handleOrId) {
      setCompareCreatorA(handleOrId);
    } else if (!compareCreatorB || compareCreatorB !== compareCreatorA) {
      setCompareCreatorB(handleOrId);
    }
    selectView('comparison');
  };

  return (
    <section className="ds-workspace" aria-label="DealSense AI workspace">
      {!embedded && <header className="ds-hero">
        <div>
          <span className="sim-eyebrow">DEALSENSE AI INTELLIGENCE SUITE</span>
          <h1>Creator Intelligence &amp; Campaign Planner</h1>
          <p>
            Hybrid semantic creator matching, 8-metric performance intelligence, Trust Radar audit
            checks, head-to-head comparison, and budget-constrained campaign optimization.
          </p>
        </div>

        <div className="ds-health-pills">
          {health ? (
            <>
              <span className="ds-badge ds-badge--simulated">
                {formatNumber(health.instagram_creators)} Simulated Instagram
              </span>
              <span className="ds-badge ds-badge--synthetic">
                {formatNumber(health.dataset_influencers)} Synthetic Dataset
              </span>
              <span className={`ds-badge ${health.engine_initialized ? 'ds-badge--low' : 'ds-badge--neutral'}`}>
                Engine: {health.engine_initialized ? 'Ready' : 'On-Demand'}
              </span>
            </>
          ) : healthError ? (
            <span className="ds-badge ds-badge--high">{healthError}</span>
          ) : (
            <span className="ds-badge ds-badge--neutral">Checking AI status...</span>
          )}
        </div>
      </header>}

      {!embedded && <nav className="ds-subtabs" role="tablist" aria-label="DealSense AI tools">
        {SUB_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeSubTab === tab.id}
            className={`ds-subtab${activeSubTab === tab.id ? ' is-active' : ''}`}
            onClick={() => selectView(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </nav>}

      {activeSubTab === 'recommendations' && (
        <RecommendationsView
          creators={creators}
          brief={brief}
          onBriefChange={setBrief}
          onOpenProfile={onOpenProfile}
          onInspectPerformance={handleInspectPerformance}
          onInspectTrust={handleInspectTrust}
          onSelectForCompare={handleSelectForCompare}
        />
      )}

      {activeSubTab === 'performance' && (
        <PerformanceIntelligenceView
          creators={creators}
          brief={brief}
          onBriefChange={setBrief}
          initialHandleOrId={selectedCreatorId}
          initialCandidateSource={selectedCandidateSource}
          onOpenProfile={onOpenProfile}
          onInspectTrust={(handle) => handleInspectTrust(handle, null)}
        />
      )}

      {activeSubTab === 'trust' && (
        <TrustRadarView
          creators={creators}
          initialHandleOrId={selectedCreatorId}
          initialRecommendationItem={selectedTrustCreator}
          onOpenProfile={onOpenProfile}
          onInspectPerformance={handleInspectPerformance}
        />
      )}

      {activeSubTab === 'comparison' && (
        <CreatorComparisonView
          creators={creators}
          brief={brief}
          onBriefChange={setBrief}
          initialCreatorA={compareCreatorA}
          initialCreatorB={compareCreatorB}
          onInspectTrust={(handle) => handleInspectTrust(handle, null)}
          onInspectPerformance={handleInspectPerformance}
        />
      )}

      {activeSubTab === 'optimizer' && (
        <CampaignOptimizerView
          creators={creators}
          brief={brief}
          onBriefChange={setBrief}
          onOpenProfile={onOpenProfile}
          onInspectPerformance={handleInspectPerformance}
          onInspectTrust={(handle) => handleInspectTrust(handle, null)}
        />
      )}
    </section>
  );
}

export default DealSenseWorkspace;
