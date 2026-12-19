/** DOM 工具：统一的元素选择与创建。 */

/** 按 id 取元素（等价于 document.getElementById）。 */
export const $ = (id) => document.getElementById(id);

/**
 * 创建元素。
 * @param {string} tag 标签名
 * @param {Object} props class / text / on* 事件 / 其他 attribute
 * @param {...(Node|string|null|undefined)} children 子节点
 */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2).toLowerCase(), value);
    else node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child != null) node.append(child);
  }
  return node;
}
