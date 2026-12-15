import { useState } from 'react';
import Lens from './Lens';
import { InsightCard } from './PremiumUI';

const show = value => value ?? 'Unavailable';
export default function ContentInsights({creator}) {
  const [filter,setFilter] = useState('');
  const items = creator.contents || [];
  const rows = items.filter(x=>!filter || x.media_type===filter)
    .sort((a,b)=>String(a.posted_at).localeCompare(String(b.posted_at)))
    .map(x=>{
      const date = x.posted_at ? new Date(x.posted_at) : null;
      const note = [creator.display_name, x.caption || x.content_slug, date?.toLocaleString() || 'Date unavailable',
        x.media_type+' · '+x.category+' · ID '+x.id,
        'Likes '+show(x.likes)+' · Comments '+show(x.comments_count),
        'Views '+show(x.views)+' · Unique reach '+show(x.reach)].join('\n');
      return {...x, label:date?.toLocaleDateString() || '#'+x.id, note,
        interactions:x.likes==null || x.comments_count==null ? null : x.likes+x.comments_count};
    });
  function groups(field) {
    return [...new Set(rows.map(x=>x[field]))].map(key=>{
      const contributors = rows.filter(x=>x[field]===key);
      const total = metric => contributors.every(x=>Number.isFinite(x[metric])) ?
        contributors.reduce((sum,x)=>sum+x[metric],0) : null;
      return {label:key || 'Uncategorized', count:contributors.length, views:total('views'), interactions:total('interactions'),
        note:'Totals for content IDs '+contributors.map(x=>x.id).join(', '), records:contributors.map(x=>x.note)};
    });
  }
  if(!items.length) return <p>No published content available.</p>;
  return <InsightCard title="Content performance" subtitle="Each point represents one published item. Select a point to inspect the record.">
    <div className="lens"><label>Format <select value={filter} onChange={e=>setFilter(e.target.value)}>
      <option value="">All formats</option>{[...new Set(items.map(x=>x.media_type))].map(t=><option key={t}>{t}</option>)}
    </select></label></div>
    <div className="premium-grid-2">
      <Lens title="Engagement by publication date" kind="area" data={rows} series={{interactions:'Likes + comments'}}/>
      <Lens title="Views by publication date" kind="area" data={rows} series={{views:'Views'}}/>
      <Lens title="Audience response" kind="area" data={rows} series={{likes:'Likes',comments_count:'Comments'}}/>
      <Lens title="Posts vs reels · totals" data={groups('media_type')} series={{views:'Views',interactions:'Interactions'}}/>
      <Lens title="Content categories" data={groups('category')} series={{count:'Items'}}/>
      <Lens title="Most viewed" data={rows.filter(r=>r.views!=null).sort((a,b)=>b.views-a.views).slice(0,5).map(x=>({...x,label:x.media_type+' #'+x.id}))} series={{views:'Views'}}/>
      {rows.some(r=>r.reach!=null) ? <Lens title="Reach over time" kind="area" data={rows} series={{reach:'Unique reach'}}/> : <p>Unique reach is unavailable. Views can include repeat plays.</p>}
      {Object.entries({audience_age:'Audience age', audience_gender_distribution:'Audience gender', audience_location:'Audience location'}).map(([key,title])=>{
        const metric=creator.demographics?.[key];
        const data=Object.entries(metric?.normalized || {}).map(([label,value])=>({label,value}));
        if(!data.length || data.some(x=>!Number.isFinite(x.value)||x.value<0) ||
          Math.abs(data.reduce((total,x)=>total+x.value,0)-100)>0.00001)
          return <p key={key}>{title} unavailable or invalid.</p>;
        return <div key={key}>{metric.status==='normalized' && <p role="note">Normalized from {metric.original_total}% using each category’s share of the total.</p>}
          <Lens title={title} data={data} series={{value:'Audience %'}}/></div>;
      })}
    </div>
  </InsightCard>;
}
