# 微信导入与学校作息回归
以合成课程/文件/内存 DB 验证；不会读取个人课表或写入实际云。
- 安装 Node 22+ 与 unzip (Linux/WSL)，在仓库根目录运行：
  - `node --experimental-vm-modules verification/weekly-import/regression.cjs`
  - `node verification/weekly-import/school-schedule.cjs`
  - `node verification/weekly-import/cloud-groups.cjs`
- 第二个脚本使用已同步的生成云函数（真实业务路由和模拟 DB）。
- 微信开发工具预览：在 app 目录运行 npm ci 及 npm run build:mp-weixin，
  导入 app/dist/build/mp-weixin。选择学校后，上下节次应随所选方案变化；
  选合成 Word/Excel/JSON，应预览到同一门“试验课”，1、3、5周不被填成1–5周。
- 要真正使用学校作息，前端与相应云函数 api 必须是同一版本。此提交不发布。
- 预设来源、适用校区和查验日期见 app/src/utils/slots.js；原14节表继续作为默认值。
  模板是单一校区/学段的一份作息，不涵盖临时调课、季节变更或教学楼特殊情况。
