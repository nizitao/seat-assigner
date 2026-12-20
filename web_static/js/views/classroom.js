/** 教室设置：行列、算法、每周轮换参数。 */

import { $ } from "../dom.js";
import { actions, subscribe } from "../store.js";

/** 仅当控件未被聚焦且值不一致时回写，避免打断用户输入。 */
function syncValue(input, value) {
  const next = String(value);
  if (document.activeElement !== input && input.value !== next) {
    input.value = next;
  }
}

export function initClassroom() {
  const bind = (id, parse) => {
    $(id).addEventListener("change", () => {
      const value = parse($(id).value);
      if (id === "rows" || id === "cols") {
        const rows = id === "rows" ? value : Number($("rows").value);
        const cols = id === "cols" ? value : Number($("cols").value);
        actions.setLayout(rows, cols);
      } else {
        actions.setConfig({ [id]: value });
      }
    });
  };

  bind("rows", Number);
  bind("cols", Number);
  bind("algorithm", String);
  bind("rowShift", Number);
  bind("colShift", Number);
  bind("weeks", Number);

  $("rotation").addEventListener("change", () => {
    actions.setConfig({ rotation: $("rotation").checked });
  });

  subscribe((state) => {
    syncValue($("rows"), state.rows);
    syncValue($("cols"), state.cols);
    syncValue($("algorithm"), state.algorithm);
    syncValue($("rowShift"), state.rowShift);
    syncValue($("colShift"), state.colShift);
    syncValue($("weeks"), state.weeks);

    $("rotation").checked = state.rotation;
    $("rotation-options").classList.toggle("hidden", !state.rotation);
  });
}
