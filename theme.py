# -*- coding: utf-8 -*-
"""集中式主题管理。

设计要点
--------
1. 调色板是唯一颜色来源：QSS 模板里的 ``{{token}}`` 由调色板填充，
   表格 / 列表的单元格着色也读同一份调色板 —— 不会出现「QSS 一套色、
   代码里硬编码另一套色」导致深色模式下文字看不见的问题。
2. 只有一份 QSS 模板（style.qss），深浅色共用，杜绝两份文件改漂。
3. 主题通过 ``QApplication.setStyleSheet`` 下发，弹窗 / 下拉列表 / 文件对话框
   全部跟随，不再出现「主窗口深色、弹窗浅色」。
4. 偏好用 QSettings 持久化。
5. QSS 覆盖 indicator 后 Qt 不再绘制默认图形，所以复选框的对勾与下拉箭头
   一样，按当前主题色现场渲染 PNG 再注入。
"""

from __future__ import annotations

import os
import sys
import tempfile
from typing import Dict, Any

from PyQt5.QtCore import QSettings, QPointF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

TEMPLATE_FILE = "style.qss"

# 箭头图标在 QSS 里必须用 image: url()，而 Qt 不提供可用的默认图，
# 所以按主题色现场渲染成 PNG 缓存，再注入样式表。
_ARROW_SPECS = {
    "arrow_up": ("up", 9, 6),
    "arrow_down": ("down", 9, 6),
    "arrow_combo": ("down", 11, 7),
}

# ---------------------------------------------------------------- 调色板
LIGHT: Dict[str, Any] = {
    "name": "light",
    # 基础
    "bg": "#f3f5f9",
    "card": "#ffffff",
    "card_border": "#e3e7ef",
    "text": "#1f2937",
    "text_muted": "#6b7280",
    "divider": "#e8ebf2",
    # 主色 / 语义色
    "primary": "#3b6ef0",
    "primary_hover": "#2f5cd9",
    "primary_pressed": "#254bb8",
    "on_primary": "#ffffff",
    "success": "#12a150",
    "success_hover": "#0e8a45",
    "success_pressed": "#0b7239",
    "danger": "#e5484d",
    "danger_hover": "#d13a40",
    "danger_pressed": "#b42e33",
    "on_danger": "#ffffff",
    # 标题栏
    "title_bg1": "#3b6ef0",
    "title_bg2": "#6d5cf0",
    "title_text": "#ffffff",
    "title_sub": "#dfe6ff",
    # 输入控件
    "input_bg": "#ffffff",
    "input_border": "#d5dae3",
    "input_focus": "#3b6ef0",
    "input_text": "#1f2937",
    # 表头
    "header_bg": "#f6f8fb",
    "header_text": "#4b5563",
    "header_border": "#e3e7ef",
    # 表格
    "table_bg": "#ffffff",
    "table_grid": "#eef1f6",
    "table_alt": "#fafbfd",
    # 列表项
    "item_hover": "#f2f5fb",
    "item_selected": "#e6edfe",
    "item_selected_text": "#1d4ed8",
    # 复选框
    "check_border": "#b6bfcd",
    "check_bg": "#ffffff",
    "check_checked_bg": "#3b6ef0",
    "check_checked_fg": "#ffffff",
    # 规则组配色（每组一个颜色，8 色循环）
    "rule_fg": ["#1d4ed8", "#b42318", "#067647", "#b54708",
                "#6d28d9", "#0e7490", "#be185d", "#4d7c0f"],
    "rule_bg": ["#eaf1ff", "#fdecec", "#eafaf1", "#fff7e6",
                "#f3ebff", "#e6f6f9", "#fdecf3", "#f2f7e4"],
    "rule_border": ["#cfe0ff", "#ffd8d6", "#c6eed6", "#ffe2b0",
                    "#ddd0ff", "#c7e9f0", "#f9d3e3", "#dbe9c3"],
    # 禁止毗邻
    "banned_bg": "#fdecec",
    "banned_text": "#c62a2f",
    "banned_border": "#f5b5b7",
    # 空位
    "empty_bg": "#f5f6f8",
    "empty_text": "#9aa3b2",
    # 违规（相邻的禁止配对）
    "violation": "#e5484d",
    # 分组（每 2 列一组，4 色循环）
    "group_bg": ["#eaf1ff", "#fff0ef", "#eafaf1", "#fff7e6"],
    "group_text": ["#1d4ed8", "#b42318", "#067647", "#b54708"],
    "group_border": ["#cfe0ff", "#ffd8d6", "#c6eed6", "#ffe2b0"],
    # 滚动条
    "scroll_bg": "#f3f5f9",
    "scroll_handle": "#c9d0dc",
    "scroll_handle_hover": "#aab3c2",
    # 进度条
    "progress_bg": "#e6e9f0",
    "progress_chunk": "#3b6ef0",
    # 状态栏 / 水印
    "status_bg": "#ffffff",
    "status_text": "#4b5563",
    "watermark": "#9aa3b2",
    # 提示条
    "podium_bg": "#eef2ff",
    "podium_text": "#3b5bdb",
    "podium_border": "#d5defc",
}

DARK: Dict[str, Any] = {
    "name": "dark",
    "bg": "#14161a",
    "card": "#1d2026",
    "card_border": "#2c313a",
    "text": "#e6e8ec",
    "text_muted": "#9aa3b2",
    "divider": "#2a2f38",
    "primary": "#4c7dff",
    "primary_hover": "#5f8dff",
    "primary_pressed": "#3b6ef0",
    "on_primary": "#ffffff",
    "success": "#1f9d57",
    "success_hover": "#27b264",
    "success_pressed": "#187f46",
    "danger": "#d94a4f",
    "danger_hover": "#e55b60",
    "danger_pressed": "#bf3a3f",
    "on_danger": "#ffffff",
    "title_bg1": "#243b7a",
    "title_bg2": "#3a2f7a",
    "title_text": "#ffffff",
    "title_sub": "#c7d2f5",
    "input_bg": "#22262d",
    "input_border": "#363c47",
    "input_focus": "#4c7dff",
    "input_text": "#e6e8ec",
    "header_bg": "#242830",
    "header_text": "#b8c0cc",
    "header_border": "#2c313a",
    "table_bg": "#1d2026",
    "table_grid": "#2a2f38",
    "table_alt": "#20242b",
    "item_hover": "#262b33",
    "item_selected": "#2b3a63",
    "item_selected_text": "#a9c1ff",
    "check_border": "#4a5261",
    "check_bg": "#22262d",
    "check_checked_bg": "#4c7dff",
    "check_checked_fg": "#ffffff",
    "rule_fg": ["#9db9ff", "#ff9b9e", "#7fe0a8", "#f3c66b",
                "#c4b5fd", "#7dd3e0", "#f9a8c8", "#bcd98a"],
    "rule_bg": ["#1f2b47", "#3a2226", "#1c3529", "#3a2f1b",
                "#2b2145", "#17323a", "#3a1f2b", "#2a331b"],
    "rule_border": ["#2e3f66", "#5c2f35", "#285340", "#5a4a28",
                    "#43356b", "#255059", "#5c2f43", "#3f5228"],
    "banned_bg": "#3a2024",
    "banned_text": "#ff8a8e",
    "banned_border": "#6b2f35",
    "empty_bg": "#20232a",
    "empty_text": "#6c7483",
    "violation": "#ff5a5f",
    "group_bg": ["#1f2b47", "#3a2226", "#1c3529", "#3a2f1b"],
    "group_text": ["#9db9ff", "#ff9b9e", "#7fe0a8", "#f3c66b"],
    "group_border": ["#2e3f66", "#5c2f35", "#285340", "#5a4a28"],
    "scroll_bg": "#1d2026",
    "scroll_handle": "#3a414d",
    "scroll_handle_hover": "#4c5564",
    "progress_bg": "#2a2f38",
    "progress_chunk": "#4c7dff",
    "status_bg": "#1d2026",
    "status_text": "#b8c0cc",
    "watermark": "#6c7483",
    "podium_bg": "#232b44",
    "podium_text": "#9db9ff",
    "podium_border": "#313d63",
}

PALETTES = {"light": LIGHT, "dark": DARK}


def resource_path(relative_path: str) -> str:
    """兼容 PyInstaller 打包前后的资源路径"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, relative_path)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), relative_path)


def _fill(template: str, palette: Dict[str, Any]) -> str:
    """把 {{token}} 替换成调色板里的值。列表值展开为逗号分隔（供 QSS 备用）。"""
    out = template
    for key, value in palette.items():
        if isinstance(value, list):
            value = ", ".join(value)
        out = out.replace("{{%s}}" % key, str(value))
    return out


def _asset_dir() -> str:
    cache_dir = os.path.join(tempfile.gettempdir(), "seat_assigner_assets")
    os.makedirs(cache_dir, exist_ok=True)
    return cache_dir


def _arrow_assets(palette: Dict[str, Any]) -> Dict[str, str]:
    """按主题色渲染下拉/微调箭头，返回 {token: png 路径}。"""
    color = QColor(palette["text_muted"])
    cache_dir = _asset_dir()
    assets: Dict[str, str] = {}
    for token, (direction, w, h) in _ARROW_SPECS.items():
        path = os.path.join(cache_dir, f"{token}_{color.name().lstrip('#')}.png")
        if not os.path.exists(path):
            pix = QPixmap(w * 2, h * 2)  # 2x 渲染，高分屏不糊
            pix.fill(Qt.transparent)
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setPen(QPen(color, 2.0))
            painter.setBrush(color)
            if direction == "up":
                pts = [QPointF(w, 1.5), QPointF(w * 2 - 2, h * 2 - 2.5), QPointF(2, h * 2 - 2.5)]
            else:
                pts = [QPointF(2, 3), QPointF(w * 2 - 2, 3), QPointF(w, h * 2 - 1.5)]
            painter.drawPolygon(QPolygonF(pts))
            painter.end()
            pix.save(path, "PNG")
        assets[token] = path.replace("\\", "/")
    return assets


def _check_asset(palette: Dict[str, Any]) -> str:
    """复选框对勾：QSS 接管 indicator 后默认对勾不再绘制，这里按主题色渲一张。"""
    color = QColor(palette["on_primary"])
    path = os.path.join(_asset_dir(), f"check_{color.name().lstrip('#')}_v1.png")
    if not os.path.exists(path):
        size = 32  # 2x 于 16px 的 indicator
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(color, 4.0)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        tick = QPainterPath()
        tick.moveTo(7, 17)
        tick.lineTo(13, 24)
        tick.lineTo(26, 9)
        painter.drawPath(tick)
        painter.end()
        pix.save(path, "PNG")
    return path.replace("\\", "/")


class ThemeManager:
    """主题的加载 / 切换 / 持久化"""

    def __init__(self, app, settings_org: str = "SeatAssigner", settings_app: str = "SeatAssigner"):
        self.app = app
        self.settings = QSettings(settings_org, settings_app)
        self.dark = self.settings.value("theme/dark", False, type=bool)
        self._template_cache = None

    # -------------------------------------------------------------- 查询
    @property
    def palette(self) -> Dict[str, Any]:
        return DARK if self.dark else LIGHT

    # -------------------------------------------------------------- 加载
    def _template(self) -> str:
        if self._template_cache is None:
            with open(resource_path(TEMPLATE_FILE), encoding="utf-8") as f:
                self._template_cache = f.read()
        return self._template_cache

    def apply(self) -> Dict[str, Any]:
        """把当前主题下发到整个 QApplication，返回生效的调色板"""
        try:
            qss = _fill(self._template(), self.palette)
            for token, path in _arrow_assets(self.palette).items():
                qss = qss.replace("{{%s}}" % token, path)
            qss = qss.replace("{{check_mark}}", _check_asset(self.palette))
        except Exception as exc:  # 模板缺失时退化为仅调色板，不让程序崩
            print(f"[theme] 样式模板加载失败: {exc}")
            qss = ""
        self.app.setStyleSheet(qss)
        return self.palette

    def set_dark(self, dark: bool) -> Dict[str, Any]:
        self.dark = bool(dark)
        self.settings.setValue("theme/dark", self.dark)
        return self.apply()

    def toggle(self) -> Dict[str, Any]:
        return self.set_dark(not self.dark)
