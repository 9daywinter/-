// uses only disposable, in-memory documents; no real WeChat account or network
const fs=require('fs'), path=require('path'), vm=require('vm'), assert=require('assert/strict');
const root=process.argv[2] || path.resolve(__dirname,"../.."),base=path.join(root,'app/cloudfunctions/api'),core=require(path.join(base,'db-core.cjs.js'));let who='A';const cp=structuredClone;
const tables={userData:[],groups:[]};let failNextWrite=false;
const db={createCollection:async()=>{},collection:name=>{let r=tables[name];return{where:q=>{const key=Object.keys(q)[0];const get=async()=>({data:cp(r.filter(d=>key==='members.openid'?d.members.some(m=>m.openid===q[key]):d[key]===q[key]))});return{limit:()=>({get}),get}},add:async({data})=>{if(failNextWrite)throw Error('simulated write failure');const row=cp(data);row._id=name+'-'+(r.length+1);r.push(row);return {_id:row._id}},doc:id=>({update:async({data})=>{if(failNextWrite)throw Error('simulated write failure');Object.assign(r.find(x=>x._id===id),cp(data));}})}}};
const cloud={init(){},DYNAMIC_CURRENT_ENV:'fake',getWXContext:()=>({OPENID:who}),database:()=>db};const moduleWrapper={exports:{}};const req=x=>x==='wx-server-sdk'?cloud:x==='adm-zip'?class{}:require(path.resolve(base,x));vm.runInNewContext(fs.readFileSync(path.join(base,'index.js'),'utf8'),{module:moduleWrapper,exports:moduleWrapper.exports,require:req,Date,Buffer});const run=(u,method,path,body)=>{who=u;return moduleWrapper.exports.main({method,path,body})};const raw=async(...a)=>{const res=await run(...a);if(!res.ok)throw new Error(res.error);return res.data};const out=(name,ok,detail)=>{console.log(JSON.stringify({test:name,passed:!!ok,actual:detail}));if(!ok)process.exitCode=1;};
(async()=>{const date='2027-01-04';const term={name:'Test term',start_monday:date,total_weeks:18};
for(let u of ['A','B'])await raw(u,'PUT','/api/terms',{...term});await raw('B','POST','/api/events',{title:'合成日程',start_at:date+' 09:00:00',end_at:date+' 10:00:00'});const g=await raw('A','POST','/api/groups',{name:'测试组',nickname:'甲'});const joined=await raw('B','POST','/api/groups/join',{code:g.code,nickname:'乙'});out('两名合成成员正常建组和入组',joined.members.length===2,joined.members.length);
const gp='/api/groups/'+g.code;let r=await raw('A','POST',gp+'/check',{day:date,start_min:550,end_min:560});out('普通成员查询忙闲不展示未共享日程细节',r.members.some(m=>m.nickname==='乙'&&m.status==='busy'&&m.details.length===0),r.members);
const b=await raw('A','POST',gp+'/settle',{title:'合成小组会',day:date,start_min:840,end_min:900});const pending=await raw('B','GET',gp+'/pending');out('待确认定档',pending.pending.length===1,pending.pending.length);
let x=await raw('B','POST',gp+'/respond',{batch:b.batch,ok:true});let c=await raw('A','GET','/api/events');out('全员确认后写入个人日程',x.settled&&c.some(e=>e.title==='合成小组会'),c.filter(e=>e.type==='group').length);
x=await raw('B','POST',gp+'/respond',{batch:b.batch,ok:false});c=await raw('A','GET','/api/events');out('撤销已确认定档后个人占用应同步解除',!x.settled&&!c.some(e=>e.type==='group'&&e.status==='ok'),{settled:x.settled,activeEvents:c.filter(e=>e.type==='group'&&e.status==='ok').length});
await raw('B','POST',gp+'/respond',{batch:b.batch,ok:true});
await raw('B','POST',gp+'/respond',{batch:b.batch,ok:true});
c=await raw('A','GET','/api/events');
out('重新确认和重复确认只生成一条关联日程',c.filter(e=>e.group_batch===b.batch).length===1,c.filter(e=>e.group_batch===b.batch).length);
failNextWrite=true;let ex=await run('A','POST','/api/events',{title:'临时写入失败',start_at:date+' 15:00:00',end_at:date+' 16:00:00'});out('保存失败不能报成功',ex.ok===false,{reportedOk:ex.ok});failNextWrite=false;
if(!process.argv[3] || process.argv[3]==='new'){
  const personal=async (u,method,p,b)=>await raw(u,method,p,b);const slot=id=>({id});
  const school1=await personal('A','PUT','/api/terms',{...term,slot_schedule:slot('bjut-ple')});
  const school2=await personal('B','PUT','/api/terms',{...term,slot_schedule:slot('bjut-tz')});out('两个成员可分别选平乐园和通州',school1.slot_schedule.times[0][0]==='08:00'&&school2.slot_schedule.times[0][0]==='08:30',[school1.slot_schedule.times[0],school2.slot_schedule.times[0]]);
  for (const u of ['A','B']) await personal(u,'POST','/api/courses',{name:'课',start_slot:1,end_slot:1,day_of_week:1,weeks:[1]});
  const byDay=await personal('A','POST',gp+'/check',{day:date,start_min:490,end_min:500});out('组队同一节但不同校区按每人时间计算',byDay.members.find(m=>m.nickname==='甲').status==='busy'&&byDay.members.find(m=>m.nickname==='乙').status==='free',byDay.members);
  const nowB=await personal('B','GET','/api/backup');const dateRange=await personal('B','POST','/api/events/conflict',{start_at:date+' 08:03:00',end_at:date+' 08:18:00',time_status:'exact'});out('通州尚未上课不报冲突',!dateRange.courses.length,dateRange.courses.length);
  await personal('B','PUT','/api/terms',{...term,slot_schedule:{id:'custom',times:[['10:00','10:40'],['10:50','11:30']]}});await personal('B','POST','/api/backup',{json:nowB});const restored=await personal('B','GET','/api/terms');out('恢复完整备份会还原学校作息',restored.slot_schedule.id==='bjut-tz',restored.slot_schedule.id);
 }
})().catch(e=>{console.error(e);process.exit(1)});
