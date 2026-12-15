import {useEffect,useState} from 'react';
import {Alert,Button,Chip,LinearProgress,Stack,TextField} from '@mui/material';
import {apiGet,apiPost} from '../../api/client';
import {useSession} from '../../context/SessionContext';
import {PageIntro,InsightCard,MetricCard} from '../../components/PremiumUI';
import Lens from '../../components/Lens';

const root='/api/enterprise/demand/';
const names={project:'Project-authorized simulation',monitoring:'Creator-consented monitoring',synthetic:'Synthetic demonstration'};
const empty='No authorized audience evidence is currently available for this analysis.';
const fmt=x=>x==null?'Unavailable':String(x);
const when=x=>new Date(x).toLocaleString();
const percent=x=>Number.isFinite(x)?(x*100).toFixed(1)+'%':'Unavailable';
const intentText=obj=>Object.entries(obj).map(([k,v])=>k.replaceAll('_',' ')+' '+v).join(' · ')||'No relevant intent';
const chart=(obj,note)=>Object.entries(obj).map(([key,value])=>({label:key.replaceAll('_',' '),value,note}));
const count={value:'Records'};

function Picker({label,value,onChange,children}){
  return <TextField fullWidth select label={label} value={value} SelectProps={{native:true}}
    InputLabelProps={{shrink:true}} onChange={e=>onChange(e.target.value)}>{children}</TextField>;
}

function NoEvidence({source}){
  return <Alert severity="info"><strong>{empty}</strong>
    <p>{source==='monitoring'?'A connection alone does not permit analysis. The creator must approve comment and aggregate access, and a documented release for this enterprise must cover current observations.':
      'Storage alone does not establish permission. A trusted operator must verify the record source and document permission for this enterprise.'}</p>
  </Alert>;
}

function Snapshot({data,history}){
  const {summary:s,run}=data;
  const [creators,setCreators]=useState([]);
  const [page,setPage]=useState(1);
  const [other,setOther]=useState('');
  const [comparison,setComparison]=useState(null);
  const [error,setError]=useState('');
  const path=root+'runs/'+run.id;
  useEffect(()=>{
    let current=true;
    setCreators([]);
    if(run.authorized_count) apiGet(path+'/creators?page='+page).then(rows=>{if(current)setCreators(rows);})
      .catch(e=>{if(current)setError(e.message);});
    return ()=>{current=false;};
  },[page,path,run.authorized_count]);
  useEffect(()=>{
    let current=true;
    setComparison(null);
    if(other)apiGet(path+'/compare/'+other).then(x=>{if(current)setComparison(x);}).catch(e=>{if(current)setError(e.message);});
    return ()=>{current=false;};
  },[other,path]);
  const time=when(run.completed_at);
  const windowLabel=s.window_start==null?'No observation window':when(s.window_start*1000)+' – '+when(s.window_end*1000);
  const creatorBars=creators.map(x=>({label:x.creator_name,note:windowLabel+' · '+intentText(x.counts),
    indicator:x.indicator,price:x.counts.price||0,category:x.metrics.category,product:x.metrics.product}));
  const comparisons=history.filter(x=>x.id!==run.id&&x.requested_source===run.requested_source&&
    ['completed','insufficient'].includes(x.status)&&x.engine_version===run.engine_version&&x.taxonomy_version===run.taxonomy_version);
  const metrics=s.metrics;
  return <Stack spacing={3}>
    <InsightCard title={'Snapshot #'+run.id+' · '+s.category} subtitle={time+' · '+names[run.requested_source]}>
      {error&&<Alert severity="error">{error}</Alert>}
      {!run.authorized_count?<NoEvidence source={run.requested_source}/>:<>
        <p>{windowLabel}</p>
        {s.indicator==null&&<Alert severity="info">Insufficient evidence for an indicator. At least {run.config.minimum} distinct relevant signals are required.</Alert>}
        <div className="premium-metric-grid">
          {Object.entries({'Eligible evidence':s.eligible,'Relevant signals':s.relevant,'Purchase intent':s.counts.purchase||0,
            'Price inquiries':s.counts.price||0,'Recommendation requests':s.counts.recommendation||0,
            'Uncertain':metrics.uncertain,'Relative interest / 100':s.indicator,'Evidence confidence':s.confidence})
            .map(([label,value])=><MetricCard key={label} label={label} value={value}
              format={label==='Evidence confidence'?percent:fmt} detail={value==null?'Insufficient evidence':undefined}/>)}
        </div>
        <p>Counts use primary intent. Additional labels · {intentText(s.secondary_counts)}</p>
        <div className="premium-grid-2">
          <Lens title="Product-relevant intent" data={chart(s.counts,windowLabel)} series={count}/>
          <Lens title="Product and category interest" data={chart({'Product name':metrics.product,'Category only':metrics.category},s.category)} series={count}/>
          <Lens title="Classification confidence" data={chart(metrics.confidence_bands,windowLabel)} series={count}/>
          <Lens title="Relevance of eligible evidence" data={chart({Relevant:s.relevant,'Other engagement':s.eligible-s.relevant},windowLabel)} series={count}/>
          <Lens title="Evidence by source" data={chart({[names[run.actual_source]]:run.authorized_count},time)} series={count}/>
          <Lens title="Reported product experiences" data={chart({Positive:s.counts.positive_experience||0,Negative:s.counts.negative_experience||0},windowLabel)} series={count}/>
        </div>
      </>}
      <details><summary>Method, coverage and exclusions</summary>
        <p>{run.engine_version} · {run.taxonomy_version} · {names[run.requested_source]} · {run.candidate_count} candidate records · {run.authorized_count} checked · {run.excluded_count} excluded</p>
        <p>{run.candidate_count-run.authorized_count} outside permission, eligibility or batch limits · {metrics.spam} spam · {metrics.duplicates} duplicates · {metrics.uncertain} uncertain.</p>
        <p>{run.authorized_content_count} authorized posts or reels out of {run.candidate_content_count} candidate content items.</p>
        <p>Usable coverage {percent(s.coverage)} · uncertainty {percent(s.uncertainty)}. Phrase rules abstain on ambiguous language. Confidence is a heuristic. Distinct text does not prove unique people.</p>
        <p>Only scoped releases are processed. Monitoring also requires a current grant. Scores combine intent strength, relevance, confidence and source quality, discounted for coverage and small samples. A price inquiry is not a purchase.</p>
        <p>Relative audience interest cannot establish sales, conversions, revenue or ROI. AI match scores remain unchanged.</p>
      </details>
    </InsightCard>
    {!!run.authorized_count&&<InsightCard title="Creator audiences" subtitle={'Page '+page+' · '+windowLabel}>
      <div className="premium-grid-2">
        <Lens title="Creator interest comparison" data={creatorBars} series={{indicator:'Interest / 100'}}/>
        <Lens title="Price inquiries by creator" data={creatorBars} series={{price:'Inquiries'}}/>
        <Lens title="Category relevance by creator" data={creatorBars} series={{product:'Product',category:'Category only'}}/>
      </div>
      {creators.map(x=><article key={x.id} style={{borderTop:'1px solid #354060',padding:'14px 0'}}>
        <strong>{x.creator_name}</strong> · {x.category} · {x.authorization}
        <p>{x.relevant} relevant of {x.eligible} eligible · {intentText(x.counts)}</p>
        <p>Interest {x.indicator??'Insufficient evidence'} · Confidence {percent(x.confidence)} · {x.metrics.uncertain} uncertain</p>
      </article>)}
      <Button disabled={page===1} onClick={()=>setPage(page-1)}>Previous creators</Button>
      <Button disabled={creators.length<20} onClick={()=>setPage(page+1)}>Next creators</Button>
    </InsightCard>}
    {!!comparisons.length&&<InsightCard title="Compare snapshots" subtitle="Same source, product, brief and method. Observations may overlap.">
      <Picker label="Comparison run" value={other} onChange={setOther}>
        <option value="">Choose another saved run</option>
        {comparisons.map(x=><option key={x.id} value={x.id}>#{x.id} · {when(x.completed_at)}</option>)}
      </Picker>
      {comparison&&<>
        {comparison.same_evidence&&<p>Both runs used the same evidence. No new trend is implied.</p>}
        <Lens key={other} title="Snapshot comparison" series={{relevant:'Relevant signals',eligible:'Eligible evidence'}}
          data={[comparison.selected,comparison.comparison].map(x=>({...x,label:'Run '+x.run_id,note:when(x.created_at)+' · Indicator '+fmt(x.indicator)}))}/>
      </>}
    </InsightCard>}
  </Stack>;
}

function Workspace({id,version}){
  const path=root+'promotions/'+id;
  const [source,setSource]=useState('project');
  const [available,setAvailable]=useState([]);
  const [history,setHistory]=useState([]);
  const [page,setPage]=useState(1);
  const [selected,select]=useState(null);
  const [data,show]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [tick,refresh]=useState(0);
  useEffect(()=>{
    const reload=()=>refresh(v=>v+1);
    const timer=setInterval(reload,30000);
    window.addEventListener('focus',reload);
    return ()=>{clearInterval(timer);window.removeEventListener('focus',reload);};
  },[]);
  useEffect(()=>{
    let current=true;
    Promise.all([apiGet(path+'/availability?version='+version),apiGet(path+'/runs?version='+version+'&page='+page),
      selected?apiGet(root+'runs/'+selected+'/summary'):null]).then(([a,h,s])=>{
        if(current){setAvailable(a);setHistory(h);show(s);}
      }).catch(e=>{if(current){show(null);setHistory([]);setAvailable([]);select(null);setError(e.message);}});
    return ()=>{current=false;};
  },[path,version,page,tick,selected]);
  function open(row){setError('');setSource(row.requested_source);show(null);select(row.id);refresh(v=>v+1);}
  async function start(choice){
    setBusy(true);setError('');
    try{const run=await apiPost(path+'/briefs/'+version+'/runs',{source:choice});setPage(1);open(run);}
    catch(e){setError(e.message);refresh(v=>v+1);}
    finally{setBusy(false);}
  }
  const info=available.find(x=>x.source===source);
  return <>
    <InsightCard title="Evidence access" subtitle="Each run covers one source. Synthetic evidence is always separate.">
      <Picker label="Requested source" value={source} onChange={s=>{setSource(s);select(null);show(null);setError('');}}>
        {Object.entries(names).map(([k,v])=><option key={k} value={k}>{v}</option>)}
      </Picker>
      {info&&<>
        <p>{info.candidates} candidate records · {info.releases} current releases · {info.available} available for validation · {info.excluded} excluded</p>
        {!info.available&&<NoEvidence source={source}/>}
        <p>Availability is checked again at collection. A connection alone is not monitoring consent.</p>
        <Button variant="contained" disabled={busy} onClick={()=>start(source)}>{info.available?'Analyze audience':'Record evidence check'}</Button>
      </>}
      {(busy||(!info&&!error))&&<LinearProgress/>}
      {error&&<Alert severity="error">{error}</Alert>}
    </InsightCard>
    <InsightCard title="Saved analyses" subtitle="Opening a snapshot reads stored aggregates. Rerunning starts a new analysis.">
      {!history.length&&<p>No saved analyses on this page.</p>}
      {history.map(h=><div className="premium-data-row" key={h.id}>
        <span>#{h.id} · {names[h.requested_source]} · {when(h.started_at)} <Chip label={h.status} size="small"/></span>
        <span>{['completed','insufficient'].includes(h.status)&&<Button disabled={busy} onClick={()=>open(h)}>Open snapshot</Button>}
          <Button disabled={busy} onClick={()=>start(h.requested_source)}>Rerun</Button></span>
      </div>)}
      <Button disabled={page===1} onClick={()=>setPage(page-1)}>Previous runs</Button>
      <Button disabled={history.length<10} onClick={()=>setPage(page+1)}>Next runs</Button>
    </InsightCard>
    {data&&<Snapshot key={data.run.id} data={data} history={history}/>}
  </>;
}

export default function DemandPage(){
  const {session}=useSession();
  const [promos,setPromos]=useState([]);
  const [id,setId]=useState(null);
  const [v,setVersion]=useState(null);
  const [error,setError]=useState('');
  useEffect(()=>{
    let current=true;
    apiGet('/api/enterprise/promotions?enterprise_id='+session.enterpriseId).then(rows=>{if(current)setPromos(rows);})
      .catch(e=>setError(e.message));
    return ()=>{current=false;};
  },[session.enterpriseId]);
  const p=promos.find(x=>x.id===id)||promos[0];
  const version=v||p?.brief_version;
  return <Stack spacing={3}>
    <PageIntro eyebrow="Audience intelligence" title="Audience Demand Intelligence" description="Explore permitted product interest independently of creator rankings."/>
    {error&&<Alert severity="error">{error}</Alert>}
    {p?<><Stack direction={{xs:'column',sm:'row'}} spacing={2}>
      <Picker label="Promotion" value={p.id} onChange={value=>{setId(Number(value));setVersion(null);}}>
        {promos.map(x=><option key={x.id} value={x.id}>{x.product_name}</option>)}
      </Picker>
      <Picker label="Saved brief" value={version} onChange={value=>setVersion(Number(value))}>
        {Array.from({length:p.brief_version},(_,i)=><option key={i} value={i+1}>Version {i+1}</option>)}
      </Picker>
    </Stack><Workspace key={p.id+'-'+version} id={p.id} version={version}/></>:<p>Select or create a saved promotion to begin.</p>}
  </Stack>;
}
