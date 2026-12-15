import { Dialog, DialogContent, Button } from '@mui/material';
import ContentInsights from '../ContentInsights';
import { apiGet } from '../../api/client';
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
}) {
  const [profile,show] = useState(null);
  const inspectProfile = async ref => {
    const handle = typeof ref === 'string' ? ref : ref.handle || ref.instagram_handle;
    show({loading:true});
    try { const creator = await apiGet("/api/sim/creators/"+encodeURIComponent(handle)); show(prev=>prev ? {creator} : null); }
    catch (e) { show(prev=>prev ? {error:e.message} : null); }
  };
  const openProfile = process.env.REACT_APP_SITE === 'dealsense' ? inspectProfile : onOpenProfile || inspectProfile;
  const [activeSubTab, setActiveSubTab] = useState(initialSubTab);
  const [brief, setBrief] = useState({ ...DEFAULT_PRODUCT_BRIEF });
  useEffect(()=>{
    const ref = new URLSearchParams(window.location.search).get("creator");
    if (ref && process.env.REACT_APP_SITE === "dealsense") inspectProfile(ref);
  },[]);
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState('');

  // Cross-tab context state
  const [selectedCreatorId, setSelectedCreatorId] = useState(
    initialCreatorHandle || creatorReference(creators[0]) || ''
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
  }, []);

  const handleInspectPerformance = (creatorIdOrHandle, source = 'combined') => {
    setSelectedCreatorId(creatorIdOrHandle);
    setSelectedCandidateSource(source || 'combined');
    setActiveSubTab('performance');
  };

  const handleInspectTrust = (handleOrId, recommendationItem = null) => {
    setSelectedCreatorId(handleOrId);
    setSelectedTrustCreator(recommendationItem);
    setActiveSubTab('trust');
  };

  const handleSelectForCompare = (handleOrId) => {
    if (compareCreatorB === handleOrId) setCompareCreatorB(compareCreatorA);
    setCompareCreatorA(handleOrId);
    setActiveSubTab('comparison');
  };

  return (
    <section className="ds-workspace" aria-label="DealSense AI workspace">
      <Dialog open={!!profile} onClose={()=>show(null)} fullWidth maxWidth="md">
        <DialogContent>{profile?.loading && 'Loading profile…'}{profile?.error && <p role="alert">{profile.error}</p>}
          {profile?.creator && <><h2>{profile.creator.display_name}</h2><p>{profile.creator.bio}</p><ContentInsights creator={profile.creator}/></>}
          <Button onClick={()=>show(null)}>Close</Button>
        </DialogContent>
      </Dialog>
      <header className="ds-hero">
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
      </header>

      <nav className="ds-subtabs" role="tablist" aria-label="DealSense AI tools">
        {SUB_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeSubTab === tab.id}
            className={`ds-subtab${activeSubTab === tab.id ? ' is-active' : ''}`}
            onClick={() => setActiveSubTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {activeSubTab === 'recommendations' && (
        <RecommendationsView
          creators={creators}
          brief={brief}
          onBriefChange={setBrief}
          onOpenProfile={openProfile}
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
          onOpenProfile={openProfile}
          onInspectTrust={(handle) => handleInspectTrust(handle, null)}
        />
      )}

      {activeSubTab === 'trust' && (
        <TrustRadarView
          creators={creators}
          initialHandleOrId={selectedCreatorId}
          initialRecommendationItem={selectedTrustCreator}
          onOpenProfile={openProfile}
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
          onOpenProfile={openProfile}
          onInspectPerformance={handleInspectPerformance}
          onInspectTrust={(handle) => handleInspectTrust(handle, null)}
        />
      )}
    </section>
  );
}

export default DealSenseWorkspace;
