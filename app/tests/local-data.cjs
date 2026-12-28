/* node app/tests/local-data.cjs — no npm install, credentials, network or real phone data. */
'use strict';
const { test } = require('node:test');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'),vm=require('node:vm');
const src=path.join(__dirname,'../src');
const read=p=>fs.readFileSync(path.join(src,p),'utf8');
const strip=s=>s.replace(/^import .*;\s*$/gm,'').replace(/^export /gm,'');
const copy=x=>x===undefined?x:JSON.parse(JSON.stringify(x));
function app(){
 const kv=new Map();let writes=0,failsAt=-1;const uni={getStorageSync:k=>copy(kv.get(k)),removeStorageSync:k=>kv.delete(k),setStorageSync:(k,v)=>{if(++writes===failsAt)throw Error('test: write failed');kv.set(k,copy(v))},showToast(){}};
 const ctx=vm.createContext({uni,Date,console});const run=s=>vm.runInContext(s,ctx);
 run(strip(read('utils/slots.js')));run(strip(read('utils/db.js')));
 const db=run('({localRequest,importAll,exportAll,importTimetable})');const q=db.localRequest;
 const api={get:p=>q('GET',p),post:(p,b)=>q('POST',p,b),put:(p,b)=>q('PUT',p,b),del:p=>q('DELETE',p)};ctx.api=api;
 const page=read('pages/index/index.vue').split('<script>')[1].split('</script>')[0].replace(/^import .*;\s*$/gm,'').replace('export default','return ');
 const home=run('(function(){'+page+'})()').methods;
 return {...db,...api,home,kv,failAfter:n=>{failsAt=writes+n}};
}
const term={name:'测试学期',start_monday:'2026-12-28',total_weeks:2};
const c={name:'测试课程',day_of_week:1,start_slot:1,end_slot:1,weeks:[1]};
const e={title:'测试日程',start_at:'2026-12-28 08:15:00',end_at:'2026-12-28 08:30:00'};
const payload=(day)=>({start_at:day+' 08:05:00',end_at:day+' 08:15:00',time_status:'exact'});
const stable=a=>JSON.stringify(Array.from(a.kv).sort());
test('首次空库、周一对齐、课程和日程 CRUD',async()=>{const a=app();await assert.rejects(a.get('/api/terms'));assert.equal((await a.put('/api/terms',{...term,start_monday:'2026-12-29'})).start_monday,term.start_monday);let k=await a.post('/api/courses',c),v=await a.post('/api/events',e);await a.put('/api/courses/'+k.id,{name:'改课名'});await a.put('/api/events/'+v.id,{title:'改日程名'});assert.equal((await a.get('/api/courses'))[0].name,'改课名');assert.equal((await a.get('/api/events'))[0].title,'改日程名');await a.del('/api/courses/'+k.id);await a.del('/api/events/'+v.id);assert.equal((await a.get('/api/courses')).length+(await a.get('/api/events')).length,0)});
test('单次课执行停课后所有周都不再显示；补回某周可以恢复',async()=>{const a=app();await a.put('/api/terms',term);let row=await a.post('/api/courses',c);let view={...a.home,week:1,load(){},applyEvents(){}};await view.skipWeek(row);view.courses=await a.get('/api/courses');for(const week of [1,2]){view.week=week;view.applyRows();assert.equal(view.weekCount,0)};assert.match(view.courses[0].remark,/停课/);await a.put('/api/courses/'+row.id,{weeks:[2]});assert.deepEqual(copy((await a.get('/api/courses'))[0].weeks),[2])});
test('旧版空周次仍代表各周，课表及冲突一致',async()=>{const a=app();await a.put('/api/terms',term);await a.post('/api/courses',{...c,weeks:[]});assert.deepEqual(copy((await a.get('/api/courses'))[0].weeks),[1,2]);assert.equal((await a.post('/api/events/conflict',payload('2027-01-04'))).courses.length,1)});
test('末周允许冲突，学期外前后不碰撞',async()=>{const a=app();await a.put('/api/terms',term);await a.post('/api/courses',{...c,weeks:[2]});for(const [d,n] of [['2026-12-21',0],['2026-12-28',0],['2027-01-04',1],['2027-01-11',0]])assert.equal((await a.post('/api/events/conflict',payload(d))).courses.length,n)});
test('不连续的周次不伪装成连续区间',()=>{const a=app();assert.equal(a.home.courseWeeksText.call({term:{total_weeks:20}},{weeks:[1,3,5]}),'第 1、3、5 周')});
test('合法备份往返保留课程、日程、考试及资料',async()=>{const a=app();await a.put('/api/terms',term);await a.post('/api/courses',c);await a.post('/api/events',e);await a.post('/api/ddls',{title:'考试',kind:'exam',due_at:'2027-01-07 09:00'});await a.put('/api/profile',{nickname:'合成昵称'});const b=app();b.importAll(a.exportAll());assert.equal((await b.get('/api/courses')).length,1);assert.equal((await b.get('/api/events')).length,2);assert.equal((await b.get('/api/ddls')).length,1);assert.equal((await b.get('/api/profile/summary')).profile.nickname,'合成昵称')});
test('坏备份（空项/重复编号/日期/节次/未知版本）均不改库',async()=>{const a=app();await a.put('/api/terms',term);await a.post('/api/courses',c);await a.post('/api/events',e);const snap=a.exportAll(),before=stable(a);for(const mut of [d=>d.courses.push(null),d=>d.courses.push(d.courses[0]),d=>d.events[0].end_at='2027-02-30 14:30',d=>d.courses[0].end_slot=40,d=>d.version=88]){let d=JSON.parse(snap);mut(d);assert.throws(()=>a.importAll(d));assert.equal(stable(a),before)}});
test('第二步写入失败时已写入的学期设置回滚',async()=>{const a=app();await a.put('/api/terms',term);await a.post('/api/courses',c);let d=JSON.parse(a.exportAll());const before=stable(a);d.term.name='备份中的另一学期';a.failAfter(2);assert.throws(()=>a.importAll(d));assert.equal(stable(a),before)});
test('换课表的节次/周次错误不伤旧课，不消耗新编号',async()=>{const a=app();await a.put('/api/terms',term);await a.post('/api/courses',c);const before=stable(a);for(const bad of [{...c,weeks:[3]},{...c,end_slot:100}]){assert.throws(()=>a.importTimetable({app:'pintime',kind:'timetable',courses:[c,bad]}));assert.equal(stable(a),before)}});
test('明确交集周次可裁剪；换课表保留日程与DDL',async()=>{const a=app();await a.put('/api/terms',term);await a.post('/api/events',e);await a.post('/api/ddls',{title:'作业',due_at:'2027-01-25 08:00'});a.importTimetable({app:'pintime',kind:'timetable',courses:[{...c,weeks:[2,3]}]});assert.deepEqual(copy((await a.get('/api/courses'))[0].weeks),[2]);assert.equal((await a.get('/api/events')).length,1);assert.equal((await a.get('/api/ddls')).length,1)});
