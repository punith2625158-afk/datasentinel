'use strict';
const $=id=>document.getElementById(id);
let token='',active=null,pending=null,busy=false;
function node(tag,text,cls){const n=document.createElement(tag);n.textContent=text??'';if(cls)n.className=cls;return n;}
function status(text){$('status').textContent=text;}
async function api(path,method='GET',body){
 const options={method,headers:{Authorization:'Bearer '+token}};
 if(body!==undefined){options.headers['Content-Type']='application/json';options.body=JSON.stringify(body);}
 const r=await fetch('/api'+path,options);
 if(!r.ok){let detail;try{detail=(await r.json()).detail;}catch{}throw new Error(typeof detail==='string'?detail:'Request failed ('+r.status+')');}
 return r.status===204?null:r.json();
}
function sync(){for(const id of ['refresh','create'])$(id).disabled=busy||!token;for(const id of ['next','export'])$(id).disabled=busy||!active;for(const id of ['zero','one'])$(id).disabled=busy||pending===null;}
async function run(fn){if(busy)return;busy=true;sync();try{await fn();status('Ready.');}catch(e){status(e.message);}finally{busy=false;sync();}}
function render(r){
 pending=r.pending_record??null;
 const metrics=$('metrics');metrics.replaceChildren();
 for(const [label,value] of [['Labels acquired',r.used+' / '+r.budget],['Audit pool',r.pool],['Confidence',Math.round(r.confidence*100)+'%']]){const m=node('div','','metric');m.append(node('span',label),node('strong',value));metrics.append(m);}
 $('progress').max=Math.max(1,r.budget);$('progress').value=r.used;
 $('scope').textContent=r.confidence_warning?'Confidence warning: all decisions withheld.':r.scope;
 $('pending').textContent=pending===null?'No pending record.':('Requested record index: '+pending);
 const holder=$('candidates');holder.replaceChildren();
 for(const c of r.candidates){
  const box=node('div','','candidate'),head=node('div','','inline spread');head.append(node('h3','Candidate '+c.candidate),node('span',c.decision,'decision '+c.decision));box.append(head);
  const table=node('table'),thead=node('thead'),tr=node('tr');for(const label of ['Constraint','Lower','Upper','Limit'])tr.append(node('th',label));thead.append(tr);table.append(thead);
  const tb=node('tbody');for(const v of c.constraints){const row=node('tr'),pct=x=>(100*x).toFixed(2)+'%';for(const s of [v.metric.replaceAll('_',' '),pct(v.lower),pct(v.upper),(v.rule==='min'?'≥ ':'≤ ')+pct(v.threshold)])row.append(node('td',s));tb.append(row);}table.append(tb);box.append(table);holder.append(box);
 }
 sync();
}
async function refresh(){const list=await api('/audits');const container=$('sessions');container.replaceChildren();for(const a of list){const b=node('button',a.audit_id.slice(0,10)+' · '+a.used+'/'+a.budget,'secondary session');b.addEventListener('click',()=>run(async()=>{const r=await api('/audits/'+a.audit_id);active=a.audit_id;render(r);}));container.append(b);}if(!list.length)container.append(node('p','No saved audits.'));}
$('connect').addEventListener('submit',e=>{e.preventDefault();run(async()=>{active=null;pending=null;$('metrics').replaceChildren();$('candidates').replaceChildren();$('sessions').replaceChildren();$('scope').textContent='Select an audit.';$('pending').textContent='No record requested.';$('progress').value=0;token=$('token').value;$('token').value='';try{await refresh();}catch(e){token='';throw e;}});});
$('refresh').onclick=()=>run(refresh);
$('create').onclick=()=>run(async()=>{const spec=JSON.parse($('spec').value);const r=await api('/audits','POST',spec);active=r.audit_id;render(r);await refresh();});
$('next').onclick=()=>run(async()=>render(await api('/audits/'+active+'/next','POST')));
for(const [id,label] of [['zero',0],['one',1]])$(id).onclick=()=>run(async()=>{render(await api('/audits/'+active+'/labels','POST',{record_id:pending,label}));await refresh();});
$('export').onclick=()=>run(async()=>{const report=await api('/audits/'+active+'/evidence');const href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=href;a.download='repairlens-evidence-'+active+'.json';a.click();URL.revokeObjectURL(href);});
sync();