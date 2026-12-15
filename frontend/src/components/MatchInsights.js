import React, { useState } from 'react';
import Lens from './Lens';

const dimensions = {
  niche:'How well the content fits the product category',
  audience:'Alignment with the target audience',
  engagement:'Engagement quality relative to the model benchmark',
  budget:'Compatibility with the campaign budget',
  location:'Alignment with the target location',
};

export function Autopsy({item}) {
  const audit = item.match_autopsy || {};
  const points = audit.weighted_contributions || {};
  const rows = Object.entries(dimensions).map(([key,meaning])=>{
    const score = item[key+'_score'] ?? audit[key+'_score'];
    const contribution = points[key+'_contribution'];
    const weight = score>0 && contribution!=null ? 'Effective weight ≈ '+(100*contribution/score).toFixed(1)+'%' : 'Weight unavailable';
    return {label:key,score,contribution,note:[meaning,weight,contribution==null ? null : contribution+" weighted points", item.reason].filter(Boolean).join('\n'),records:audit.primary_drivers};
  });
  return <div className="audit-grid">
    <Lens title={'Match · '+(item.match_score ?? 'Unavailable')+' / 100'} data={rows} kind="radar" series={{score:'Factor / 100'}}/>
    <div><Lens title="Text similarity" data={['semantic','tfidf'].map((key,i)=>({
      label:i?'TF-IDF':'MiniLM',value:item[key+'_similarity'] ?? audit[key+'_similarity'],note:item.matching_mode
    }))} series={{value:'Similarity coefficient'}}/>
    <h3>Weighted contributions</h3>
    {rows.map(row=><details key={row.label}><summary>{row.label} · {row.contribution ?? 'Unavailable'} pts
      {row.contribution!=null && <meter min="0" max="100" value={row.contribution}/>}</summary>
      <p style={{whiteSpace:'pre-line'}}>{row.note}</p></details>)}</div>
  </div>;
}

export function Ranking({items}) {
  const [index,choose]=useState(0);
  const [all,expand]=useState(false);
  const item=items[index] || items[0];
  if(!item) return null;
  return <aside className="ds-card rank-insights">
    {items.length>6 && <label><input type="checkbox" checked={all} onChange={e=>expand(e.target.checked)}/> Show all {items.length} results</label>}
    <Lens title={all || items.length<=6 ? "Ranked matches" : "Top six on this page"} series={{score:'Match / 100',confidence:'Evidence / 100'}} data={(all ? items : items.slice(0,6)).map(x=>({
      label:'#'+x.rank,score:x.match_score,confidence:x.evidence_confidence_score,note:[x.instagram_handle, x.reason].join(" · "),
      records:[x.content_niche,x.trust_radar?.risk_level,...(x.possible_limitations || [])]}))}/>
    <div className="lens"><label>Explain match <select value={items.indexOf(item)} onChange={e=>choose(Number(e.target.value))}>
      {items.map((x,i)=><option key={x.influencer_id || i} value={i}>#{x.rank ?? i+1} · {x.instagram_handle}</option>)}
    </select></label></div>
    <p>{item.reason}</p><strong>Risk · {item.trust_radar?.risk_level ?? "Unavailable"}</strong>
    <details><summary>Inspect factors</summary><Autopsy item={item}/></details>
  </aside>;
}
