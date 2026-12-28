<template>
  <view class="page">
    <view class="card">
      <view class="row">
        <text class="label">学期名</text>
        <input v-model="form.name" placeholder="本学期" />
      </view>
      <view class="row">
        <text class="label">第一周周一</text>
        <picker mode="date" :value="form.start_monday" @change="(e) => (form.start_monday = e.detail.value)">
          <view class="val">{{ form.start_monday }} ▾</view>
        </picker>
      </view>
      <view class="row">
        <text class="label">总周数</text>
        <picker :range="weekRange" :value="form.total_weeks - weekRange[0]" @change="(e) => (form.total_weeks = weekRange[0] + Number(e.detail.value))">
          <view class="val">{{ form.total_weeks }} 周 ▾</view>
        </picker>
      </view>
      <view class="tip">
        教学周从这个周一开始数：当天自动算出“现在是第几周”，单双周课程据此显隐。
      </view>
    </view>

    <view class="card schedule-card">
      <view class="card-title">学校上课时间</view>
      <text class="section-note">从官方预设选取，或根据实际课表自定义</text>
      <view class="row school-picker-row">
        <picker :range="choiceLabels" :value="choiceIndex" @change="chooseSchedule">
          <view class="val">{{ scheduleLabel }} ▾</view>
        </picker>
      </view>
      <view class="source-line">{{ sourceTitle }}<text v-if="sourceUrl" class="copy" @click="copySource">复制官方来源</text></view>
      <view class="notice-line">切换作息会重新计算本学期课程的钟点时间，不修改课程节次、名称或周次。请核对校区、学期与官方课表。</view>
      <view class="period-head"><text>节次</text><text>{{ times.length }} 节 · 起止时间</text></view>
      <view v-for="(pair,i) in times" :key="i" class="row period-row">
        <text class="label">第 {{ i+1 }} 节</text>
        <template v-if="isCustom">
          <picker mode="time" :value="pair[0]" @change="setTime(i,0,$event)"><view class="val">{{ pair[0] }}</view></picker>
          <text class="sep">至</text>
          <picker mode="time" :value="pair[1]" @change="setTime(i,1,$event)"><view class="val">{{ pair[1] }}</view></picker>
        </template>
        <text v-else class="time-range">{{ pair[0] }} — {{ pair[1] }}</text>
      </view>
      <view v-if="isCustom" class="row">
        <button class="mini" :disabled="times.length >= maxSlots" @click="addPeriod">＋ 添加一节</button>
        <button class="mini" :disabled="times.length <= 1" @click="removePeriod">－ 删除末节</button>
      </view>
    </view>
    <button class="save" :disabled="!ready || busy" @click="save">保存</button>
  </view>
</template>

<script>
import { api } from "../../utils/api";
import { SCHOOL_SCHEDULES, MAX_CUSTOM_SLOTS, makeSchoolSchedule, schoolScheduleFor, validateSlotTimes } from "../../utils/slots";

function todayStr() {
  const d = new Date();
  const p = (n) => (n < 10 ? "0" + n : n);
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export default {
  data() {
    return {
      form: { name: "本学期", start_monday: todayStr(), total_weeks: 20 },
      choiceLabels: [...SCHOOL_SCHEDULES.map((p) => p.label), "自定义作息"],
      choiceIndex: 0,
      originalSchedule: makeSchoolSchedule("default"),
      selected: makeSchoolSchedule("default"),
      times: makeSchoolSchedule("default").times,
      maxSlots: MAX_CUSTOM_SLOTS,
      ready: false, busy: false, hasTerm: false,
      weekRange: [16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26],
    };
  },
  computed: {
    isCustom() { return this.selected.id === "custom"; },
    scheduleLabel() { return this.selected.label; },
    sourceTitle() { return this.selected.source_title || "按你的学校实际节次自行录入"; },
    sourceUrl() { return this.selected.source_url || ""; },
  },
  async onLoad() {
    try {
      const t = await api.get("/api/terms");
      this.form = { name: t.name, start_monday: t.start_monday, total_weeks: t.total_weeks };
      this.hasTerm = true;
      this.originalSchedule = schoolScheduleFor(t);
      this.selected = { ...this.originalSchedule };
      this.times = this.originalSchedule.times.map((p) => p.slice());
      const i = SCHOOL_SCHEDULES.findIndex((p) => p.id === this.selected.id);
      this.choiceIndex = i < 0 ? SCHOOL_SCHEDULES.length : i;
    } catch (e) {
      if (!/未设置学期/.test(e.message || "")) {
        uni.showModal({ title: "读取设置失败", content: "请返回重试，避免覆盖已有学期。", showCancel: false });
        return;
      }
    }
    this.ready = true;
  },
  methods: {
    chooseSchedule(e) {
      this.choiceIndex = Number(e.detail.value);
      const p = SCHOOL_SCHEDULES[this.choiceIndex];
      this.selected = p ? makeSchoolSchedule(p.id) : makeSchoolSchedule("custom", this.times);
      this.times = this.selected.times.map((x) => x.slice());
    },
    setTime(i,j,e) {
      this.times[i][j] = e.detail.value;
    },
    addPeriod() {
      if (this.times.length >= this.maxSlots) return;
      const last = this.times[this.times.length-1][1];
      const [h,m]=last.split(":").map(Number);
      const start=h*60+m+5, end=start+45;
      if (end >= 1440) { uni.showToast({title:"已接近午夜，请先调整上一节",icon:"none"}); return; }
      const fmt=(n)=>String(Math.floor(n/60)).padStart(2,"0")+":"+String(n%60).padStart(2,"0");
      this.times.push([fmt(start),fmt(end)]);
    },
    removePeriod() {
      if (this.times.length > 1) this.times.pop();
    },
    copySource() { uni.setClipboardData({data:this.sourceUrl}); },
    async save() {
      if (!this.ready || this.busy) return;
      this.busy = true;
      try {
        // 仅发送变更，保留已选作息快照，不因软件更新而重载同名模板。
        const schedule = { id: this.selected.id, times: validateSlotTimes(this.times) };
        const changed = schedule.id !== this.originalSchedule.id || JSON.stringify(schedule.times) !== JSON.stringify(this.originalSchedule.times);
        if (this.hasTerm && changed) {
          const yes = await new Promise((resolve) => uni.showModal({
            title: "确认切换作息？", content: "原课程与日程保留，课程钟点时间按新表重新计算。节次超出的课程会阻止保存。",
            success: (r)=>resolve(r.confirm), fail:()=>resolve(false),
          }));
          if (!yes) return;
        }
        const term = await api.put("/api/terms", { ...this.form, ...((changed || !this.hasTerm) ? { slot_schedule: schedule } : {}) });
        uni.showToast({ title: `已是第 ${term.current_week} 教学周`, icon: "none" });
        setTimeout(() => uni.navigateBack(), 600);
      } catch (e) {
        uni.showModal({ title:"保存失败", content:e.message, showCancel:false });
      } finally { this.busy = false; }
    },
  },
};
</script>

<style scoped>
.schedule-card { margin-top:24rpx; }
.period-row .label { width:145rpx; }
.sep { margin:0 16rpx; }
.period-row { font-size:26rpx; }
.page {
  padding: 24rpx;
  max-width: 950px; /* 电脑端居中限宽 */
  margin: 0 auto;
  box-sizing: border-box;
}
.card {
  background: #fff;
  border-radius: 16rpx;
  padding: 12rpx 24rpx;
}
.row {
  display: flex;
  align-items: center;
  padding: 24rpx 0;
  border-bottom: 1rpx solid #e8ebe5;
}
.label {
  width: 180rpx;
  color: #53645f;
  font-size: 28rpx;
  flex-shrink: 0;
}
.row input {
  flex: 1;
  font-size: 28rpx;
  min-width: 0;
}
.val {
  flex: 1;
  background: #f6f5f1;
  border-radius: 10rpx;
  padding: 14rpx 18rpx;
  font-size: 26rpx;
}
/* 日期 picker 原生输入框遮盖修复：文字自绘 + 透明点击层（同 add 页） */
.pick-wrap { position: relative; display: flex; align-items: center; justify-content: space-between; }
.pick-wrap .caret { color: #76877f; margin-left: 8rpx; }
.cover { position: absolute; top: 0; left: 0; right: 0; bottom: 0; opacity: 0; }
.tip {
  padding: 20rpx 0;
  font-size: 22rpx;
  color: #687c72;
}
.card-title {
  padding-top: 24rpx;
  font-size: 30rpx;
  font-weight: 600;
}
.code {
  flex: 1;
  font-size: 28rpx;
  color: #225b57;
  word-break: break-all;
}
.copy {
  color: #225b57;
  font-size: 24rpx;
  padding: 6rpx 16rpx;
  background: #e7eeea;
  border-radius: 999rpx;
  flex-shrink: 0;
}
.mini {
  flex-shrink: 0;
  margin: 0 0 0 12rpx;
  padding: 0 24rpx;
  height: 60rpx;
  line-height: 60rpx;
  font-size: 24rpx;
  color: #fff;
  background: #225b57;
  border-radius: 10rpx;
}
.mini::after {
  border: none;
}
.save {
  margin-top: 60rpx;
  background: #225b57;
  color: #fff;
  font-size: 31rpx;
  border-radius: 14rpx;
  height: 88rpx;
  line-height: 88rpx; /* 行高=按钮高，兜底垂直居中 */
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
}
.save::after {
  border: none;
}

.page { padding:24rpx 24rpx 150rpx; }
.card { border:1rpx solid #dce5dd; border-radius:20rpx; padding:8rpx 24rpx; }
.schedule-card { margin-top:22rpx; }
.card-title { font-size:33rpx; font-weight:700; color:#1f2926; padding-top:22rpx; }
.section-note { display:block; color:#53645f; font-size:23rpx; margin-top:5rpx; }
.school-picker-row { padding:20rpx 0 12rpx; }
.school-picker-row picker { flex:1; min-width:0; }
.school-picker-row .val { background:#e7eeea; color:#225b57; border:1rpx solid #c5d8ce; padding:20rpx 18rpx; font-size:27rpx; font-weight:600; white-space:normal; overflow-wrap:break-word; }
.source-line { display:flex; align-items:center; flex-wrap:wrap; gap:8rpx; font-size:22rpx; color:#53645f; padding:8rpx 0; }
.copy { border-radius:10rpx; padding:8rpx 10rpx; color:#225b57; background:#e7eeea; }
.notice-line { margin:10rpx 0 16rpx; border-left:4rpx solid #9b5e31; padding:12rpx 16rpx; background:#f4eee5; color:#6e5038; font-size:22rpx; line-height:1.55; border-radius:7rpx; }
.period-head { display:flex; justify-content:space-between; font-size:22rpx; color:#53645f; padding:10rpx 0; border-bottom:1rpx solid #dce5dd; }
.period-row { justify-content:space-between; min-height:70rpx; box-sizing:border-box; padding:14rpx 0; }
.period-row .label { color:#53645f; }
.time-range { font-size:28rpx; font-weight:600; color:#1f2926; font-variant-numeric:tabular-nums; }
.save { position:fixed; bottom:calc(20rpx + env(safe-area-inset-bottom)); left:24rpx; right:24rpx; width:auto; max-width:950px; margin:auto; z-index:4; box-shadow:0 8rpx 24rpx rgba(31,41,38,.12); }
</style>
