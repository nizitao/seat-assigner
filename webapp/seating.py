"""排座领域逻辑：输入校验与求解编排。

这里只做“把一份 JSON 请求变成一份 JSON 结果”，不涉及 HTTP 细节；
校验失败统一抛出 ``ValueError``，由路由层转成 400 响应。
"""

from __future__ import annotations

from itertools import combinations
from typing import Any, Dict, List, Set
import time

from algorithms import SOLVERS, cp_available, verify_layout, week_layout

# —— 输入边界（与前端提示保持一致） ——
MAX_STUDENTS = 200
MAX_NAME_LENGTH = 100
MAX_ROWS = 20
MAX_COLS = 20
MAX_WEEKS = 12
MAX_SHIFT = 20
MAX_GROUPS = 200


def _as_int(value: Any, field: str) -> int:
    """把前端传来的数字统一转 int；无法转换时给出可读的中文错误。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field}必须是整数。") from None


def parse_students(data: Dict[str, Any]) -> List[str]:
    students = data.get("students", [])
    if not isinstance(students, list) or not students:
        raise ValueError("请输入 1–200 名有效学生。")
    if len(students) > MAX_STUDENTS:
        raise ValueError("请输入 1–200 名有效学生。")
    for s in students:
        if not isinstance(s, str) or not s.strip() or len(s) > MAX_NAME_LENGTH:
            raise ValueError("请输入 1–200 名有效学生。")
    return [s.strip() for s in students]


def parse_dimensions(data: Dict[str, Any]) -> tuple[int, int]:
    rows = _as_int(data.get("rows", 5), "行数")
    cols = _as_int(data.get("cols", 8), "列数")
    if not 1 <= rows <= MAX_ROWS or not 1 <= cols <= MAX_COLS:
        raise ValueError("行数和列数须在 1–20 之间。")
    return rows, cols


def parse_blocked(data: Dict[str, Any], rows: int, cols: int) -> Set[int]:
    blocked = data.get("blocked", [])
    if not isinstance(blocked, list):
        raise ValueError("禁用座位无效。")
    result: Set[int] = set()
    for i in blocked:
        if type(i) is not int or i < 0 or i >= rows * cols:
            raise ValueError("禁用座位无效。")
        result.add(i)
    return result


def parse_groups(data: Dict[str, Any], student_count: int) -> Set[frozenset]:
    """把规则组展开成两两禁止相邻的学生对集合。"""
    groups = data.get("groups", [])
    if not isinstance(groups, list) or len(groups) > MAX_GROUPS:
        raise ValueError("规则组无效。")
    pairs: Set[frozenset] = set()
    for group in groups:
        if (
            not isinstance(group, list)
            or len(group) < 2
            or any(type(i) is not int or i < 0 or i >= student_count for i in group)
            or len(set(group)) != len(group)
        ):
            raise ValueError("规则组中的学生无效。")
        pairs.update(frozenset(pair) for pair in combinations(group, 2))
    return pairs


def parse_rotation(data: Dict[str, Any]) -> tuple[int, int, int]:
    row_shift = _as_int(data.get("rowShift", 0), "行向位移")
    col_shift = _as_int(data.get("colShift", 0), "列向位移")
    weeks = _as_int(data.get("weeks", 1), "推演周数")
    if not -MAX_SHIFT <= row_shift <= MAX_SHIFT or not -MAX_SHIFT <= col_shift <= MAX_SHIFT:
        raise ValueError("轮换参数无效。")
    if not 1 <= weeks <= MAX_WEEKS:
        raise ValueError("轮换参数无效。")
    return row_shift, col_shift, weeks


def solve(data: Dict[str, Any]) -> Dict[str, Any]:
    """校验请求、调用求解器、生成各周座位与冲突，返回可 JSON 化的结果。"""
    started = time.perf_counter()

    students = parse_students(data)
    rows, cols = parse_dimensions(data)
    blocked = parse_blocked(data, rows, cols)
    if len(students) > rows * cols - len(blocked):
        raise ValueError("学生人数超过可用座位数。")

    pairs = parse_groups(data, len(students))

    algorithm = data.get("algorithm", "TS")
    if algorithm not in SOLVERS:
        raise ValueError("未知算法。")

    row_shift, col_shift, weeks = parse_rotation(data)

    solver = SOLVERS[algorithm](
        len(students),
        pairs,
        rows,
        cols,
        row_shift=row_shift,
        col_shift=col_shift,
        weeks=weeks,
        blocked_seats=blocked,
    )
    solution = solver.to_physical_solution(solver.solve())

    layouts, conflicts = [], []
    for step in range(solver.weeks):
        layout = week_layout(
            solution, rows, cols, row_shift, col_shift, step, blocked_seats=blocked
        )
        layouts.append(layout)
        conflicts.append(verify_layout(layout, pairs, rows, cols))

    return {
        "students": students,
        "rows": rows,
        "cols": cols,
        "blocked": sorted(blocked),
        "layouts": layouts,
        "conflicts": conflicts,
        "infeasible": bool(getattr(solver, "infeasible", False)),
        "cpAvailable": cp_available() if algorithm == "CPSAT" else None,
        "elapsedMs": round((time.perf_counter() - started) * 1000),
    }
