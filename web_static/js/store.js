/** 全局状态：单一数据源 + 订阅通知 + localStorage 持久化。 */

const STORAGE_KEY = "seat-planner-state";

/** 配置类字段（会随页面刷新持久化；求解结果不持久化）。 */
const PERSISTED = [
  "students", "rows", "cols", "algorithm",
  "rotation", "rowShift", "colShift", "weeks",
  "groups", "blocked",
];

const ALGORITHMS = ["TS", "CPSAT", "GA", "SA"];

const DEFAULT_STATE = {
  // —— 配置（持久化） ——
  students: [],            // 姓名列表（重名按位置区分）
  rows: 5,
  cols: 8,
  algorithm: "TS",
  rotation: false,         // 是否启用每周轮换
  rowShift: 1,
  colShift: 0,
  weeks: 4,
  groups: [],              // 规则组：成员为学生下标，组内两两不相邻
  blocked: [],             // 禁用座位（座位网格下标）
  rosterEpoch: 0,          // 名单被“外部替换”的计数（导入/示例/重置），驱动 textarea 回填

  // —— 会话（不持久化） ——
  result: null,            // /api/solve 的返回
  weekIndex: 0,            // 当前查看的周
  phase: "idle",           // idle | solving | done
  revision: 0,             // 配置变更计数：用于丢弃过期的求解响应
};

function clampInt(value, lo, hi, fallback) {
  const n = Number.parseInt(value, 10);
  if (Number.isNaN(n)) return fallback;
  return Math.min(hi, Math.max(lo, n));
}

/** 清洗从 localStorage 恢复的数据，避免脏数据破坏界面。 */
function sanitize(saved) {
  const s = { ...DEFAULT_STATE, ...(saved && typeof saved === "object" ? saved : {}) };

  s.students = (Array.isArray(s.students) ? s.students : [])
    .filter((name) => typeof name === "string" && name.trim())
    .slice(0, 200);

  s.rows = clampInt(s.rows, 1, 20, 5);
  s.cols = clampInt(s.cols, 1, 20, 8);
  s.algorithm = ALGORITHMS.includes(s.algorithm) ? s.algorithm : "TS";
  s.rotation = Boolean(s.rotation);
  s.rowShift = clampInt(s.rowShift, -20, 20, 1);
  s.colShift = clampInt(s.colShift, -20, 20, 0);
  s.weeks = clampInt(s.weeks, 1, 12, 4);

  const seatCount = s.rows * s.cols;
  s.blocked = [...new Set(Array.isArray(s.blocked) ? s.blocked : [])]
    .filter((i) => Number.isInteger(i) && i >= 0 && i < seatCount);

  s.groups = (Array.isArray(s.groups) ? s.groups : []).slice(0, 200)
    .filter((group) =>
      Array.isArray(group)
      && group.length >= 2
      && group.every((i) => Number.isInteger(i) && i >= 0 && i < s.students.length)
      && new Set(group).size === group.length);

  // 会话字段强制回到初始值
  s.result = null;
  s.weekIndex = 0;
  s.phase = "idle";
  s.revision = 0;
  s.rosterEpoch = 0;
  return s;
}

function load() {
  try {
    return sanitize(JSON.parse(localStorage.getItem(STORAGE_KEY)));
  } catch {
    return { ...DEFAULT_STATE };
  }
}

let state = load();
const listeners = new Set();

function persist() {
  const data = {};
  for (const key of PERSISTED) data[key] = state[key];
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  } catch {
    /* 隐私模式或配额不足时忽略：不影响本次使用 */
  }
}

function notify() {
  for (const listener of [...listeners]) listener(state);
}

/** 统一的状态变更入口。config=true 表示配置变了：递增 revision 并作废结果。 */
function update(patch, { config = false } = {}) {
  state = { ...state, ...patch };
  if (config) {
    state = { ...state, revision: state.revision + 1, result: null, weekIndex: 0, phase: "idle" };
  }
  persist();
  notify();
}

export function getState() {
  return state;
}

/**
 * 订阅状态变化；订阅时立即以当前状态调用一次。
 * @returns {() => void} 取消订阅函数
 */
export function subscribe(listener) {
  listeners.add(listener);
  listener(state);
  return () => listeners.delete(listener);
}

/** 所有会改变配置的动作（都会作废已生成的结果）。 */
export const actions = {
  /** 键盘输入名单：清空规则组（规则会指向错误的学生）。 */
  typeStudents(students) {
    update({ students, groups: [] }, { config: true });
  },

  /** 外部替换名单（导入 / 示例 / 重置）：额外递增 rosterEpoch 以便回填 textarea。 */
  replaceStudents(students) {
    update({ students, groups: [], rosterEpoch: state.rosterEpoch + 1 }, { config: true });
  },

  /** 修改教室尺寸；行列变化时禁用座位全部失效。 */
  setLayout(rows, cols) {
    const patch = { rows, cols };
    if (rows !== state.rows || cols !== state.cols) patch.blocked = [];
    update(patch, { config: true });
  },

  setConfig(patch) {
    update(patch, { config: true });
  },

  toggleBlocked(seat) {
    const blocked = state.blocked.includes(seat)
      ? state.blocked.filter((n) => n !== seat)
      : [...state.blocked, seat];
    update({ blocked }, { config: true });
  },

  addGroup(members) {
    update({ groups: [...state.groups, members] }, { config: true });
  },

  updateGroup(index, members) {
    const groups = [...state.groups];
    groups[index] = members;
    update({ groups }, { config: true });
  },

  removeGroup(index) {
    update({ groups: state.groups.filter((_, i) => i !== index) }, { config: true });
  },

  // —— 以下动作不作废结果 ——

  setWeek(weekIndex) {
    update({ weekIndex });
  },

  setResult(result) {
    update({ result, weekIndex: 0, phase: "done" });
  },

  setPhase(phase) {
    update({ phase });
  },

  /** 重置全部配置（主题不受影响）。 */
  resetAll() {
    state = {
      ...DEFAULT_STATE,
      rosterEpoch: state.rosterEpoch + 1,
      revision: state.revision + 1,
    };
    persist();
    notify();
  },
};
