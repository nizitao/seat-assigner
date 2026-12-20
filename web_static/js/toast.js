/** 底部提示条（toast）。 */

import { $ } from "./dom.js";

let timer = null;

export function toast(text) {
  const node = $("toast");
  node.textContent = text;
  node.classList.add("show");
  clearTimeout(timer);
  timer = setTimeout(() => node.classList.remove("show"), 3500);
}
