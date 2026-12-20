/** 排座规则：规则组列表与编辑器（组内两两不相邻）。 */

import { $, el } from "../dom.js";
import { actions, getState, subscribe } from "../store.js";
import { toast } from "../toast.js";

export function initRules() {
  let editing = -1;          // 正在编辑的规则下标；-1 表示新建
  let lastStudents = null;   // 名单引用：变化时关闭编辑器（下标会失效）

  const openEditor = (index = -1) => {
    const { students, groups } = getState();
    editing = index;

    if (students.length < 2) toast("请先添加至少两名学生");

    const container = $("student-checks");
    container.replaceChildren();
    students.forEach((name, i) => {
      const check = el("input", { type: "checkbox", value: String(i) });
      check.checked = index >= 0 && groups[index].includes(i);
      container.append(el("label", {}, check, document.createTextNode(`${name} (${i + 1})`)));
    });

    $("rule-editor").classList.remove("hidden");
    $("add-rule").classList.add("hidden");
  };

  const closeEditor = () => {
    editing = -1;
    $("rule-editor").classList.add("hidden");
    $("add-rule").classList.remove("hidden");
  };

  $("add-rule").addEventListener("click", () => openEditor());
  $("cancel-rule").addEventListener("click", closeEditor);

  $("save-rule").addEventListener("click", () => {
    const selected = [...$("student-checks").querySelectorAll("input:checked")]
      .map((box) => Number(box.value));
    if (selected.length < 2) {
      toast("请至少选择两名学生");
      return;
    }
    if (editing < 0) actions.addGroup(selected);
    else actions.updateGroup(editing, selected);
    closeEditor();
  });

  const renderList = (state) => {
    const list = $("rules-list");
    list.replaceChildren();

    if (!state.groups.length) {
      list.append(el("div", { class: "empty-rules", text: "还没有规则，按需添加即可" }));
      return;
    }

    state.groups.forEach((group, index) => {
      const label = group
        .map((i) => state.students[i] || "已删除")
        .join(" · ");
      list.append(el(
        "div",
        { class: "rule-row" },
        el("span", { text: label }),
        el("button", { text: "编辑", onClick: () => openEditor(index) }),
        el("button", {
          text: "×",
          title: "删除规则",
          onClick: () => actions.removeGroup(index),
        }),
      ));
    });
  };

  subscribe((state) => {
    // 名单变化会使组内下标失效，与旧版行为一致：直接关闭编辑器
    if (state.students !== lastStudents) {
      lastStudents = state.students;
      if (editing >= 0) closeEditor();
    }
    renderList(state);
    $("rule-count").textContent = `${state.groups.length} 组`;
  });
}
