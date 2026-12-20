/** 学生名单：textarea 编辑、示例名单、Excel 导入。 */

import { $ } from "../dom.js";
import { actions, getState, subscribe } from "../store.js";
import { importRoster } from "../api.js";
import { toast } from "../toast.js";

const SAMPLE_NAMES = [
  "林一凡", "陈思远", "李沐阳", "王梓涵", "张欣怡", "刘子墨",
  "黄若溪", "周嘉宁", "吴雨桐", "徐子涵", "孙一诺", "胡嘉乐",
  "朱思齐", "高予安", "林知夏", "何景行", "郭书瑶", "马俊熙",
  "罗可欣", "梁浩然", "宋雨薇", "郑明轩", "谢语桐", "韩亦辰",
  "唐诗涵", "冯子谦", "于清越", "董思源", "萧雨辰", "程一诺",
  "曹文博", "袁星禾", "邓思睿", "许安然", "傅嘉佑", "沈乐言",
];

/** 把 textarea 内容解析成姓名列表（去空行、去首尾空白）。 */
function parseLines(text) {
  return text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
}

export function initStudents() {
  const textarea = $("names");
  let lastEpoch = getState().rosterEpoch;

  // 初始回填（恢复 localStorage 中的名单）
  textarea.value = getState().students.join("\n");

  textarea.addEventListener("input", () => {
    actions.typeStudents(parseLines(textarea.value));
  });

  $("sample").addEventListener("click", () => {
    actions.replaceStudents([...SAMPLE_NAMES]);
    toast("已添加示例名单");
  });

  $("file").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    try {
      const students = await importRoster(file);
      actions.replaceStudents(students);
      toast(`已导入 ${students.length} 名学生`);
    } catch (error) {
      toast(error.message);
    }
    event.target.value = ""; // 允许重复选择同一文件
  });

  subscribe((state) => {
    // 名单被外部替换（导入 / 示例 / 重置）时回填 textarea；
    // 用户正在输入时不回写，避免光标跳动。
    if (state.rosterEpoch !== lastEpoch) {
      lastEpoch = state.rosterEpoch;
      textarea.value = state.students.join("\n");
    }

    $("student-count").textContent = `${state.students.length} 人`;
    $("names-count").textContent = `${state.students.length} / 200`;
  });
}
