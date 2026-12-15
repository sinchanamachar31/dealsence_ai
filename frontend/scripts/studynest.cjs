// Run explicitly for the local StudyNest demonstration only. Requires interactive sign-in.
const {chromium}=require('../../.local/browser/node_modules/playwright-core');
(async()=>{
const browser=await chromium.launch({channel:'msedge',headless:false});
try {
async function page(){const p=await browser.newPage();
p.setDefaultTimeout(90000);p.on('response',r=>{if(r.status()>=400&&r.url().includes('campaigns'))console.log('server error',r.status(),r.url());});
await p.route('**/*',route=>{
 const u=new URL(route.request().url());
 return ['3001','8000'].includes(u.port) && u.hostname==='localhost'?route.continue():route.abort();
});
return p;} const p=await page();
const click=name=>p.getByRole('button',{name,exact:true}).click();
const see=async text=>{await p.getByText(text,{exact:false}).filter({visible:true}).first().waitFor();console.log('verified',text)};
const fill=(label,v)=>p.locator('input[name='+({'Username':'username','Password':'password','Confirm password':'confirmation'}[label])+']').fill(v);
await p.goto('http://localhost:3001/');
await click('Enterprise');

await fill('Username','yashaswi_g');
console.log('Waiting for enterprise sign-in');
await p.getByRole('button',{name:'Continue to Enterprise',exact:true,disabled:false}).waitFor({timeout:900000});
if(!p.url().endsWith('/enterprise'))await click('Continue to Enterprise');
await see('Enterprise Console');
const info=await p.evaluate(async({brief,account,handle})=>{
 const url='http://localhost:8000/api/';
 const session=await (await fetch(url+'accounts/core/session',{credentials:'include'})).json();
 if(session.username!==account||session.role!=='enterprise')throw Error('Wrong enterprise account');
 const request=async(path,body)=>{
  const res=await fetch(url+'enterprise/'+path,{credentials:'include',method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-DealSense-Intent':'account-action','X-CSRF-Token':session.csrf},body:body?JSON.stringify(body):undefined});
  if(!res.ok) throw Error(path+' HTTP '+res.status);
  return res.json();
 };
 const businesses=await request('enterprises');
 if(!businesses.some(e=>e.id===1&&e.company_name==='DealSense Partner Brands'))throw Error('Owner mismatch');
 const existing=(await request('promotions?enterprise_id=1')).filter(x=>x.product_name.trim().toLowerCase()===brief.product_name.toLowerCase());
 if(existing.length>1)throw Error('Multiple promotions');
 const promo=existing[0]||await request('promotions?unique_name=true',brief);
 const pid=promo.id;
 const saved=await request('promotions/'+pid+'?version=1');
 if(saved.product_name!==brief.product_name||saved.min_demand_score!==0||promo.brief_version!==1||saved.enterprise_id!==1||saved.status!=='active')throw Error('Brief changed');
 const prefix='promotions/'+pid;
 const past=await request(prefix+'/runs');
 if(past.some(r=>r.status==='running'))throw Error('Inference running');
 const run=past.find(r=>r.status==='completed'&&r.brief_version===1)||await request(prefix+'/briefs/1/runs',{source:'instagram_backend',limit:200});
 const results=(await request('runs/'+run.id+'/results?size=200')).results;
 const candidate=results.find(r=>r.sim_creator_id===121);
 if(!candidate?.assignment_eligible||candidate.candidate_source!=='instagram_backend')throw Error('Not eligible');
 const campaigns='campaigns';
 const find=async()=> (await request('campaigns?enterprise_id=1')).campaigns.find(c=>c.promotion_id===pid&&c.brief_version===1&&c.name==='StudyNest Campus Launch');
 const day=n=>new Date(Date.now()+n*86400000).toISOString().slice(0,10);
 let c=await find();
 if(!c){
 await request(campaigns,{name:'StudyNest Campus Launch',promotion_id:pid,brief_version:1,objective:brief.campaign_objective,requirements:'Emerging student lifestyle and education creators welcome. No minimum audience history. Disclose the fictional demo collaboration.',currency:'INR',budget:5000,start_date:day(0),end_date:day(30),deliverables:[{kind:'reel',description:'One simulated Instagram Reel showing how to organize a study week, exam dates and revision tasks in StudyNest.',due_date:day(21)}]});
 c=await find();
 }
 const path='campaigns/'+c.id;
 if(c.status==='DRAFT')await request(path+'/state/READY',{});
 c=await find();
 if(c.status==='READY')await request(path+'/state/ACTIVE',{});
 c=await find();
 if(c.status!=='ACTIVE'||c.currency!=='INR') throw Error('Campaign unavailable');
 let invite=c.invitations.find(i=>i.sim_creator_id===121);
 if(!invite){
 if(!c.eligible.some(x=>x.result_id===candidate.id&&x.creator_handle===handle))throw Error('Not shortlisted');
 await request(path+'/invitations',{result_id:candidate.id,terms:'Local demonstration only. Fixed fee for one approved Reel, one revision if needed. No real payment or external publication.',fee:2500,deadline:new Date(Date.now()+7*86400000).toISOString(),deliverables:c.deliverables});
 invite=(await find()).invitations.find(i=>i.sim_creator_id===121);
 }
 if(invite.creator_handle!==handle||invite.result_id!==candidate.id||invite.fee_minor!==250000)throw Error('Invitation mismatch');
 if(invite.status==='DRAFT')await request('campaigns/invitations/'+invite.id+'/send',{});
 const sent=(await find()).invitations.filter(i=>i.sim_creator_id===121);
 if(sent.length!==1||sent[0].status!=='SENT'||sent[0].assignment_id)throw Error('Unexpected status');
 return {pid,run:run.id,rank:candidate.rank,score:candidate.match_score,components:candidate.components,campaign:c.id,invitation:invite.id,status:sent[0].status};
},{brief:{"enterprise_id":1,"title":"StudyNest Digital Study Planner","product_name":"StudyNest Digital Study Planner","category":"Education / Student Productivity","product_description":"StudyNest is a fictional local demo brand operated by DealSense Partner Brands. Its digital study planner and academic organization toolkit helps college students plan study routines, manage time and prepare for exams.","product_keywords":["digital study planner","academic organization","student productivity","study routines","exam preparation","time management"],"preferred_creator_niches":["Student Lifestyle","Education","Productivity","College Life"],"target_audience":{"interests":["college students","learners","academic productivity","study planning"]},"campaign_objective":"Promote a digital study planner through creator-generated educational content.","campaign_budget":5000,"compensation_model":"flat_fee","flat_fee":2500,"commission_pct":0,"min_demand_score":0},account:'yashaswi_g',handle:'@sinchana_m'});
console.log('StudyNest',JSON.stringify(info));
await p.goto('http://localhost:3001/enterprise/studio');
const menu=p.locator('select').first();
const option=menu.locator('option').filter({hasText:'StudyNest'}).first();
await menu.selectOption(await option.getAttribute('value'));
await p.getByRole('heading',{name:/^StudyNest/}).first().waitFor();
await click('Open saved');await see('Ranked creators');
await p.getByLabel('Find by name, handle or creator ID').fill('121');
await see('Sinchana M');
await p.goto('http://localhost:3001/enterprise/campaigns');await see('StudyNest Campus Launch');await see('Invitation SENT');
}finally{await browser.close();}
})().catch(e=>{console.error(e.message.slice(0,220));process.exitCode=1});
