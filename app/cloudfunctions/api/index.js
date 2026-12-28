// 云函数 api：小程序线的全部后端。
// 数据模型：collection userData 每用户（OPENID）一个文档，store 字段存整份
// {db_term, db_courses, db_events, db_ddls, db_profile, db_seq} —— 与单机版
// uni storage 的键完全一致，跑的是同一份 db-core 逻辑（sync-cf.mjs 同步生成）。
// 个人规模下全量读写一个 <100KB 的 JSON 文档，性能与一致性都够用。
const cloud = require("wx-server-sdk");
cloud.init({ env: cloud.DYNAMIC_CURRENT_ENV });
const db = cloud.database();
const AdmZip = require("adm-zip");
const COL = "userData";

// db-core.cjs.js 由 scripts/sync-cf.mjs 从 src/utils/db-core.js + slots.js 生成
const { bindStorage, localRequest, SLOT_TIMES } = require("./db-core.cjs");
const { handleGroupsRoute } = require("./groups");

exports.main = async (event) => {
  const { OPENID } = cloud.getWXContext();
  const method = event.method || "GET";
  const path = event.path || "";
  const body = event.body || {};

  // 首次调用时确保集合存在（已存在会抛错，忽略）
  for (const col of [COL, "groups"]) {
    try { await db.createCollection(col); } catch (e) { /* 已存在 */ }
  }

  // 读用户文档 → 内存 KV → 跑路由
  let doc = null;
  try {
    const found = await db.collection(COL).where({ _openid: OPENID }).limit(1).get();
    doc = (found.data && found.data[0]) || null;
  } catch (e) { return { ok: false, error: "读取个人数据失败，未修改任何设置，请重试" }; }
  const store = doc && doc.store ? { ...doc.store } : {};
  bindStorage({
    get: (k) => store[k],
    set: (k, v) => { store[k] = v; },
  });

  // 文件解压：小程序端 FileSystemManager.unzip 有兼容性 bug（真机也报
  // parameter error），云端用 adm-zip 代替。入参 base64，出参 XML 字符串
  if (path === "/api/unzip-file") {
    try {
      const buf = Buffer.from(body.file_base64 || "", "base64");
      if (!buf.length) throw new Error("没收到文件内容");
      const zip = new AdmZip(buf);
      const out = {};
      for (const p of body.paths || []) {
        const entry = zip.getEntry(p);
        if (entry) out[p] = zip.readAsText(entry);
      }
      if (!Object.keys(out).length) throw new Error("zip 里没找到 " + (body.paths || []).join(", "));
      return { ok: true, data: { files: out } };
    } catch (e) {
      return { ok: false, error: e instanceof Error ? e.message : String(e) };
    }
  }

  // 组队（拼时间）：跨用户共享数据，走 groups 集合，不进个人 KV
  if (path.startsWith("/api/groups")) {
    const loadUserData = async (openid) => {
      try {
        const f = await db.collection(COL).where({ _openid: openid }).limit(1).get();
        const st = (f.data && f.data[0] && f.data[0].store) || {};
        return {
          term: st.db_term || null,
          courses: st.db_courses || [],
          events: st.db_events || [],
          ddls: st.db_ddls || [],
        };
      } catch (e) {
        return { term: null, courses: [], events: [], ddls: [] };
      }
    };
    try {
      const out = await handleGroupsRoute(method, path, body, {
        db, openid: OPENID, loadUserData, SLOT_TIMES,
      });
      if (out !== null) {
        // 每次答复都同步：全员同意时幂等写入，撤销定档时移除同批次日程。
        if (/\/api\/groups\/[^/]+\/respond$/.test(path)) {
          await writeSettledToCalendars(db, path.split("/")[3], String(body.batch || ""));
        }
        return { ok: true, data: out };
      }
    } catch (e) {
      return { ok: false, error: e instanceof Error ? e.message : String(e) };
    }
  }

  let ok = true;
  let out;
  try {
    out = await localRequest(method, path, body);
  } catch (e) {
    ok = false;
    out = e instanceof Error ? e.message : String(e);
  }

  if (!ok) return { ok: false, error: out };
  // 写回（整份 store 落库）：失败必须让用户知道，不能显示保存成功。
  try {
    if (doc) {
      await db.collection(COL).doc(doc._id).update({ data: { store, updated_at: Date.now() } });
    } else {
      await db.collection(COL).add({ data: { _openid: OPENID, store, updated_at: Date.now() } });
    }
  } catch (e) { return { ok: false, error: "保存失败，请重试" }; }

  return ok ? { ok: true, data: out } : { ok: false, error: out };
};

// 按稳定批次标识同步日程；撤销只移除本批次生成的事件，不会删除同名手工日程。
async function writeSettledToCalendars(db, code, batchKey) {
  const g = await db.collection("groups").where({ code }).limit(1).get();
  const gdoc = g.data && g.data[0];
  const b = gdoc && gdoc.settle && gdoc.settle.batches && gdoc.settle.batches[batchKey];
  if (!b) return;
  const asTime = (min) => {
    const [y,m,d] = b.day.split("-").map(Number);
    const day = new Date(y,m-1,d);
    if (min === 1440) { day.setDate(day.getDate()+1); min = 0; }
    const p = (n)=>String(n).padStart(2,"0");
    return `${day.getFullYear()}-${p(day.getMonth()+1)}-${p(day.getDate())} ${p(Math.floor(min/60))}:${p(min%60)}:00`;
  };
  const startAt = asTime(b.start_min), endAt = asTime(b.end_min);
  const col = db.collection(COL);
  for (const openid of b.members || []) {
    const f = await col.where({ _openid: openid }).limit(1).get();
    const ud = f.data && f.data[0];
    const store = { ...(ud && ud.store || {}) };
    const events = (store.db_events || []).slice();
    const linked = events.filter((e)=>e.group_batch === batchKey);
    // 老版本无批次ID；仅当一个未标记旧事件精确吻合且同组无其他完全相同批次时迁移。
    const identicalBatch = Object.entries(gdoc.settle.batches).some(([key,x]) => key !== batchKey && x.title===b.title && x.day===b.day && x.start_min===b.start_min && x.end_min===b.end_min);
    const legacyEnd = b.end_min === 1440 ? b.day + " 23:59:00" : endAt;
    const legacy = b.written && !identicalBatch && !linked.length ? events.filter((e)=>!e.group_batch && e.type==="group" && e.source==="group" && e.note==="拼时间定档" && e.title===b.title && e.start_at===startAt && e.end_at===legacyEnd) : [];
    const old = linked[0] || (legacy.length===1 ? legacy[0] : null);
    if (!b.settled) {
      if (!old) continue;
      store.db_events = events.filter((e)=>e.group_batch !== batchKey && e.id !== old.id);
    } else {
      const seq = old ? old.id : (store.db_seq || 0) + 1;
      const event = { id:seq,title:b.title,note:"拼时间定档",location:"",icon:"👥",color_idx:0,time_status:"exact",type:"group",source:"group",status:"ok",
        start_at:startAt,end_at:endAt,series_id:null,group_batch:batchKey };
      store.db_events = events.filter((e)=>e.group_batch!==batchKey && (!old || e.id!==old.id)).concat(event);
      if (!old) store.db_seq = seq;
    }
    if (ud) await col.doc(ud._id).update({data:{store,updated_at:Date.now()}});
    else if (b.settled) await col.add({data:{_openid:openid,store,updated_at:Date.now()}});
  }
  // 成功才更新标记；失败由调用方报告并可重试，已有批次事件不会重复产生。
  gdoc.settle.batches[batchKey].written = !!b.settled;
  await db.collection("groups").doc(gdoc._id).update({ data: { settle: gdoc.settle } });
}
