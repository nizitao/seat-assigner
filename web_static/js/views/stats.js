/** 顶部统计卡片：学生人数 / 座位容量 / 规则组数 / 推演周数。 */

import { $ } from "../dom.js";
import { subscribe } from "../store.js";

export function initStats() {
  subscribe((state) => {
    const seatCount = Math.max(0, state.rows * state.cols - state.blocked.length) || 0;
    const weeks = state.rotation ? state.weeks : 1;

    $("stat-students").innerHTML = `${state.students.length} <small>人</small>`;
    $("stat-seats").innerHTML = `${seatCount} <small>个</small>`;
    $("stat-rules").innerHTML = `${state.groups.length} <small>组</small>`;
    $("stat-weeks").innerHTML = `${weeks} <small>周</small>`;
  });
}
