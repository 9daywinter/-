/* Run from repository root: node --experimental-vm-modules verification/weekly-import/regression.cjs
 * WeChat UI/FS adapter contract test, NOT a phone test. Only the OS ZIP helper
 * and Wx boundary are substituted; page, request dispatch and parser are real.
 */
const fs = require("node:fs"), vm = require("node:vm"), path = require("node:path");
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const here = __dirname, app = path.resolve(here, "../../app"), samples = path.join(here, "examples");
const sandbox = fs.mkdtempSync(path.join(require("node:os").tmpdir(), "wx-import-test-"));
let pick, errors = [], cloud = [], toasts = [];
const adapter = {
  mkdirSync: fs.mkdirSync, readFileSync: fs.readFileSync,
  rmdirSync: (dir, recursive) => { assert.equal(path.dirname(dir), sandbox); fs.rmSync(dir, { recursive }); },
  readFile({ filePath, encoding, success, fail }) {
    try { assert.ok(filePath); success({ data: fs.readFileSync(filePath, encoding) }); }
    catch (e) { fail({ errMsg: "readFile:fail " + e.message }); }
  },
  unzip({ zipFilePath, targetPath, success, fail }) {
    try {
      assert.ok(zipFilePath); assert.ok(targetPath);
      execFileSync("unzip", ["-qq", zipFilePath, "-d", targetPath], {stdio:"pipe"}); success({});
    } catch (e) { fail({errMsg:"unzip:fail invalid archive"}); }
  },
};
const uni = {
  getStorageSync: () => "", setStorageSync() {},
  showModal: x => errors.push(x), showToast: x => toasts.push(x), navigateBack() {},
  cloud: { async callFunction({ data }) {
    cloud.push(data);
    if (data.path !== "/api/courses/batch") throw Error("原文件或解析不应经过云端");
    return { result: { ok: true, data: {} } };
  }},
};
const wx = { env: { USER_DATA_PATH: sandbox }, getFileSystemManager: () => adapter, chooseMessageFile: opt => { pick = opt; } };
const context = vm.createContext({ wx, uni, console, setTimeout(){} });
const mods = new Map();
function preprocess(src) {
  const kept = [], stack = [true];
  for (const line of src.split("\n")) {
    const start = /^\s*\/\/\s*#(ifdef|ifndef)\s+(\S+)/.exec(line);
    if (start) { stack.push(stack.at(-1) && ((start[2] === "MP-WEIXIN") === (start[1] === "ifdef"))); continue; }
    if (/^\s*\/\/\s*#endif/.test(line)) { stack.pop(); continue; }
    if (stack.at(-1)) kept.push(line);
  }
  return kept.join("\n");
}
function getModule(id) {
  if (!path.extname(id)) id += ".js";
  if (!mods.has(id)) {
    let src = fs.readFileSync(id,"utf8");
    if(id.endsWith(".vue")) src = src.split("<script>")[1].split("</script>")[0];
    mods.set(id, new vm.SourceTextModule(preprocess(src), { identifier: id, context }));
  }
  return mods.get(id);
}
(async () => {
  const entry = getModule(path.join(app, "src/pages/import/import.vue"));
  await entry.link((s, ref) => getModule(path.resolve(path.dirname(ref.identifier),s)));
  await entry.evaluate();
  const page = entry.namespace.default;
  const view = Object.assign(page.data(), page.methods);
  const select = async (file, name = path.basename(file)) => {
    view.mode = "file"; errors = [];
    view.pickFile();
    assert.deepEqual(Array.from(pick.extension), ["docx","xlsx","json"]);
    const first = pick; view.pickFile(); assert.equal(first,pick,"prevent duplicate picks");
    await pick.success({ tempFiles:[{ name, path:file }] });
    assert.equal(view.busy,false);
    assert.deepEqual(fs.readdirSync(sandbox), [], "remove temporary XML");
  };
  for (const name of ["synthetic.docx","synthetic.xlsx","shared-strings.xlsx","synthetic.json"]) {
    const ext = name.split(".").pop();
    await select(path.join(samples, name));
    if (ext === "json") { assert.equal(view.mode, "text"); await view.parseText(); }
    else { assert.equal(view.fileName,name); await view.parseFile(); }
    assert.deepEqual(errors, []); assert.equal(cloud.length,0,"selection and parsing stay local");
    assert.equal(view.rows.length,1);
    const row = view.rows[0];
    assert.deepEqual([row.checked,row.name,row.location,row.teacher,row.day_of_week,row.start_slot,row.end_slot,row.weeksText],
                     [true,"试验课","A101","示例教师",1,1,2,"1,3,5"]);
    await view.saveSelected(); assert.equal(cloud.length,1); assert.deepEqual(Array.from(cloud.pop().body.courses[0].weeks), [1,3,5]);
    console.log("PASS: " + name + " select → parse → preview → mock save (no upload of original)");
  }
  await select(path.join(samples,"synthetic.json"),"not-a-zip.xlsx");
  assert.ok(errors[0].content.includes("unzip")); assert.equal(view.fileName,""); assert.equal(view.rows.length,0);
  console.log("PASS: corrupt Office file clears previous successful preview");
  await select(path.join(samples,"not-present.json"));
  assert.ok(errors[0].content.includes("readFile")); assert.equal(view.pasted,"");
  console.log("PASS: unreadable JSON gives explicit failure");
  await select(path.join(samples,"not-timetable.xlsx")); await view.parseFile();
  assert.ok(errors[0].content.includes("没解析出课程")); assert.equal(view.rows.length,0);
  console.log("PASS: valid workbook with wrong layout is not reported as a successful import");
  view.pickFile(); pick.fail({errMsg:"chooseMessageFile:fail cancel"}); assert.equal(view.busy,false);
  console.log("PASS: cancellation releases picker; no temporary directories left");
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>fs.rmSync(sandbox,{recursive:true,force:true}));
