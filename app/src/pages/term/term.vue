<template>
  <view class="page">
    <view class="card">
      <view class="row">
        <text class="label">学期名</text>
        <input v-model="form.name" placeholder="本学期" />
      </view>
      <view class="row">
        <text class="label">第一周周一</text>
        <view class="val pick-wrap">
          <text>{{ form.start_monday }}</text>
          <text class="caret">▾</text>
          <picker class="cover" mode="date" :value="form.start_monday" @change="(e) => (form.start_monday = e.detail.value)"></picker>
        </view>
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

    <button class="save" @click="save">保存</button>
  </view>
</template>

<script>
import { api } from "../../utils/api";

function todayStr() {
  const d = new Date();
  const p = (n) => (n < 10 ? "0" + n : n);
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export default {
  data() {
    return {
      form: { name: "本学期", start_monday: todayStr(), total_weeks: 20 },
      weekRange: [16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26],
    };
  },
  methods: {
    async save() {
      try {
        const term = await api.put("/api/terms", this.form);
        uni.showToast({ title: `已是第 ${term.current_week} 教学周`, icon: "none" });
        setTimeout(() => uni.navigateBack(), 600);
      } catch (e) {
        uni.showToast({ title: e.message, icon: "none" });
      }
    },
  },
};
</script>

<style scoped>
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
  border-bottom: 1rpx solid #E9EDE7;
}
.label {
  width: 180rpx;
  color: #53645F;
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
  background: #F6F5F1;
  border-radius: 10rpx;
  padding: 14rpx 18rpx;
  font-size: 26rpx;
}
/* 日期 picker 原生输入框遮盖修复：文字自绘 + 透明点击层（同 add 页） */
.pick-wrap { position: relative; display: flex; align-items: center; justify-content: space-between; }
.pick-wrap .caret { color: #66776D; margin-left: 8rpx; }
.cover { position: absolute; top: 0; left: 0; right: 0; bottom: 0; opacity: 0; }
.tip {
  padding: 20rpx 0;
  font-size: 22rpx;
  color: #66776D;
}
.card-title {
  padding-top: 24rpx;
  font-size: 30rpx;
  font-weight: 600;
}
.code {
  flex: 1;
  font-size: 28rpx;
  color: #225B57;
  word-break: break-all;
}
.copy {
  color: #225B57;
  font-size: 24rpx;
  padding: 6rpx 16rpx;
  background: #E8F0EA;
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
  background: #225B57;
  border-radius: 10rpx;
}
.mini::after {
  border: none;
}
.save {
  margin-top: 60rpx;
  background: #225B57;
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

.card { border: 1px solid #DCE5DD; border-radius: 12px; }
.row { min-height: 48px; padding: 10px 0; box-sizing: border-box; }
.row input, .val { min-height: 38px; box-sizing: border-box; }
.tip { font-size: 13px; line-height: 1.6; color: #53645F; }
.save { min-height: 44px; margin-top: 18px; }

</style>
