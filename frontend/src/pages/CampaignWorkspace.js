import {useCallback,useEffect,useRef,useState} from 'react';
import {Link,useSearchParams} from 'react-router-dom';
import {Alert,Button,Chip,Container,Divider,LinearProgress,Stack,TextField} from '@mui/material';
import {apiGet,apiPost} from '../api/client';
import {accountRequest} from '../community/accounts';
import {useSession} from '../context/SessionContext';
import {InsightCard,PageIntro} from '../components/PremiumUI';
import Lens from '../components/Lens';
import Legacy from './enterprise/CampaignsPage';
import {logoutCore} from './enterprise/EnterpriseAccess';

const base='/api/enterprise/campaigns';
const core='/api/accounts/core/';
const date=t=>new Date(t).toLocaleString();
const money=(n,c)=>new Intl.NumberFormat(undefined,{style:'currency',currency:c}).format(n/100);
const pct=n=>n==null?'Unavailable':n+'%';
const field=(name,label,type='text',value='')=><TextField required fullWidth {...{name,label,type}} defaultValue={value}
  InputLabelProps={{shrink:true}} inputProps={type==='number'?{min:0,step:0.01}:{}}/>;
const select=(name,label,items,value)=><TextField required select fullWidth SelectProps={{native:true}}
  InputLabelProps={{shrink:true}} name={name} label={label} defaultValue={value}>
  {items.map(([key,text])=><option value={key} key={key}>{text}</option>)}</TextField>;

function Form({submit,children,title}){
  return <Stack component="form" spacing={2} onSubmit={event=>{
    event.preventDefault();
    submit(Object.fromEntries(new FormData(event.currentTarget)),event.nativeEvent.submitter?.value);
  }}>{children}{title&&<Button type="submit" variant="contained">{title}</Button>}</Stack>;
}

function Requirements({defaults=[{}]}){
  const [count,set]=useState(defaults.length);
  return <>
    {Array.from({length:count},(_,i)=><Stack key={i} spacing={2}>
      {select('kind'+i,'Content type',['post','reel','story','other'].map(k=>[k,k]),defaults[i]?.kind)}
      {field('description'+i,'Deliverable '+(i+1),'text',defaults[i]?.description)}
      {field('due'+i,'Due date '+(i+1),'date',defaults[i]?.due_date)}
    </Stack>)}
    <Stack direction="row"><Button disabled={count===20} onClick={()=>set(count+1)}>Add deliverable</Button>
      <Button disabled={count===1} onClick={()=>set(count-1)}>Remove last</Button></Stack>
  </>;
}
function duties(f){
  const result=[];
  for(let n=0;f['kind'+n];n++){
    result.push({kind:f['kind'+n],description:f['description'+n],due_date:f['due'+n]});
  }
  return result;
}

function History({events}){
  return <details><summary>Activity timeline · {events.length}</summary>
    {events.map(e=><p key={e.id}>{date(e.created_at)} · {e.event.replaceAll('_',' ')}
      {e.invitation_id&&' · Invitation #'+e.invitation_id}{e.deliverable_id&&' · Item #'+e.deliverable_id} {e.detail}</p>)}
  </details>;
}

function Metrics({data:m}){
  return <Stack spacing={1}>
    <p>{m.sent} invitations sent · {m.accepted} accepted · Acceptance {pct(m.acceptance)} · {m.confirmed} confirmed assignments</p>
    <strong>Completion {pct(m.completion)} · {m.approved} of {m.total} approved</strong>
    {m.total>0&&<LinearProgress variant="determinate" value={m.completion} aria-label="Completion"/>}
    <p>{m.pending} pending or in revision · {m.submitted} awaiting review · {m.approved} approved</p>
  </Stack>;
}

function Delivery({d,creator,active,post}){
  const url='/deliverables/'+d.id;
  return <Stack spacing={1.5}>
    <Divider/><strong>#{d.id} · {d.kind} · {d.description} · Due {d.due_date}</strong>
    <Chip sx={{alignSelf:'start'}} label={d.status}/>
    {d.reference&&<p>Creator reference · {d.reference}</p>}
    {d.content_id&&<p>Simulated content #{d.content_id}</p>}
    {d.feedback&&<Alert severity="info">Enterprise feedback · {d.feedback}</Alert>}
    {d.source?<p>Simulated Instagram · Published {date(d.posted_at)} · Observed {date(d.observed_at)}
      {' · '}{d.likes??'Unknown'} likes · {d.views??'Unknown'} views · {d.comments_count??'Unknown'} comments</p>
      :<small>No verified engagement observation</small>}
    {active&&creator&&['PENDING','CHANGES_REQUESTED'].includes(d.status)&&
      <Form title={d.status==='PENDING'?'Submit deliverable':'Resubmit deliverable'}
        submit={({reference})=>post(url+'/submit',/^\d+$/.test(reference)?{content_id:Number(reference)}:{reference})}>
        {field('reference','Public HTTPS link or simulated content ID')}
      </Form>}
    {active&&!creator&&['SUBMITTED','RESUBMITTED'].includes(d.status)&&
      <Form submit={({feedback},status)=>post(url+'/review',{feedback,status})}>
        {field('feedback','Review feedback')}
        <Stack direction="row" flexWrap="wrap">
          <Button type="submit" value="APPROVED">Approve</Button>
          <Button type="submit" value="CHANGES_REQUESTED">Request changes</Button>
          <Button type="submit" color="error" value="REJECTED">Reject permanently</Button>
        </Stack>
      </Form>}
  </Stack>;
}

function Invitation({item:i,creator,post}){
  const act=a=>post('/invitations/'+i.id+'/'+a);
  return <InsightCard title={i.name+' · '+i.creator_handle+' · #'+i.id} subtitle={i.company_name+' · '+i.product_name}>
    <Stack spacing={1.5}>
      <strong>Invitation {i.status} · Campaign {i.campaign_status}</strong>
      <span>{i.start_date} – {i.end_date} · {i.objective} · {i.requirements}</span>
      <span>{money(i.fee_minor,i.currency)} + {i.commission_pct}% commission · {i.terms}</span>
      <span>Respond by {date(i.deadline)}</span>
      {!i.assignment_id&&i.deliverables.map((d,k)=><span key={k}>{d.kind} · {d.description} · Due {d.due_date}</span>)}
      {creator&&i.status==='SENT'&&<Stack direction="row">
        <Button variant="contained" disabled={i.campaign_status==='PAUSED'} onClick={()=>act('accept')}>Accept invitation</Button>
        <Button onClick={()=>act('decline')}>Decline</Button></Stack>}
      {!creator&&['DRAFT','SENT'].includes(i.status)&&<Stack direction="row">
        {i.status==='DRAFT'&&<Button variant="contained" onClick={()=>act('send')}>Confirm and send</Button>}
        <Button onClick={()=>act('cancel')}>Cancel invitation</Button></Stack>}
      {i.assignment_id&&<strong>Assignment #{i.assignment_id} · {i.assignment}</strong>}
      {i.tasks.map(d=><Delivery key={d.id+d.status} d={d} creator={creator} active={i.campaign_status==='ACTIVE'} post={post}/>)}
      {creator&&<History events={i.events}/>}
    </Stack>
  </InsightCard>;
}

function Detail({c,post,result}){
  const choices=c.eligible.filter(x=>!result||String(x.result_id)===result);
  const linked=c.invitations.some(i=>String(i.result_id)===result);
  return <>
    <InsightCard title={c.name+' · '+c.status} subtitle={c.product_name+' · '+c.category+' · Brief v'+c.brief_version}>
      <p>{c.start_date} – {c.end_date} · {money(c.budget_minor,c.currency)} · {c.objective}</p>
      <p>{c.requirements}</p>
      {c.deliverables.map((d,k)=><p key={k}>{d.kind} · {d.description} · Due {d.due_date}</p>)}
      <Stack direction="row" flexWrap="wrap">{c.next.map(s=><Button key={s} onClick={()=>{
        if(s!=='CANCELLED'||window.confirm('Cancel this campaign and close all collaborations?'))post('/'+c.id+'/state/'+s);
      }}>Set {s}</Button>)}</Stack>
      <Metrics data={c.metrics}/><History events={c.events}/>
    </InsightCard>
    {['READY','ACTIVE'].includes(c.status)&&<InsightCard title="Creator shortlist" subtitle="Current connected candidates from saved recommendations">
      {choices.length?<Form key={choices.map(x=>x.result_id).join()} title="Review invitation" submit={f=>post('/'+c.id+'/invitations',{
        result_id:Number(f.result),fee:f.fee,terms:f.terms,deadline:new Date(f.deadline).toISOString(),deliverables:duties(f)})}>
        {select('result','Eligible creator',choices.map(x=>[x.result_id,x.creator_handle+' · Run #'+x.run_id+' · Rank '+x.rank+' · Score '+x.match_score]))}
        {field('terms','Collaboration terms')}{field('fee','Proposed fee in '+c.currency+' plus '+c.commission_pct+'% commission','number')}
        {field('deadline','Response deadline (local time)','datetime-local')}
        <Requirements defaults={c.deliverables}/>
      </Form>:<p>{linked?'See invitation below.':'No eligible saved match available. Check the current brief, listing availability and creator connection.'}</p>}
    </InsightCard>}
    {c.invitations.map(i=><Invitation key={i.id} item={i} post={post}/>)}
  </>;
}

function Manager({data,post,promos}){
  const [params,set]=useSearchParams();
  const product=params.get('promotion'), result=params.get('result');
  const list=data.campaigns.filter(c=>!product||String(c.promotion_id)===product);
  const selected=list.find(c=>String(c.id)===params.get('campaign'))||list[0];
  const options=promos.filter(p=>p.status==='active'&&(!product||String(p.id)===product));
  const [creating,toggle]=useState(false);
  return <>
    <InsightCard title="Workflow performance" subtitle={data.campaigns.length+' total campaigns · '+data.active+' active'}>
      <Metrics data={data.metrics}/>
      {!!data.campaigns.length&&<Lens title="Delivery by campaign" data={data.campaigns.map(c=>({label:c.name+' #'+c.id,...c.metrics}))}
        series={{pending:'Pending',submitted:'In review',approved:'Approved'}}/>}
      <small>Simulated engagement appears on approved linked items. Synthetic matches are discovery only.
        Real reach, impressions, sales, revenue, conversions, ROI and acquisition costs are unavailable.</small>
    </InsightCard>
    {result&&<Alert severity="info">Saved result #{result} · Select a matching campaign or create one and set it READY.
      <Button onClick={()=>set({})}>Clear selection</Button></Alert>}
    <Button variant="contained" onClick={()=>toggle(!creating)}>{creating?'Close form':'New campaign'}</Button>
    {creating&&<InsightCard title="Create campaign">{options.length?<Form title="Save campaign" submit={async f=>{
      const p=options.find(p=>String(p.id)===f.product);
      const saved=await post('',{promotion_id:p.id,brief_version:p.brief_version,name:f.name,objective:f.objective,
        requirements:f.requirements,start_date:f.start,end_date:f.end,currency:f.currency,budget:f.budget,deliverables:duties(f)});
      if(saved){toggle(false);set({...Object.fromEntries(params),campaign:saved.id});}
    }}>
      {select('product','Promotion',options.map(p=>[p.id,p.product_name+' · v'+p.brief_version]))}
      {field('name','Campaign name')}{field('objective','Objective')}{field('requirements','Creator requirements')}
      {field('budget','Budget','number')}{select('currency','Currency',['INR','USD','EUR'].map(s=>[s,s]))}
      {field('start','Start date','date')}{field('end','End date','date')}<Requirements/>
    </Form>:<p>No active promotion available.</p>}</InsightCard>}
    <Stack direction="row" flexWrap="wrap">{list.map(c=><Button key={c.id} variant={c===selected?'outlined':'text'}
      onClick={()=>set({...Object.fromEntries(params),campaign:c.id})}>#{c.id} {c.name} · {c.status}</Button>)}</Stack>
    {selected?<Detail key={selected.id} c={selected} result={result} post={post}/>:<p>No campaigns yet for this selection.</p>}
    <details><summary>Legacy promotion proposals</summary><Legacy/></details>
  </>;
}

export default function CampaignWorkspace({creator=false}){
  const {session}=useSession();
  const eid=session?.enterpriseId;
  const [view,set]=useState(null);
  const [busy,wait]=useState(false);
  const [error,fail]=useState('');
  const generation=useRef({ticket:0});
  const load=useCallback(async()=>{
    const ticket=++generation.current.ticket;
    try{
      let next;
      if(creator){
        const user=await accountRequest(core+'session').catch(e=>{if(e.status!==401)throw e;return null;});
        next={user,data:user?.role==='creator'?await apiGet(base+'/inbox'):null};
      }else{
        const [data,promos]=await Promise.all([apiGet(base+'?enterprise_id='+eid),
          apiGet('/api/enterprise/promotions?enterprise_id='+eid)]);
        next={data,promos};
      }
      if(ticket===generation.current.ticket){set(next);fail('');}
    }catch(e){if(ticket===generation.current.ticket){set(null);fail(e.message);}}
  },[creator,eid]);
  useEffect(()=>{
    const guard=generation.current;
    load();
    window.addEventListener('focus',load);
    return ()=>{guard.ticket++;window.removeEventListener('focus',load);};
  },[load]);
  async function run(operation){
    if(busy)return;
    wait(true);fail('');
    try{const result=await operation();await load();return result;}
    catch(e){if([401,403].includes(e.status))await load();fail(e.message);}
    finally{wait(false);}
  }
  const post=(path,body={})=>run(()=>apiPost(base+path,body));
  const {user,data,promos}=view||{};
  return <Container sx={{py:4,overflowWrap:'anywhere'}}>
    <PageIntro eyebrow="DealSense · Collaborations" title={creator?'Creator collaborations':'Campaign Manager'}
      description={creator?'Your verified account controls access to invitations and assigned work.':'Plan a brief, invite connected creators and review their work.'}/>
    {creator&&<Button component={Link} to="/login">Role selection</Button>}
    <Button onClick={load}>Refresh workspace</Button>
    {(busy||(!view&&!error))&&<LinearProgress/>}
    {error&&<Alert sx={{position:'sticky',top:8,zIndex:10}} severity="error">{error}</Alert>}
    <Stack component="fieldset" disabled={busy} spacing={3} sx={{border:0,minWidth:0,p:0,m:0}}>
      {creator&&view&&(user?<Stack>
        <strong>Signed in as {user.username} · {user.role}</strong>
        {user.role!=='creator'&&<p>Sign out and use a linked creator account.</p>}
        <Button onClick={()=>run(logoutCore)}>Sign out</Button>
      </Stack>:<InsightCard title="Creator sign in">
        <Form title="Sign in as creator" submit={body=>run(()=>accountRequest(core+'login',{method:'POST',body}))}>
          {field('username','Creator username')}{field('password','Password','password')}
        </Form>
      </InsightCard>)}
      {creator&&data&&<InsightCard title="Connected Instagram profiles" subtitle="Local simulation · Campaign eligibility is evaluated separately">
        {data.profiles?.length?data.profiles.map(profile=><p key={profile.creator_id}>
          <strong>{profile.handle}</strong> · Connected · {profile.listed?'Marketplace listed':'Listing pending'}
        </p>):<p>No active creator connection.</p>}
      </InsightCard>}
      {data&&<InsightCard title={'Notifications · '+data.notifications.filter(n=>!n.read_at).length+' unread'}>
        {!data.notifications.length&&<p>No notifications yet.</p>}
        <div style={{maxHeight:200,overflow:'auto'}}>
          {data.notifications.map(n=><div key={n.id}>{n.name} · #{n.invitation_id} · {n.event.replaceAll('_',' ')} · {date(n.created_at)}
            {!n.read_at&&<Button onClick={()=>post('/notifications/'+n.id+'/read')}>Mark read</Button>}</div>)}
        </div>
      </InsightCard>}
      {data&&(creator?<><h2>Invitation inbox & collaborations</h2>
        {!data.invitations.length&&<p>No invitations for your current verified connections.</p>}
        {data.invitations.map(i=><Invitation key={i.id} item={i} creator post={post}/>)}
      </>:<Manager data={data} promos={promos} post={post}/>)}
    </Stack>
  </Container>;
}
