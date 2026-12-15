import { useState } from 'react';
import { fetchCreatorTrustAnalysis } from '../api';
import Lens from './Lens';
import { InsightCard } from './PremiumUI';

export function TrustPlot({reports}) {
  const keys = {audience_authenticity:'Authenticity',audience_engagement_quality:'Quality',audience_consistency:'Consistency',audience_demographic_completeness:'Coverage',overall_audience_quality:'Overall'};
  const series = Object.fromEntries(reports.map((r,i)=>[i,r.creator?.instagram_handle || 'Creator '+(i+1)]));
  const rows = Object.entries(keys).map(([key,label])=>({label,
    ...Object.fromEntries(reports.map((r,i)=>[i,r.audience_quality?.scores?.[key]])),
    note:key.replaceAll('_',' ')+' · model score out of 100',
    records:reports.flatMap(r=>r.profile_analysis?.trust_radar?.anomaly_flags || [])}));
  return <div className="premium-grid-2">
    <Lens title="Audience quality · /100" kind="radar" data={rows} series={series}/>
    <Lens title="Evidence and risk" data={reports.map(r=>{
      const radar=r.profile_analysis?.trust_radar || {};
      return {label:r.creator?.instagram_handle,confidence:radar.evidence_confidence_score,risk:radar.anomaly_risk_score,
        note:radar.risk_level,records:[...(radar.anomaly_flags || []),radar.anomaly_disclaimer]};
    })} series={{confidence:'Confidence',risk:'Anomaly risk'}}/>
  </div>;
}

export default function TrustPanel({handles}) {
  const [a,first]=useState('');
  const [b,second]=useState('');
  const [reports,show]=useState([]);
  const [error,fail]=useState('');
  const [busy,setBusy]=useState(false);
  const targets=[a || handles[0],b].filter(Boolean);
  async function inspect(){
    setBusy(true);fail('');show([]);
    try { show(await Promise.all(targets.map(h=>fetchCreatorTrustAnalysis(h,null,'instagram_backend')))); }
    catch(e){ fail(e.message); } finally { setBusy(false); }
  }
  if(!handles.length) return null;
  return <InsightCard title="Trust Radar" subtitle="Review model evidence for selected profiles. Anomalies require manual review.">
    <div className="lens">
      {handles.length>1 && [a,b].map((val,i)=><label key={i}>{i?' Compare with ':' Creator '}
        <select disabled={busy} value={i?val:val || handles[0]} onChange={e=>{(i?second:first)(e.target.value);show([]);}}>
          {!!i && <option value="">None</option>}{handles.map(h=><option key={h}>{h}</option>)}
        </select></label>)}
      <button type="button" disabled={busy || targets[0]===targets[1]} onClick={inspect}>{busy?'Analyzing…':'Review evidence'}</button>
    </div>
    {error && <p role="alert">{error}</p>}
    {!!reports.length && <TrustPlot reports={reports}/>}
  </InsightCard>;
}
