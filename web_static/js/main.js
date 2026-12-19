/** 应用入口：装配各视图、绑定生成与重置动作。 */

import { $ } from "./dom.js";
import { actions, getState, subscribe } from "./store.js";
import { solve } from "./api.js";
import { toast } from "./toast.js";
import { initTheme } from "./theme.js";
import { initStats } from "./views/stats.js";
import { initStudents } from "./views/students.js";
import { initClassroom } from "./views/classroom.js";
import { initRules } from "./views/rules.js";
import { initBoard } from "./views/board.js";

/** 按当前状态构造 /api/solve 请求体（未启用轮换时位移归零、周数为 1）。 */
function buildPayload(state) {
  return {
    students: state.students,
    rows: state.rows,
    cols: state.cols,
    blocked: state.blocked,
    groups: state.groups,
    algorithm: state.algorithm,
    rowShift: state.rotation ? state.rowShift : 0,
    colShift: state.rotation ? state.colShift : 0,
    weeks: state.rotation ? state.weeks : 1,
  };
}

function initGenerate() {
  const button = $("generate");

  button.addEventListener("click", async () => {
    const snapshot = getState();
    if (snapshot.phase === "solving") return;
    const revision = snapshot.revision; // 捕获配置版本，响应回来时校验
    actions.setPhase("solving");

    try {
      const data = await solve(buildPayload(snapshot));
      if (revision !== getState().revision) {
        toast("配置已更改，请重新生成");
        return;
      }
      actions.setResult(data);
      if (data.cpAvailable === false) {
        toast("未安装或无法加载 OR-Tools，已回退禁忌搜索");
      }
    } catch (error) {
      toast(error.message || "生成失败，请检查配置");
      if (getState().phase === "solving") {
        actions.setPhase(getState().result ? "done" : "idle");
      }
    }
  });

  subscribe((state) => {
    const solving = state.phase === "solving";
    button.disabled = solving;
    button.innerHTML = solving ? "正在生成…" : "✦ &nbsp;生成座位表";
  });
}

function initReset() {
  $("reset").addEventListener("click", () => {
    if (!confirm("确定重置所有设置吗？")) return;
    actions.resetAll();
  });
}

/** 侧边栏导航高亮。 */
function initNav() {
  document.querySelectorAll(".nav").forEach((link) => {
    link.addEventListener("click", () => {
      document.querySelectorAll(".nav").forEach((item) => item.classList.remove("active"));
      link.classList.add("active");
    });
  });
}

function main() {
  initTheme();
  initStats();
  initStudents();
  initClassroom();
  initRules();
  initBoard();
  initGenerate();
  initReset();
  initNav();
}

main();
