import {useEffect, useState} from 'react';
import {fetchCreatorPerformanceIntelligence, fetchCreatorTrustAnalysis} from '../api';
import Lens from './Lens';
import {TrustPlot} from './TrustPanel';

export function Reach({profiles}) {
  const [rows,update]=useState(null);
  useEffect(()=>{
    let active=true;
    Promise.all(profiles.map(async x=>{
      const id=x.influencer_id || x.instagram_handle || x.handle;
      try {
        const report=await fetchCreatorPerformanceIntelligence(id,{candidate_source:x.candidate_source || 'instagram_backend'});
        const reach=report.metrics?.estimated_reach;
        return {label:report.instagram_handle || id,mid:reach?.estimated_reach_midpoint,
          low:reach?.estimated_reach_range?.min,high:reach?.estimated_reach_range?.max,note:reach?.basis};
      } catch(error) {return {label:id,note:error.message,error:true};}
    })).then(values=>{if(active)update(values);});
    return ()=>{active=false;};
  },[profiles]);
  if(!rows) return <p>Loading reach estimates…</p>;
  return <>{rows.filter(x=>x.error).map(x=><p key={x.label} role="alert">{x.label} · {x.note}</p>)}
    <Lens title="Estimated reach · model range" data={rows} series={{low:'Low',mid:'Midpoint',high:'High'}}/></>;
}

export function Pair({a,b,deltas}) {
  const [data,setData]=useState(null);
  useEffect(()=>{
    let active=true;
    setData(null);
    Promise.all([a,b].map(x=>fetchCreatorTrustAnalysis(x.influencer_id || x.handle,null,x.candidate_source || 'combined')))
      .then(reports=>{if(active)setData({reports,profiles:reports.map(r=>r.creator)});})
      .catch(e=>{if(active)setData({error:e.message});});
    return ()=>{active=false;};
  },[a,b]);
  const profiles=data?.profiles || [];
  return <section className="ds-card">
    <div className="premium-grid-2">
      <Lens title="Campaign match" series={{match_score:'Match / 100'}} data={[a,b].map(x=>({...x,label:x.handle,note:x.trust_risk_level}))}/>
      <Lens title="Score differences · A minus B" series={{value:'Points'}} data={deltas.map(([label,value])=>({label,value}))}/>
    </div>
    {!data && <p role="status">Loading audience evidence…</p>}
    {data?.error && <p role="alert">{data.error}</p>}
    {profiles.length===2 && profiles.every(Boolean) && <>
      <TrustPlot reports={data.reports}/>
      <div className="premium-grid-2">
        <Lens title="Audience and views" series={{followers:'Followers',average_views:'Average views'}} data={profiles.map(x=>({...x,label:x.instagram_handle,note:'Unique reach unavailable'}))}/>
        <Lens title="Engagement" series={{engagement_rate:'Engagement %'}} data={profiles.map(x=>({...x,label:x.instagram_handle,note:x.engagement_metrics_source}))}/>
        <Reach profiles={profiles}/>
        <Lens title="Content response" series={{average_likes:'Average likes',average_comments:'Average comments'}} data={profiles.map(x=>({...x,label:x.instagram_handle,note:x.content_niche}))}/>
      </div>
    </>}
  </section>;
}

export function Products({result}) {
  const [metric,choose]=useState('match_score');
  const [shared,filter]=useState(false);
  const {left,right}=result;
  const index = side => new Map(side.recommendations.map(x=>[x.influencer_id,x]));
  const a=index(left), b=index(right);
  const rows=[...new Set([...a.keys(),...b.keys()])].map(id=>{
    const x=a.get(id),y=b.get(id);
    const diff = x?.match_score!=null && y?.match_score!=null ? (y.match_score-x.match_score).toFixed(2) : null;
    const rank=item=>item?'#'+item.rank:'outside shortlist';
    return {label:(x||y).instagram_handle,a:x?.[metric],b:y?.[metric],both:!!(x&&y),
      note:'A '+rank(x)+' → B '+rank(y)+(diff==null?'':' · Match Δ '+diff),
      records:[x,y].map((r,i)=>(i?'B · ':'A · ')+(r ? [r.reason,'Niche '+r.niche_score,'Budget '+r.budget_score].join(' · ') : 'Outside shortlist'))};
  }).filter(r=>!shared || r.both);
  return <section className="premium-panel lens">
    <label>Compare <select value={metric} onChange={e=>choose(e.target.value)}>
      {Object.entries({match_score:'Match / 100',niche_score:'Category relevance / 100', budget_score:'Budget compatibility / 100',rank:'Rank · lower is better'}).map(([k,v])=><option key={k} value={k}>{v}</option>)}
    </select></label>
    <label><input type="checkbox" checked={shared} onChange={e=>filter(e.target.checked)}/> Shared creators only</label>
    <Lens title="Ranking changes" data={rows} series={{a:'A · '+left.product,b:'B · '+right.product}}/>
    {rows.map(row=><details key={row.label}><summary>{row.label} · {row.note}</summary>{row.records.map(t=><p key={t}>{t}</p>)}</details>)}
    {!rows.length && <p>No creators in this selection.</p>}
  </section>;
}
