/** 深浅色主题：持久化到 localStorage，与业务状态互不影响。 */

import { $ } from "./dom.js";

const THEME_KEY = "seat-theme";

export function initTheme() {
  if (localStorage.getItem(THEME_KEY) === "dark") {
    document.body.classList.add("dark");
  }
  $("theme").addEventListener("click", () => {
    const dark = document.body.classList.toggle("dark");
    localStorage.setItem(THEME_KEY, dark ? "dark" : "light");
  });
}
