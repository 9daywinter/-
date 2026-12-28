/* Test actual generated cloud route + group handler, using synthetic local storage.
   node verification/weekly-import/school-schedule.cjs */
const assert=require('node:assert/strict');
const root=require('node:path').resolve(__dirname,'../../app');
const core=require(root+'/cloudfunctions/api/db-core.cjs.js');
const {handleGroupsRoute}=require(root+'/cloudfunctions/api/groups.js');
const route=core.localRequest;
const store={};
core.bindStorage({get:k=>store[k],set:(k,v)=>store[k]=structuredClone(v)});
const base={name:"测试学期",start_monday:"2027-01-04",total_weeks:20};
const course={name:"测试课",teacher:"示例教师",location:"B101",day_of_week:1,start_slot:1,end_slot:2,weeks:[1,2]};
const conflict=(day,s,e)=>route("POST","/api/events/conflict",{start_at:day+" "+s+":00",end_at:day+" "+e+":00",time_status:"exact"});
(async()=>{
 const t0=await route("PUT","/api/terms",base);
 assert.equal(t0.slot_schedule.times.length,14);
 assert.deepEqual(t0.slot_schedule.times[0],["08:00","08:45"]);
 await route("POST","/api/courses",course);
 const old=structuredClone(store.db_courses);
 const t1=await route("PUT","/api/terms",{...base,slot_schedule:{id:"bjut-tz"}});
 assert.equal(t1.slot_schedule.times.length,12);
 assert.deepEqual(t1.slot_schedule.times[0],["08:30","09:15"]);
 assert.deepEqual(old,store.db_courses);
 assert.equal((await conflict("2027-01-04","08:00","08:20")).courses.length,0);
 assert.equal((await conflict("2027-01-04","08:30","08:40")).courses[0].time_text,"08:30-10:05");
 assert.equal((await conflict("2027-06-07","08:30","08:40")).courses.length,0);
 const free=await route("GET","/api/suggestions/free?start=2027-01-04&days=1",{});
 assert.ok(free.days[0].segs.some(([a,b])=>a===605 && b>=660),"free segment begins at 10:05 after new class");
 assert.ok(!free.days[0].segs.some(([a,b])=>a<540&&b>540));
 console.log("PASS: school switch retains course, alters actual conflicts and free time");
 const before=structuredClone(store);
 await assert.rejects(route("PUT","/api/terms",{...base,slot_schedule:{id:"custom",times:[["08:00","08:30"],["08:15","09:00"]]}}));
 await assert.rejects(route("PUT","/api/terms",{...base,slot_schedule:{id:"custom",times:[["08:00","08:30"]]}}));
 await assert.rejects(route("POST","/api/courses/batch",{courses:[course,{...course,start_slot:13,end_slot:13}]}));
 await assert.rejects(route("PUT","/api/courses/"+old[0].id,{end_slot:13}));
 assert.deepEqual(store,before);
 console.log("PASS: invalid schedule/short selection, bad batch/edit leave original storage intact");
 const custom=Array.from({length:16},(_,i)=>{
   const f=(m)=>String(Math.floor(m/60)).padStart(2,'0')+":"+String(m%60).padStart(2,'0');
   return [f(450+i*45),f(490+i*45)];
 });
 await route("PUT","/api/terms",{...base,slot_schedule:{id:"custom",times:custom}});
 const p=await route("POST","/api/courses",{...course,start_slot:15,end_slot:16});
 assert.equal(p.end_slot,16);
 const back=await route("GET","/api/backup");
 const snapshot=JSON.parse(back);
 assert.equal(snapshot.term.slot_schedule.times.length,16);
 await assert.rejects(route("POST","/api/backup",{json:{...snapshot,courses:[null]}}));
 assert.equal((await route("GET","/api/courses")).length,2);
 await route("PUT","/api/terms",{...base,name:"改学期名"});
 assert.equal((await route("GET","/api/terms")).slot_schedule.times.length,16);
 console.log("PASS: custom 16 slots, snapshot and backup integrity");
 const g={members:[{openid:"a"},{openid:"b"}],privacy:{}};
 const ctx={db:{collection:()=>({where:()=>({limit:()=>({get:async()=>({data:[g]})})})})},
  openid:"a",loadUserData:async(id)=>({term:{...base,slot_schedule:{times:id==="a"?[["08:00","08:45"],["08:50","09:35"]]:[["09:00","09:50"],["10:00","10:50"]]}},courses:[course],events:[]}),SLOT_TIMES:core.SLOT_TIMES};
 const check=await handleGroupsRoute("POST","/api/groups/TEST/check",{day:"2027-01-04",start_min:490,end_min:505},ctx);
 assert.deepEqual(check.members.map(m=>m.status),["busy","free"]);
 console.log("PASS: group check uses each member's own school timetable");
})().catch(e=>{console.error(e);process.exitCode=1;});
