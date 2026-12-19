/** 座位板：网格渲染、点击禁用、周切换、冲突明细、导出。 */

import { $, el } from "../dom.js";
import { actions, getState, subscribe } from "../store.js";
import { downloadExport } from "../api.js";
import { toast } from "../toast.js";

/** 座位下标 → “第 R 排第 C 列” 文案。 */
function seatLabel(index, cols) {
  const row = Math.floor(index / cols) + 1;
  const col = (index % cols) + 1;
  return `第${row}排第${col}列`;
}

export function initBoard() {
  const grid = $("seat-grid");
  // 网格渲染指纹：任一维度变化才重建 DOM（result 按对象身份比较，
  // 同配置二次生成也会拿到新对象，必须触发重建）
  let rendered = { rows: -1, cols: -1, blockedKey: null, week: -1, result: null };
  let lastResult = null;    // 结果引用：变化时重建周选择器

  const renderGrid = (state) => {
    const { rows, cols, blocked, result, weekIndex } = state;
    const blockedKey = blocked.join(",");
    if (
      rows === rendered.rows && cols === rendered.cols
      && blockedKey === rendered.blockedKey && weekIndex === rendered.week
      && result === rendered.result
    ) return;
    rendered = { rows, cols, blockedKey, week: weekIndex, result };

    grid.replaceChildren();
    if (!(rows >= 1 && rows <= 20 && cols >= 1 && cols <= 20)) return;
    grid.style.gridTemplateColumns = `repeat(${cols}, minmax(70px, 1fr))`;

    const layout = result?.layouts[weekIndex];
    const bad = new Set((result?.conflicts[weekIndex] || []).flat());

    for (let i = 0; i < rows * cols; i++) {
      const row = Math.floor(i / cols) + 1;
      const col = (i % cols) + 1;
      const seat = el("button", {
        class: "seat",
        title: `第 ${row} 排，第 ${col} 列；点击切换禁用`,
        onClick: () => actions.toggleBlocked(i),
      });

      const number = el("small", {
        text: `${String(row).padStart(2, "0")} · ${String(col).padStart(2, "0")}`,
      });
      const name = el("b");

      if (blocked.includes(i)) {
        seat.classList.add("blocked");
        name.textContent = "已禁用";
      } else if (layout && layout[i] >= 0) {
        seat.classList.add("filled", `group-${Math.floor(col / 2) % 4}`);
        if (bad.has(i)) seat.classList.add("bad");
        name.textContent = result.students[layout[i]];
      } else {
        seat.classList.add("vacant");
        name.textContent = layout ? "空位" : "—";
      }

      seat.append(number, name);
      grid.append(seat);
    }
  };

  const renderWeekSelect = (state) => {
    const select = $("week-select");
    const { result, weekIndex } = state;

    if (result !== lastResult) {
      lastResult = result;
      if (result) {
        select.replaceChildren(...result.layouts.map((_, i) => el(
          "option",
          { value: String(i), text: `第 ${i + 1} 周` },
        )));
      } else {
        select.replaceChildren(el("option", { text: "第 1 周" }));
      }
    }
    select.disabled = !result;
    if (result && select.value !== String(weekIndex)) select.value = String(weekIndex);
  };

  const renderStatus = (state) => {
    const { result, weekIndex, phase } = state;
    const badge = $("result-badge");

    const total = result ? result.conflicts.reduce((sum, list) => sum + list.length, 0) : 0;
    const current = result ? result.conflicts[weekIndex].length : 0;

    if (phase === "solving") {
      badge.textContent = "生成中…";
      badge.className = "result-badge";
    } else if (!result) {
      badge.textContent = "等待生成";
      badge.className = "result-badge";
    } else {
      badge.textContent = total ? `${total} 处冲突` : "已生成";
      badge.className = `result-badge ${total ? "warning" : "success"}`;
    }

    const message = $("result-message");
    const detail = $("result-detail");
    if (!result) {
      message.textContent = phase === "solving" ? "正在生成…" : "准备就绪";
      detail.textContent = "添加学生后，点击「生成座位表」";
    } else if (result.infeasible) {
      message.textContent = "已证明不存在零冲突解";
      detail.textContent = `共推演 ${result.layouts.length} 周 · 耗时 ${result.elapsedMs} ms`;
    } else if (total) {
      message.textContent = "已生成，仍有规则冲突";
      detail.textContent = `本周 ${current} 处相邻冲突 · 共推演 ${result.layouts.length} 周 · 耗时 ${result.elapsedMs} ms`;
    } else {
      message.textContent = "座位安排已生成";
      detail.textContent = `本周无相邻冲突 · 共推演 ${result.layouts.length} 周 · 耗时 ${result.elapsedMs} ms`;
    }

    // 冲突明细面板
    const panel = $("conflict-panel");
    const pairs = result ? result.conflicts[weekIndex] : [];
    panel.classList.toggle("hidden", pairs.length === 0);
    if (pairs.length) {
      $("conflict-list").replaceChildren(...pairs.map(([a, b]) => el("li", {
        text: `${seatLabel(a, state.cols)} ↔ ${seatLabel(b, state.cols)}`,
      })));
    }
  };

  $("week-select").addEventListener("change", (event) => {
    actions.setWeek(Number(event.target.value));
  });

  $("export").addEventListener("click", async () => {
    const { result } = getState();
    if (!result) return;
    try {
      await downloadExport(result);
    } catch (error) {
      toast(error.message);
    }
  });

  subscribe((state) => {
    renderGrid(state);
    renderWeekSelect(state);
    renderStatus(state);
    $("export").disabled = !state.result;
  });
}
