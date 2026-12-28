<template>
  <view class="page" :class="{ narrow: !isWide, wide: isWide }">
    <!-- 无学期引导 -->
    <view v-if="!term" class="empty">
      <view class="empty-visual"><text>无闲</text><text class="empty-visual-sub">每一天，都有自己的刻度</text></view>
      <text class="empty-title">还没设置学期</text>
      <text class="empty-sub">先告诉 App 这学期什么时候开学，才能推算教学周</text>
      <button class="btn-primary" @click="goTerm">设置学期</button>
    </view>

    <block v-else>
      <!-- 周切换 -->
      <view class="week-bar">
        <view class="wk-btn" @click="shiftWeek(-1)">‹ 上一周</view>
        <view class="wk-cur" @click="goTerm">
          <view class="week-kicker">第 {{ week }} / {{ term.total_weeks }} 教学周 <text v-if="week === term.current_week" class="wk-now">本周</text></view>
          <text class="week-span">{{ weekSpan }}</text>
          <text class="school-name">{{ term.slot_schedule ? term.slot_schedule.label : "原默认作息" }} ▾</text>
        </view>
        <view class="wk-btn" @click="shiftWeek(1)">下一周 ›</view>
      </view>

      <!-- 工具入口 -->
      <view class="tool-bar">
        <view class="tool-btn tool-primary" @click="go('/pages/add/add')"><text class="tool-glyph">＋</text><text>添加日程</text></view>
        <view class="tool-btn" @click="go('/pages/voice/voice')"><text class="tool-glyph">≋</text><text>速记</text></view>
        <view class="tool-btn" @click="go('/pages/ddl/ddl')"><text class="tool-glyph">◷</text><text>DDL<template v-if="ddlOpenCount > 0"> {{ ddlOpenCount }}</template></text></view>
        <view class="tool-btn" @click="go('/pages/profile/profile')"><text class="tool-glyph">◎</text><text>主页</text></view>
      </view>

      <!-- FR-51 今日概览：打开即看今天的课 + 临近 DDL + 建议数，单屏 -->
      <view v-if="hasToday" class="today-card">
        <view class="today-head" @click="go('/pages/ddl/ddl')">
          <text>今日 · {{ todayText }}</text>
          <text class="today-stat">{{ todayView.courses.length }} 门课<template v-if="todayView.ddls.length"> · ⏰ {{ todayView.ddls.length }} 个 DDL</template></text>
        </view>
        <view v-for="c in todayView.courses.slice(0, 3)" :key="'c' + c.id" class="today-row" @click="onCourse(c)">
          <text class="today-time">{{ courseTimeText(c) }}</text>
          <text class="today-name">{{ c.name }}<text v-if="c.location" class="today-loc"> 📍{{ c.location }}</text></text>
        </view>
        <view v-for="d in todayView.ddls" :key="'d' + d.id" class="today-row ddl" @click="go('/pages/ddl/ddl')">
          <text class="today-time">⏰ {{ String(d.due_at).slice(11, 16) }}</text>
          <text class="today-name">{{ d.title }}</text>
          <text class="today-tag" :class="d.tier">{{ d.remain_text }}</text>
        </view>
      </view>

      <!-- 时间冲突入口：可视化小课表里点哪块删/改哪边 -->
      <view v-if="conflicts.length" class="conflict-card" @click="openConflicts">
        <text class="conflict-head">⚠️ 发现 {{ conflicts.length }} 处时间冲突</text>
        <text class="conflict-go">点这里处理 ›</text>
      </view>

      <!-- 课表头部：星期行（当天有 DDL 的列挂红色小药丸，区别于课/日程块） -->
      <view class="grid-caption"><text class="grid-title">一周安排</text><text class="grid-note">{{ weekCount }} 门课程 · 点按查看详情</text></view>
      <view class="grid-head">
        <view class="col-label axis-heading"><text>节次</text><text>时间</text></view>
        <view class="col-day" :class="{ 'day-today': weekDates[d-1] === todayKey }" v-for="d in 7" :key="d">
          <text class="day-name">{{ DAY_NAMES[d - 1] }}</text>
          <text class="day-date">{{ weekDates[d-1] ? Number(weekDates[d-1].slice(8,10)) : '' }}</text>
          <view v-if="ddlChips(d).length" class="ddl-chips" @click="go('/pages/ddl/ddl')">
            <view v-for="(c, i) in ddlChips(d)" :key="i" class="ddl-chip" :class="c.tier">
              {{ c.kind === "exam" ? "📝" : "⏰" }}{{ shortTitle(c.title) }}
            </view>
            <view v-if="ddlMore(d) > 0" class="ddl-chip more">+{{ ddlMore(d) }}</view>
          </view>
        </view>
      </view>

      <!-- 课表网格：节次列 + 7 天。课前/课后的留白区不再强调"无课"，
           时刻直接标在节次列（对齐整时线），不占额外宽度 -->
      <view class="grid-body">
        <view class="col-labels">
          <view v-if="padTopMin > 0" class="pad-cell" :style="{ height: (padTopMin * rowH / 60) + 'rpx' }"></view>
          <view
            v-for="l in hourLines"
            :key="'pt' + l.h"
            class="pad-time"
            :style="{ top: l.y + 'rpx' }"
          >{{ l.h }}:00</view>
          <view
            v-for="s in SLOT_COUNT"
            :key="s"
            class="slot-label"
            :style="[
              gapSpacerH(s) > 0 ? { marginBottom: gapSpacerH(s) + 'rpx' } : {},
              s > 1 && gapSpacerH(s - 1) > 0 ? { borderTop: '1rpx solid #e3e7ef' } : {},
            ]"
          >
            <view class="slot-no"><text class="period-num">{{ s }}</text><view class="slot-times"><text class="slot-time">{{ SLOT_TIMES[s - 1][0] }}</text><text class="slot-time">{{ SLOT_TIMES[s - 1][1] }}</text></view></view>
          </view>
        </view>
        <view class="days">
          <view class="grid-lines">
            <view
              v-for="l in hourLines"
              :key="'gl' + l.h"
              class="grid-line"
              :class="{ strong: l.strong }"
              :style="{ top: l.y + 'rpx' }"
            ></view>
          </view>
          <!-- 现在时刻线：线沉底不压字，时间胶囊独立浮在左端（每 30 秒走一格） -->
          <view v-if="nowLineY !== null" class="now-line" :style="{ top: nowLineY + 'rpx' }"></view>
          <text v-if="nowLineY !== null" class="now-tag" :style="{ top: nowLineY + 'rpx' }">{{ nowText }}</text>
          <view v-for="d in 7" :key="d" class="day-col">
            <view v-if="padTopMin > 0" class="slot-cell pad-cell-day" :style="{ height: (padTopMin * rowH / 60) + 'rpx' }"></view>
            <view
              v-for="s in SLOT_COUNT"
              :key="s"
              class="slot-cell"
              :style="[
                gapSpacerH(s) > 0 ? { marginBottom: gapSpacerH(s) + 'rpx' } : {},
                s > 1 && gapSpacerH(s - 1) > 0 ? { borderTop: '1rpx solid #e3e7ef' } : {},
              ]"
            ></view>
            <view v-if="padBottomMin > 0" class="slot-cell pad-cell-day" :style="{ height: (padBottomMin * rowH / 60 + gapTotal()) + 'rpx', borderBottom: 'none' }"></view>
            <view
              v-for="c in rows[d]"
              :key="c.id"
              class="course"
              :style="courseStyle(c)"
              @click="onCourse(c)"
            >
              <text class="course-name" :style="{ color: courseColor(c.name)[1] }">{{ c.name }}</text>
              <text class="course-loc" v-if="c.location">{{ c.location }}</text>
              <text class="course-teacher" v-if="c.teacher">{{ c.teacher }}</text>
            </view>
            <view
              v-for="ev in eventRows[d]"
              :key="'e' + ev.id"
              class="ev-block"
              :style="[eventStyle(ev), evTone(ev)]"
              @click="openEventSheet(ev)"
            >
              <text class="ev-title" :style="{ color: evTone(ev).tt, fontSize: evFont(ev).title + 'rpx' }">{{ isWide ? (ev.icon || defaultIcon) + " " : "" }}{{ ev.title }}</text>
              <text v-if="isWide" class="ev-time" :style="{ color: evTone(ev).tt, fontSize: evFont(ev).sub + 'rpx' }">{{ evRangeText(ev) }}</text>
              <view v-else-if="evGeom(ev).h >= 78" class="ev-compact-time" :style="{ color: evTone(ev).tt }">
                <text>{{ ev.time_status === "todo" ? "待定" : String(ev.start_at).slice(11,16) }}</text>
                <text v-if="evGeom(ev).h >= 115 && ev.time_status !== 'todo' && ev.time_status !== 'start_only'">{{ String(ev.end_at).slice(11,16) }}</text>
              </view>
              <text class="ev-note" v-if="ev.note && evFont(ev).showNote" :style="{ color: evTone(ev).tt, fontSize: evFont(ev).note + 'rpx' }">{{ ev.note }}</text>
            </view>
          </view>
        </view>
      </view>
    </block>

    <!-- 课程详情：点框外直接退出（无关闭按钮），管理收进右上角 ⋯，以后好加项 -->
    <view v-if="showCourse && courseDetail" class="sheet-mask" @click="closeCourse">
      <view class="sheet center-sheet" @click.stop>
        <view class="course-sheet-head">
          <view class="course-sheet-title">
            <view class="course-dot" :style="{ background: courseColor(courseDetail.name)[0] }"></view>
            <text class="course-sheet-name">{{ courseDetail.name }}</text>
          </view>
          <text class="course-menu" @click="courseMenu">⋯</text>
        </view>
        <view class="course-sheet-body">
          <view class="course-row" v-if="courseDetail.teacher">
            <text class="cr-label">教师</text><text class="cr-val">👤 {{ courseDetail.teacher }}</text>
          </view>
          <view class="course-row">
            <text class="cr-label">地点</text><text class="cr-val">📍 {{ courseDetail.location || "地点未知" }}</text>
          </view>
          <view class="course-row">
            <text class="cr-label">时间</text><text class="cr-val">🕐 {{ courseSlotText(courseDetail) }}</text>
          </view>
          <view class="course-row">
            <text class="cr-label">周次</text><text class="cr-val">📅 {{ courseWeeksText(courseDetail) }}</text>
          </view>
          <view class="course-row" v-if="courseDetail.remark">
            <text class="cr-label">备注</text><text class="cr-val">📝 {{ courseDetail.remark }}</text>
          </view>
        </view>
        <view class="course-sheet-tip">点框外退出 · 右上角 ⋯ 管理</view>
      </view>
    </view>

    <!-- 加课弹层 -->
    <view v-if="showAdd" class="sheet-mask" @click="showAdd = false">
      <view class="sheet" @click.stop>
        <view class="sheet-title">{{ addTitle || "添加课程" }}</view>
        <view class="form-row">
          <text class="label">课程名</text>
          <input v-model="form.name" placeholder="如 高等数学" />
        </view>
        <view class="form-row">
          <text class="label">教师</text>
          <input v-model="form.teacher" placeholder="可选" />
        </view>
        <view class="form-row">
          <text class="label">地点</text>
          <input v-model="form.location" placeholder="如 教三-301" />
        </view>
        <view class="form-row">
          <text class="label">周几</text>
          <picker :range="dayRange" :value="form.day_of_week - 1" @change="(e) => (form.day_of_week = Number(e.detail.value) + 1)">
            <view class="picker-val">{{ dayRange[form.day_of_week - 1] }} ▾</view>
          </picker>
        </view>
        <view class="form-row">
          <text class="label">节次</text>
          <picker :range="slotRange" :value="form.start_slot - 1" @change="(e) => (form.start_slot = Number(e.detail.value) + 1)">
            <view class="picker-val">{{ slotRange[form.start_slot - 1] }}</view>
          </picker>
          <text class="label">至</text>
          <picker :range="slotRange" :value="form.end_slot - 1" @change="(e) => (form.end_slot = Number(e.detail.value) + 1)">
            <view class="picker-val">{{ slotRange[form.end_slot - 1] }} ▾</view>
          </picker>
        </view>
        <view class="form-row" v-if="courseFormMode === 'move'">
          <text class="label">原周次</text>
          <input v-model="form.fromWeekText" placeholder="如 10" />
          <text class="to-label">→</text>
          <text class="label">调到</text>
          <input v-model="form.weeksText" placeholder="如 12 或 12,13" />
        </view>
        <view class="form-row" v-else>
          <text class="label">周次</text>
          <input v-model="form.weeksText" :placeholder="weeksPlaceholder" />
        </view>
        <view class="hint-row">{{ courseFormMode === "move" ? "原周次从这门课里移除，新周次生成调课记录（时间地点可改）" : "单双周写 1,3,5，区间写 14-16，留空 = 每周都上" }}</view>
        <view class="sheet-btns">
          <button class="btn-plain" @click="showAdd = false">取消</button>
          <button class="btn-primary" @click="saveCourse">保存</button>
        </view>
      </view>
    </view>

    <!-- 日程详情：与课程详情同款居中框，点框外退出（改/删在各自页面） -->
    <view v-if="showEvSheet" class="sheet-mask" @click="showEvSheet = false">
      <view class="sheet center-sheet" @click.stop>
        <view class="course-sheet-head">
          <view class="course-sheet-title">
            <text class="course-sheet-name">{{ evFromExam ? "📝" : (evDraft.icon || defaultIcon) }} {{ evDraft.title }}</text>
          </view>
        </view>
        <view class="detail-row"><text class="d-label">时间</text><text class="d-val">{{ evDetailTime }}</text></view>
        <view v-if="evFromExam || evFromDdl" class="detail-row">
          <text class="d-label">{{ evFromExam ? "类型" : "来源" }}</text>
          <text class="d-val">{{ evFromExam ? "📝 考试" : "📌 DDL 安排" }}</text>
        </view>
        <view v-else class="detail-row"><text class="d-label">状态</text><text class="d-val">{{ evStatusLabel }}</text></view>
        <view v-if="evDraft.loc" class="detail-row"><text class="d-label">地点</text><text class="d-val">{{ evDraft.loc }}</text></view>
        <view v-if="evDraft.note" class="detail-row"><text class="d-label">备注</text><text class="d-val">{{ evDraft.note }}</text></view>
        <view v-if="evSeriesN > 1 && !evFromExam && !evFromDdl" class="detail-row"><text class="d-label">重复</text><text class="d-val">🔁 共 {{ evSeriesN }} 条</text></view>
        <view class="course-sheet-tip">点框外退出</view>
      </view>
    </view>

    <!-- 冲突处理：迷你时间表可视化，点色块选边，再改/删 -->
    <view v-if="showConflicts" class="sheet-mask conflict-mask" @click="showConflicts = false">
      <view class="sheet conflict-sheet" @click.stop>
        <view class="sheet-title">⚠️ 时间冲突（{{ conflicts.length }}）· 点色块选要处理的一侧</view>
        <scroll-view scroll-y class="cf-list">
          <view v-for="(c, i) in conflicts" :key="i" class="cf-item">
            <text class="cf-text">{{ c.text }}</text>
            <view class="cf-axis">
              <view
                v-for="(it, j) in c.items"
                :key="j"
                class="cf-block"
                :class="{ sel: selConflict === i && selItem === j, course: it.type === 'course' }"
                :style="cfBlockStyle(c, it, j)"
                @click="selConflict = i; selItem = j"
              >
                <text class="cf-block-t">{{ it.title }}</text>
                <text class="cf-block-s">{{ cfRange(it) }}</text>
              </view>
            </view>
            <view v-if="selConflict === i && selItem !== null" class="cf-actions">
              <text class="cf-act" @click="cfEdit">✏️ 改时间</text>
              <text class="cf-act danger" @click="cfDelete">🗑 删除</text>
            </view>
          </view>
          <view v-if="!conflicts.length" class="cf-empty">🎉 冲突都处理完了</view>
        </scroll-view>
        <view class="sheet-btns">
          <button class="btn-plain" @click="showConflicts = false">关闭</button>
        </view>
      </view>
    </view>
  </view>
</template>

<script>
import { api, parseWeeks } from "../../utils/api";
import { DAY_NAMES, DEFAULT_EVENT_ICON, EVENT_ICONS, SLOT_COUNT, SLOT_TIMES, courseWeeks, slotTimesFor, TIME_STATUS, courseColor } from "../../utils/slots";

const hms = (t) => {
  const [h, m] = t.split(":").map(Number);
  return h * 60 + m;
};

export default {
  data() {
    return {
      term: null,
      courses: [],
      events: [],
      week: 1,
      rows: {}, // 按周几(1-7)分组的本周课程，applyRows() 生成
      eventRows: {}, // 按周几(1-7)分组的本周速记日程，applyEvents() 生成
      weekDates: [], // 本周 7 天的 "YYYY-MM-DD"，applyEvents() 生成，跨天日程按天切分用
      isWide: true, // 宽屏/横屏=完整信息；竖屏手机=关键信息模式（课名两行，细节点卡片）
      weekCount: 0,
      ddlOpenCount: 0,
      ddls: [], // 表头 DDL 药丸用（loadDdlCount 拉）
      showAdd: false,
      form: { name: "", location: "", day_of_week: 1, start_slot: 1, end_slot: 1, weeksText: "" },
      weeksPlaceholder: "",
      DAY_NAMES,
      SLOT_COUNT,
      SLOT_TIMES,
      slotGaps: SLOT_TIMES.slice(0, -1).map((t, i) => hms(SLOT_TIMES[i + 1][0]) - hms(t[1])),
      courseColor, // 模板里要用，必须挂到实例上
      dayRange: DAY_NAMES.map((d) => "周" + d),
      slotRange: SLOT_TIMES.map((t, i) => `第${i + 1}节 ${t[0]}-${t[1]}`),
      // 网格几何（computeGrid 依据"这一周的日程"重算）：
      //   gridStartMin          网格顶对应的时刻（分钟），event/course 都靠它换算 top
      //   padTopMin / padBottomMin  首节之前 / 末节之后的"无课留白"分钟数
      //   hourLines             只在留白里出现的整时线（有课区已自带每节时间标注，不叠整时线）
      gridStartMin: 480,
      padTopMin: 0,
      padBottomMin: 0,
      hourLines: [],
      evColors: [
        { bg:"#faf0df", bd:"#b98243", tt:"#754b24", nm:"琥珀" },
        { bg:"#f3e8e9", bd:"#b77c86", tt:"#77444f", nm:"粉" },
        { bg:"#e8eff5", bd:"#7999b5", tt:"#345a79", nm:"天蓝" },
        { bg: "#ecfdf5", bd: "#059669", tt: "#047857", nm: "绿" },
        { bg:"#f0eaf3", bd:"#aa93b7", tt:"#654f76", nm:"紫" },
        { bg: "#f5f6fa", bd: "#94a3b8", tt: "#475569", nm: "灰" },
      ],
      showEvSheet: false,
      _evId: null,
      evDraft: { title: "", note: "", icon: "", loc: "", timeStatus: "exact", sd: "", st: "", ed: "", et: "" },
      evSeriesN: 0, // 详情弹层显示的重复条数（改/删在主页按单条操作）
      eventIcons: EVENT_ICONS,
      defaultIcon: DEFAULT_EVENT_ICON,
      timeStatuses: TIME_STATUS,
      addTitle: "",
      courseFormMode: "add",
      showCourse: false, // 课程详情弹层（点框外退出，管理收在右上角 ⋯）
      courseDetail: null,
      evFromExam: false, // 详情对象是考试本体
      evFromDdl: false,  // 详情对象是 DDL 关联安排
      conflicts: [], // 全量扫描出的时间冲突（主页集中改/删）
      showConflicts: false,
      selConflict: -1,
      selItem: -1,
      todayView: { courses: [], ddls: [], sugCount: 0 }, // FR-51 今日概览
      nowMin: -1, // 当前分钟数（-1 = 不显示现在线）
    };
  },
  computed: {
    // 一节课的行高（rpx）：横屏/宽屏用紧凑行高，同屏能看更多节次
    rowH() {
      return this.isWide ? 78 : 100;
    },
    todayKey() {
      const n = new Date();
      return `${n.getFullYear()}-${String(n.getMonth()+1).padStart(2,'0')}-${String(n.getDate()).padStart(2,'0')}`;
    },
    weekSpan() {
      if (!this.weekDates.length) return "一周安排";
      const fmt = (d) => Number(d.slice(5,7)) + "月" + Number(d.slice(8,10)) + "日";
      return fmt(this.weekDates[0]) + " – " + fmt(this.weekDates[6]);
    },
    // FR-51：今天日期文案 + 是否值得显示概览卡
    todayText() {
      const n = new Date();
      return `${n.getMonth() + 1}/${n.getDate()} 周${DAY_NAMES[(n.getDay() || 7) - 1]}`;
    },
    hasToday() {
      const v = this.todayView;
      return v.courses.length || v.ddls.length || v.sugCount;
    },
    // 详情弹层：时间一行字（同一天只写一次日期）
    evDetailTime() {
      const d = this.evDraft;
      return d.ed === d.sd
        ? `${d.sd} ${d.st}–${d.et}`
        : `${d.sd} ${d.st} → ${d.ed} ${d.et}`;
    },
    evStatusLabel() {
      const t = TIME_STATUS.find((x) => x.key === (this.evDraft.timeStatus || "exact"));
      return t ? t.label.slice(2) : "准点";
    },
    // 现在时刻线的纵坐标：只在看本周、且当前时间落在网格范围内时有效
    nowLineY() {
      if (this.nowMin < 0 || !this.term || this.week !== this.term.current_week) return null;
      const bottom = hms(this.SLOT_TIMES[this.SLOT_COUNT - 1][1]) + this.padBottomMin; // 末节结束 + 底部留白
      if (this.nowMin < this.gridStartMin || this.nowMin > bottom) return null;
      return Math.round(this.minToYrpx(this.nowMin));
    },
    nowText() {
      const m = this.nowMin;
      return m < 0 ? "" : `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
    },
  },
  async onShow() {
    this.updateWide();
    this.startNowTimer();
    await this.load();
    // 主页「添加课程」跳转过来时自动弹加课表单。
    // 用一次性存储标记而不是网址参数——参数会留在地址栏，浏览器刷新会再触发一次
    const autoAdd = uni.getStorageSync("_autoAdd");
    if (autoAdd) {
      uni.removeStorageSync("_autoAdd");
      if (this.term) this.openAdd(); // 没设学期时不弹，让用户先看到设置学期引导
    }
  },
  onHide() {
    this.stopNowTimer(); // 离开页面不必刷新
  },
  onUnload() {
    this.stopNowTimer();
  },
  mounted() {
    this.updateWide();
    // 横竖屏切换实时响应（H5 + App 通用 API）
    this._onWinResize = () => this.updateWide();
    if (uni.onWindowResize) uni.onWindowResize(this._onWinResize);
  },
  beforeUnmount() {
    this.stopNowTimer();
    if (this._onWinResize && uni.offWindowResize) {
      uni.offWindowResize(this._onWinResize);
    }
  },
  methods: {
    // ---- 现在时刻线：每 30 秒对一次表 ----
    startNowTimer() {
      this.tickNow();
      clearInterval(this._nowT);
      this._nowT = setInterval(() => this.tickNow(), 30000);
    },
    tickNow() {
      const d = new Date();
      this.nowMin = d.getHours() * 60 + d.getMinutes();
    },
    stopNowTimer() {
      clearInterval(this._nowT);
      this._nowT = null;
    },
    updateWide() {
      try {
        const info = uni.getSystemInfoSync();
        const w = info.windowWidth || info.screenWidth;
        const h = info.windowHeight || info.screenHeight;
        const was = this.isWide;
        this.isWide = w >= 600 || w > h;
        // 横竖屏切换改变行高 → 课程/日程块的坐标全部重算（hourLines 在 applyEvents 里建）
        if (was !== this.isWide && this.term) this.applyRows();
      } catch (e) {
        this.isWide = true;
      }
    },
    async load() {
      try {
        this.term = await api.get("/api/terms");
        const times = slotTimesFor(this.term);
        this.SLOT_TIMES = times;
        this.SLOT_COUNT = times.length;
        this.slotGaps = times.slice(0,-1).map((t,i) => hms(times[i+1][0]) - hms(t[1]));
        this.slotRange = times.map((t,i) => `第${i+1}节 ${t[0]}-${t[1]}`);
        this.week = Math.min(Math.max(this.term.current_week, 1), this.term.total_weeks);
      } catch (e) {
        this.term = null;
        return;
      }
      this.courses = await api.get("/api/courses");
      try {
        this.events = await api.get("/api/events");
      } catch (e) {
        this.events = [];
      }
      this.applyRows();
      await this.loadDdlCount();
      this.loadConflicts();
      this.loadTodayView();
    },
    // FR-51 今日概览：今天的课（按真实今天，不受周切换影响）+ 今天/明天截止的 DDL + 建议数
    async loadTodayView() {
      const v = { courses: [], ddls: [], sugCount: 0 };
      try {
        const wd = new Date().getDay() || 7;
        const week = this.term ? this.term.current_week : 0;
        v.courses = this.courses
          .filter((c) => c.day_of_week === wd && courseWeeks(c, this.term).includes(week))
          .sort((a, b) => a.start_slot - b.start_slot);
        const now = new Date();
        const tmr = new Date(now.getTime() + 86400000);
        const key = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
        const grace = key(new Date(now.getTime() - 3 * 86400000));
        v.ddls = (this.ddls || [])
          .filter((d) => d.status !== "done" && String(d.due_at).slice(0, 10) <= key(tmr)
                         && String(d.due_at).slice(0, 10) >= grace)
          .slice(0, 3);
      } catch (e) { /* 概览失败不影响主页 */ }
      this.todayView = v;
    },
    courseTimeText(c) {
      const t0 = this.SLOT_TIMES[c.start_slot - 1][0];
      const t1 = this.SLOT_TIMES[Math.min(c.end_slot, this.SLOT_TIMES.length) - 1][1];
      return `${t0}-${t1}`;
    },
    async loadConflicts() {
      try {
        const r = await api.get("/api/events/conflicts");
        this.conflicts = r.conflicts || [];
      } catch (e) {
        this.conflicts = [];
      }
    },
    openConflicts() {
      this.selConflict = -1;
      this.selItem = -1;
      this.showConflicts = true;
    },
    _cfAxis(c) {
      // 冲突块时间轴：min(开始) -15分 ~ max(结束) +15分
      let lo = Infinity, hi = -Infinity;
      for (const it of c.items) {
        lo = Math.min(lo, new Date(it.start_at.replace(" ", "T")).getTime());
        hi = Math.max(hi, new Date(it.end_at.replace(" ", "T")).getTime());
      }
      const pad = 15 * 60000;
      return [lo - pad, Math.max(hi + pad, lo + 3600000)];
    },
    cfBlockStyle(c, it, j) {
      const [lo, hi] = this._cfAxis(c);
      const s = new Date(it.start_at.replace(" ", "T")).getTime();
      const e = new Date(it.end_at.replace(" ", "T")).getTime();
      const left = Math.max(0, ((s - lo) / (hi - lo)) * 100);
      const width = Math.max(14, ((e - s) / (hi - lo)) * 100);
      // 车道：与前块时间重叠就降一层，两块互不遮挡、都能点（冲突最多两方）
      let lane = 0;
      for (let k = 0; k < j; k++) {
        const o = c.items[k];
        const os = new Date(o.start_at.replace(" ", "T")).getTime();
        const oe = new Date(o.end_at.replace(" ", "T")).getTime();
        if (s < oe && os < e) lane = k + 1;
      }
      return {
        left: left.toFixed(1) + "%",
        width: Math.min(100 - left, width).toFixed(1) + "%",
        top: 8 + lane * 50 + "rpx",
      };
    },
    cfRange(it) {
      const s = it.start_at.replace("T", " ").slice(5, 16);
      const e = it.end_at.replace("T", " ").slice(5, 16);
      return it.multi_day ? `${s} → ${e}` : `${s.slice(6)} ~ ${e.slice(6)}`;
    },
    _cfSel() {
      if (this.selConflict < 0 || this.selItem < 0) return null;
      const c = this.conflicts[this.selConflict];
      return c ? { c, it: c.items[this.selItem] } : null;
    },
    cfEdit() {
      const sel = this._cfSel();
      if (!sel) return;
      this.showConflicts = false;
      if (sel.it.type === "event") {
        const ev = (this.events || []).find((e) => e.id === sel.it.id);
        if (ev) uni.navigateTo({ url: "/pages/add/add?edit=" + ev.id }); // 编辑移到添加日程页
        else uni.showToast({ title: "该日程不在列表中，试试直接删除后重建", icon: "none" });
      } else {
        const co = (this.courses || []).find((x) => x.id === sel.it.id);
        if (co) this.openCourseForm(co, "edit");
        else uni.showToast({ title: "课程不存在了", icon: "none" });
      }
    },
    cfDelete() {
      const sel = this._cfSel();
      if (!sel) return;
      const { it } = sel;
      if (it.type === "course") {
        const co = (this.courses || []).find((x) => x.id === it.id);
        this.showConflicts = false;
        this.delCourse(co || { id: it.id, name: it.title });
        return;
      }
      // 日程：重复组给"只删这条/整组删"的选择；跨周日程按 id 直接删，不受当前显示周限制
      if (it.series_id) {
        uni.showActionSheet({
          itemList: ["只删这一条", "删除整组重复"],
          success: async (r) => {
            try {
              if (r.tapIndex === 0) await api.del("/api/events/" + it.id);
              else await api.del("/api/events/series/" + it.series_id);
              uni.showToast({ title: "已删除", icon: "none" });
              this.selConflict = -1;
              this.selItem = -1;
              await this.loadConflicts();
              this.load();
            } catch (e) {
              uni.showToast({ title: e.message, icon: "none" });
            }
          },
        });
      } else {
        uni.showModal({
          title: "删除日程",
          content: it.title,
          confirmText: "删除",
          confirmColor: "#dc2626",
          success: async (r) => {
            if (!r.confirm) return;
            try {
              await api.del("/api/events/" + it.id);
              uni.showToast({ title: "已删除", icon: "none" });
              this.selConflict = -1;
              this.selItem = -1;
              await this.loadConflicts();
              this.load();
            } catch (e) {
              uni.showToast({ title: e.message, icon: "none" });
            }
          },
        });
      }
    },
    async loadDdlCount() {
      try {
        this.ddls = await api.get("/api/ddls");
        this.ddlOpenCount = this.ddls.filter((d) => d.status !== "done").length;
      } catch (e) {
        this.ddlOpenCount = 0;
        this.ddls = [];
      }
    },
    // 这一天到期的 DDL（表头小药丸，最多露 2 个，多了折叠 +N）
    ddlChips(d) {
      const date = (this.weekDates || [])[d - 1];
      if (!date) return [];
      return this.ddls
        .filter((x) => x.status !== "done" && String(x.due_at || "").slice(0, 10) === date)
        .sort((a, b) => String(a.due_at).localeCompare(String(b.due_at)))
        .slice(0, 2);
    },
    ddlMore(d) {
      const date = (this.weekDates || [])[d - 1];
      if (!date) return 0;
      const n = this.ddls.filter(
        (x) => x.status !== "done" && String(x.due_at || "").slice(0, 10) === date
      ).length;
      return Math.max(n - 2, 0);
    },
    shortTitle(t) {
      return t && t.length > 5 ? t.slice(0, 5) + "…" : t;
    },
    // 按当前 week 把课程分到 周一~周日（键 1-7），不用 computed：uni-h5 编译后
    // $options.<computed>[下标] 取不到值，data 下标访问才可靠（同 this.SLOT_TIMES）
    applyRows() {
      const rows = {};
      for (let d = 1; d <= 7; d++) rows[d] = [];
      let count = 0;
      for (const c of this.courses) {
        const weeks = courseWeeks(c, this.term);
        if (!weeks.includes(this.week)) continue;
        if (!rows[c.day_of_week]) rows[c.day_of_week] = [];
        rows[c.day_of_week].push(c);
        count++;
      }
      this.rows = rows;
      this.weekCount = count;
      this.applyEvents();
    },
    // 把速记日程挂到当前周的每一天：跨天日程在它覆盖的每一天都显示一段
    applyEvents() {
      const evs = {};
      for (let d = 1; d <= 7; d++) evs[d] = [];
      this.weekDates = [];
      if (this.term && this.term.start_monday) {
        const [y, mo, da] = this.term.start_monday.split("-").map(Number);
        const monday = new Date(y, mo - 1, da + (this.week - 1) * 7);
        const dates = [];
        for (let d = 1; d <= 7; d++) {
          const dt = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + d - 1);
          dates.push(
            `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`
          );
        }
        this.weekDates = dates;
        for (const ev of this.events || []) {
          const sStr = String(ev.start_at || "").slice(0, 10);
          const eStr = String(ev.end_at || "").slice(0, 10);
          const d0 = dates[0], d6 = dates[6];
          // 与本周日期区间无交集 → 不挂（YYYY-MM-DD 字符串比较安全）。
          // 跨周：开始日在本周之前 → 从周一起挂；结束日在本周之后 → 挂到周日。
          // 每天挂一个带 _spanDay 的副本，evGeom/computeGrid 按"落在当天的那一段"画
          if (!sStr || !eStr || eStr < d0 || sStr > d6) continue;
          const startIdx = dates.indexOf(sStr); // -1 = 开始在本周之前
          const endIdx = dates.indexOf(eStr);   // -1 = 结束在本周之后
          const from = startIdx === -1 ? 0 : startIdx;
          const to = endIdx === -1 ? 6 : endIdx;
          for (let k = from; k <= to; k++) {
            evs[k + 1].push({ ...ev, _spanDay: k + 1 });
          }
        }
      }
      this.eventRows = evs;
      this.computeGrid();
    },
    // 无课区长度跟随日程自适应：
    //   最早开始早于首节 → 顶部留白撑到装下（30 分钟取整，最少 1 小时）
    //   最晚结束晚于末节 → 底部留白撑到装下
    //   整时线只在留白里每 1 小时画一条——有课区维持每节标注，不叠整时线
    computeGrid() {
      const s0 = hms(this.SLOT_TIMES[0][0]);
      const e0 = hms(this.SLOT_TIMES[this.SLOT_COUNT - 1][1]);
      let minS = Infinity, maxE = -Infinity;
      for (const ev of Object.values(this.eventRows || {}).flat()) {
        // 事件在 _spanDay 这天的可见时段（分钟）：开始日=[开始时刻,24:00)，
        // 结束日=(00:00,结束时刻]，中间日=全天。留白按所有天的可见段一起撑，
        // 跨天日程的尾段（如次日 0-1 点）才不至于被画到网格外
        const dayDate = (this.weekDates || [])[(ev._spanDay || 1) - 1] || "";
        const sMin = hms(String(ev.start_at || "").slice(11, 16) || "08:00");
        let eMin = hms(String(ev.end_at || "").slice(11, 16) || "09:00");
        const isStart = dayDate === String(ev.start_at || "").slice(0, 10);
        const isEnd = dayDate === String(ev.end_at || "").slice(0, 10);
        let v0 = isStart ? sMin : 0;
        let v1 = isEnd ? eMin : 1440;
        if (v1 <= v0) v1 = isStart ? 1440 : Math.min(v0 + 60, 1440);
        if (v0 < minS) minS = v0;
        if (v1 > maxE) maxE = v1;
      }
      const has = minS !== Infinity;
      const padTop = has && minS < s0 ? Math.max(60, Math.ceil((s0 - minS) / 30) * 30) : 0;
      const padBottom = has && maxE > e0 ? Math.max(60, Math.ceil((maxE - e0) / 30) * 30) : 0;
      const g0 = s0 - padTop;
      this.gridStartMin = g0;
      this.padTopMin = padTop;
      this.padBottomMin = padBottom;
      const lines = [];
      if (has) {
        // 顶留白整时线：[网格顶, 首节) 每整点一条（不含网格顶边那条——
        // 网格顶恰逢整点时线会压在卡片边框上，标签也贴不准，宁可不画）
        for (let m = Math.ceil((g0 + 1) / 60 - 1e-6) * 60; m < s0; m += 60)
          lines.push({ h: Math.round(m / 60), y: Math.round(this.minToYrpx(m)), strong: m % 180 === 0 });
        // 底留白整时线：(末节, 网格底) 每整点一条（不含网格底边那条，避免"24时"压在底边上）
        const gEnd = e0 + padBottom;
        for (let m = Math.ceil((e0 + 1) / 60 - 1e-6) * 60; m < gEnd; m += 60)
          lines.push({ h: Math.round(m / 60), y: Math.round(this.minToYrpx(m)), strong: m % 180 === 0 });
      }
      this.hourLines = lines;
    },
    // 分钟数 → 距网格顶的 rpx。课表区是"每节固定 rowH rpx"的节次网格：870 分钟被压进
    // 14×rowH，若全程按 rowH=60min 线性换算，23 点日程会算到列底之外被 overflow
    // 裁掉（不显示），下午日程也会比对应节次低一格。所以分三段：
    //   顶留白线性 → 课表区按节次边界分段线性（课间压缩、节内精确）→ 底留白线性
    minToYrpx(m) {
      const s0 = hms(this.SLOT_TIMES[0][0]);
      const e0 = hms(this.SLOT_TIMES[this.SLOT_COUNT - 1][1]);
      const H = this.rowH;
      const padTopRpx = (this.padTopMin * H) / 60;
      if (m <= s0) return ((m - this.gridStartMin) / 60) * H;
      if (m >= e0) return padTopRpx + this.SLOT_COUNT * H + this.gapTotal() + ((m - e0) / 60) * H;
      let i = 0;
      while (i < this.SLOT_COUNT - 1 && hms(this.SLOT_TIMES[i + 1][0]) <= m) i++;
      const a = hms(this.SLOT_TIMES[i][0]);
      const se = hms(this.SLOT_TIMES[i][1]); // 本节结束
      const b = i < this.SLOT_COUNT - 1 ? hms(this.SLOT_TIMES[i + 1][0]) : e0;
      if (m <= se) {
        // 节内：线性映射到本节的 rowH
        return padTopRpx + this.gapOffset(i + 1) + (i + (m - a) / Math.max(se - a, 1)) * H;
      }
      // 课间（含午休/晚饭长间隙）：先到本节底，再按比例穿过间隙空行
      const gapH = this.gapSpacerH(i + 1);
      return padTopRpx + this.gapOffset(i + 1) + (i + 1) * H + ((m - se) / Math.max(b - se, 1)) * gapH;
    },
    // 所有间隙空行的总高度（底留白区起算用）
    gapTotal() {
      return this.gapOffset(this.SLOT_COUNT + 1);
    },
    timeToY(t) {
      return this.minToYrpx(hms(t));
    },
    evGeom(ev) {
      const t0 = String(ev.start_at).slice(11, 16) || "08:00";
      const t1 = String(ev.end_at).slice(11, 16) || "09:00";
      const dayDate = (this.weekDates || [])[(ev._spanDay || 1) - 1] || "";
      const isStart = dayDate === String(ev.start_at).slice(0, 10);
      const isEnd = dayDate === String(ev.end_at).slice(0, 10);
      let v0 = hms(t0), v1 = hms(t1);
      if (!isStart || !isEnd) {
        // 跨天日程：只画落在这一天里的那段——开始日画到 24:00，
        // 结束日从 00:00 画到结束时刻，中间日画满全天
        if (!isStart) v0 = 0;
        if (!isEnd) v1 = 1440;
        if (v1 <= v0) v1 = Math.min(v0 + 60, 1440);
      } else if (v1 <= v0) {
        v1 = 1440; // 同一天内时刻倒挂（异常数据）撑到当天末尾，避免算出负高度
      }
      const y0 = this.minToYrpx(v0);
      const y1 = this.minToYrpx(v1);
      return { top: y0 + 2, h: Math.max(y1 - y0 - 8, 42) }; // +2 露出上方整时线
    },
    eventStyle(ev) {
      const g = this.evGeom(ev);
      return { top: g.top + "rpx", height: g.h + "rpx" };
    },
    // 日程块字号随时长自适应：块越高字越大；块太矮（<2 小时）放不下备注就隐藏，
    // 避免 20rpx 小字——长日程（如全天活动）能放大到 26-30rpx。
    // 横屏/宽屏 rpx 换算大（整屏宽撑满），整体再乘 0.78 压一档
    evFont(ev) {
      const h = this.evGeom(ev).h;
      if (!this.isWide) return { title: h < 70 ? 19 : 21, sub: 18, note: 0, showNote:false };
      const k = this.isWide ? 0.78 : 1;
      const s = (n) => Math.round(n * k);
      if (h >= 200) return { title: s(32), sub: s(28), note: s(28), showNote: true };
      if (h >= 120) return { title: s(29), sub: s(25), note: s(25), showNote: true };
      if (h >= 70) return { title: s(27), sub: s(23), note: 0, showNote: false };
      return { title: s(25), sub: s(21), note: 0, showNote: false };
    },
    evTone(ev) {
      // 考试本体：朱红渐变 + 金边 + 白字，课表上一眼认出（与课程块/日程块完全不同）
      if (ev.type === "exam") {
        return {
          background: "#8e3835",
          border: "2rpx solid #73302f",
          tt: "#ffffff",
          boxShadow: "none",
        };
      }
      const c = this.evColors[(ev.color_idx || 0) % this.evColors.length];
      // 大概/待定/想做（非 exact）→ 虚框，和确定的日程视觉上区分开
      const fuzzy = (ev.time_status || "exact") !== "exact";
      return { background: c.bg, border: `2rpx ${fuzzy ? "dashed" : "solid"} ${c.bd}`, tt: c.tt };
    },
    evRangeText(ev) {
      const st = ev.time_status || "exact";
      const sameDay =
        String(ev.start_at).slice(0, 10) === String(ev.end_at).slice(0, 10);
      const plain = sameDay
        ? `${String(ev.start_at).slice(11, 16)}-${String(ev.end_at).slice(11, 16)}`
        : `${String(ev.start_at).slice(11, 16)} → ${String(ev.end_at).slice(5, 16).replace("T", " ")}`;
      if (st === "todo") return "❓ 时间待定";
      if (st === "start_only") return `${String(ev.start_at).slice(11, 16)} 起`;
      if (st === "fuzzy") return `⏰约 ${plain}`;
      return plain;
    },
    openEventSheet(ev) {
      // 统一只读详情：普通日程/考试/DDL 安排都进同一个居中框（改/删在各自页面）
      this.evDraft = {
        title: ev.title,
        note: ev.note || "",
        icon: ev.icon || "",
        loc: ev.location || "",
        timeStatus: ev.time_status || "exact",
        sd: String(ev.start_at).slice(0, 10),
        st: String(ev.start_at).slice(11, 16),
        ed: String(ev.end_at).slice(0, 10),
        et: String(ev.end_at).slice(11, 16),
      };
      this.evSeriesN = ev.series_count || (ev.series_id ? 2 : 1);
      this.evFromExam = ev.type === "exam";
      this.evFromDdl = !this.evFromExam && (!!ev.ddl_id || ev.source === "ddl");
      this.showEvSheet = true;
    },
    goTerm() {
      uni.navigateTo({ url: "/pages/term/term" });
    },
    go(url) {
      uni.navigateTo({ url });
    },
    shiftWeek(delta) {
      const total = this.term.total_weeks;
      this.week = Math.min(Math.max(this.week + delta, 1), total);
      this.applyRows();
    },
    // 长间隙（午休/晚饭）的额外空行高度（rpx）：间隙 > 15 分钟时，多出的部分变成空白
    gapSpacerH(s) {
      const gap = this.slotGaps[s - 1] || 0;
      return gap > 15 ? Math.round((gap - 5) / 60 * this.rowH) : 0;
    },
    // 第 1~s-1 节之间累积的空行总高度
    gapOffset(s) {
      let sum = 0;
      for (let i = 1; i < s; i++) sum += this.gapSpacerH(i);
      return sum;
    },
    courseStyle(c) {
      const ROW_H = this.rowH;
      const firstSlotY = (hms(this.SLOT_TIMES[0][0]) - this.gridStartMin) / 60 * ROW_H;
      const off = this.gapOffset(c.start_slot); // 午休/晚饭空行
      // 跨间隙的课（不太可能，但兜底）：中间的空行也计入高度
      let midGaps = 0;
      for (let i = c.start_slot; i < c.end_slot; i++) midGaps += this.gapSpacerH(i);
      return {
        top: firstSlotY + (c.start_slot - 1) * ROW_H + off + 2 + "rpx", // +2 露出格子顶线
        height: (c.end_slot - c.start_slot + 1) * ROW_H + midGaps - 10 + "rpx",
        background: courseColor(c.name)[0],
        borderLeftColor: courseColor(c.name)[1],
      };
    },
    onCourse(c) {
      // 点课卡片 → 详情弹层；管理操作收进右上角 ⋯（以后加项只改 courseMenu 的 itemList）
      this.courseDetail = c;
      this.showCourse = true;
    },
    closeCourse() {
      this.showCourse = false;
    },
    courseSlotText(c) {
      const t = this.SLOT_TIMES;
      return `第 ${c.start_slot}-${c.end_slot} 节 · ${t[c.start_slot - 1][0]}-${t[c.end_slot - 1][1]}`;
    },
    courseWeeksText(c) {
      const w = courseWeeks(c, this.term);
      if (!w.length) return "已无剩余上课周";
      if (w.length === this.term.total_weeks) return "每周都上";
      return `第 ${w[0]}-${w[w.length - 1]} 周`;
    },
    courseMenu() {
      const c = this.courseDetail;
      if (!c) return;
      uni.showActionSheet({
        itemList: ["编辑课程", `第${this.week}周停课`, `第${this.week}周调课`, "删除课程"],
        success: (r) => {
          if (r.tapIndex === 0) { this.showCourse = false; this.openCourseForm(c, "edit"); }
          else if (r.tapIndex === 1) { this.showCourse = false; this.skipWeek(c); }
          else if (r.tapIndex === 2) { this.showCourse = false; this.openCourseForm(c, "move"); }
          else if (r.tapIndex === 3) this.delCourse(c);
        },
      });
    },
    async delCourse(c) {
      const ok = await new Promise((resolve) =>
        uni.showModal({
          title: "删除课程",
          content: `确定删掉《${c.name}》？`,
          confirmText: "删除",
          success: (r) => resolve(r.confirm),
          fail: () => resolve(false),
        })
      );
      if (!ok) return;
      try {
        await api.del("/api/courses/" + c.id);
        uni.showToast({ title: "已删除", icon: "none" });
        this.showCourse = false;
        this.load();
      } catch (e) {
        uni.showToast({ title: e.message, icon: "none" });
      }
    },
    // 调课/停课标记：追加到 remark（"；"分隔，个人主页展示），重复操作不重复记
    addMark(oldMark, mark) {
      if (!oldMark) return mark;
      if (oldMark.includes(mark)) return oldMark;
      const parts = oldMark.split("；");
      parts.push(mark);
      return parts.join("；").slice(-120); // 数据库 128 上限，留余量
    },
    async skipWeek(c) {
      // 本周停课 = 周次数组去掉当前查看周（可再编辑周次恢复）
      const originalWeeks = courseWeeks(c, this.term);
      const weeks = originalWeeks.filter((x) => x !== this.week);
      if (weeks.length === originalWeeks.length) {
        uni.showToast({ title: `本来第${this.week}周就没课`, icon: "none" });
        return;
      }
      await api.put("/api/courses/" + c.id, {
        ...c,
        weeks,
        weeks_explicit: true,
        remark: this.addMark(c.remark, `第${this.week}周停课`),
      });
      uni.showToast({ title: `第${this.week}周已停课`, icon: "none" });
      this.load();
    },
    openCourseForm(c, mode) {
      // mode: edit=改这条 | move=调课（原周次移除 + 新周次建记录，可跨周）
      const total = this.term.total_weeks;
      this.courseFormMode = mode;
      this._courseFormId = c ? c.id : null;
      this._editRemark = c ? c.remark || "" : ""; // 编辑时保留调课/停课标记
      this._moveFrom = mode === "move" ? c : null;
      this.form = {
        name: c ? c.name : "",
        location: c ? c.location : "",
        teacher: c ? c.teacher : "",
        day_of_week: c ? c.day_of_week : Math.min(new Date().getDay() || 7, 7),
        start_slot: c ? c.start_slot : 1,
        end_slot: c ? c.end_slot : 1,
        fromWeekText: String(this.week),
        weeksText: mode === "move" ? String(this.week) : c
          ? courseWeeks(c, this.term).join(",")
          : `1-${total}`,
      };
      this.weeksPlaceholder = `1-${total}（1-${total} 每周）`;
      this.addTitle = mode === "edit" ? "编辑课程"
        : mode === "move" ? "调课" : "添加课程";
      this.showAdd = true;
    },
    openAdd() {
      this.openCourseForm(null, "add");
    },
    async saveCourse() {
      if (!this.form.name.trim()) {
        uni.showToast({ title: "填个课程名", icon: "none" });
        return;
      }
      if (this.form.end_slot < this.form.start_slot) {
        uni.showToast({ title: "结束节次要 ≥ 开始", icon: "none" });
        return;
      }
      const mode = this.courseFormMode || "add";
      const weeks = parseWeeks(this.form.weeksText, this.term.total_weeks);
      const body = {
        name: this.form.name.trim(),
        location: this.form.location.trim(),
        teacher: (this.form.teacher || "").trim(),
        day_of_week: this.form.day_of_week,
        start_slot: this.form.start_slot,
        end_slot: this.form.end_slot,
        weeks,
        weeks_explicit: !!this.form.weeksText.trim(),
      };
      if (body.weeks_explicit && !weeks.length) { uni.showToast({title:"周次超出学期范围",icon:"none"}); return; }
      try {
        if (mode === "edit") {
          await api.put("/api/courses/" + this._courseFormId, { ...body, remark: this._editRemark || "" });
          uni.showToast({ title: "已更新", icon: "none" });
        } else if (mode === "move" && this._moveFrom) {
          // 调课：原课移除「原周次」→ 新建「新周次」记录（时间/地点/周几可改，支持跨周）
          const src = this._moveFrom;
          const fromWeeks = parseWeeks(this.form.fromWeekText, this.term.total_weeks);
          const fw = fromWeeks.length ? fromWeeks : [this.week];
          const fromTxt = fw.join("、");
          const remain = courseWeeks(src, this.term).filter((x) => !fw.includes(x));
          await api.put("/api/courses/" + src.id, {
            ...src,
            weeks: remain,
            weeks_explicit: true,
            remark: this.addMark(src.remark, `第${fromTxt}周调出`),
          });
          await api.post("/api/courses", {
            ...body,
            weeks: weeks.length ? weeks : fw,
            weeks_explicit: true,
            remark: `第${fromTxt}周调入`,
          });
          uni.showToast({ title: "已调课", icon: "none" });
        } else {
          await api.post("/api/courses", body);
          uni.showToast({ title: "已加课", icon: "none" });
        }
        this.showAdd = false;
        this.load();
      } catch (e) {
        uni.showToast({ title: e.message, icon: "none" });
      }
    },
  },
};
</script>

<style scoped>
.school-name { display:block; font-size: 20rpx; color:#64748b; text-align:center; }
.page {
  padding: 16rpx;
  padding-bottom: calc(140rpx + env(safe-area-inset-bottom));
}
.empty {
  margin-top: 200rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20rpx;
}
.empty-title {
  font-size: 36rpx;
  font-weight: 600;
}
.empty-sub {
  color: #5e7068;
  font-size: 26rpx;
  margin-bottom: 40rpx;
}
.week-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #fff;
  border-radius: 16rpx;
  padding: 16rpx 20rpx;
  margin-bottom: 16rpx;
}
.wk-btn {
  color: #225b57;
  font-size: 26rpx;
  padding: 8rpx 0;
}
.wk-cur {
  font-size: 30rpx;
  font-weight: 600;
  display: flex;
  gap: 10rpx;
  align-items: center;
}
.wk-now {
  font-size: 20rpx;
  color: #fff;
  background: #225b57;
  border-radius: 8rpx;
  padding: 2rpx 10rpx;
}
.tool-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 16rpx;
  margin-bottom: 16rpx;
}
.tool-btn {
  flex: 1;
  min-width: 158rpx;
  background: #fff;
  color: #225b57;
  font-size: 25rpx;
  border-radius: 14rpx;
  padding: 18rpx 0;
  text-align: center;
  font-weight: 500;
  box-sizing: border-box;
  white-space: nowrap;
  overflow: hidden;
}
.grid-head {
  display: flex;
  background: #fff;
  border-radius: 16rpx 16rpx 0 0;
  border-bottom: 1rpx solid #dce5dd;
}
/* 整时线：只画在无课时段（顶部早段/末节之后），有课区靠每节自己的时间标注 */
.grid-lines {
  position: absolute;
  /* 直接挂在 .days 里，只跨 7 个日期列（左侧小时列 / 节次列不画线） */
  top: 0;
  bottom: 0;
  left: 0;
  right: 0;
  pointer-events: none;
  z-index: 1; /* 课程块 z1 同层但 DOM 在后 → 盖住线；日程块 z2 同理。线永远垫底 */
}
.grid-line {
  position: absolute;
  left: 0;
  right: 0;
  height: 1rpx;
  background: #d4ded7;
}
/* 现在时刻线：线在最底层（课块 z1/日程块 z2 之下），从空格透出不压字 */
.now-line {
  position: absolute;
  left: 0;
  right: 0;
  height: 3rpx;
  background: #ef4444;
  border-radius: 2rpx;
  z-index: 0;
  pointer-events: none;
}
/* 时间胶囊：独立元素浮在线左端（不能当线的子元素——线 z0 成了叠层上下文，
   子元素会被一起压到底层让块盖住） */
.now-tag {
  position: absolute;
  left: 0;
  top: 0;
  transform: translateY(-50%);
  background: #ef4444;
  color: #fff;
  font-size: 18rpx;
  line-height: 1.2;
  padding: 2rpx 8rpx;
  border-radius: 8rpx;
  z-index: 3;
  pointer-events: none;
}
.grid-line.strong {
  background: #a9bdb1;
}
.col-label {
  width: 132rpx;
  flex-shrink: 0;
}
.col-day {
  flex: 1;
  border-left: 1rpx solid transparent; /* 与 .day-col 的左边框同几何，周几文字才能对齐格子 */
  text-align: center;
  padding: 12rpx 0;
  font-size: 26rpx;
  color: #53645f;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6rpx;
}
.day-name { font-size: 26rpx; }
/* DDL 到期药丸：和课表块（实色块）/日程块（描边块）都不同形 */
.ddl-chips {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4rpx;
  width: 100%;
}
.ddl-chip {
  max-width: 92%;
  font-size: 18rpx;
  line-height: 1.5;
  color: #fff;
  border-radius: 8rpx;
  padding: 0 10rpx;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.ddl-chip.red { background: #dc2626; }
.ddl-chip.yellow { background: #d97706; }
.ddl-chip.green { background: #059669; }
.ddl-chip.overdue { background: #53645f; }
.ddl-chip.more { background: #e7eeea; color: #225b57; }

/* 课程详情弹层：头部色点+课名，右上角 ⋯ 菜单 */
.course-sheet-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 24rpx;
}
.course-sheet-title { display: flex; align-items: center; gap: 16rpx; min-width: 0; }
.course-dot { width: 24rpx; height: 24rpx; border-radius: 8rpx; flex-shrink: 0; }
.course-sheet-name { font-size: 34rpx; font-weight: 700; color: #1f2926; }
.course-menu {
  font-size: 44rpx;
  font-weight: 700;
  color: #53645f;
  padding: 0 20rpx;
  line-height: 1;
  letter-spacing: 2rpx;
}
.course-menu:active { color: #225b57; }
.course-sheet-body {
  background: #f4f6f2;
  border-radius: 16rpx;
  padding: 8rpx 24rpx;
}
.course-row {
  display: flex;
  align-items: baseline;
  gap: 20rpx;
  padding: 18rpx 0;
  border-bottom: 1rpx solid #e4e9e3;
}
.course-row:last-child { border-bottom: none; }
.cr-label { width: 64rpx; font-size: 24rpx; color: #5e7068; flex-shrink: 0; }
.cr-val { font-size: 27rpx; color: #30403a; flex: 1; min-width: 0; }
.course-sheet-tip { text-align: center; font-size: 22rpx; color: #687c72; margin-top: 24rpx; }
.grid-body {
  display: flex;
  background: #fff;
  border-radius: 0 0 16rpx 16rpx;
  overflow: hidden;
  position: relative;
}
.col-labels {
  width: 132rpx;
  flex-shrink: 0;
  position: relative; /* 留白区时刻标签的定位包含块 */
}
.slot-label {
  position: relative;
  box-sizing: border-box; /* border-left 计入宽度，与表头 132rpx 占位对齐 */
  height: 100rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  border-bottom: 1rpx solid #dce5dd;
}
.slot-no {
  font-size: 26rpx;
  font-weight: 600;
  color: #53645f;
  display: flex;
  gap: 6rpx;
  align-items: baseline;
}
.slot-time {
  font-size: 18rpx;
  color: #5e7068;
  font-weight: 400;
}
.slot-gap {
  position: absolute;
  bottom: -12rpx;
  left: -8rpx;
  right: -8rpx;
  text-align: center;
  font-size: 16rpx;
  color: #687c72;
  background: #fff;
  line-height: 1.3;
  z-index: 1;
}
/* 小时标尺的线只在 .days 里（.grid-line）；时刻标签由 .pad-time 标在节次列 */
.days {
  display: flex;
  flex: 1;
  position: relative; /* 整时线 absolute 的包含块 */
}
.day-col {
  position: relative;
  flex: 1;
  border-left: 1rpx solid #dce5dd;
}
.slot-cell {
  box-sizing: border-box; /* border-bottom 计入 100rpx，否则每行实际 101rpx，课程块逐行偏上卡线 */
  height: 100rpx;
  border-bottom: 1rpx solid #dce5dd;
}
/* 留白区（课前/课后）占位：不着色不强调"无课"，时刻交给 .pad-time 标注 */
/* 留白区时刻标签：贴整时线右对齐，比节次时刻大一档 */
.pad-time {
  position: absolute;
  right: 8rpx;
  transform: translateY(-50%);
  font-size: 26rpx;
  color: #5e7068;
  font-variant-numeric: tabular-nums;
  z-index: 1;
}
.course {
  position: absolute;
  left: 6rpx;
  right: 6rpx;
  border-radius: 10rpx;
  padding: 10rpx;
  box-sizing: border-box; /* 高度按 JS 指定的整盒算，否则 content-box 会多出 20rpx 压到下一节 */
  display: flex;
  flex-direction: column;
  justify-content: center; /* 单节课的短内容垂直居中，不顶上沿 */
  gap: 4rpx;
  overflow: hidden;
  z-index: 1;
}
.course-name {
  font-size: 29rpx;
  font-weight: 600;
  line-height: 1.25;
}
.course-loc {
  font-size: 23rpx;
  color: #53645f;
}
.course-teacher {
  font-size: 22rpx;
  color: #5e7068;
}
.ev-block {
  position: absolute;
  left: 6rpx;
  right: 6rpx;
  border-radius: 10rpx;
  padding: 8rpx 10rpx;
  box-sizing: border-box; /* 同 .course：内边距+边框计入高度，避免压到相邻时段 */
  display: flex;
  flex-direction: column;
  justify-content: center; /* 短日程垂直居中，不顶上沿 */
  gap: 2rpx;
  overflow: hidden;
  z-index: 2;
  border: 2rpx solid #f59e0b; /* 具体颜色由 evTone() 内联覆盖 */
}
.ev-title {
  font-size: 24rpx;
  font-weight: 600;
  line-height: 1.25;
}
.ev-time {
  font-size: 21rpx;
}
.ev-note {
  font-size: 23rpx;
  line-height: 1.35;
}
.color-dots {
  display: flex;
  flex-wrap: wrap;
  gap: 18rpx;
}
.color-dots .dot {
  flex-shrink: 0;
}
.icon-dots {
  display: flex;
  flex-wrap: wrap;
  gap: 10rpx;
}
.icon-dot {
  width: 56rpx;
  height: 56rpx;
  flex-shrink: 0;
  border-radius: 12rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 30rpx;
  background: #f6f5f1;
}
.icon-dot.sel {
  background: #e7eeea;
  box-shadow: 0 0 0 3rpx #225b57 inset;
}
.icon-dot.ts-dot {
  width: auto;
  min-width: 96rpx;
  padding: 0 16rpx;
}
.dot {
  width: 52rpx;
  height: 52rpx;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 24rpx;
}
.sheet-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.4);
  z-index: 10;
  display: flex;
  align-items: flex-end;
}
.sheet {
  width: 100%;
  background: #fff;
  border-radius: 24rpx 24rpx 0 0;
  padding: 32rpx 28rpx calc(32rpx + env(safe-area-inset-bottom));
}
.sheet-title {
  font-size: 32rpx;
  font-weight: 600;
  margin-bottom: 24rpx;
}
/* 居中详情框：课程/日程详情共用。固定宽度（两框一样大），
   左右 auto 让 flex 主轴真正居中，align-self 垂直居中 */
.center-sheet {
  width: 640rpx;
  max-width: calc(100% - 48rpx);
  border-radius: 24rpx;
  margin-left: auto;
  margin-right: auto;
  align-self: center;
}
/* 日程详情行 */
.detail-row {
  display: flex;
  gap: 20rpx;
  padding: 12rpx 0;
  border-bottom: 1rpx solid #e8ebe5;
}
.detail-row:last-of-type {
  border-bottom: none;
}
.d-label {
  width: 76rpx;
  flex-shrink: 0;
  color: #53645f;
  font-size: 26rpx;
}
.d-val {
  flex: 1;
  font-size: 26rpx;
  overflow-wrap: break-word;
}
.form-row {
  display: flex;
  align-items: center;
  margin-bottom: 20rpx;
}
.form-row.icon-row {
  align-items: flex-start;
  flex-wrap: wrap;
}
.icon-row .label {
  padding-top: 12rpx;
}
.to-label {
  color: #225b57;
  font-size: 26rpx;
  margin: 0 4rpx;
}

/* ---------- 窄屏（竖屏手机）关键信息模式 ----------
   只留课名两行截断 + 色块 + 节次号，地点/教师/日程备注藏起来（点卡片弹窗看）。
   横屏 / ≥600px 宽自动恢复完整展示。 */
/* FR-51 今日概览卡片 */
.today-card {
  background: #fff;
  border-radius: 14rpx;
  padding: 18rpx 22rpx;
  margin-bottom: 14rpx;
}
.today-head {
  display: flex;
  align-items: center;
  gap: 14rpx;
  font-size: 27rpx;
  font-weight: 600;
  color: #1f2926;
  padding-bottom: 10rpx;
  border-bottom: 1rpx solid #e8ebe5;
}
.today-stat {
  flex: 1;
  min-width: 0;
  text-align: right;
  font-size: 22rpx;
  font-weight: 400;
  color: #5e7068;
}
.today-row {
  display: flex;
  align-items: center;
  gap: 14rpx;
  padding: 12rpx 0 0;
}
.today-time {
  flex-shrink: 0;
  font-size: 22rpx;
  color: #53645f;
  font-variant-numeric: tabular-nums;
}
.today-name {
  flex: 1;
  min-width: 0;
  font-size: 26rpx;
  color: #30403a;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.today-loc {
  font-size: 22rpx;
  color: #5e7068;
}
.today-row.ddl .today-name {
  color: #b91c1c;
}
.today-row.sug .today-name {
  color: #225b57;
  font-size: 24rpx;
}
.today-tag {
  flex-shrink: 0;
  font-size: 20rpx;
  border-radius: 999rpx;
  padding: 4rpx 14rpx;
}
.today-tag.red { color: #b91c1c; background: #fee2e2; }
.today-tag.yellow { color: #b45309; background: #fef3c7; }
.today-tag.green { color: #047857; background: #d1fae5; }
.today-tag.overdue { color: #53645f; background: #dce5dd; }

/* 时间冲突卡片入口 */
.conflict-card {
  display: flex;
  align-items: center;
  gap: 16rpx;
  background: #fef2f2;
  border: 2rpx solid #fecaca;
  border-radius: 14rpx;
  padding: 20rpx 24rpx;
  margin-bottom: 14rpx;
}
.conflict-head {
  flex: 1;
  min-width: 0;
  font-size: 26rpx;
  font-weight: 600;
  color: #b91c1c;
}
.conflict-go {
  flex-shrink: 0;
  font-size: 24rpx;
  color: #fff;
  background: #dc2626;
  border-radius: 999rpx;
  padding: 8rpx 26rpx;
}

/* 冲突处理弹层：迷你时间表可视化 */
.conflict-sheet {
  max-height: 86vh;
  display: flex;
  flex-direction: column;
}
.cf-list {
  flex: 1;
  min-height: 0;
  max-height: 62vh;
}
.cf-item {
  padding: 20rpx 0;
  border-bottom: 1rpx solid #e8ebe5;
}
.cf-text {
  display: block;
  font-size: 25rpx;
  color: #30403a;
  margin-bottom: 12rpx;
  line-height: 1.4;
}
.cf-axis {
  position: relative;
  height: 116rpx;
  background: #f6f5f1;
  border-radius: 10rpx;
  overflow: hidden;
}
.cf-block {
  position: absolute;
  height: 46rpx;
  border-radius: 8rpx;
  background: #fee2e2;
  border: 2rpx solid #f87171;
  box-sizing: border-box;
  padding: 4rpx 10rpx;
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 8rpx;
  overflow: hidden;
}
.cf-block.course {
  background: #dce8e3;
  border-color: #78a29a;
}
.cf-block.sel {
  border: 4rpx solid #dc2626;
  background: #fecaca;
  z-index: 2;
}
.cf-block.course.sel {
  background: #c9ddd5;
  border-color: #225b57;
}
.cf-block-t {
  font-size: 22rpx;
  color: #7f1d1d;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.cf-block.course .cf-block-t {
  color: #274b47;
}
.cf-block-s {
  font-size: 19rpx;
  color: rgba(0, 0, 0, 0.55);
  white-space: nowrap;
}
.cf-actions {
  display: flex;
  gap: 16rpx;
  margin-top: 12rpx;
}
.cf-act {
  font-size: 25rpx;
  color: #fff;
  background: #225b57;
  border-radius: 999rpx;
  padding: 10rpx 32rpx;
}
.cf-act.danger {
  background: #dc2626;
}
.cf-empty {
  padding: 60rpx 0;
  text-align: center;
  font-size: 26rpx;
  color: #5e7068;
}

/* 表单内的实时冲突提示（只提示不阻断） */
.clash-hint {
  margin: 10rpx 0 4rpx;
  font-size: 24rpx;
  color: #b91c1c;
  background: #fef2f2;
  border-radius: 10rpx;
  padding: 14rpx 18rpx;
  line-height: 1.45;
}
.clash-sub {
  color: #b91c1c;
  opacity: 0.65;
  font-size: 21rpx;
}
.narrow .course-loc,
.narrow .course-teacher,
.narrow .ev-note {
  display: none;
}
.narrow .course-name {
  font-size: 22rpx;
  line-height: 1.25;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
}
.narrow .col-day {
  font-size: 24rpx;
}
.narrow .slot-gap {
  display: none;
}
/* 竖屏：节号+时刻是重要信息不丢，改为上下两行的紧凑排布 */
.narrow .slot-no {
  font-size: 22rpx;
  flex-direction: column;
  gap: 2rpx;
  line-height: 1.2;
}
.narrow .slot-time {
  display: block;
  font-size: 20rpx;
}
.narrow .pad-time {
  font-size: 26rpx;
}
.narrow .ev-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  display: block;
}
.narrow .ev-time {
  font-size: 20rpx;
}

/* ---------- 横屏/宽屏（≥600px 或 w>h）：整屏宽度下 rpx 换算变大，
   整体压一档：紧凑行高 + 小字号 + 小按钮，同屏看更多内容 ---------- */
.wide .slot-cell,
.wide .slot-label {
  height: 78rpx; /* 与 JS rowH 保持一致，改动要同步 */
}
.wide .course-name {
  font-size: 20rpx;
  line-height: 1.25;
}
.wide .course-loc,
.wide .course-teacher {
  font-size: 17rpx;
}
.wide .col-day {
  font-size: 21rpx;
  padding: 8rpx 0;
}
.wide .slot-no {
  font-size: 19rpx;
}
.wide .slot-time {
  font-size: 14rpx;
}
.wide .pad-time {
  font-size: 22rpx;
}
.wide .tool-btn {
  font-size: 21rpx;
  padding: 12rpx 0;
}
.wide .wk-btn,
.wide .wk-cur {
  font-size: 21rpx;
}
.form-row input {
  flex: 1;
  font-size: 28rpx;
  min-width: 0;
}
.label {
  width: 90rpx;
  color: #53645f;
  font-size: 26rpx;
  flex-shrink: 0;
}
.picker-val {
  flex: 1;
  background: #f6f5f1;
  border-radius: 10rpx;
  padding: 14rpx 18rpx;
  font-size: 26rpx;
}
/* 日期/时间 picker 会垫系统原生输入框盖住文字：文字自绘，picker 透明铺满做点击区 */
.pick-wrap {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.pick-wrap .caret {
  color: #76877f;
  margin-left: 8rpx;
}
.cover {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  opacity: 0;
}
.hint-row {
  font-size: 20rpx;
  color: #687c72;
  margin: -10rpx 0 16rpx 90rpx;
}
.sheet-btns {
  display: flex;
  gap: 20rpx;
  margin-top: 30rpx;
}
.btn-primary {
  background: #225b57;
  color: #fff;
  font-size: 31rpx;
  border-radius: 14rpx;
  padding: 0;
  line-height: 84rpx; /* 行高=按钮高：部分浏览器忽略 button 上的 flex，行高兜底垂直居中 */
  height: 84rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
}
.btn-primary::after {
  border: none;
}
.btn-plain {
  background: #e8ebe5;
  color: #53645f;
  font-size: 31rpx;
  border-radius: 14rpx;
  height: 84rpx;
  line-height: 84rpx;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
}
.btn-plain::after {
  border: none;
}
.sheet-btns button {
  flex: 1;
}

/* 无闲｜暖纸深青。以下只调整渲染层，不变更课表几何中的 rowH / 节次逻辑。 */
.page { padding: 20rpx 22rpx calc(154rpx + env(safe-area-inset-bottom)); max-width: 1160px; margin: 0 auto; box-sizing:border-box; }
.week-bar { background: transparent; border-radius:0; padding: 12rpx 0 20rpx; margin-bottom:14rpx; gap:10rpx; align-items:center; border-bottom:1rpx solid #dce5dd; }
.wk-btn { background:#fff; border:1rpx solid #dce5dd; color:#225b57; border-radius:14rpx; display:flex; align-items:center; justify-content:center; min-height:80rpx; width:126rpx; padding:0; flex-shrink:0; font-size:24rpx; box-sizing:border-box; }
.wk-cur { display:flex; flex:1; min-width:0; flex-direction:column; align-items:center; gap:5rpx; }
.week-kicker { font-size:22rpx; font-weight:500; color:#53645f; white-space:nowrap; }
.wk-now { display:inline-block; color:#225b57; background:#e1ece5; font-size:18rpx; margin-left:5rpx; padding:2rpx 8rpx; border-radius:5rpx; }
.week-span { color:#1f2926; font-size:34rpx; font-weight:700; line-height:1.22; text-align:center; letter-spacing:-1rpx; white-space:nowrap; font-variant-numeric:tabular-nums; }
.school-name { color:#53645f; font-size:20rpx; width:100%; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; display:block; text-align:center; font-weight:400; }
.tool-bar { position:fixed; left:0; right:0; bottom:0; z-index:5; background:#fff; border-top:1rpx solid #dce5dd; padding:12rpx 24rpx calc(12rpx + env(safe-area-inset-bottom)); margin:0; display:flex; flex-wrap:nowrap; gap:8rpx; box-sizing:border-box; }
.tool-btn { flex:1; min-width:0; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:2rpx; min-height:94rpx; padding:5rpx 0; font-size:22rpx; color:#53645f; font-weight:600; border-radius:12rpx; background:transparent; }
.tool-glyph { font-size:36rpx; color:#225b57; line-height:1.1; font-weight:500; }
.tool-primary { flex:1.35; background:#225b57; color:#fff; }
.tool-primary .tool-glyph { color:#fff; }
.today-card { background:#fff; border:1rpx solid #dce5dd; border-radius:18rpx; padding:14rpx 18rpx; margin-bottom:18rpx; }
.today-head { border-bottom-color:#e8ebe5; color:#1f2926; font-size:25rpx; padding-bottom:10rpx; }
.today-stat,.today-time,.today-loc { color:#53645f; }
.today-time { background:#f6f5f1; border-radius:7rpx; padding:4rpx 8rpx; font-size:22rpx; }
.today-row { padding:10rpx 0 0; }
.grid-caption { display:flex; align-items:baseline; justify-content:space-between; gap:8rpx; margin:20rpx 0 10rpx; }
.grid-title { font-size:31rpx; font-weight:700; color:#1f2926; letter-spacing:1rpx; }
.grid-note { font-size:20rpx; color:#53645f; }
.grid-head { border:1rpx solid #dce5dd; border-radius:18rpx 18rpx 0 0; box-sizing:border-box; overflow:hidden; }
.grid-body { border:1rpx solid #dce5dd; border-top:0; box-sizing:border-box; }
.col-label,.col-labels { width:100rpx; }
.axis-heading { font-size:20rpx; line-height:1.25; color:#53645f; display:flex; flex-direction:column; align-items:center; justify-content:center; background:#fafbf8; }
.col-day { padding:10rpx 0 8rpx; gap:2rpx; color:#53645f; }
.day-name { font-weight:600; font-size:22rpx; }
.day-date { font-weight:600; font-size:27rpx; color:#1f2926; font-variant-numeric:tabular-nums; line-height:1.15; }
.day-today { background:#e3eee8; }
.day-today .day-name,.day-today .day-date { color:#225b57; }
.days,.day-col { min-width:0; }
.col-labels { background:#fafbf8; }
.slot-label,.slot-cell { border-bottom-color:#e6ebe5; }
.day-col { border-left-color:#e6ebe5; }
.slot-no,.narrow .slot-no { display:flex; flex-direction:column; align-items:center; justify-content:center; gap:2rpx; }
.period-num { font-size:22rpx; line-height:1; color:#225b57; font-weight:700; }
.slot-times { display:flex; flex-direction:column; gap:1rpx; align-items:center; }
.slot-time,.narrow .slot-time { font-size:19rpx; line-height:1.05; color:#53645f; font-variant-numeric:tabular-nums; }
.course { left:3rpx; right:3rpx; padding:8rpx 5rpx 6rpx; border-left:4rpx solid; border-radius:8rpx; gap:3rpx; }
.narrow .course-name { font-size:23rpx; line-height:1.27; -webkit-line-clamp:3; word-break:break-word; }
.course-loc,.course-teacher { color:#53645f; }
.ev-block { left:3rpx; right:3rpx; padding:5rpx; border-radius:8rpx; }
.narrow .ev-title { white-space:normal; display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; word-break:break-word; }
.narrow .ev-time { color:#53645f; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
.empty { margin:18vh auto 0; max-width:620rpx; padding:30rpx; }
.empty-visual { display:flex; flex-direction:column; align-items:center; gap:16rpx; color:#225b57; margin-bottom:26rpx; font-size:66rpx; font-weight:700; letter-spacing:7rpx; }
.empty-visual-sub { font-size:22rpx; letter-spacing:2rpx; font-weight:400; color:#53645f; }
.empty-sub { text-align:center; line-height:1.6; }
.sheet { box-sizing:border-box; }
.center-sheet { box-sizing:border-box; }
.course-sheet-tip,.hint-row { color:#53645f; }
.wide .week-span { font-size:28rpx; }
.wide .tool-bar { padding:8px 12px 10px; max-width:1160px; margin:auto; border-radius:14px 14px 0 0; }
.wide .tool-btn { min-height:44px; font-size:14px; }
.wide .tool-glyph { font-size:22px; }

.ev-compact-time { display:flex; flex-direction:column; align-items:flex-start; font-size:17rpx; line-height:1.08; font-variant-numeric:tabular-nums; padding-top:2rpx; gap:2rpx; }
.narrow .ev-title { line-height:1.19; }
</style>
