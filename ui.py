# -*- coding: utf-8 -*-
"""界面层：布局 + 自绘委托。

设计要点
--------
* 单元格 / 列表项的着色全部走自绘委托（QStyledItemDelegate），颜色只从
  主题调色板读取。旧版用 ``QTableWidgetItem.setBackground`` 被 QSS 的
  ``::item`` 规则覆盖，是深色模式「浅底浅字」和列表红底失效的根因。
* 座位渲染成圆角「座位卡」，违规的禁止配对用描边标出，而不是整格涂色。
* 主题切换后调用 ``refresh_theme()`` 触发重绘即可，不需要重建控件。
"""

from __future__ import annotations

import math
import time

from typing import Any, Callable, Dict, Optional

from PyQt5.QtCore import QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStyledItemDelegate,
    QStyle,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)
from PyQt5.QtWidgets import QShortcut  # noqa: E402
from PyQt5.QtGui import QKeySequence  # noqa: E402

# 座位单元格的自定义数据角色
ROLE_KIND = Qt.UserRole + 1       # "student" | "empty"
ROLE_BANNED = Qt.UserRole + 2     # bool，是否被任何规则约束
ROLE_VIOLATION = Qt.UserRole + 3  # bool
ROLE_GROUP = Qt.UserRole + 4      # int，座位小组序号
# 学生行 / 座位卡：所属规则组的颜色下标列表（调色板 rule_* 的下标）
ROLE_COLORS = Qt.UserRole + 5     # list[int]
# 规则行
ROLE_RULE_ID = Qt.UserRole + 6    # int，组 id
ROLE_RULE_COLOR = Qt.UserRole + 7 # int，颜色下标
ROLE_RULE_PAIRS = Qt.UserRole + 8 # int，该组拆出的成对规则数
ROLE_PENDING = Qt.UserRole + 9    # bool，是否在「待成组」队列里（Ctrl 跳选）
ROLE_EXCLUDED = Qt.UserRole + 10  # bool，该生不安排座位（右键排除）
ROLE_EDITABLE = Qt.UserRole + 11   # bool，规则编辑模式下显示勾选框
ROLE_CHECKED = Qt.UserRole + 12    # bool，该生属于正在编辑的规则组
ROLE_SEAT = Qt.UserRole + 13       # int，座位号（供变更动画按座位索引定位）


def _rounded(rect: QRect, radius: int) -> QPainterPath:
    """圆角矩形路径。注意 addRoundedRect 只接受 QRectF。"""
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), float(radius), float(radius))
    return path


def _elide(text: str, font: QFont, width: int) -> str:
    from PyQt5.QtGui import QFontMetrics

    return QFontMetrics(font).elidedText(text, Qt.ElideRight, width)


# ====================================================================== 列表控件
class StudentListWidget(QListWidget):
    """拖动框选多名学生成组。

    交互约定（对应「单人不能成组」）：

    * 单击：只高亮该行，不改规则；
    * 拖动：橡皮筋框选，松开时发 ``groupDragged(rows)``（≥2 行）；
    * 只框到 1 行就松手：发 ``singleDragged()``，由 logic 提示并阻止；
    * Ctrl + 单击：切换该行的「待成组」状态（可跳着选）；
    * Ctrl + 拖动：把框住的行整段加入「待成组」，不改动已有队列；
    * 每次框选都是**新的一组**，不保留上次选择，所以「松开后再次点击或拖动」
      天然就是在建下一组。
    """

    groupDragged = pyqtSignal(list)
    singleDragged = pyqtSignal()
    pendingChanged = pyqtSignal(int)   # 待成组人数
    commitRequested = pyqtSignal()     # 回车提交待成组队列
    memberToggled = pyqtSignal(int)    # 编辑规则组时，点击某行切换是否属于该组
    editDoneRequested = pyqtSignal()   # 编辑模式按 Esc

    DRAG_THRESHOLD = 6

    def __init__(self, palette_getter=None, parent=None):
        super().__init__(parent)
        self._palette = palette_getter or (lambda: {})
        self._press = None
        self._dragging = False
        self._band = QRect()
        self._band_rows = []
        self._drag_ctrl = False   # 本次拖动是否按着 Ctrl：加到待成组而非成组
        self._press_idx = None    # 按下行的学生索引，Ctrl+单击松手时用
        # 待成组队列：存学生索引（不是行号），搜索过滤后也不会错位
        self._pending = []
        self._editable = False
        # 鼠标事件落在 viewport 上，跟踪必须开在这里，否则收不到 move
        self.viewport().setMouseTracking(True)

    # ---------------------------------------------------------- 框选
    def _rows_in_band(self, rect: QRect) -> list:
        rows = []
        for row in range(self.count()):
            item = self.item(row)
            if item is None or item.isHidden():
                continue
            if self.visualItemRect(item).intersects(rect):
                rows.append(row)
        return rows

    def _reset_band(self):
        self._press = None
        self._dragging = False
        self._band = QRect()
        self._band_rows = []
        self._drag_ctrl = False
        self._press_idx = None
        self.viewport().update()

    def set_editable(self, editable: bool):
        """规则编辑模式：整行点击 = 切换勾选，不再触发拖动成组。"""
        self._editable = bool(editable)
        self.viewport().setCursor(
            Qt.PointingHandCursor if self._editable else Qt.ArrowCursor
        )

    def mousePressEvent(self, event):
        index = self.indexAt(event.pos())
        if self._editable and event.button() == Qt.LeftButton and index.isValid():
            self.setFocus()  # 让 Esc 能结束编辑
            item = self.item(index.row())
            idx = item.data(Qt.UserRole) if item is not None else None
            if idx is not None:
                self.memberToggled.emit(int(idx))
            event.accept()
            return
        if event.button() == Qt.LeftButton and index.isValid():
            item = self.item(index.row())
            self._press = event.pos()
            self._dragging = False
            self._band_rows = []
            # 先记下 Ctrl 状态：松手时没拖动 = Ctrl+单击（切换），
            # 拖动过 = Ctrl+拖动（整段加入待成组）
            self._drag_ctrl = bool(event.modifiers() & Qt.ControlModifier)
            self._press_idx = item.data(Qt.UserRole) if item is not None else None
            if not self._drag_ctrl:
                self.clearSelection()
                self.setCurrentIndex(index)
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if self._editable:
            if event.key() == Qt.Key_Escape:
                self.editDoneRequested.emit()
                event.accept()
                return
            if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                event.accept()
                return
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.commitRequested.emit()
            event.accept()
            return
        if event.key() == Qt.Key_Escape:
            self.clear_pending()
            event.accept()
            return
        super().keyPressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is not None:
            if not self._dragging:
                if (event.pos() - self._press).manhattanLength() >= self.DRAG_THRESHOLD:
                    self._dragging = True
                    if not self._drag_ctrl:
                        self.clearSelection()
            if self._dragging:
                self._band = QRect(self._press, event.pos()).normalized()
                self._band_rows = self._rows_in_band(self._band)
                self.viewport().update()
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._press is not None:
            rows, dragging = self._band_rows, self._dragging
            ctrl, press_idx = self._drag_ctrl, self._press_idx
            self._reset_band()
            if ctrl:
                # Ctrl+拖动：整段加入待成组；原地松手按 Ctrl+单击处理
                if dragging:
                    indices = []
                    for row in rows:
                        item = self.item(row)
                        if item is not None:
                            indices.append(item.data(Qt.UserRole))
                    self.add_to_pending(indices)
                elif press_idx is not None:
                    self.toggle_pending(press_idx)
                event.accept()
                return
            if dragging:
                self.clearSelection()
                if len(rows) >= 2:
                    self.groupDragged.emit(rows)
                else:
                    self.singleDragged.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # ---------------------------------------------------------- 跳选
    def pending_indices(self) -> list:
        return list(self._pending)

    def toggle_pending(self, index: int):
        if index in self._pending:
            self._pending.remove(index)
        else:
            self._pending.append(index)
        self._apply_pending()

    def add_to_pending(self, indices: list):
        """整段加入待成组（Ctrl+拖动）：已在队列里的不重复添加。"""
        added = False
        for index in indices:
            if index is not None and index not in self._pending:
                self._pending.append(index)
                added = True
        if added:
            self._apply_pending()

    def clear_pending(self):
        if not self._pending:
            return
        self._pending.clear()
        self._apply_pending()

    def _apply_pending(self):
        pending = set(self._pending)
        for row in range(self.count()):
            item = self.item(row)
            if item is None:
                continue
            item.setData(ROLE_PENDING, item.data(Qt.UserRole) in pending)
        self.viewport().update()
        self.pendingChanged.emit(len(self._pending))

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self._band.isValid():
            return
        pal = self._palette()
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.Antialiasing, True)
        band_color = QColor(pal.get("primary", "#3b6ef0"))
        fill = QColor(band_color)
        fill.setAlpha(36)
        painter.fillRect(self._band, fill)
        painter.setPen(QPen(band_color, 1, Qt.DashLine))
        painter.drawRect(self._band.adjusted(0, 0, -1, -1))
        painter.end()


# ====================================================================== 列表委托
class StudentItemDelegate(QStyledItemDelegate):
    """学生名单项：左侧规则色条 + 选中 / 悬停高亮。"""

    ROW_HEIGHT = 38

    def __init__(self, palette_getter: Callable[[], Dict[str, Any]], parent=None):
        super().__init__(parent)
        self._palette = palette_getter

    def sizeHint(self, option, index) -> QSize:
        return QSize(option.rect.width(), self.ROW_HEIGHT)

    def paint(self, painter: QPainter, option, index):
        pal = self._palette()
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        colors = [int(c) for c in (index.data(ROLE_COLORS) or [])]
        pending = bool(index.data(ROLE_PENDING))
        excluded = bool(index.data(ROLE_EXCLUDED))
        editable = bool(index.data(ROLE_EDITABLE))
        checked = bool(index.data(ROLE_CHECKED))

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = option.rect.adjusted(6, 3, -6, -3)
        if selected:
            bg, border, width = QColor(pal["item_selected"]), QColor(pal["item_selected"]), 1
        elif pending:
            bg, border, width = QColor(pal["item_selected"]), QColor(pal["primary"]), 2
        elif hovered:
            bg, border, width = QColor(pal["item_hover"]), QColor(pal["item_hover"]), 1
        else:
            bg = QColor(0, 0, 0, 0)
            border = QColor(pal["card_border"] if colors else pal["item_hover"])
            width = 1

        if bg.alpha() > 0:
            painter.fillPath(_rounded(rect, 6), bg)
        if selected or hovered or colors or pending:
            painter.setPen(QPen(border, width))
            painter.drawPath(_rounded(rect, 6))

        # 待成组的行：右侧画个勾，和「已选」区分开
        if pending:
            pen = QPen(QColor(pal["primary"]), 2)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            tick = QPainterPath()
            cx = rect.right() - 14
            cy = rect.center().y()
            tick.moveTo(cx - 5, cy)
            tick.lineTo(cx - 1, cy + 4)
            tick.lineTo(cx + 5, cy - 4)
            painter.drawPath(tick)

        # 规则编辑模式：左侧勾选框（勾选 = 属于正在编辑的组）
        left = rect.left() + 6
        if editable:
            box = QRect(left, rect.center().y() - 7, 14, 14)
            if checked:
                painter.fillPath(_rounded(box, 3), QColor(pal["primary"]))
                pen = QPen(QColor(pal.get("check_checked_fg", "#ffffff")), 2)
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                painter.setPen(pen)
                tick = QPainterPath()
                tick.moveTo(box.left() + 3, box.center().y())
                tick.lineTo(box.left() + 6, box.bottom() - 4)
                tick.lineTo(box.right() - 3, box.top() + 4)
                painter.drawPath(tick)
            else:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor(pal["card_border"]), 1))
                painter.drawPath(_rounded(box, 3))
            left = box.right() + 8

        # 左侧色条：一名学生在多组里时按段堆叠（最多 4 段）
        rule_fg = pal.get("rule_fg", ["#3b6ef0"])
        if colors:
            bar = QRect(left, rect.top() + 5, 5, max(6, rect.height() - 10))
            shown = colors[:4]
            seg = bar.height() / max(1, len(shown))
            for i, c in enumerate(shown):
                seg_rect = QRect(
                    bar.left(),
                    int(bar.top() + i * seg),
                    bar.width(),
                    max(1, int(seg) + (1 if i == len(shown) - 1 else 0)),
                )
                painter.fillRect(seg_rect, QColor(rule_fg[c % len(rule_fg)]))
            left = bar.right() + 8

        # 姓名（被排除的学生：灰色 + 删除线）
        font = QFont(option.font)
        if excluded:
            font.setStrikeOut(True)
        painter.setFont(font)
        if excluded:
            painter.setPen(QColor(pal["empty_text"]))
        elif selected:
            painter.setPen(QColor(pal["item_selected_text"]))
        else:
            painter.setPen(QColor(pal["text"]))

        text_rect = QRect(left + 4, rect.top(), rect.right() - left - 10, rect.height())
        painter.drawText(
            text_rect,
            Qt.AlignVCenter | Qt.AlignLeft,
            _elide(str(index.data(Qt.DisplayRole) or ""), font, text_rect.width()),
        )
        painter.restore()


# ====================================================================== 座位委托
class SeatItemDelegate(QStyledItemDelegate):
    """座位卡：小组底色 + 规则色点 + 违规红描边 / 空位。"""

    def __init__(
        self,
        palette_getter: Callable[[], Dict[str, Any]],
        anim_progress: Optional[Callable[[int], Optional[float]]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self._palette = palette_getter
        self._anim_progress = anim_progress

    def sizeHint(self, option, index) -> QSize:
        return QSize(96, 54)

    def paint(self, painter: QPainter, option, index):
        pal = self._palette()
        kind = index.data(ROLE_KIND) or "student"
        banned = bool(index.data(ROLE_BANNED))
        violation = bool(index.data(ROLE_VIOLATION))
        group = int(index.data(ROLE_GROUP) or 0)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = option.rect.adjusted(4, 4, -4, -4)
        path = _rounded(rect, 8)

        if kind == "blocked":
            # 被排除的座位：不安排人员，用灰底 + 斜线区分于普通空位
            bg = QColor(pal["empty_bg"])
            fg = QColor(pal["empty_text"])
            border = QColor(pal["card_border"])
            border_width = 1
            dashed = True
        elif kind == "empty":
            bg = QColor(pal["empty_bg"])
            fg = QColor(pal["empty_text"])
            border = QColor(pal["card_border"])
            border_width = 1
            dashed = True
        else:
            # 规则不再整卡涂红：一律保留小组底色，规则靠右上角色点表示；
            # 只有当前仍相邻的违规对用红色粗描边提醒。
            g = group % len(pal["group_bg"])
            bg = QColor(pal["group_bg"][g])
            fg = QColor(pal["group_text"][g])
            border = QColor(pal["violation"] if violation else pal["group_border"][g])
            border_width = 2 if violation else 1
            dashed = False

        painter.fillPath(path, bg)
        pen = QPen(border, border_width)
        if dashed:
            pen.setStyle(Qt.DashLine)
        painter.setPen(pen)
        painter.drawPath(path)

        # 座位内容刚变化：约半秒的蓝色呼吸光晕，播完自动结束
        seat = index.data(ROLE_SEAT)
        if (
            kind != "blocked"  # 禁用座位不参与变更动画
            and seat is not None
            and self._anim_progress is not None
        ):
            progress = self._anim_progress(int(seat))
            if progress is not None:
                fade = math.sin(math.pi * max(0.0, min(1.0, progress)))
                glow = QColor(pal.get("primary", "#3b6ef0"))
                glow.setAlpha(int(52 * fade))
                painter.fillPath(path, glow)
                ring = QColor(pal.get("primary", "#3b6ef0"))
                ring.setAlpha(int(235 * fade))
                painter.setPen(QPen(ring, 2))
                painter.drawPath(path)

        if kind == "blocked":
            painter.setPen(QPen(QColor(pal["empty_text"]), 1.5))
            painter.drawLine(
                rect.left() + 10, rect.bottom() - 9, rect.right() - 10, rect.top() + 9
            )

        font = QFont(option.font)
        font.setBold(banned)
        if kind == "empty":
            font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
        painter.setFont(font)
        painter.setPen(fg)
        text = str(index.data(Qt.DisplayRole) or "")
        painter.drawText(rect, Qt.AlignCenter, _elide(text, font, rect.width() - 8))

        # 右上角色点：这名学生被哪几组规则约束，一眼可见
        colors = [int(c) for c in (index.data(ROLE_COLORS) or [])]
        if colors and kind != "empty":
            rule_fg = pal.get("rule_fg", ["#3b6ef0"])
            dot = 8  # 色点直径（原 6，太小不易辨认）
            x = rect.right() - 8
            painter.setPen(Qt.NoPen)
            for c in reversed(colors[:3]):
                painter.setBrush(QColor(rule_fg[c % len(rule_fg)]))
                painter.drawEllipse(QRect(x - dot, rect.top() + 5, dot, dot))
                x -= dot + 3
            painter.setBrush(Qt.NoBrush)
        painter.restore()


class SeatTableWidget(QTableWidget):
    """座位表：Ctrl + 左键快速切换「不安排人员」，方便连续点选一组座位。"""

    seatToggled = pyqtSignal(int)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.modifiers() & Qt.ControlModifier:
            index = self.indexAt(event.pos())
            if index.isValid():
                self.seatToggled.emit(
                    index.row() * self.columnCount() + index.column()
                )
                event.accept()
                return
        super().mousePressEvent(event)


# ====================================================================== 规则委托
class RuleItemDelegate(QStyledItemDelegate):
    """规则行：左侧色块 + 成员链 + 右侧「N 对」+ 删除叉。"""

    ROW_HEIGHT = 34
    DELETE_W = 22

    def __init__(self, palette_getter, parent=None):
        super().__init__(parent)
        self._palette = palette_getter

    def sizeHint(self, option, index) -> QSize:
        return QSize(option.rect.width(), self.ROW_HEIGHT)

    def paint(self, painter: QPainter, option, index):
        pal = self._palette()
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        color = index.data(ROLE_RULE_COLOR)
        gid = index.data(ROLE_RULE_ID)
        pairs = int(index.data(ROLE_RULE_PAIRS) or 0)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = option.rect.adjusted(2, 2, -2, -2)

        if selected:
            painter.fillPath(_rounded(rect, 5), QColor(pal["item_selected"]))
        elif hovered:
            painter.fillPath(_rounded(rect, 5), QColor(pal["item_hover"]))

        if gid is None:  # 空状态提示
            font = QFont(option.font)
            font.setPointSizeF(max(7.5, font.pointSizeF() - 0.5))
            painter.setFont(font)
            painter.setPen(QColor(pal["text_muted"]))
            painter.drawText(rect, Qt.AlignCenter,
                             _elide(str(index.data(Qt.DisplayRole) or ""), font, rect.width() - 8))
            painter.restore()
            return

        rule_fg = pal.get("rule_fg", ["#3b6ef0"])
        rule_bg = pal.get("rule_bg", ["#eaf1ff"])
        rule_border = pal.get("rule_border", ["#cfe0ff"])
        c = int(color or 0) % len(rule_fg)

        chip = QRect(rect.left() + 6, rect.center().y() - 7, 14, 14)
        painter.fillPath(_rounded(chip, 4), QColor(rule_bg[c]))
        painter.setPen(QPen(QColor(rule_border[c]), 1))
        painter.drawPath(_rounded(chip, 4))
        painter.fillRect(QRect(chip.center().x() - 3, chip.center().y() - 3, 6, 6), QColor(rule_fg[c]))

        # 删除叉（贴最右，留 4px 内边距）
        cross = QRect(rect.right() - 16, rect.center().y() - 6, 12, 12)
        pen = QPen(QColor(pal["violation"] if hovered else pal["text_muted"]), 1.6)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.drawLine(cross.topLeft(), cross.bottomRight())
        painter.drawLine(cross.topRight(), cross.bottomLeft())

        font = QFont(option.font)
        painter.setFont(font)
        painter.setPen(QColor(pal["text"]))
        tail = 40
        text_left = chip.right() + 8
        text_right = rect.right() - 26 - tail
        text_rect = QRect(text_left, rect.top(), max(10, text_right - text_left), rect.height())
        painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft,
                         _elide(str(index.data(Qt.DisplayRole) or ""), font, text_rect.width()))

        small = QFont(font)
        small.setPointSizeF(max(7.0, font.pointSizeF() - 1))
        painter.setFont(small)
        painter.setPen(QColor(pal["text_muted"]))
        count_rect = QRect(text_right + 2, rect.top(), tail, rect.height())
        painter.drawText(count_rect, Qt.AlignVCenter | Qt.AlignRight, f"{pairs} 对")
        painter.restore()


class RuleListWidget(QListWidget):
    """规则列表：点右侧叉删除该组，点其它位置选中。"""

    deleteRequested = pyqtSignal(int)

    DELETE_W = 22

    def __init__(self, palette_getter=None, parent=None):
        super().__init__(parent)
        self._palette = palette_getter or (lambda: {})

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            index = self.indexAt(event.pos())
            if index.isValid():
                item = self.item(index.row())
                gid = item.data(ROLE_RULE_ID) if item is not None else None
                rect = self.visualItemRect(item) if item is not None else QRect()
                if gid is not None and event.pos().x() >= rect.right() - 30:
                    self.deleteRequested.emit(int(gid))
                    event.accept()
                    return
        super().mousePressEvent(event)


# ====================================================================== 帮助
class ShortcutDialog(QDialog):
    """快捷操作说明：样式走主题，Esc / 「知道了」关闭。"""

    ROWS = (
        ("拖动", "在名单里按住左键拖过连续几行，松开即把这几个学生组成一组"),
        ("改行列 / 选座", "停手后自动重排右侧座位表，无需点「生成座位表」"),
        ("Ctrl + 单击", "加入或移出「待成组」——可以跳着选不相邻的学生"),
        ("Ctrl + 拖动", "把框住的一段学生一次性加入「待成组」"),
        ("Enter", "把「待成组」的学生提交为一组（≥2 人才生效，按钮同效）"),
        ("Esc", "清空「待成组」；弹窗打开时关闭弹窗"),
        ("规则行 ✕", "删除这一组规则（只影响该组，其他人不受影响）"),
        ("右键名单", "排除 / 恢复该生的座位安排（该生不参与排座）"),
        ("右键座位", "禁用 / 恢复某个座位（该座位不安排人员）"),
        ("Ctrl + 单击座位", "快速切换单个座位；连续点选可一次排除一组座位"),
        ("座位闪一下", "表示该座位内容刚刚变化，约半秒后自动结束"),
        ("右键规则", "「编辑」后本组成员会置顶，勾选 / 取消勾选即可增删；也可删除整组"),
        ("撤销 / 清空", "底部按钮：撤回上一组 / 清空全部规则"),
        ("第 N 周", "右上角下拉：逐周查看轮换后的座位"),
        ("F1", "随时打开这份快捷操作说明"),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("helpDialog")
        self.setWindowTitle("快捷操作")
        self.setModal(True)
        self.setMinimumWidth(540)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)

        title = QLabel("快捷操作")
        title.setObjectName("helpTitle")
        outer.addWidget(title)

        tip = QLabel("约束的最小单位是「两名学生不能相邻」；一组 n 人会自动拆成 n(n-1)/2 条成对规则。")
        tip.setObjectName("helpDesc")
        tip.setWordWrap(True)
        outer.addWidget(tip)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 1)
        for row, (key, desc) in enumerate(self.ROWS):
            chip = QLabel(key)
            chip.setObjectName("keyChip")
            chip.setAlignment(Qt.AlignCenter)
            chip.setSizePolicy(chip.sizePolicy().horizontalPolicy(), chip.sizePolicy().verticalPolicy())
            text = QLabel(desc)
            text.setObjectName("helpDesc")
            text.setWordWrap(True)
            grid.addWidget(chip, row, 0, Qt.AlignTop | Qt.AlignLeft)
            grid.addWidget(text, row, 1)
        outer.addLayout(grid)

        btns = QHBoxLayout()
        btns.addStretch()
        close_btn = QPushButton("知道了")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setFixedHeight(32)
        close_btn.setMinimumWidth(96)
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        outer.addLayout(btns)


# ====================================================================== 主体
class SeatAssignerUI(QWidget):
    def __init__(self, palette_getter: Optional[Callable[[], Dict[str, Any]]] = None):
        super().__init__()
        self._palette_getter = palette_getter or (lambda: {})
        self.setWindowTitle("课堂座位智慧分配系统")
        self.resize(1200, 800)
        self.setMinimumSize(980, 660)
        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.timeout.connect(self._restore_hint)
        # 座位变更动画：按座位号记录起始时间，16ms 刷新一次
        self._seat_anim: Dict[int, float] = {}
        self._seat_anim_timer = QTimer(self)
        self._seat_anim_timer.setInterval(16)
        self._seat_anim_timer.timeout.connect(self._tick_seat_anim)
        self._setup_ui()
        self._help_shortcut = QShortcut(QKeySequence("F1"), self)
        self._help_shortcut.activated.connect(self.show_shortcuts)

    # -------------------------------------------------------------- 主题
    def refresh_theme(self):
        """主题切换后重绘所有自绘控件"""
        self.student_list.viewport().update()
        self.table.viewport().update()
        self.table.horizontalHeader().viewport().update()
        self.table.verticalHeader().viewport().update()

    # -------------------------------------------------------------- 布局
    def _card(self, object_name: str = "card") -> QFrame:
        frame = QFrame()
        frame.setObjectName(object_name)
        return frame

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 12)
        root.setSpacing(12)

        # ---------- 1. 标题栏 ----------
        header = self._card("headerCard")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 14, 16, 14)
        header_layout.setSpacing(12)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.title_label = QLabel("课堂座位智慧分配系统")
        self.title_label.setObjectName("titleLabel")
        self.subtitle_label = QLabel("TS 禁忌搜索 / CP-SAT 判定 · 每周轮换推演")
        self.subtitle_label.setObjectName("subtitleLabel")
        title_box.addWidget(self.title_label)
        title_box.addWidget(self.subtitle_label)
        header_layout.addLayout(title_box)
        header_layout.addStretch()

        self.help_btn = QPushButton("?")
        self.help_btn.setObjectName("helpButton")
        self.help_btn.setCursor(Qt.PointingHandCursor)
        self.help_btn.setFixedSize(30, 30)
        self.help_btn.setToolTip("快捷操作（F1）")
        self.help_btn.clicked.connect(self.show_shortcuts)
        header_layout.addWidget(self.help_btn)

        self.theme_btn = QPushButton("深色模式")
        self.theme_btn.setObjectName("themeButton")
        self.theme_btn.setCheckable(True)
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.setFixedHeight(34)
        self.theme_btn.setMinimumWidth(104)
        header_layout.addWidget(self.theme_btn)
        root.addWidget(header)

        # ---------- 2. 工具栏 ----------
        toolbar = self._card()
        tb = QHBoxLayout(toolbar)
        tb.setContentsMargins(16, 12, 16, 12)
        tb.setSpacing(10)

        self.file_btn = QPushButton("选择学生名单")
        self.file_btn.setObjectName("fileButton")
        self.file_btn.setCursor(Qt.PointingHandCursor)
        self.file_btn.setFixedHeight(36)
        self.file_btn.setMinimumWidth(132)
        tb.addWidget(self.file_btn)

        self.file_label = QLabel("尚未选择 Excel 文件")
        self.file_label.setObjectName("fileLabel")
        self.file_label.setMinimumWidth(150)
        tb.addWidget(self.file_label, 1)

        tb.addWidget(self._vline())

        tb.addWidget(self._field_label("算法"))
        self.algorithm_combo = QComboBox()
        self.algorithm_combo.setObjectName("algorithmCombo")
        self.algorithm_combo.addItems(
            ["GA 遗传算法", "SA 模拟退火", "TS 禁忌搜索", "CPSAT 精确判定"]
        )
        # 默认用零依赖的禁忌搜索；GA / SA 保留供对比
        self.algorithm_combo.setCurrentIndex(2)
        self.algorithm_combo.setFixedHeight(36)
        self.algorithm_combo.setMinimumWidth(140)
        self.algorithm_combo.setCursor(Qt.PointingHandCursor)
        tb.addWidget(self.algorithm_combo)

        tb.addWidget(self._field_label("行"))
        self.rows_spinbox = QSpinBox()
        self.rows_spinbox.setObjectName("rowsSpinbox")
        self.rows_spinbox.setRange(1, 20)
        self.rows_spinbox.setValue(5)
        self.rows_spinbox.setFixedHeight(36)
        self.rows_spinbox.setFixedWidth(68)
        tb.addWidget(self.rows_spinbox)

        tb.addWidget(self._field_label("列"))
        self.cols_spinbox = QSpinBox()
        self.cols_spinbox.setObjectName("colsSpinbox")
        self.cols_spinbox.setRange(1, 20)
        self.cols_spinbox.setValue(8)
        self.cols_spinbox.setFixedHeight(36)
        self.cols_spinbox.setFixedWidth(68)
        tb.addWidget(self.cols_spinbox)

        tb.addWidget(self._vline())

        self.generate_btn = QPushButton("生成座位表")
        self.generate_btn.setObjectName("generateButton")
        self.generate_btn.setCursor(Qt.PointingHandCursor)
        self.generate_btn.setFixedHeight(36)
        self.generate_btn.setMinimumWidth(128)
        tb.addWidget(self.generate_btn)

        self.save_btn = QPushButton("导出 Excel")
        self.save_btn.setObjectName("saveButton")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setFixedHeight(36)
        self.save_btn.setMinimumWidth(112)
        self.save_btn.setEnabled(False)
        tb.addWidget(self.save_btn)

        root.addWidget(toolbar)

        # ---------- 2.5 轮换推演 ----------
        rotate_card = self._card()
        rc = QHBoxLayout(rotate_card)
        rc.setContentsMargins(16, 8, 16, 8)
        rc.setSpacing(8)

        self.rotate_check = QCheckBox("每周轮换座位")
        self.rotate_check.setObjectName("rotateCheck")
        self.rotate_check.setCursor(Qt.PointingHandCursor)
        rc.addWidget(self.rotate_check)

        # 勾选后才出现的设置区
        self.rotation_fields = QWidget()
        self.rotation_fields.setObjectName("rotationFields")
        rf = QHBoxLayout(self.rotation_fields)
        rf.setContentsMargins(0, 0, 0, 0)
        rf.setSpacing(8)

        rf.addWidget(self._vline())
        rf.addWidget(self._field_label("行向"))
        self.rotate_row_combo = QComboBox()
        self.rotate_row_combo.setObjectName("rotateRowCombo")
        self.rotate_row_combo.addItems(["后", "前", "无"])
        self.rotate_row_combo.setFixedHeight(30)
        self.rotate_row_combo.setFixedWidth(78)
        rf.addWidget(self.rotate_row_combo)

        rf.addWidget(self._field_label("每次"))
        self.rotate_row_step = QSpinBox()
        self.rotate_row_step.setObjectName("rotateRowStep")
        self.rotate_row_step.setRange(1, 6)
        self.rotate_row_step.setValue(1)
        self.rotate_row_step.setFixedHeight(30)
        self.rotate_row_step.setFixedWidth(64)
        rf.addWidget(self.rotate_row_step)
        rf.addWidget(self._field_label("排"))

        rf.addWidget(self._vline())
        rf.addWidget(self._field_label("列向"))
        self.rotate_col_combo = QComboBox()
        self.rotate_col_combo.setObjectName("rotateColCombo")
        self.rotate_col_combo.addItems(["右", "左", "无"])
        self.rotate_col_combo.setFixedHeight(30)
        self.rotate_col_combo.setFixedWidth(78)
        rf.addWidget(self.rotate_col_combo)

        rf.addWidget(self._field_label("每次"))
        self.rotate_col_step = QSpinBox()
        self.rotate_col_step.setObjectName("rotateColStep")
        self.rotate_col_step.setRange(1, 6)
        self.rotate_col_step.setValue(1)
        self.rotate_col_step.setFixedHeight(30)
        self.rotate_col_step.setFixedWidth(64)
        rf.addWidget(self.rotate_col_step)
        rf.addWidget(self._field_label("列"))

        rf.addWidget(self._vline())
        rf.addWidget(self._field_label("推演"))
        self.rotate_weeks = QSpinBox()
        self.rotate_weeks.setObjectName("rotateWeeks")
        self.rotate_weeks.setRange(1, 12)
        self.rotate_weeks.setValue(4)
        self.rotate_weeks.setFixedHeight(30)
        self.rotate_weeks.setFixedWidth(64)
        rf.addWidget(self.rotate_weeks)
        rf.addWidget(self._field_label("周"))

        rc.addWidget(self.rotation_fields)
        rc.addStretch()

        self.rotate_hint = QLabel("勾选后可按方向逐周推演，生成时一并校验每一周")
        self.rotate_hint.setObjectName("hintLabel")
        rc.addWidget(self.rotate_hint)

        root.addWidget(rotate_card)

        # ---------- 3. 主体分栏 ----------
        splitter = QSplitter(Qt.Horizontal)
        splitter.setObjectName("mainSplitter")
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(10)

        # --- 左：学生名单 ---
        self.left_group = self._card()
        left = QVBoxLayout(self.left_group)
        left.setContentsMargins(14, 12, 14, 14)
        left.setSpacing(10)

        left_head = QHBoxLayout()
        left_head.setSpacing(8)
        left_title = QLabel("学生名单")
        left_title.setObjectName("sectionTitle")
        left_head.addWidget(left_title)
        left_head.addStretch()
        self.count_label = QLabel("0 人")
        self.count_label.setObjectName("metaLabel")
        left_head.addWidget(self.count_label)
        left.addLayout(left_head)

        self.search_edit = QLineEdit()
        self.search_edit.setObjectName("searchEdit")
        self.search_edit.setPlaceholderText("搜索姓名…")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setFixedHeight(32)
        left.addWidget(self.search_edit)

        self.student_list = StudentListWidget(self._palette_getter)
        self.student_list.setObjectName("studentList")
        self.student_list.setMouseTracking(True)
        self.student_list.setUniformItemSizes(True)
        self.student_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.student_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.student_list.setItemDelegate(StudentItemDelegate(self._palette_getter, self.student_list))
        self.student_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.student_list.setToolTip(
            "拖动框选 2 名及以上学生 -> 成组；Ctrl+拖动 -> 加入待成组；右键可排除该生"
        )
        left.addWidget(self.student_list, 1)

        rules_head = QHBoxLayout()
        rules_head.setSpacing(8)
        rules_title = QLabel("约束规则")
        rules_title.setObjectName("subSectionTitle")
        rules_head.addWidget(rules_title)
        rules_head.addStretch()
        self.rule_label = QLabel("0 组 · 0 对")
        self.rule_label.setObjectName("metaLabel")
        rules_head.addWidget(self.rule_label)
        left.addLayout(rules_head)

        self.rule_list = RuleListWidget(self._palette_getter)
        self.rule_list.setObjectName("ruleList")
        self.rule_list.setMouseTracking(True)
        self.rule_list.setUniformItemSizes(True)
        self.rule_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.rule_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.rule_list.setItemDelegate(RuleItemDelegate(self._palette_getter, self.rule_list))
        self.rule_list.setFixedHeight(122)
        self.rule_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.rule_list.setToolTip("右键：编辑成员（本组置顶、勾选增删）/ 删除该组；点右侧叉也可删除")
        left.addWidget(self.rule_list)

        self.hint_label = QLabel(self.DEFAULT_HINT)
        self.hint_label.setObjectName("hintLabel")
        self.hint_label.setWordWrap(True)
        left.addWidget(self.hint_label)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.pending_btn = QPushButton("成组")
        self.pending_btn.setCursor(Qt.PointingHandCursor)
        self.pending_btn.setFixedHeight(30)
        self.pending_btn.setMinimumWidth(56)
        self.pending_btn.setEnabled(False)
        self.pending_btn.setToolTip("把 Ctrl 跳选的学生作为一组（回车同效）")
        self.undo_btn = QPushButton("撤销")
        self.undo_btn.setObjectName("ghostButton")
        self.clear_btn = QPushButton("清空规则")
        self.clear_btn.setObjectName("ghostButton")
        self.edit_done_btn = QPushButton("完成编辑")
        self.edit_done_btn.setObjectName("ghostButton")
        for btn in (self.undo_btn, self.clear_btn, self.edit_done_btn):
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(30)
        self.edit_done_btn.setVisible(False)
        self.edit_done_btn.setToolTip("结束组内成员编辑（Esc 同效）")
        btn_row.addWidget(self.pending_btn)
        btn_row.addWidget(self.undo_btn)
        btn_row.addWidget(self.clear_btn)
        btn_row.addWidget(self.edit_done_btn)
        btn_row.addStretch()
        left.addLayout(btn_row)

        # --- 右：座位表 ---
        self.right_group = self._card()
        right = QVBoxLayout(self.right_group)
        right.setContentsMargins(14, 12, 14, 14)
        right.setSpacing(10)

        right_head = QHBoxLayout()
        right_head.setSpacing(8)
        right_title = QLabel("座位表")
        right_title.setObjectName("sectionTitle")
        right_head.addWidget(right_title)

        self.week_combo = QComboBox()
        self.week_combo.setObjectName("weekCombo")
        self.week_combo.setFixedHeight(28)
        self.week_combo.setMinimumWidth(150)
        self.week_combo.setCursor(Qt.PointingHandCursor)
        self.week_combo.setVisible(False)
        self.week_combo.setToolTip("切换查看各周的座位")
        right_head.addWidget(self.week_combo)

        right_head.addStretch()
        self.stats_label = QLabel("尚未生成")
        self.stats_label.setObjectName("metaLabel")
        right_head.addWidget(self.stats_label)
        right.addLayout(right_head)

        self.podium_label = QLabel("讲   台")
        self.podium_label.setObjectName("podiumLabel")
        self.podium_label.setAlignment(Qt.AlignCenter)
        self.podium_label.setFixedHeight(28)
        right.addWidget(self.podium_label)

        self.table = SeatTableWidget()
        self.table.setObjectName("seatTable")
        self.table.setMouseTracking(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setShowGrid(False)
        self.table.setCornerButtonEnabled(False)
        self.table.setWordWrap(False)
        self.table.setItemDelegate(
            SeatItemDelegate(
                self._palette_getter, self._seat_anim_progress, self.table
            )
        )
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.setToolTip(
            "右键座位：不安排人员 / 恢复该座位；Ctrl+单击可快速切换（连续点选一组）"
        )
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.verticalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignCenter)
        self.table.verticalHeader().setDefaultAlignment(Qt.AlignCenter)
        self.table.horizontalHeader().setFixedHeight(30)
        self.table.verticalHeader().setDefaultSectionSize(54)
        right.addWidget(self.table, 1)

        self.legend_label = QLabel(
            "每 2 列为一个小组 · 色点 = 规则组 · 红描边 = 仍相邻 · 右键可排除座位 / 学生"
        )
        self.legend_label.setObjectName("hintLabel")
        right.addWidget(self.legend_label)

        splitter.addWidget(self.left_group)
        splitter.addWidget(self.right_group)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([300, 860])
        root.addWidget(splitter, 1)

        # ---------- 4. 状态栏 ----------
        status = self._card("statusCard")
        st = QHBoxLayout(status)
        st.setContentsMargins(16, 8, 16, 8)
        st.setSpacing(12)

        self.status_label = QLabel("就绪")
        self.status_label.setObjectName("statusLabel")
        st.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("progressBar")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setFixedWidth(220)
        self.progress_bar.setVisible(False)
        st.addWidget(self.progress_bar)

        st.addStretch()

        self.watermark_label = QLabel("© 2026 课堂座位智慧分配系统 · Powered by Nzt")
        self.watermark_label.setObjectName("watermarkLabel")
        st.addWidget(self.watermark_label)
        root.addWidget(status)

        # 轮换设置默认隐藏，勾选后展开
        self.set_rotation_enabled(False)

    # -------------------------------------------------------------- 辅助
    @staticmethod
    def _field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("fieldLabel")
        return label

    @staticmethod
    def _vline() -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setObjectName("vline")
        line.setFixedHeight(22)
        return line

    # -------------------------------------------------------------- 帮助
    def show_shortcuts(self):
        ShortcutDialog(self).exec_()

    # -------------------------------------------------------------- 规则 / 提示
    DEFAULT_HINT = "拖动连续行即时成组；Ctrl+单击 / 拖动加入待成组，回车或「成组」提交"

    def flash_hint(self, text: str, warn: bool = True, ms: int = 2600):
        """临时提示：单人成组被拒等场景用，不需要弹窗打断操作。"""
        self.hint_label.setText(text)
        self.hint_label.setProperty("state", "warn" if warn else "")
        self.hint_label.style().unpolish(self.hint_label)
        self.hint_label.style().polish(self.hint_label)
        self._hint_timer.start(ms)

    def _restore_hint(self):
        self.hint_label.setText(self.DEFAULT_HINT)
        self.hint_label.setProperty("state", "")
        self.hint_label.style().unpolish(self.hint_label)
        self.hint_label.style().polish(self.hint_label)

    def set_edit_mode(self, enabled: bool, members=()):
        """切换名单的规则编辑模式，并按 members 设置勾选状态。"""
        self.student_list.set_editable(enabled)
        member_set = set(members or ())
        self.student_list.blockSignals(True)
        for row in range(self.student_list.count()):
            item = self.student_list.item(row)
            if item is None:
                continue
            idx = item.data(Qt.UserRole)
            item.setData(ROLE_EDITABLE, enabled)
            item.setData(ROLE_CHECKED, bool(enabled and idx in member_set))
        self.student_list.blockSignals(False)
        self.student_list.viewport().update()

    def set_edit_checks(self, members):
        """只刷新勾选状态（成员变化后调用）。"""
        member_set = set(members or ())
        for row in range(self.student_list.count()):
            item = self.student_list.item(row)
            if item is None or not item.data(ROLE_EDITABLE):
                continue
            item.setData(ROLE_CHECKED, item.data(Qt.UserRole) in member_set)
        self.student_list.viewport().update()

    def reorder_student_items(self, order):
        """按给定学生索引顺序重排名单（保留每项的规则色条等数据）。"""
        items = {}
        while self.student_list.count():
            item = self.student_list.takeItem(0)
            if item is None:
                break
            idx = item.data(Qt.UserRole)
            if idx is not None:
                items[int(idx)] = item
        for idx in order:
            item = items.pop(idx, None)
            if item is not None:
                self.student_list.addItem(item)
        for item in items.values():  # 兜底：不在 order 里的项追加到末尾
            self.student_list.addItem(item)
        self.student_list.viewport().update()

    def set_student_excluded(self, index: int, excluded: bool):
        """标记 / 取消名单里某个学生的「不安排座位」状态。"""
        for row in range(self.student_list.count()):
            item = self.student_list.item(row)
            if item is not None and item.data(Qt.UserRole) == index:
                item.setData(ROLE_EXCLUDED, excluded)
                item.setToolTip(
                    "已排除：不安排座位（右键可恢复）" if excluded else ""
                )
                break
        self.student_list.viewport().update()

    def set_student_colors(self, color_map):
        """color_map: {学生索引: [颜色下标, ...]}，刷新左侧色条与座位卡色点。"""
        for row in range(self.student_list.count()):
            item = self.student_list.item(row)
            if item is None:
                continue
            idx = item.data(Qt.UserRole)
            item.setData(ROLE_COLORS, list(color_map.get(idx, [])) if idx is not None else [])

    def set_rule_items(self, groups):
        """groups: [{gid, text, color, pairs}]；空列表显示占位提示。"""
        self.rule_list.blockSignals(True)
        self.rule_list.clear()
        if not groups:
            item = QListWidgetItem("拖动框选 2 名及以上学生 -> 生成第一组")
            item.setData(ROLE_RULE_ID, None)
            item.setFlags(Qt.NoItemFlags)
            item.setSizeHint(QSize(240, RuleItemDelegate.ROW_HEIGHT))
            self.rule_list.addItem(item)
        else:
            for g in groups:
                item = QListWidgetItem(g["text"])
                item.setData(ROLE_RULE_ID, g["gid"])
                item.setData(ROLE_RULE_COLOR, g["color"])
                item.setData(ROLE_RULE_PAIRS, g["pairs"])
                item.setSizeHint(QSize(240, RuleItemDelegate.ROW_HEIGHT))
                self.rule_list.addItem(item)
        self.rule_list.blockSignals(False)

    # -------------------------------------------------------------- 轮换
    def set_rotation_enabled(self, enabled: bool):
        """只有勾选「每周轮换座位」后才展开方向 / 步长 / 周数"""
        self.rotation_fields.setVisible(enabled)
        self.rotate_hint.setText(
            "末排末列绕回 · 空位自动靠后 · 逐周校验不出现相邻"
            if enabled
            else "勾选后可按方向逐周推演，生成时一并校验每一周"
        )

    def set_week_options(self, labels):
        """生成后按推演周数填充「第 N 周」切换器"""
        self.week_combo.blockSignals(True)
        self.week_combo.clear()
        self.week_combo.addItems(labels)
        self.week_combo.setCurrentIndex(0)
        self.week_combo.blockSignals(False)
        self.week_combo.setVisible(len(labels) > 1)

    def clear_week_selector(self):
        self.week_combo.blockSignals(True)
        self.week_combo.clear()
        self.week_combo.blockSignals(False)
        self.week_combo.setVisible(False)

    # -------------------------------------------------------------- 座位动画
    SEAT_ANIM_SECONDS = 0.55
    SEAT_ANIM_STAGGER = 0.012   # 多个座位同时变化时轻微错峰，避免整屏一起闪
    SEAT_ANIM_STAGGER_MAX = 0.12

    def flash_seats(self, indices):
        """让刚变化的座位闪一下；重复调用会重新计时，不会叠加。"""
        now = time.monotonic()
        for order, seat in enumerate(indices):
            delay = min(
                self.SEAT_ANIM_STAGGER_MAX, order * self.SEAT_ANIM_STAGGER
            )
            self._seat_anim[int(seat)] = now + delay
        if self._seat_anim:
            if not self._seat_anim_timer.isActive():
                self._seat_anim_timer.start()
            self.table.viewport().update()

    def _seat_anim_progress(self, seat: int) -> Optional[float]:
        started = self._seat_anim.get(seat)
        if started is None:
            return None
        now = time.monotonic()
        if now < started:  # 错峰队列里还没轮到
            return None
        progress = (now - started) / self.SEAT_ANIM_SECONDS
        if progress >= 1.0:
            self._seat_anim.pop(seat, None)
            if not self._seat_anim:  # 最后一帧在绘制里结束时立即停表
                self._seat_anim_timer.stop()
            return None
        return progress

    def _tick_seat_anim(self):
        now = time.monotonic()
        for seat, started in list(self._seat_anim.items()):
            if now - started >= self.SEAT_ANIM_SECONDS:
                del self._seat_anim[seat]
        self.table.viewport().update()
        if not self._seat_anim:
            self._seat_anim_timer.stop()

    def clear_seat_animations(self):
        self._seat_anim.clear()
        self._seat_anim_timer.stop()
        self.table.viewport().update()

    # -------------------------------------------------------------- 座位表
    def build_seat_table(self, rows: int, cols: int):
        """按实际行列重建表头（旧版表头写死 4 组，列数一变就错位）"""
        self.table.clear()
        self.table.setRowCount(rows)
        self.table.setColumnCount(cols)

        headers = []
        for c in range(cols):
            group, side = divmod(c, 2)
            headers.append(f"{group + 1}{'A' if side == 0 else 'B'}")
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setVerticalHeaderLabels([f"第 {r + 1} 排" for r in range(rows)])

        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.table.verticalHeader().setDefaultSectionSize(54)

    def set_seat_cell(
        self,
        r: int,
        c: int,
        text: str,
        kind: str = "student",
        banned: bool = False,
        violation: bool = False,
        colors=None,
    ):
        from PyQt5.QtWidgets import QTableWidgetItem

        item = QTableWidgetItem(text)
        item.setData(ROLE_KIND, kind)
        item.setData(ROLE_BANNED, banned)
        item.setData(ROLE_VIOLATION, violation)
        item.setData(ROLE_GROUP, c // 2)
        item.setData(ROLE_COLORS, list(colors or []))
        item.setData(ROLE_SEAT, r * max(1, self.table.columnCount()) + c)
        item.setToolTip(text)
        self.table.setItem(r, c, item)

    # -------------------------------------------------------------- 名单
    def add_student_item(self, name: str, index: int) -> QListWidgetItem:
        item = QListWidgetItem(name)
        item.setData(Qt.UserRole, index)
        item.setData(ROLE_COLORS, [])
        item.setData(ROLE_EDITABLE, False)
        item.setData(ROLE_CHECKED, False)
        item.setSizeHint(QSize(240, StudentItemDelegate.ROW_HEIGHT))
        self.student_list.addItem(item)
        return item
