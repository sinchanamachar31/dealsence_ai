import {useEffect,useState} from 'react';
import {Link,useSearchParams} from 'react-router-dom';
import {Alert,Button,Chip,Stack,TextField,Tooltip} from '@mui/material';
import {API_BASE_URL,apiGet} from '../../api/client';
import {useSession} from '../../context/SessionContext';
import {InsightCard,MetricCard,PageIntro} from '../../components/PremiumUI';
import Lens from '../../components/Lens';
import LoadingSkeleton from '../../components/LoadingSkeleton';
import {Evidence} from './SavedStudio';
import './Analytics.css';

const base='/api/enterprise/analytics';
const titles={overview:'Overview',campaigns:'Campaign performance',creators:'Creator comparison',
  recommendations:'AI recommendations',invitations:'Invitations & collaborations'};
const labels={campaigns:'Campaigns',active:'Active campaigns',completed:'Completed campaigns',completion_rate:'Campaign completion',
  sent:'Invitations sent',pending:'Pending invitations',accepted:'Accepted',declined:'Declined',acceptance_rate:'Acceptance rate',
  collaborations:'Active collaborations',pending_items:'Pending deliverables',submitted:'Awaiting review',approved:'Approved deliverables',
  progress:'Delivery progress',approval_rate:'Approval rate',revision_rate:'Revision rate',runs:'Recommendation runs',results:'Saved results',
  eligible:'Eligible results',promotions:'Promotions'};
const tips={sent:'Includes every sent offer, even if it was later cancelled or expired.',pending:'Sent and still awaiting a response.',
  acceptance_rate:'Accepted invitations divided by all invitations sent.',progress:'Approved items divided by assigned items. No assignments means no progress.',
  completion_rate:'Completed campaigns divided by selected campaigns.',approval_rate:'Approved items divided by all items ever submitted.',
  revision_rate:'Distinct submitted items returned for changes at least once, divided by all submitted items.',
  eligible:'Eligible when scored. Availability can change before an invitation.',collaborations:'Confirmed and in-progress contracts.'};
const value=v=>v==null||v===''?'Not available':typeof v==='object'?JSON.stringify(v):String(v);
const human=k=>k.replaceAll('_',' ');
const money=(v,c='INR')=>v==null?'Not available':new Intl.NumberFormat('en-IN',{style:'currency',currency:c}).format(v);
const label=x=>(x.handle||x.name||x.external_id)+' · R'+x.run_id;
const percent=n=>n+'%';
const yes=v=>v==null?'Not available':v?'Yes':'No';
const counts=(rows,key)=>Array.from(new Set(rows.map(x=>x[key]))).map(k=>{
  const items=rows.filter(x=>x[key]===k);
  return {label:k,count:items.length,records:items.map(x=>'#'+x.id+' · '+(x.name||x.kind||x.creator_handle)+' · '+(x.updated_at||x.created_at))};
});
const hist=(rows,field)=>Array.from({length:5},(_,i)=>{
  const items=rows.filter(x=>field(x)!=null&&Math.min(4,Math.floor(field(x)/20))===i);
  return {label:i*20+(i===4?'–100':'–<'+(i+1)*20),count:items.length,
    records:items.map(x=>label(x)+' · '+field(x)+' · '+x.created_at)};
});
function Select({title,options,current,change,all=true}){
  return <TextField size="small" select fullWidth label={title} SelectProps={{native:true}} InputLabelProps={{shrink:true}}
    value={current||''} onChange={e=>change(e.target.value)}>
    {all&&<option value="">All</option>}
    {options.map(o=>{const [id,name]=Array.isArray(o)?o:[o,o];return <option key={id} value={id}>{name}</option>;})}
  </TextField>;
}
function Table({columns,rows,caption}){
  const [page,set]=useState(0);
  const start=page*15<rows.length?page*15:0;
  if(!rows.length)return <p>No {caption.toLowerCase()} in this selection.</p>;
  return <><div className="ea-scroll" tabIndex={0} role="region" aria-label={caption}>
    <table><caption>{caption} · {rows.length}</caption><thead><tr>{Object.keys(columns).map(k=><th key={k}>{k}</th>)}</tr></thead>
      <tbody>{rows.slice(start,start+15).map((r,i)=><tr key={i}>{Object.entries(columns).map(([k,f])=>
        <td key={k}>{typeof f==='function'?f(r):value(r[f])}</td>)}</tr>)}</tbody></table></div>
    {rows.length>15&&<><Button disabled={!start} onClick={()=>set(page-1)}>Previous</Button>{start+1}–{Math.min(start+15,rows.length)}
      <Button disabled={start+15>=rows.length} onClick={()=>set(start/15+1)}>Next</Button></>}</>;
}

function Metrics({m,keys}){
  return <div className="ea-cards">{keys.split(' ').map((k,i)=><Tooltip key={k} title={tips[k]||labels[k]+' in this selection'} arrow>
    <div tabIndex={0}><MetricCard label={labels[k]} value={m[k]} accent={['violet','cyan','green','amber'][i%4]}
      format={k.endsWith('_rate')||k==='progress'?percent:undefined}/></div></Tooltip>)}</div>;
}
function Finance({d}){
  const groups=Array.from(new Set(d.financials.map(f=>f.currency)));
  return <InsightCard title="Budget allocation" subtitle="Fixed fees only · Proposed amounts include all sent offers. Accepted commitments are not payments.">
    {!groups.length&&<p>No campaign budgets in this selection.</p>}
    {groups.map(c=>{
      const list=d.financials.filter(f=>f.currency===c);
      return <div key={c}><div className="ea-cards">
        {['budget','proposed','committed','unallocated'].map(k=><MetricCard key={k} label={human(k)+' · '+c}
          value={list.reduce((a,f)=>a+f[k],0)} format={n=>money(n,c)}/>)}</div>
        <Lens title={'Campaign allocation · '+c} series={{allocated_all:'Allocated',unallocated:'Unallocated'}}
          data={list.map(f=>({...f,label:f.campaign,note:'Pending offers '+money(f.reserved_all,c)}))}/>
        <Table caption="Fixed fee commitments" rows={list} columns={{Campaign:'campaign',Proposed:'proposed',Committed:'committed',
          'All pending':'reserved_all','Commitment / approved item':'commitment_per_approved'}}/>
      </div>;
    })}
    <p>Allocation uses all open reservations and accepted commitments for each selected campaign, including other creators. Proposed and committed columns follow the filters.</p>
    <p>Actual payments, revenue and ROI · Not available</p>
    <Table caption="Latest promotion briefs" rows={d.promotions} columns={{Promotion:'product_name',Version:'version',
      'Configured budget (INR)':x=>money(x.campaign_budget),'Saved results':'recommendations'}}/>
  </InsightCard>;
}
function Workflow({d}){
  const m=d.metrics;
  const daily={};
  for(const e of d.events){
    const day=e.created_at.slice(0,10);
    const row=daily[day]??={label:day,sent:0,accepted:0,submitted:0,approved:0,records:[]};
    const key={INVITATION_SENT:'sent',INVITATION_ACCEPTED:'accepted',DELIVERABLE_SUBMITTED:'submitted',
      DELIVERABLE_RESUBMITTED:'submitted',DELIVERABLE_APPROVED:'approved'}[e.event];
    if(key){row[key]++;row.records.push(e.created_at+' · Campaign #'+e.campaign_id+' · '+human(e.event));}
  }
  const dates=Object.values(daily).filter(x=>x.records.length).reverse();
  return <>
    <Metrics m={m} keys="pending_items submitted approved progress approval_rate revision_rate"/>
    <div className="premium-grid-2">
      <Lens title="Campaign status" data={counts(d.campaigns,'status')} series={{count:'Campaigns'}}/>
      <Lens title="Invitation funnel" series={{count:'Offers'}} data={[{label:'Sent',count:m.sent},{label:'Accepted',count:m.accepted},
        {label:'Assigned',count:d.invitations.filter(x=>x.assignment_id).length}]}/>
      <Lens title="Deliverable status" data={counts(d.deliverables,'status')} series={{count:'Items'}}/>
      <Lens title="Campaign progress" series={{progress:'Approved %'}} data={d.campaigns.map(c=>({...c,label:c.name,note:c.approved+' / '+c.items+' items approved'}))}/>
    </div>
    <InsightCard title="Campaign milestones">
      <Table caption="Campaigns" rows={d.campaigns} columns={{Campaign:'name',Status:'status',Start:'start_date',End:'end_date',Sent:'sent',Accepted:'accepted',
        Delivery:c=>c.approved+' / '+c.items+' · '+c.progress+'%'}}/>
      {dates.length>1?<Lens title="Workflow events · recorded days (UTC)" data={dates}
        series={{sent:'Sent',accepted:'Accepted',submitted:'Submissions',approved:'Approved'}}/>:<p>Not enough recorded days for a trend.</p>}
      <Table caption="Activity timeline" rows={d.events} columns={{'UTC':'created_at',Campaign:'campaign_id',Invitation:'invitation_id',
        Deliverable:'deliverable_id',Milestone:x=>human(x.event)}}/>
    </InsightCard>
    <InsightCard title="Simulated content and reviews">
      <Table caption="Deliverables" rows={d.deliverables} columns={{Item:'id',Type:'kind',Status:'status',Due:'due_date',Revisions:'revisions',
        'Observed UTC':'observed_at',Likes:'likes',Views:'views',Comments:'comments_count'}}/>
    </InsightCard>
  </>;
}

function Intelligence({d}){
  const [a,left]=useState(String(d.runs[0]?.id||''));
  const [b,right]=useState(String(d.runs[1]?.id||''));
  const promos=Object.fromEntries(d.promotions.map(x=>[x.id,x.product_name]));
  const options=d.runs.map(r=>[r.id,'#'+r.id+' · '+promos[r.promotion_id]+' v'+r.brief_version]);
  const identity=x=>x.candidate_source+'|'+x.external_id;
  const earlier=new Map(d.candidates.filter(x=>String(x.run_id)===b).map(x=>[identity(x),x]));
  const common=d.candidates.filter(x=>String(x.run_id)===a&&earlier.has(identity(x))).map(x=>({
    ...x,previous:earlier.get(identity(x)).rank,delta:earlier.get(identity(x)).rank-x.rank
  }));
  const same=d.runs.find(r=>String(r.id)===a)?.promotion_id===d.runs.find(r=>String(r.id)===b)?.promotion_id;
  return <>
    <Metrics m={d.metrics} keys="runs results eligible"/>
    <p>{d.metrics.results-d.metrics.eligible} ineligible results · Counts include separate snapshots of the same creator.</p>
    <div className="premium-grid-2">
      <Lens title="Invitation eligibility at run time" series={{eligible:'Eligible',other:'Ineligible'}}
        data={d.runs.map(r=>({label:'Run '+r.id,eligible:r.eligible,other:r.selected-r.eligible,note:r.started_at}))}/>
      <Lens title="Recommendations per promotion" series={{recommendations:'Results'}} data={d.promotions.map(x=>({...x,label:x.product_name}))}/>
      <Lens title="Match score distribution" series={{count:'Results'}} data={hist(d.candidates,x=>x.match_score)}/>
      <Lens title="Niche compatibility distribution" series={{count:'Results'}} data={hist(d.candidates,x=>x.components.niche)}/>
    </div>
    <InsightCard title="Saved recommendation snapshots" subtitle="Eligibility is evaluated separately from original ranking.">
      <Table caption="Run history" rows={d.runs} columns={{Run:'id',Product:x=>promos[x.promotion_id],Brief:'brief_version',Started:'started_at',
        Source:'actual_source',Mode:'actual_mode',Pool:'candidate_count',Filters:'filters',Status:'status',Saved:'result_count','In view':'selected'}}/>
      <Table caption="First three eligible ranks per run" rows={d.runs.flatMap(r=>d.candidates.filter(x=>x.run_id===r.id&&x.assignment_eligible).slice(0,3))}
        columns={{Creator:label,Rank:'rank',Score:'match_score',Outcome:'invitations'}}/>
    </InsightCard>
    {options.length>1&&<InsightCard title="Compare runs">
      <div className="premium-grid-2"><Select title="Run A" options={options} current={a} change={left} all={false}/>
        <Select title="Run B" options={options} current={b} change={right} all={false}/></div>
      {a===b?<p>Select distinct runs.</p>:<>
        <p>{same?'Same promotion':'Different promotions'} · Compare source, pool size, filters, brief version and timestamps above.
          Rank changes among shared creators do not demonstrate model improvement.</p>
        <Lens title="Original ranks · first ten shared results in A" series={{rank:'A',previous:'B'}}
          data={common.slice(0,10).map(x=>({...x,label:label(x)}))}/>
        <Table caption="Shared results" rows={common} columns={{Creator:label,'Rank A':'rank','Rank B':'previous','Places gained in A':'delta'}}/>
      </>}
    </InsightCard>}
  </>;
}

function Compare({d,ids,choose}){
  const [query,search]=useState(''),[sort,order]=useState('rank'),[pool,filter]=useState('');
  const [detail,open]=useState(null),[error,fail]=useState('');
  const found=d.candidates.filter(x=>(!pool||(pool==='yes')===!!x.assignment_eligible)&&
    [x.name,x.handle,x.sim_creator_id,x.niche].some(v=>v!=null&&String(v).toLowerCase().includes(query.trim().toLowerCase())))
    .sort((a,b)=>sort==='rank'?a.rank-b.rank:sort==='score'?b.match_score-a.match_score:value(a.name).localeCompare(value(b.name)));
  const picked=d.candidates.filter(x=>ids.includes(x.id));
  const fields={'Creator':x=>x.name,'Run / product / brief':x=>{
    const r=d.runs.find(v=>v.id===x.run_id);
    return '#'+x.run_id+' · '+d.promotions.find(p=>p.id===x.promotion_id)?.product_name+' v'+r.brief_version;
  },'Snapshot UTC':x=>x.created_at,'Niche':x=>x.niche,'Original rank':x=>x.rank,'Match score':x=>x.match_score,
    ...Object.fromEntries(['niche','audience','engagement','budget','location'].map(k=>[k+' component',x=>x.components[k]])),
    'Listing available now':x=>yes(x.available),'Eligible at run time':x=>yes(x.assignment_eligible),'Explanation':x=>x.eligibility_reason,
    'Invitation':x=>x.invitations,'Contract':x=>x.collaborations,'Approved / assigned':x=>x.items?x.approved+' / '+x.items:null,
    'Simulated followers':x=>x.sim_creator_id?x.followers:null,'Recorded engagement rate':x=>x.sim_creator_id?x.engagement_rate:null};
  async function inspect(x){
    fail('');
    try{open(await apiGet(base+'/results/'+x.id+'?enterprise_id='+d.enterprise.id));}
    catch(e){fail(e.message);}
  }
  return <InsightCard title="Creator comparison" subtitle="Select up to six saved results. R denotes the run. Eligibility and matching components are model-time values.">
    <div className="ea-fields">
      <TextField size="small" label="Search creators" value={query} onChange={e=>search(e.target.value)}/>
      <Select title="Sort results" options={['rank','score','name']} current={sort} change={order} all={false}/>
      <Select title="Eligibility" options={[[ 'yes','Eligible'],['no','Ineligible']]} current={pool} change={filter}/>
    </div>
    <Table key={query+pool+sort} caption="Candidate snapshots" rows={found} columns={{
      Select:x=><input type="checkbox" aria-label={'Select '+label(x)} checked={ids.includes(x.id)}
        disabled={ids.length>=6&&!ids.includes(x.id)} onChange={e=>choose(e.target.checked?[...ids,x.id]:ids.filter(i=>i!==x.id))}/>,
      Creator:label,Niche:'niche',Rank:'rank',Score:'match_score',Eligibility:'eligibility_reason',
      Details:x=><Button onClick={()=>inspect(x)}>Match Autopsy & Trust Radar</Button>}}/>
    {error&&<Alert severity="error">{error}</Alert>}
    {detail&&<Evidence row={detail} brief={d.runs.find(r=>r.id===detail.run_id)} close={()=>open(null)}/>}
    {!picked.length?<p>Choose results above to compare their evidence.</p>:<>
      <Button onClick={()=>choose([])}>Clear comparison</Button>
      <div className="premium-grid-2">
        <Lens title="Selected match scores" data={picked.map(x=>({...x,label:label(x),note:x.created_at}))} series={{match_score:'Score'}}/>
        <Lens title="Model components" data={['niche','audience','engagement','budget','location'].map(k=>
          ({label:k,...Object.fromEntries(picked.map(x=>['r'+x.id,x.components[k]]))}))}
          series={Object.fromEntries(picked.map(x=>['r'+x.id,label(x)]))}/>
      </div>
      <div className="ea-scroll"><table><caption>Side-by-side evidence</caption>
        <thead><tr><th>Measure</th>{picked.map(x=><th key={x.id}>{label(x)}</th>)}</tr></thead>
        <tbody>{Object.entries(fields).map(([k,get])=><tr key={k}><th>{k}</th>{picked.map(x=><td key={x.id}>{value(get(x))}</td>)}</tr>)}</tbody>
      </table></div>
      <p>Model engagement points are separate from observed rates. Outcomes refer to offers originating from the selected result.</p>
    </>}
  </InsightCard>;
}

function Exports({query,ids,tab}){
  const [kind,set]=useState(tab);
  const [error,fail]=useState('');
  const url=base+'/reports/'+kind+'?'+query+(kind==='creators'&&ids.length?'&selection='+ids.join(','):'');
  async function print(){
    const w=window.open('','_blank');
    if(!w){fail('Allow the report window to print.');return;}
    w.opener=null;
    try{
      const result=await apiGet(url+'&output=print');
      const doc=w.document;
      doc.title=result.title;
      const add=(tag,t)=>{const node=doc.createElement(tag);node.textContent=t;doc.body.appendChild(node);};
      add('style','body{font:11pt system-ui;color:#172245;margin:6%;overflow-wrap:anywhere} h2{color:#6136ba} p{white-space:pre-line;break-inside:avoid;border-bottom:1px solid #ddd;padding:6px}');
      add('h1',result.title);
      let headers=null;
      for(const row of result.rows){
        if(row.length===1){add('h2',row[0]);headers=[];}
        else if(headers?.length===0)headers=row;
        else {
          const names=headers;
          add('p',row.map((v,i)=>(names?human(names[i])+' · ':'')+value(v)).join(names?'\n':' · '));
        }
      }
      w.print();
    }catch(e){w.close();fail(e.message);}
  }
  return <InsightCard title="Report center" subtitle="Exports recheck access and apply the current dashboard filters. Creator reports use selected snapshots, or all filtered results if none are selected.">
    <div className="ea-fields">
      <Select title="Report type" options={Object.entries(titles)} current={kind} change={set} all={false}/>
      <Button variant="contained" href={API_BASE_URL+url}>Download CSV</Button>
      <Button variant="outlined" onClick={print}>Print / Save PDF</Button>
    </div>{error&&<Alert severity="error">{error}</Alert>}
  </InsightCard>;
}

function Results({d,query,tab}){
  const [ids,choose]=useState([]);
  const m=d.metrics;
  return <>
    {tab==='overview'&&<>
      <Metrics m={m} keys="promotions active completed completion_rate sent pending accepted declined acceptance_rate collaborations pending_items submitted approved progress"/>
      <InsightCard title="Enterprise insights" subtitle="Rules based on saved evidence and current workflow state">
        {!d.insights.length&&<p>No action identified in this selection.</p>}
        {d.insights.map((x,i)=><article className="ea-signal" key={i}><strong>{x.title}</strong><span>{x.evidence}</span>
          <span>{x.why} {x.action}</span></article>)}
      </InsightCard>
      <Finance d={d}/>
      <InsightCard title="Audience demand">
        {d.demand.length?<Table caption="Authorized snapshots" rows={d.demand} columns={{Run:'run_id',Promotion:'promotion_id',Indicator:'indicator',Recorded:'created_at'}}/>:
          <><p>No authorized demand data available</p><p>Valid monitoring authorization or a verified data release and source provenance are required.</p></>}
        <Button component={Link} to="/enterprise/demand">Audience Demand</Button>
      </InsightCard>
    </>}
    {tab==='campaigns'&&<><Workflow d={d}/><Finance d={d}/></>}
    {tab==='invitations'&&<>
      <Metrics m={m} keys="sent pending accepted declined acceptance_rate collaborations"/>
      <InsightCard title="Invitations & collaborations">
        <Table caption="Invitations" rows={d.invitations} columns={{ID:'id',Creator:'creator_handle',Campaign:'campaign_id',Status:'status',
          'Sent UTC':'sent_at',Deadline:'deadline',Offer:x=>money(x.proposed_fee,x.currency),Contract:'collaboration',Approved:'approved',Items:'items'}}/>
        <Button component={Link} to="/enterprise/campaigns">Open Campaign Manager</Button>
      </InsightCard>
    </>}
    {tab==='creators'&&<Compare d={d} ids={ids} choose={choose}/>}
    {tab==='recommendations'&&<Intelligence d={d}/>}
    <Exports tab={tab} ids={ids} query={query}/>
    <details><summary>Definitions and provenance</summary>{d.notes.map(x=><p key={x}>{x}</p>)}</details>
  </>;
}

export default function AnalyticsPage(){
  const {session}=useSession();
  const [params,set]=useSearchParams();
  const [response,store]=useState(null),[error,fail]=useState(''),[version,refresh]=useState(0);
  const tab=Object.hasOwn(titles,params.get('tab'))?params.get('tab'):'overview';
  const fields=['promotion','campaign','creator','status','invitation','start','end'];
  const q=new URLSearchParams({enterprise_id:session.enterpriseId});
  for(const key of fields)if(params.get(key))q.set(key,params.get(key));
  const query=q.toString();
  const d=response?.query===query?response.data:null;
  const options=response?.data.enterprise.id===session.enterpriseId?response.data.options:null;
  function update(k,v){
    const next=new URLSearchParams(params);
    if(v)next.set(k,v);else next.delete(k);
    if(k==='promotion')next.delete('campaign');
    set(next,{replace:true});
  }
  useEffect(()=>{
    let current=true;
    fail('');store(prev=>prev?{...prev,query:null}:null);
    apiGet(base+'?'+query,{quiet:true}).then(data=>{if(current)store({query,data});})
      .catch(e=>{if(current)fail(e.message);});
    return ()=>{current=false;};
  },[query,version]);
  const select=(key,name,items)=><Select title={name} options={items} current={params.get(key)} change={v=>update(key,v)}/>;
  return <Stack spacing={2} className="ea">
    <PageIntro eyebrow="Enterprise intelligence" title="Enterprise Analytics" description={session.entityName}
      actions={<Button onClick={()=>refresh(x=>x+1)}>Refresh analytics</Button>}/>
    <InsightCard title="Explore records" subtitle="UTC dates · Campaigns created or active in the period, invitations sent and runs started in the period. Status reflects current records.">
      <div className="ea-fields">
        {select('promotion','Promotion',options?.promotions.map(p=>[p.id,p.product_name])||[])}
        {select('campaign','Campaign',options?.campaigns.filter(p=>!params.get('promotion')||String(p.promotion_id)===params.get('promotion')).map(p=>[p.id,p.name])||[])}
        {select('creator','Creator',options?.creators.map(p=>[p.id,p.handle])||[])}
        {select('status','Campaign status',['DRAFT','READY','ACTIVE','PAUSED','COMPLETED','CANCELLED'])}
        {select('invitation','Invitation status',['DRAFT','SENT','ACCEPTED','DECLINED','EXPIRED','CANCELLED'])}
        {['start','end'].map(k=><TextField size="small" type="date" label={k==='start'?'From':'Through'} key={k}
          InputLabelProps={{shrink:true}} value={params.get(k)||''} onChange={e=>update(k,e.target.value)}/>)}
        <Button onClick={()=>set({tab})}>Reset filters</Button>
      </div>
    </InsightCard>
    <Stack direction="row" flexWrap="wrap" gap={1}>{Object.entries(titles).map(([k,title])=>
      <Button key={k} aria-pressed={k===tab} variant={k===tab?'contained':'outlined'} onClick={()=>update('tab',k)}>{title}</Button>)}</Stack>
    {error?<Alert severity="error">{error}</Alert>:!d?<LoadingSkeleton rows={4}/>:<>
      <div><Chip label={d.enterprise.company_name}/> <small>Snapshot · {new Date(d.generated).toLocaleString()}</small></div>
      {!d.promotions.length&&<Alert severity="info">No matching records. Adjust the filters to expand the selection.</Alert>}
      <Stack direction="row" flexWrap="wrap">
        <Button component={Link} to="/enterprise/studio">Open saved runs</Button>
        <Button component={Link} to="/enterprise/campaigns">Campaign Manager</Button>
        <Button component={Link} to="/enterprise/reports">Report center</Button>
      </Stack>
      <Results key={query+tab+d.generated} d={d} query={query} tab={tab}/>
    </>}
  </Stack>;
}
