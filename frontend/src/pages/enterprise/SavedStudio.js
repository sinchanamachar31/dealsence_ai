import {useEffect,useState} from 'react';
import {Link,useSearchParams} from 'react-router-dom';
import {Alert,Button,Chip,Dialog,DialogContent,DialogTitle,LinearProgress,Stack,TextField} from '@mui/material';
import {apiGet,apiPost} from '../../api/client';
import {useSession} from '../../context/SessionContext';
import {InsightCard,PageIntro} from '../../components/PremiumUI';
import Lens from '../../components/Lens';

const base='/api/enterprise/';
const sources={combined:'Combined',instagram_backend:'Simulated Instagram',synthetic_dataset:'Synthetic dataset'};
const date=value=>new Date(value).toLocaleString();
const label=r=>r.display.name||r.display.instagram_handle||r.external_id;
const list=values=>(values||[]).map(x=>typeof x==='string'?x:JSON.stringify(x)).join(' · ')||'None recorded';
const bars=obj=>Object.entries(obj||{}).map(([key,value])=>({label:key.replaceAll('_',' '),value}));
const entries=obj=>bars(obj).map(x=>x.label+' '+x.value).join(' · ');

function distribution(rows,key){
  const groups=new Map();
  rows.forEach(row=>{
    const group=key(row)||'Unknown';
    if(!groups.has(group)) groups.set(group,[]);
    groups.get(group).push(label(row)+' · '+row.match_score+' · '+date(row.created_at));
  });
  return Array.from(groups,([label,records])=>({label,count:records.length,records}));
}

export function Evidence({row:r,close,brief}){
  const a=r.match_autopsy,t=r.trust_radar;
  return <Dialog open onClose={close} fullWidth maxWidth="md">
    <DialogTitle>{label(r)} · Match Autopsy <Button onClick={close}>Close</Button></DialogTitle>
    <DialogContent>
      <p>{r.display.reason}</p>
      <div className="premium-grid-2">
        <Lens kind="radar" title="Component scores" data={bars(r.components)} series={{value:'Score'}}/>
        <Lens title="Weighted contributions and adjustments" data={bars(a.weighted_contributions)} series={{value:'Points'}}/>
      </div>
      <p>Factor weights · {entries(r.ranking_weights)}</p>
      <p>MiniLM similarity {r.semantic_similarity??'Unavailable'} · TF-IDF similarity {r.tfidf_similarity??'Unavailable'}</p>
      <p>{list(a.primary_drivers)}</p><p>Penalties · {list(a.score_penalties)}</p>
      <p>{a.missing_information_summary}</p><p>{a.counterfactual_insight}</p>
      <h3>Trust Radar</h3>
      <p>{t.risk_level} · {t.anomaly_status} · Confidence {r.confidence??'Unavailable'}</p>
      <p>Statistical review flags are not proof of fraud. This snapshot uses {sources[r.candidate_source]} evidence. No private comments were used.</p>
      <div className="premium-grid-2">
        <Lens title="Audience quality" kind="radar" data={bars(t.scores)} series={{value:'Score'}}/>
        <Lens title="Consistency checks" data={t.checks.map(c=>({label:c.check,value:c.score,note:c.status}))} series={{value:'Score'}}/>
      </div>
      <p>Flags · {list(t.anomaly_flags)}</p><p>Missing evidence · {list(t.missing_fields)} · {list(t.unknown)}</p>
      <p>{r.eligibility_reason} at {date(r.created_at)} · {r.pricing_source}</p>
      {r.candidate_source==='instagram_backend'&&<Button variant="contained" component={Link}
        to={'/enterprise/campaigns?promotion='+brief.promotion_id+'&result='+r.id}>Invite creator</Button>}
    </DialogContent>
  </Dialog>;
}

function DemandNote({item}){
  if(!item)return <p>Demand evidence unavailable.</p>;
  return <p>{item.category} · {item.relevant} relevant of {item.eligible} eligible · Interest {item.indicator??'insufficient evidence'}
    {' · Confidence '+(item.confidence*100).toFixed(1)+'% · '+item.source+' · '+date(item.created_at)}</p>;
}

function Results({run,rows,history}){
  const [focus,select]=useState(null);
  const [filter,change]=useState('');
  const [previous,compare]=useState('');
  const [diff,setDiff]=useState([]);
  const [page,setPage]=useState(0);
  useEffect(()=>{
    let current=true;
    setDiff([]);
    if(previous) apiGet(base+'runs/'+run.id+'/compare/'+previous).then(data=>{if(current)setDiff(data);}).catch(()=>{});
    return ()=>{current=false;};
  },[previous,run.id]);
  const [search,setSearch]=useState('');
  const [eligible,setEligible]=useState(false);
  const data=rows.filter(x=>!filter||x.candidate_source===filter);
  const matches=data.filter(x=>(!eligible||x.assignment_eligible)&&
    [x.display.name,x.display.instagram_handle,x.sim_creator_id].some(v=>v!=null&&
      String(v).toLowerCase().includes(search.trim().toLowerCase().replace(/^@/,''))));
  const ids=matches.slice(page*10,page*10+10).map(x=>x.sim_creator_id).filter(Boolean).join(',');
  const [demand,setDemand]=useState({});
  useEffect(()=>{
    let current=true;
    setDemand({});
    if(!ids)return;
    const reload=()=>apiGet(base+'demand/promotions/'+run.promotion_id+'/latest?version='+run.brief_version+'&creator_ids='+ids)
      .then(x=>{if(current)setDemand(x);}).catch(()=>{if(current)setDemand({});});
    reload();
    const timer=setInterval(reload,30000);
    window.addEventListener('focus',reload);
    return ()=>{current=false;clearInterval(timer);window.removeEventListener('focus',reload);};
  },[ids,run.promotion_id,run.brief_version]);
  const top=data.slice(0,10).map(r=>({label:label(r),score:r.match_score,fee:r.estimated_fee,note:date(r.created_at)+' · '+r.display.content_niche}));
  const count={count:'Creators'};
  return <>
    <InsightCard title={run.product_context.product_name+' · Run #'+run.id} subtitle={'Brief v'+run.brief_version+' · '+date(run.completed_at)}>
      <p>{run.product_context.category} · Model keywords · {list(run.nlp_context.extracted_keywords)}</p>
      {run.nlp_context.description_fallback && <p>Without a saved description the model used the product name and category.</p>}
      <p>{run.model_name} · {run.actual_mode} · {entries(run.semantic_weights)} · {sources[run.actual_source]}</p>
      <p>{run.candidate_count} evaluated · {run.eligible_count} passed ranking filters · {run.result_count} saved. Proposal eligibility is checked separately.</p>
      <details><summary>Model and input details</summary>
        <p>{entries(run.ranking_weights)}</p><p>{entries(run.filters)}</p>
        <p style={{overflowWrap:'anywhere'}}>Artifact SHA-256 · {run.artifact_sha256}<br/>Input SHA-256 · {run.input_sha256}</p>
        <p>Model query · {run.nlp_context.query}</p></details>
      <Stack direction="row" flexWrap="wrap" gap={1}>
        {['','instagram_backend','synthetic_dataset'].map(k=><Button key={k} variant={filter===k?'contained':'outlined'}
          onClick={()=>{change(k);setPage(0);}}>{sources[k]||'All saved'}</Button>)}
      </Stack>
      <div className="premium-grid-2" key={filter}>
        <Lens title="Match scores" data={distribution(data,x=>Math.floor(x.match_score/10)*10+'–<'+(Math.floor(x.match_score/10)+1)*10)} series={count}/>
        <Lens title="Top creators" data={top} series={{score:'Match score'}}/>
        <Lens title="Creator niches" data={distribution(data,x=>x.display.content_niche)} series={count}/>
        <Lens title="Candidate sources" data={distribution(data,x=>sources[x.candidate_source])} series={count}/>
        <Lens title="Collaboration cost" data={top} series={{fee:'Estimated INR'}}/>
        <Lens title="Trust Radar review categories" data={distribution(data,x=>x.trust_radar.risk_level.split(' (')[0])} series={count}/>
      </div>
      <TextField select fullWidth label="Compare rankings with" SelectProps={{native:true}} InputLabelProps={{shrink:true}}
        value={previous} onChange={e=>compare(e.target.value)}>
        <option value="">Choose a completed run</option>
        {history.filter(h=>h.status==='completed'&&h.id!==run.id).map(h=><option key={h.id} value={h.id}>#{h.id} · {h.product_context.product_name} · v{h.brief_version}</option>)}
      </TextField>
      {diff.length>0 && <Lens key={previous} title="Rank changes · lower is better" series={{previous:'Earlier selection',current:'Open run'}}
        data={diff.map(x=>({label:x.name||x.external_id,previous:x.previous?.rank,current:x.current?.rank,note:sources[x.source]}))}/>}
    </InsightCard>
    <InsightCard title="Ranked creators" subtitle="Availability reflects run time. Creating an invitation checks the current brief and availability again.">
      <Stack direction={{xs:'column',sm:'row'}} gap={2}>
        <TextField fullWidth label="Find by name, handle or creator ID" value={search}
          onChange={event=>{setSearch(event.target.value);setPage(0);}}/>
        <Button aria-pressed={eligible} variant={eligible?'contained':'outlined'}
          onClick={()=>{setEligible(!eligible);setPage(0);}}>Eligible at run time</Button>
      </Stack>
      <p>{matches.length} results · Original ranks retained</p>
      {!matches.length && <p>No saved results for this filter.</p>}
      {matches.slice(page*10,page*10+10).map(r=><article key={r.id} style={{padding:'18px 0',borderBottom:'1px solid #354060'}}>
        <Stack direction="row" alignItems="center" flexWrap="wrap" gap={1}>
          <strong>#{r.rank} · {label(r)}</strong><Chip label={'Match '+r.match_score} color="primary"/>
          <Chip label={sources[r.candidate_source]}/><span>{r.display.content_niche}</span>
        </Stack>
        <p>Fee {r.estimated_fee==null?'unavailable':'₹'+r.estimated_fee} · Confidence {r.confidence??'unavailable'} · {r.available==null?'No listing':r.available?'Available':'Unavailable'} · {r.eligibility_reason}</p>
        <p>{r.display.reason}</p>
        <p>Niche {r.components.niche} · Audience {r.components.audience} · Engagement component {r.components.engagement}</p>
        <p>Followers {r.display.followers??'Unavailable'} · Recorded engagement rate {r.display.engagement_rate??'Unavailable'}
          {' · '}Brief minimum demand {run.product_context.min_demand_score??'Unavailable'}</p>
        <strong>Audience Demand Insights</strong>
        <DemandNote item={r.sim_creator_id?demand[r.sim_creator_id]:null}/>
        <Button variant="outlined" onClick={()=>select(r)}>Match Autopsy & Trust Radar</Button>
      </article>)}
      <Button disabled={!page} onClick={()=>setPage(page-1)}>Previous</Button>
      <Button disabled={(page+1)*10>=matches.length} onClick={()=>setPage(page+1)}>Next</Button>
    </InsightCard>
    {focus && <Evidence row={focus} close={()=>select(null)} brief={run}/>}
  </>;
}

function ProductRuns({id,version,history,refresh}){
  const [brief,setBrief]=useState(null);
  const [source,setSource]=useState('combined');
  const [active,setActive]=useState(null);
  const [busy,setBusy]=useState('');
  const [error,setError]=useState('');
  const url=base+'promotions/'+id;
  useEffect(()=>{
    let current=true;
    apiGet(url+'?version='+version).then(b=>{if(current)setBrief(b);}).catch(e=>setError(e.message));
    return ()=>{current=false;};
  },[url,version]);
  async function open(run,action){
    setBusy(action==='open'?'Reading the saved snapshot…':'Evaluating candidates and saving results…');
    setActive(null);setError('');
    try {
      const data=action==='open'?await apiGet(base+'runs/'+run.id):
        action==='rerun'?await apiPost(base+'runs/'+run.id+'/rerun',{}):
        await apiPost(url+'/briefs/'+version+'/runs',{source});
      if(data.promotion_id!==id||data.brief_version!==version) throw new Error('Run and brief do not match.');
      const page=await apiGet(base+'runs/'+data.id+'/results?size=200');
      setActive({run:data,rows:page.results});
    } catch(e){setError(e.message);}
    finally{setBusy('');if(action!=='open')refresh();}
  }
  return <>
    {error && <Alert severity="error">{error}</Alert>}
    {brief && <InsightCard title={brief.product_name} subtitle={brief.category+' · Saved brief v'+brief.version}>
      <p>{brief.product_description||'No description saved. Matching uses the saved name and category.'}</p>
      <p>Saved keywords · {list(brief.product_keywords)}</p>
      <Stack direction={{xs:'column',sm:'row'}} gap={2}>
        <TextField select label="Candidate pool" SelectProps={{native:true}} value={source} disabled={!!busy} onChange={e=>setSource(e.target.value)}>
          {Object.entries(sources).map(([key,value])=><option key={key} value={key}>{value}</option>)}
        </TextField>
        <Button disabled={!!busy} variant="contained" onClick={()=>open(null,'new')}>Run AI matching</Button>
      </Stack>
      {busy && <div role="status"><p>{busy}</p><LinearProgress/></div>}
    </InsightCard>}
    <InsightCard title="Saved runs" subtitle="Opening a completed snapshot never starts inference.">
      {!history.some(r=>r.brief_version===version)&&<p>No runs for this version yet.</p>}
      {history.filter(r=>r.brief_version===version).map(r=><div className="premium-data-row" key={r.id}>
        <span>#{r.id} · {date(r.started_at)} · {r.status} · {sources[r.requested_source]} · {r.actual_mode||r.requested_mode} {r.failure}</span>
        <span>{r.status==='completed'&&<Button disabled={!!busy} onClick={()=>open(r,'open')}>Open saved</Button>}
          <Button disabled={!!busy} onClick={()=>open(r,'rerun')}>Rerun</Button></span>
      </div>)}
    </InsightCard>
    {active && <Results key={active.run.id} {...active} history={history}/>}
  </>;
}

export default function SavedStudio(){
  const {session}=useSession();
  const [params,setParams]=useSearchParams();
  const [promos,setPromos]=useState(null);
  const [history,setHistory]=useState([]);
  const [reload,update]=useState(0);
  const [error,setError]=useState('');
  useEffect(()=>{
    let current=true;
    apiGet(base+'promotions?enterprise_id='+session.enterpriseId).then(rows=>{if(current)setPromos(rows);}).catch(e=>setError(e.message));
    return ()=>{current=false;};
  },[session.enterpriseId]);
  const promo=promos?.find(p=>p.id===Number(params.get('promotion')))||promos?.[0];
  const id=promo?.id;
  const v=Number(params.get('version'));
  const version=Number.isInteger(v)&&v>0&&v<=promo?.brief_version?v:promo?.brief_version;
  useEffect(()=>{
    if(!id)return;
    let current=true;
    apiGet(base+'promotions/'+id+'/runs').then(rows=>{if(current)setHistory(rows);}).catch(e=>setError(e.message));
    return ()=>{current=false;};
  },[id,reload]);
  return <Stack spacing={3}>
    <PageIntro eyebrow="AI Match Studio" title="Saved promotion matching" description="Choose a product and a brief version to build or inspect its ranked shortlist."/>
    {error&&<Alert severity="error">{error}</Alert>}
    {!promos&&!error&&<LinearProgress/>}
    {promos&&!promo&&<p>Create a promotion to begin.</p>}
    {promo&&<>
      <Stack direction={{xs:'column',sm:'row'}} gap={2}>
        <TextField fullWidth select label="Saved product" SelectProps={{native:true}} value={id}
          onChange={e=>setParams({promotion:e.target.value})}>
          {promos.map(p=><option key={p.id} value={p.id}>{p.product_name}</option>)}
        </TextField>
        <TextField select label="Brief version" sx={{minWidth:150}} SelectProps={{native:true}} value={version}
          onChange={e=>setParams({promotion:id,version:e.target.value})}>
          {Array.from({length:promo.brief_version},(_,i)=><option key={i} value={i+1}>v{i+1}</option>)}
        </TextField>
      </Stack>
      <ProductRuns key={id+'-'+version} id={id} version={version} history={history.filter(r=>r.promotion_id===id)} refresh={()=>update(n=>n+1)}/>
    </>}
  </Stack>;
}
