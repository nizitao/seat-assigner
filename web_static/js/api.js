/** 后端接口封装：排座求解、名单导入、Excel 导出。 */

async function postJSON(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "请求失败，请稍后重试");
  return data;
}

/** 执行排座，返回各周座位与冲突。 */
export function solve(payload) {
  return postJSON("/api/solve", payload);
}

/** 上传 .xlsx，返回解析出的姓名数组。 */
export async function importRoster(file) {
  const body = new FormData();
  body.append("file", file);
  const response = await fetch("/api/import", { method: "POST", body });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "导入失败");
  return data.students;
}

/** 请求导出并触发浏览器下载。 */
export async function downloadExport(result) {
  const response = await fetch("/api/export", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(result),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error || "导出失败");
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "座位安排.xlsx";
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
