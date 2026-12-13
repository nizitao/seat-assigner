# -*- coding: utf-8 -*-
"""业务逻辑：文件读取、禁止毗邻、优化调度、渲染、导出。

修复点（相对旧版）
------------------
* 禁止配对用**学生索引**而非姓名构建，重名不再互相污染。
* 违规统计改用 ``algorithms.verify_layout`` 独立校验，与算法内部状态解耦，
  口径统一（旧版统计与 fitness 重复计数且不一致）。
* 表头按实际列数生成；空位渲染为语义化「空位」而不是灰色文字。
* 主题切换后重绘自绘控件；主题状态由 ThemeManager 持有，
  不再靠比较按钮文案判断（旧版靠 ``"☀️ 浅色模式"`` 字符串比较）。
* 导出按实际矩阵写 Excel，不再走写死 4 组的死代码。
* 生成期间禁用相关控件，避免重复点击起多个线程。
* 轮换推演：勾选后可指定每周换座的方向与步长（末排末列绕回），优化目标
  覆盖整个推演周期；右侧「第 N 周」切换器可逐周查看，导出时每周一个工作表。
* 约束以**组**维护：拖动框选 n≥2 名学生成一组，组内展开成 C(n,2) 条
  「两人不能相邻」的成对规则；单人不能成组，展开后全为已有规则的组合
  会被忽略（不成组）。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import pandas as pd
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QFileDialog, QListWidgetItem, QMenu, QMessageBox

from algorithms import (
    EMPTY,
    OptimizationThread,
    cp_available,
    rotation_weeks,
    verify_layout,
    week_layout,
)
from theme import ThemeManager
from ui import ROLE_RULE_ID


RULE_COLOR_COUNT = 8  # 规则组配色数量（与 theme.py 的 rule_* 列表等长）
RULE_MIN_MEMBERS = 2  # 每组约束规则至少保留 2 人（成对规则下限）
BLOCKED_SEAT_LABEL = "禁用"  # 被排除座位的显示文字


@dataclass
class RuleGroup:
    """一组约束：n≥2 名学生，展开成 C(n,2) 条「两人不能相邻」的成对规则。"""

    gid: int
    members: List[int] = field(default_factory=list)
    color: int = 0

    @property
    def pair_count(self) -> int:
        return len(self.members) * (len(self.members) - 1) // 2


class SeatAssignerLogic:
    # 换座方向 -> 行 / 列位移（正为向后、向右）
    ROW_DIRS: Dict[str, int] = {"后": 1, "前": -1, "无": 0}
    COL_DIRS: Dict[str, int] = {"右": 1, "左": -1, "无": 0}

    def __init__(self, ui: Any, theme: ThemeManager):
        self.ui = ui
        self.theme = theme
        self.file_path: Optional[str] = None
        self.students: List[str] = []
        # 约束按组维护：一组 -> C(n,2) 条成对规则
        self.groups: List[RuleGroup] = []
        self._next_gid = 1
        self._color_map: Dict[int, List[int]] = {}
        self._constrained: Set[int] = set()
        self._editing_gid: Optional[int] = None  # 正在编辑成员的规则组
        # 排除规则：不排座的学生（名单索引）与座位（物理座位号）
        self.excluded_students: Set[int] = set()
        self.excluded_seats: Set[int] = set()
        self.current_matrix: Optional[List[List[str]]] = None
        # 上一次真实渲染的座位内容快照（座位号 -> (文字, 类型)），用于变更动画
        self._seat_snapshot: Optional[Dict[int, Tuple[str, str]]] = None
        self.current_rows = 0
        self.current_cols = 0
        self.optimization_thread: Optional[OptimizationThread] = None

        # 轮换推演：(行位移, 列位移, 周数) 与基准解（第 1 周）
        self._base_solution: Optional[List[int]] = None
        self._rotation: Tuple[int, int, int] = (0, 0, 1)
        self._pending_rotation: Tuple[int, int, int] = (0, 0, 1)
        self._week_violations: List[List[Tuple[int, int]]] = []
        # 求解器是否**证明**了「不存在零冲突解」（CP-SAT 才会置 True）
        self._infeasible = False
        # 自动更新：任何影响排座的变更都会去抖后重算一次
        self._grid_rows = ui.rows_spinbox.value()
        self._grid_cols = ui.cols_spinbox.value()
        self._auto_pending = False
        self._auto_timer = QTimer(ui)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.setInterval(180)
        self._auto_timer.timeout.connect(self._auto_generate)

        ui.file_btn.clicked.connect(self.load_file)
        ui.generate_btn.clicked.connect(self.generate_seats)
        ui.save_btn.clicked.connect(self.save_seats)
        ui.theme_btn.toggled.connect(self.toggle_theme)
        ui.student_list.groupDragged.connect(self._on_group_dragged)
        ui.student_list.singleDragged.connect(self._on_single_dragged)
        ui.student_list.pendingChanged.connect(self._on_pending_changed)
        ui.student_list.commitRequested.connect(self._commit_pending)
        ui.pending_btn.clicked.connect(self._commit_pending)
        ui.rule_list.deleteRequested.connect(self._remove_group)
        ui.undo_btn.clicked.connect(self._undo_group)
        ui.clear_btn.clicked.connect(self._clear_groups)
        ui.search_edit.textChanged.connect(self._apply_filter)
        ui.rows_spinbox.valueChanged.connect(self._on_grid_changed)
        ui.cols_spinbox.valueChanged.connect(self._on_grid_changed)
        ui.rotate_check.toggled.connect(self._on_rotation_toggled)
        ui.week_combo.currentIndexChanged.connect(self._show_week)
        ui.student_list.customContextMenuRequested.connect(self._show_student_menu)
        ui.rule_list.customContextMenuRequested.connect(self._show_rule_menu)
        ui.table.customContextMenuRequested.connect(self._show_seat_menu)
        ui.table.seatToggled.connect(self._toggle_seat_exclusion)
        ui.student_list.memberToggled.connect(self._on_member_toggled)
        ui.student_list.editDoneRequested.connect(self._finish_group_edit)
        ui.edit_done_btn.clicked.connect(self._finish_group_edit)
        for combo in (ui.rotate_row_combo, ui.rotate_col_combo):
            combo.currentIndexChanged.connect(lambda *_: self._schedule_auto_generate())
        for spin in (ui.rotate_row_step, ui.rotate_col_step, ui.rotate_weeks):
            spin.valueChanged.connect(lambda *_: self._schedule_auto_generate())

        self._sync_theme_button()
        self._update_grid_preview()

    # ================================================================ 主题
    def _sync_theme_button(self):
        self.ui.theme_btn.blockSignals(True)
        self.ui.theme_btn.setChecked(self.theme.dark)
        self.ui.theme_btn.setText("浅色模式" if self.theme.dark else "深色模式")
        self.ui.theme_btn.blockSignals(False)

    def toggle_theme(self, checked: bool):
        self.theme.set_dark(checked)
        self._sync_theme_button()
        self.ui.refresh_theme()

    # ================================================================ 文件
    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self.ui, "选择学生名单", "", "Excel (*.xlsx *.xls)"
        )
        if not path:
            return
        self.file_path = path
        self.ui.file_label.setText(os.path.basename(path))
        self.ui.file_label.setToolTip(path)
        self._populate_student_list()

    def _read_names(self) -> List[str]:
        df = pd.read_excel(self.file_path)
        if df.empty:
            raise ValueError("Excel 中没有数据")
        # 优先「姓名」列，否则取第一个非空列
        col = next((c for c in df.columns if str(c).strip() in ("姓名", "名字", "name", "Name")), None)
        if col is None:
            col = df.columns[0]
        names = [str(v).strip() for v in df[col].tolist() if pd.notna(v) and str(v).strip()]
        if not names:
            raise ValueError("未在表格中找到有效姓名")
        return names

    def _populate_student_list(self):
        self._seat_snapshot = None
        self.ui.clear_seat_animations()
        self._editing_gid = None
        self.ui.edit_done_btn.setVisible(False)
        self.ui.set_edit_mode(False)
        self.ui.student_list.clear_pending()
        self.ui.student_list.blockSignals(True)
        self.ui.student_list.clear()
        self.groups.clear()
        self.excluded_students.clear()
        self._next_gid = 1
        try:
            self.students = self._read_names()
        except Exception as exc:  # noqa: BLE001
            self.ui.student_list.blockSignals(False)
            self.students = []
            self.ui.count_label.setText("0 人")
            # 旧名单的结果不能留下来（否则重绘会拿空名单去索引）
            self._invalidate_solution()
            self._refresh_rules()
            QMessageBox.warning(self.ui, "读取失败", f"无法读取学生名单：\n{exc}")
            return

        for i, name in enumerate(self.students):
            self.ui.add_student_item(name, i)
        self.ui.student_list.blockSignals(False)

        self._refresh_count_label()
        self.ui.file_label.setText(os.path.basename(self.file_path))
        self._invalidate_solution()
        self._apply_filter(self.ui.search_edit.text())
        self._refresh_rules()
        self.ui.status_label.setText(f"已加载 {len(self.students)} 名学生")
        self._schedule_auto_generate()

    # ================================================================ 排除
    def _refresh_count_label(self):
        n = len(self.students)
        excluded = len(self.excluded_students)
        self.ui.count_label.setText(f"{n} 人" + (f" · 排除 {excluded}" if excluded else ""))

    def _active_students(self) -> List[int]:
        """仍要安排座位的学生（名单索引，按名单顺序）。"""
        return [i for i in range(len(self.students)) if i not in self.excluded_students]

    def _solver_pairs(self, active: List[int]) -> Set[frozenset]:
        """把成对规则映射到紧凑学生编号；涉及被排除学生的规则自动丢弃。"""
        compact = {roster: k for k, roster in enumerate(active)}
        pairs: Set[frozenset] = set()
        for pair in self._forbidden_pairs():
            a, b = tuple(pair)
            ca, cb = compact.get(a), compact.get(b)
            if ca is not None and cb is not None:
                pairs.add(frozenset((ca, cb)))
        return pairs

    def _invalidate_solution(self):
        """排除规则变化后，旧座位表不再有效：清空并回到空网格预览。"""
        self._base_solution = None
        self._rotation = (0, 0, 1)
        self._week_violations = []
        self.current_matrix = None
        self.ui.save_btn.setEnabled(False)
        self.ui.clear_week_selector()
        self._update_grid_preview()

    def _toggle_student_exclusion(self, index: int):
        if not (0 <= index < len(self.students)):
            return
        name = self.students[index]
        if index in self.excluded_students:
            self.excluded_students.discard(index)
            msg = f"已恢复「{name}」的座位安排"
        else:
            self.excluded_students.add(index)
            msg = f"已排除「{name}」：不再安排座位"
        self.ui.set_student_excluded(index, index in self.excluded_students)
        self._refresh_count_label()
        self._invalidate_solution()
        self.ui.status_label.setText(msg + "；正在自动更新座位表")
        self.ui.flash_hint(msg, warn=False)
        self._schedule_auto_generate()

    def _clear_student_exclusions(self):
        if not self.excluded_students:
            return
        for index in list(self.excluded_students):
            self.ui.set_student_excluded(index, False)
        self.excluded_students.clear()
        self._refresh_count_label()
        self._invalidate_solution()
        self.ui.status_label.setText("已清除全部人员排除；正在自动更新座位表")
        self.ui.flash_hint("已清除全部人员排除", warn=False)
        self._schedule_auto_generate()

    def _toggle_seat_exclusion(self, seat: int):
        rows, cols = self.ui.rows_spinbox.value(), self.ui.cols_spinbox.value()
        if not (0 <= seat < rows * cols):
            return
        seat_name = f"第 {seat // cols + 1} 排第 {seat % cols + 1} 列"
        if seat in self.excluded_seats:
            self.excluded_seats.discard(seat)
            msg = f"已恢复座位（{seat_name}）"
        else:
            self.excluded_seats.add(seat)
            msg = f"已设为不安排人员（{seat_name}）"
        self._invalidate_solution()
        self.ui.status_label.setText(msg + "；正在自动更新座位表")
        self.ui.flash_hint(msg, warn=False)
        self._schedule_auto_generate()

    def _clear_seat_exclusions(self):
        if not self.excluded_seats:
            return
        self.excluded_seats.clear()
        self._invalidate_solution()
        self.ui.status_label.setText("已清除全部座位排除；正在自动更新座位表")
        self.ui.flash_hint("已清除全部座位排除", warn=False)
        self._schedule_auto_generate()

    def _remap_excluded_seats(self, old_rows, old_cols, new_rows, new_cols):
        """行列变化时按「排 / 列」坐标保留已选座位，超出新网格的丢弃。"""
        if not self.excluded_seats or old_cols <= 0:
            return
        remapped: Set[int] = set()
        for seat in self.excluded_seats:
            row, col = divmod(seat, old_cols)
            if row < new_rows and col < new_cols:
                remapped.add(row * new_cols + col)
        self.excluded_seats = remapped

    # ---------------------------------------------------------- 自动更新
    def _schedule_auto_generate(self):
        """去抖后自动重算：连续改行列 / 连点座位只在停手后算一次。"""
        if not (self.file_path and self.students):
            return
        if self.optimization_thread is not None:
            self._auto_pending = True
            self.optimization_thread.stop()
        self._auto_timer.start()

    def _auto_generate(self):
        if not (self.file_path and self.students):
            return
        if self.optimization_thread is not None:
            self._auto_pending = True
            self.optimization_thread.stop()
            return
        self._auto_timer.stop()
        self.generate_seats(auto=True)

    # ---------------------------------------------------------- 规则组编辑
    def _start_group_edit(self, gid: int):
        """进入成员编辑：本组成员置顶，名单变为勾选列表。"""
        group = next((g for g in self.groups if g.gid == gid), None)
        if group is None:
            return
        self._editing_gid = gid
        self.ui.student_list.clear_pending()
        self._sort_students_for_edit()
        self.ui.student_list.scrollToTop()
        self.ui.edit_done_btn.setVisible(True)
        self.ui.student_list.setToolTip(
            "编辑模式：单击学生切换是否属于当前组；Esc 或「完成编辑」退出"
        )
        self.ui.status_label.setText(
            f"正在编辑第 {gid} 组：勾选添加、取消勾选移除"
            f"（至少保留 {RULE_MIN_MEMBERS} 人）"
        )
        self.ui.flash_hint(
            "编辑模式：勾选 / 取消勾选名单中的学生，Esc 完成", warn=False, ms=4000
        )

    def _finish_group_edit(self):
        if self._editing_gid is None:
            return
        self._editing_gid = None
        self.ui.set_edit_mode(False)
        self.ui.edit_done_btn.setVisible(False)
        self.ui.reorder_student_items(list(range(len(self.students))))
        self._apply_filter(self.ui.search_edit.text())
        self.ui.student_list.scrollToTop()
        self.ui.student_list.setToolTip(
            "拖动框选 2 名及以上学生 -> 成组；Ctrl+拖动 -> 加入待成组；右键可排除该生"
        )
        self.ui.status_label.setText("已结束规则编辑")

    def _sort_students_for_edit(self):
        """按「本组成员在前、其他人按原顺序在后」重排名单。"""
        if self._editing_gid is None:
            return
        group = next((g for g in self.groups if g.gid == self._editing_gid), None)
        if group is None:
            self._finish_group_edit()
            return
        members = list(group.members)
        member_set = set(members)
        order = members + [i for i in range(len(self.students)) if i not in member_set]
        self.ui.reorder_student_items(order)
        self.ui.set_edit_mode(True, members)
        self._apply_filter(self.ui.search_edit.text())

    def _on_member_toggled(self, index: int):
        """编辑模式点击名单：取消勾选 = 移除，勾选其他人 = 添加。"""
        if self._editing_gid is None:
            return
        group = next((g for g in self.groups if g.gid == self._editing_gid), None)
        if group is None:
            self._finish_group_edit()
            return
        if index in group.members:
            if not self._remove_group_member(self._editing_gid, index):
                self.ui.set_edit_checks(group.members)  # 被拒绝：保持勾选
                return
        elif not self._add_group_member(self._editing_gid, index):
            return
        self._sort_students_for_edit()
        self.ui.status_label.setText(
            f"正在编辑第 {self._editing_gid} 组：{len(group.members)} 人"
            "（勾选添加，取消勾选移除）"
        )

    # ---------------------------------------------------------- 右键菜单
    def _show_student_menu(self, pos):
        if self._editing_gid is not None:
            return
        item = self.ui.student_list.itemAt(pos)
        index = item.data(Qt.UserRole) if item is not None else None
        menu = self._student_menu(index)
        if menu is not None and menu.actions():
            menu.exec_(self.ui.student_list.viewport().mapToGlobal(pos))

    def _student_menu(self, index: Optional[int]) -> QMenu:
        menu = QMenu(self.ui)
        if index is not None:
            text = "恢复为该生安排座位" if index in self.excluded_students else "不为该生安排座位"
            action = menu.addAction(text)
            action.triggered.connect(
                lambda checked=False, i=index: self._toggle_student_exclusion(i)
            )
        if self.excluded_students:
            if menu.actions():
                menu.addSeparator()
            clear = menu.addAction(f"清除全部人员排除（{len(self.excluded_students)}）")
            clear.triggered.connect(self._clear_student_exclusions)
        return menu

    def _show_seat_menu(self, pos):
        index = self.ui.table.indexAt(pos)
        if not index.isValid():
            return
        rows, cols = self.ui.rows_spinbox.value(), self.ui.cols_spinbox.value()
        seat = index.row() * cols + index.column()
        if not (0 <= seat < rows * cols):
            return
        menu = self._seat_menu(seat)
        if menu.actions():
            menu.exec_(self.ui.table.viewport().mapToGlobal(pos))

    def _seat_menu(self, seat: int) -> QMenu:
        menu = QMenu(self.ui)
        text = "恢复该座位（允许安排人员）" if seat in self.excluded_seats else "不安排人员（禁用该座位）"
        action = menu.addAction(text)
        action.triggered.connect(
            lambda checked=False, s=seat: self._toggle_seat_exclusion(s)
        )
        if self.excluded_seats:
            menu.addSeparator()
            clear = menu.addAction(f"清除全部座位排除（{len(self.excluded_seats)}）")
            clear.triggered.connect(self._clear_seat_exclusions)
        return menu

    def _show_rule_menu(self, pos):
        item = self.ui.rule_list.itemAt(pos)
        gid = item.data(ROLE_RULE_ID) if item is not None else None
        if gid is None:
            return
        self._rule_menu(int(gid)).exec_(
            self.ui.rule_list.viewport().mapToGlobal(pos)
        )

    def _rule_menu(self, gid: int) -> QMenu:
        """右键规则组：编辑组内人员（添加 / 移除）或删除整组。"""
        menu = QMenu(self.ui)
        group = next((g for g in self.groups if g.gid == gid), None)
        if group is None:
            return menu
        if self._editing_gid == gid:
            edit = menu.addAction("完成编辑")
            edit.triggered.connect(lambda checked=False: self._finish_group_edit())
        else:
            edit = menu.addAction("编辑（在名单中勾选成员）")
            edit.triggered.connect(
                lambda checked=False, g=gid: self._start_group_edit(g)
            )
        menu.addSeparator()
        delete = menu.addAction("删除该组规则")
        delete.triggered.connect(lambda checked=False, g=gid: self._remove_group(g))
        return menu

    def _add_group_member(self, gid: int, index: int) -> bool:
        group = next((g for g in self.groups if g.gid == gid), None)
        if group is None or index in group.members:
            return False
        if not (0 <= index < len(self.students)):
            return False
        group.members.append(index)
        group.members.sort()
        self._refresh_rules()
        self.ui.status_label.setText(
            f"已把「{self.students[index]}」加入第 {gid} 组（现 {len(group.members)} 人）"
        )
        self._schedule_auto_generate()
        return True

    def _remove_group_member(self, gid: int, index: int) -> bool:
        group = next((g for g in self.groups if g.gid == gid), None)
        if group is None or index not in group.members:
            return False
        if len(group.members) <= RULE_MIN_MEMBERS:
            msg = f"每组至少保留 {RULE_MIN_MEMBERS} 名学生，已禁止保存本次编辑"
            self.ui.flash_hint(msg, warn=True)
            self.ui.status_label.setText(msg)
            return False
        group.members.remove(index)
        self._refresh_rules()
        self.ui.status_label.setText(
            f"已从第 {gid} 组移除「{self.students[index]}」（现 {len(group.members)} 人）"
        )
        self._schedule_auto_generate()
        return True

    # ================================================================ 规则
    def _on_group_dragged(self, rows: List[int]):
        """拖动框选松手：≥2 人成一组，1 人直接拒绝。"""
        if self._editing_gid is not None:
            return
        members: List[int] = []
        for row in rows:
            item = self.ui.student_list.item(row)
            if item is None or item.isHidden():
                continue
            idx = item.data(Qt.UserRole)
            if idx is not None:
                members.append(idx)
        if len(members) < 2:
            self._on_single_dragged()
            return
        self._add_group(members)

    def _on_pending_changed(self, count: int):
        """Ctrl 跳选人数变化：≥2 才允许成组。"""
        self.ui.pending_btn.setEnabled(count >= 2)
        self.ui.pending_btn.setText(f"成组 ({count})" if count else "成组")

    def _commit_pending(self):
        """把跳选集合提交为一组（与拖动成组走同一套校验）。"""
        if self._editing_gid is not None:
            return
        members = self.ui.student_list.pending_indices()
        if len(members) < 2:
            self._on_single_dragged()
            return
        before = len(self.groups)
        self._add_group(members)
        # 只有真的加成组才清空待选；被拒（重复组合）时保留，方便改选
        if len(self.groups) > before:
            self.ui.student_list.clear_pending()

    def _on_single_dragged(self):
        """单人不能成组：提示 + 阻止（不建任何规则）。"""
        self.ui.flash_hint("至少选择 2 名学生才能成组（单人不能成组，已阻止）")
        self.ui.status_label.setText("单人不能成组：请至少选 2 人（拖动框选或 Ctrl 单击跳选）")
        self.ui.student_list.clearSelection()

    def _add_group(self, members: List[int]):
        members = list(dict.fromkeys(members))  # 去重且保序
        if len(members) < 2:
            self._on_single_dragged()
            return
        # 按「成对规则」去重：新组合拆出的每一对，若都已存在于现有规则里，
        # 就不再建组（例如先加 3 人组，再加其中任意 2 人）。
        existing = self._forbidden_pairs()
        pairs = [
            frozenset((a, b))
            for i, a in enumerate(members)
            for b in members[i + 1:]
        ]
        skipped = [pair for pair in pairs if pair in existing]
        if len(skipped) == len(pairs):
            if any(set(g.members) == set(members) for g in self.groups):
                self.ui.flash_hint("相同的组合已存在，未重复添加", warn=False)
            else:
                self.ui.flash_hint("这些成对规则已存在，未重复添加", warn=False)
            return
        group = RuleGroup(
            gid=self._next_gid,
            members=members,
            color=(self._next_gid - 1) % RULE_COLOR_COUNT,
        )
        self._next_gid += 1
        self.groups.append(group)
        self._refresh_rules()
        names = " - ".join(self.students[i] for i in members)
        added = len(pairs) - len(skipped)
        detail = f"新增 {added} 对成对规则"
        if skipped:
            detail += f"，{len(skipped)} 对已存在"
        self.ui.status_label.setText(
            f"已添加第 {len(self.groups)} 组：{names}（{detail}）"
        )
        self._schedule_auto_generate()

    def _remove_group(self, gid: int):
        before = len(self.groups)
        self.groups = [g for g in self.groups if g.gid != int(gid)]
        if len(self.groups) != before:
            if self._editing_gid == int(gid):
                self._finish_group_edit()
            self._refresh_rules()
            self.ui.status_label.setText("已删除该组规则")
            self._schedule_auto_generate()

    def _undo_group(self):
        if not self.groups:
            self.ui.flash_hint("没有可撤销的规则", warn=False)
            return
        group = self.groups.pop()
        if self._editing_gid == group.gid:
            self._finish_group_edit()
        self._refresh_rules()
        self.ui.status_label.setText(f"已撤销第 {group.gid} 组规则")
        self._schedule_auto_generate()

    def _clear_groups(self):
        if not self.groups:
            return
        self.groups.clear()
        if self._editing_gid is not None:
            self._finish_group_edit()
        self._refresh_rules()
        self.ui.status_label.setText("已清空全部规则")
        self._schedule_auto_generate()

    def _refresh_rules(self):
        """重建左侧色条 / 规则列表 / 统计，并同步座位卡色点映射。"""
        color_map: Dict[int, List[int]] = {}
        for group in self.groups:
            for member in group.members:
                color_map.setdefault(member, []).append(group.color)
        self._color_map = color_map
        self._constrained = set(color_map)

        self.ui.set_student_colors(color_map)
        self.ui.set_rule_items([
            {
                "gid": g.gid,
                "color": g.color,
                "pairs": g.pair_count,
                "text": " - ".join(self.students[i] for i in g.members),
            }
            for g in self.groups
        ])
        self.ui.rule_label.setText(f"{len(self.groups)} 组 · {len(self._forbidden_pairs())} 对")
        self.ui.undo_btn.setEnabled(bool(self.groups))
        self.ui.clear_btn.setEnabled(bool(self.groups))
        self.ui.student_list.viewport().update()
        # 规则变化后刷新已生成座位卡上的色点（布局不变，只更新标记）
        if self._base_solution is not None and self.current_rows and self.current_cols:
            week = self.ui.week_combo.currentIndex() if self._rotation[2] > 1 else 0
            self._show_week(week)

    def _apply_filter(self, keyword: str):
        kw = (keyword or "").strip().lower()
        for row in range(self.ui.student_list.count()):
            item = self.ui.student_list.item(row)
            item.setHidden(bool(kw) and kw not in item.text().lower())

    def _forbidden_pairs(self) -> Set[frozenset]:
        """所有组展开后的成对规则：一条 = 两名学生不能相邻。"""
        pairs: Set[frozenset] = set()
        for group in self.groups:
            members = group.members
            for i, a in enumerate(members):
                for b in members[i + 1:]:
                    pairs.add(frozenset((a, b)))
        return pairs

    # ================================================================ 网格
    def _on_grid_changed(self):
        self._seat_snapshot = None  # 座位编号已变，旧快照作废
        rows = self.ui.rows_spinbox.value()
        cols = self.ui.cols_spinbox.value()
        # 座位数量增减：按坐标保留已选座位，缩小时自动丢弃越界项
        self._remap_excluded_seats(self._grid_rows, self._grid_cols, rows, cols)
        self._grid_rows, self._grid_cols = rows, cols
        self._update_grid_preview()
        self._schedule_auto_generate()

    def _on_rotation_toggled(self, checked: bool):
        """勾选后才展开方向 / 步长 / 周数设置"""
        self.ui.set_rotation_enabled(checked)
        if not checked:
            # 收起轮换：按单周展示，避免「没勾选却导出多周」
            self._rotation = (0, 0, 1)
            self._week_violations = []
            self.ui.clear_week_selector()
            if self._base_solution is not None:
                self._show_week(0)
                rows, cols = self.current_rows, self.current_cols
                seats = rows * cols
                self.ui.stats_label.setText(
                    f"{rows}×{cols} = {seats} 座 · 学生 {len(self.students)} 人 · 空位 {seats - len(self.students)}"
                )
                self.ui.status_label.setText("已按单周显示；正在自动更新座位表")
        self._schedule_auto_generate()

    def _rotation_settings(self, rows: int, cols: int) -> Tuple[int, int, int]:
        """读取「每周轮换」配置，返回 (行位移, 列位移, 周数)。

        未勾选 -> (0, 0, 1)；方向选「无」-> 该轴不位移。
        位移取模，负值（向前 / 向左）也归一到等价的正位移。
        """
        if not self.ui.rotate_check.isChecked():
            return 0, 0, 1
        dr = self.ROW_DIRS.get(self.ui.rotate_row_combo.currentText(), 0) * self.ui.rotate_row_step.value()
        dc = self.COL_DIRS.get(self.ui.rotate_col_combo.currentText(), 0) * self.ui.rotate_col_step.value()
        dr %= rows
        dc %= cols
        weeks = rotation_weeks(rows, cols, dr, dc, self.ui.rotate_weeks.value())
        return dr, dc, weeks

    def _update_grid_preview(self):
        """行列变化时立即重画空网格，避免用户点生成后才发现列数不对"""
        self.ui.clear_seat_animations()
        rows = self.ui.rows_spinbox.value()
        cols = self.ui.cols_spinbox.value()
        # 网格变了，旧的基准解、矩阵与导出一律作废
        self.current_matrix = None
        self.ui.save_btn.setEnabled(False)
        self._base_solution = None
        self._rotation = (0, 0, 1)
        self._week_violations = []
        self.ui.clear_week_selector()
        self.ui.build_seat_table(rows, cols)
        for r in range(rows):
            for c in range(cols):
                seat = r * cols + c
                if seat in self.excluded_seats:
                    self.ui.set_seat_cell(r, c, BLOCKED_SEAT_LABEL, kind="blocked")
                else:
                    self.ui.set_seat_cell(r, c, EMPTY, kind="empty")
        seats = rows * cols
        available = max(0, seats - len(self.excluded_seats))
        n = len(self.students) - len(self.excluded_students)
        rot_note = ""
        if self.ui.rotate_check.isChecked():
            _, _, weeks = self._rotation_settings(rows, cols)
            rot_note = " · 轮换无位移" if weeks == 1 else f" · 推演 {weeks} 周"
        extra = (f" · 禁用 {len(self.excluded_seats)} 座" if self.excluded_seats else "")
        extra += f" · 排除 {len(self.excluded_students)} 人" if self.excluded_students else ""
        if n and n > available:
            self.ui.stats_label.setText(
                f"{rows}×{cols} = {seats} 座{extra} · 学生 {n} 人超出可用座位 {n - available} 个"
            )
            self.ui.stats_label.setProperty("state", "warn")
        else:
            self.ui.stats_label.setText(
                f"{rows}×{cols} = {seats} 座"
                + (f" · 空位 {available - n}" if n else "")
                + extra
                + rot_note
            )
            self.ui.stats_label.setProperty("state", "")
        self.ui.stats_label.style().unpolish(self.ui.stats_label)
        self.ui.stats_label.style().polish(self.ui.stats_label)

    # ================================================================ 生成
    def generate_seats(self, auto: bool = False):
        # 硬性重入保护：按钮禁用只是第一道防线，快速连点 / 键盘回车仍可能进来。
        # 重复起线程会覆盖引用，导致仍在运行的 QThread 被回收而崩溃。
        if self.optimization_thread is not None:
            return
        if not auto:
            # 用户主动生成：取消待执行的自动更新，按当前选择的算法跑
            self._auto_timer.stop()
            self._auto_pending = False

        if not self.file_path or not self.students:
            if not auto:
                QMessageBox.warning(self.ui, "提示", "请先选择学生名单 Excel 文件。")
            return

        rows = self.ui.rows_spinbox.value()
        cols = self.ui.cols_spinbox.value()
        seats = rows * cols
        blocked = sorted(s for s in self.excluded_seats if 0 <= s < seats)
        available = seats - len(blocked)
        active = self._active_students()
        n = len(active)
        if n == 0:
            msg = "所有学生都被排除，没有可安排的学生。"
            if auto:
                self.ui.status_label.setText("自动更新暂停：" + msg)
                self.ui.flash_hint("没有可安排的学生，自动更新已暂停", warn=True)
            else:
                QMessageBox.warning(self.ui, "提示", msg)
            return
        if n > available:
            msg = (
                f"需要安排 {n} 名学生，可用座位只有 {available} 个"
                f"（{rows}×{cols} = {seats} 座，已禁用 {len(blocked)} 座）。"
            )
            if auto:
                self.ui.status_label.setText("自动更新暂停：" + msg)
                self.ui.flash_hint("座位不足，自动更新已暂停", warn=True)
            else:
                QMessageBox.warning(
                    self.ui,
                    "座位不足",
                    msg + "\n请增加行数或列数、减少学生名单，或恢复被排除的座位。",
                )
            return

        pairs = self._solver_pairs(active)
        label = self.ui.algorithm_combo.currentText()
        # 自动更新固定用最快的 TS，手动生成才按用户选择的算法
        algo = "TS" if auto else label.split()[0]
        algo_label = "TS（自动预览）" if auto else label
        dr, dc, weeks = self._rotation_settings(rows, cols)
        self._pending_rotation = (dr, dc, weeks)
        self._infeasible = False

        self._set_busy(True, auto=auto)
        self.ui.progress_bar.setValue(0)
        run_text = (
            f"正在自动更新 · {algo_label}…" if auto else f"正在运行 {label}…"
        ) + (f"（推演 {weeks} 周）" if weeks > 1 else "")
        if algo == "CPSAT" and not cp_available():
            run_text += " · CP-SAT 不可用，按禁忌搜索运行"
        self.ui.status_label.setText(run_text)

        pairs_roster = self._forbidden_pairs()
        thread = OptimizationThread(
            algo,
            n,
            pairs,
            rows,
            cols,
            dr,
            dc,
            weeks,
            blocked_seats=blocked,
            time_budget=0.6 if auto else None,
        )
        thread.progress.connect(self._on_progress)
        thread.result.connect(
            lambda res: self._on_result(
                res, rows, cols, pairs_roster, active, blocked, algo_label, auto
            )
        )
        thread.error.connect(self._on_error)
        thread.infeasible.connect(self._on_infeasible)
        # QThread.finished 在 run() 完全退出后发出，用它做真正的清理，
        # 避免线程对象在 still-running 状态下被 Python 回收而崩溃。
        thread.finished.connect(self._on_thread_finished)
        self.optimization_thread = thread
        thread.start()

    def _set_busy(self, busy: bool, auto: bool = False):
        # 自动预览不锁输入：用户继续拖行列 / 改规则时，后台会自动取消并重算
        locked = busy and not auto
        self.ui.generate_btn.setEnabled(not busy)
        self.ui.file_btn.setEnabled(not busy)
        for w in (
            self.ui.rows_spinbox,
            self.ui.cols_spinbox,
            self.ui.algorithm_combo,
            self.ui.rotate_check,
            self.ui.student_list,
            self.ui.rule_list,
            self.ui.rotate_row_combo,
            self.ui.rotate_row_step,
            self.ui.rotate_col_combo,
            self.ui.rotate_col_step,
            self.ui.rotate_weeks,
            self.ui.week_combo,
            self.ui.edit_done_btn,
        ):
            w.setEnabled(not locked)
        self.ui.pending_btn.setEnabled(
            (not locked) and len(self.ui.student_list.pending_indices()) >= 2
        )
        has_rules = bool(self.groups)
        self.ui.undo_btn.setEnabled((not locked) and has_rules)
        self.ui.clear_btn.setEnabled((not locked) and has_rules)
        self.ui.progress_bar.setVisible(busy)

    def _on_infeasible(self, flag: bool):
        """求解器证明了「无零冲突解」：在结果渲染前先记下，供状态栏说明。"""
        self._infeasible = bool(flag)

    def _on_progress(self, value: float):
        self.ui.progress_bar.setValue(int(value))

    def _on_error(self, msg: str):
        self.ui.status_label.setText("优化失败")
        QMessageBox.critical(self.ui, "优化失败", msg)

    def _on_thread_finished(self):
        """线程已完全退出：此时才安全释放引用并恢复控件。"""
        thread, self.optimization_thread = self.optimization_thread, None
        if thread is not None:
            thread.wait()
            thread.deleteLater()
        self._set_busy(False)
        if self._auto_pending:
            self._auto_pending = False
            self._auto_timer.stop()
            self._auto_generate()

    def shutdown(self):
        """程序退出前调用：取消并等待后台线程，避免退出时崩溃。"""
        thread = self.optimization_thread
        if thread is not None and thread.isRunning():
            thread.stop()
            thread.wait(5000)

    # ---------------------------------------------------------------- 逐周
    def _week_solution(self, k: int) -> List[int]:
        """第 k+1 周的解：旋转 + 空位后靠；禁用座位每周保持空缺。"""
        rows, cols = self.current_rows, self.current_cols
        dr, dc, _ = self._rotation
        if self._base_solution is None:
            return []
        n_empty = sum(1 for v in self._base_solution if v < 0)
        return week_layout(
            self._base_solution,
            rows,
            cols,
            dr,
            dc,
            k,
            n_empty,
            blocked_seats=sorted(self.excluded_seats),
        )

    def _on_result(
        self,
        solution: List[int],
        rows: int,
        cols: int,
        pairs: Set[frozenset],
        active: List[int],
        blocked: List[int],
        algo_label: str,
        auto: bool = False,
    ):
        # 计算期间输入又变了：丢弃过期结果，等自动重算按最新状态出图
        if (rows, cols) != (
            self.ui.rows_spinbox.value(),
            self.ui.cols_spinbox.value(),
        ):
            return
        if list(active) != self._active_students():
            return
        if set(pairs) != self._forbidden_pairs():
            return
        if set(blocked) != {s for s in self.excluded_seats if 0 <= s < rows * cols}:
            return
        dr, dc, weeks = self._pending_rotation
        if (dr, dc, weeks) != self._rotation_settings(rows, cols):
            return  # 计算期间轮换参数变了，等自动重算
        # 求解器返回紧凑学生编号，这里换回名单索引
        solution = [active[v] if v >= 0 else -1 for v in solution]
        n_empty = max(0, rows * cols - len(blocked) - len(active))
        # 逐周校验：换座后的布局会不会把禁止配对凑到一起
        self._week_violations = [
            verify_layout(
                week_layout(
                    solution,
                    rows,
                    cols,
                    dr,
                    dc,
                    k,
                    n_empty,
                    blocked_seats=blocked,
                ),
                pairs,
                rows,
                cols,
            )
            for k in range(weeks)
        ]
        self._base_solution = list(solution)
        self._rotation = (dr, dc, weeks)
        self.current_rows = rows
        self.current_cols = cols

        if weeks > 1:
            self.ui.set_week_options([
                f"第 {k + 1} 周" + (f" · {len(v)} 处" if v else "")
                for k, v in enumerate(self._week_violations)
            ])
        else:
            self.ui.clear_week_selector()

        self._show_week(0)
        self.ui.save_btn.setEnabled(True)

        seats = rows * cols
        available = seats - len(blocked)
        empty = max(0, available - len(active))
        head = "已自动更新" if auto else "已生成"
        total_conflicts = sum(len(v) for v in self._week_violations)
        bad_weeks = [k + 1 for k, v in enumerate(self._week_violations) if v]

        if total_conflicts:
            self.ui.stats_label.setProperty("state", "warn")
            where = f"第 {'、'.join(map(str, bad_weeks))} 周 · " if weeks > 1 else ""
            if self._infeasible:
                scope = (
                    f"{len(self.groups)} 组规则（{len(pairs)} 对约束）"
                    + (f" × {weeks} 周轮换" if weeks > 1 else "")
                    + " 不存在零冲突方案"
                )
                self.ui.status_label.setText(
                    f"已证明无解 · {algo_label} · {scope}，最优仍余 {total_conflicts} 处违规；"
                    "建议减少勾选人数或缩短推演周数"
                )
            else:
                self.ui.status_label.setText(
                    f"{head} · {algo_label} · {where}仍有 {total_conflicts} 对禁止配对相邻（已用红框标出）"
                )
        else:
            self.ui.stats_label.setProperty("state", "ok")
            self.ui.status_label.setText(
                f"{head} · {algo_label} · {weeks} 周轮换内无禁止配对相邻"
                if weeks > 1
                else f"{head} · {algo_label} · 全部约束满足"
            )

        stats = f"{rows}×{cols} = {seats} 座 · 学生 {len(active)} 人 · 空位 {empty}"
        if blocked:
            stats += f" · 禁用 {len(blocked)} 座"
        if self.excluded_students:
            stats += f" · 排除 {len(self.excluded_students)} 人"
        if weeks > 1:
            stats += f" · 轮换 {weeks} 周"
        self.ui.stats_label.setText(stats)
        self.ui.stats_label.style().unpolish(self.ui.stats_label)
        self.ui.stats_label.style().polish(self.ui.stats_label)

    def _build_matrix(self, layout: List[int], rows: int, cols: int) -> List[List[str]]:
        matrix: List[List[str]] = []
        for r in range(rows):
            row: List[str] = []
            for c in range(cols):
                seat = r * cols + c
                if seat in self.excluded_seats:
                    row.append(BLOCKED_SEAT_LABEL)
                else:
                    value = layout[seat]
                    row.append(EMPTY if value < 0 else self.students[value])
            matrix.append(row)
        return matrix

    def _show_week(self, index: int):
        """切换查看第 index+1 周（index 从 0 起）"""
        if self._base_solution is None:
            return
        rows, cols = self.current_rows, self.current_cols
        dr, dc, weeks = self._rotation
        index = max(0, min(int(index), weeks - 1))
        layout = self._week_solution(index)
        matrix = self._build_matrix(layout, rows, cols)
        violations = self._week_violations[index] if index < len(self._week_violations) else []

        self.current_matrix = matrix
        self._render(matrix, layout, {idx for pair in violations for idx in pair})

        if weeks > 1:
            self.ui.week_combo.blockSignals(True)
            self.ui.week_combo.setCurrentIndex(index)
            self.ui.week_combo.blockSignals(False)

    def _render(
        self,
        matrix: List[List[str]],
        solution: List[int],
        violating_seats: Set[int],
    ):
        rows, cols = len(matrix), len(matrix[0])
        self.ui.build_seat_table(rows, cols)
        state: Dict[int, Tuple[str, str]] = {}
        for r in range(rows):
            for c in range(cols):
                idx = r * cols + c
                if idx in self.excluded_seats:
                    state[idx] = (BLOCKED_SEAT_LABEL, "blocked")
                    self.ui.set_seat_cell(r, c, BLOCKED_SEAT_LABEL, kind="blocked")
                    continue
                name = matrix[r][c]
                is_empty = solution[idx] < 0
                kind = "empty" if is_empty else "student"
                state[idx] = (name, kind)
                self.ui.set_seat_cell(
                    r,
                    c,
                    name,
                    kind=kind,
                    banned=(not is_empty) and solution[idx] in self._constrained,
                    violation=idx in violating_seats,
                    colors=self._color_map.get(solution[idx], []) if not is_empty else [],
                )
        changed = [
            idx
            for idx, value in state.items()
            if value[1] != "blocked"  # 禁用座位不闪
            and self._seat_snapshot is not None
            and self._seat_snapshot.get(idx) != value
        ]
        self._seat_snapshot = state
        if changed:
            self.ui.flash_seats(changed)

    # ================================================================ 导出
    def save_seats(self):
        if not self.current_matrix:
            QMessageBox.warning(self.ui, "提示", "请先生成座位表。")
            return

        path, _ = QFileDialog.getSaveFileName(
            self.ui, "导出座位表", "座位表.xlsx", "Excel (*.xlsx)"
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"

        try:
            rows, cols = self.current_rows, self.current_cols
            weeks = self._rotation[2]
            headers = []
            for c in range(cols):
                group, side = divmod(c, 2)
                headers.append(f"第{group + 1}组-{'A' if side == 0 else 'B'}")
            index = [f"第{r + 1}排" for r in range(rows)]
            # 有轮换时每周一个工作表，导出的就是完整的轮换方案
            with pd.ExcelWriter(path) as writer:
                for k in range(max(1, weeks)):
                    layout = self._week_solution(k)
                    matrix = (
                        self._build_matrix(layout, rows, cols)
                        if layout
                        else self.current_matrix
                    )
                    df = pd.DataFrame(matrix, index=index, columns=headers)
                    sheet = f"第{k + 1}周" if weeks > 1 else "座位表"
                    if weeks > 1 and self._week_violations[k]:
                        sheet += f"（{len(self._week_violations[k])}处冲突）"
                    df.to_excel(writer, sheet_name=sheet[:31], index=True)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self.ui, "导出失败", f"写入 Excel 失败：\n{exc}")
            return

        self.ui.status_label.setText(f"已导出：{os.path.basename(path)}")
        tip = f"座位表已保存到：\n{path}"
        if self._rotation[2] > 1:
            tip += f"\n\n已按 {self._rotation[2]} 周分别写入工作表。"
        QMessageBox.information(self.ui, "导出成功", tip)
