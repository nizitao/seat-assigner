# -*- coding: utf-8 -*-
"""CP-SAT 原生库预加载（**必须在导入 PyQt5 之前**调用）。

现象（本机实测：Windows / CPython 3.13 / PyQt5 5.15 / ortools 9.15）::

    from PyQt5.QtCore import QThread          # 只要 Qt 先加载
    from ortools.sat.python import cp_model   # 建模正常
    solver.Solve(model)                       # -> 段错误，exit 139

模型构建、参数设置都正常，崩溃点固定在求解那一步；把 ortools 自带的
``abseil_dll`` / ``libutf8_validity`` / ``libprotobuf`` / ``ortools.dll``
**先**加载，再导入 Qt，则一切正常。顺序反了无解（Qt 已经绑定了系统 DLL），
所以 ``main.py`` 的第一行就必须调用本模块。

非 Windows 平台直接视为可用（不存在此加载顺序问题）。
"""

from __future__ import annotations

import ctypes
import importlib.util
import os
import sys

PRELOADED = False
QT_LOADED_FIRST = False

_DLL_NAMES = (
    "abseil_dll.dll",
    "libutf8_validity.dll",
    "libprotobuf.dll",
    "ortools.dll",
)


def _candidate_dirs() -> list:
    """ortools 自带 DLL 可能的位置（源码安装 / PyInstaller 打包）。"""
    bases = []
    try:
        spec = importlib.util.find_spec("ortools")
    except Exception:  # noqa: BLE001
        spec = None
    if spec is not None and spec.origin:
        bases.append(os.path.dirname(spec.origin))
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bases.append(os.path.join(meipass, "ortools"))

    dirs = []
    for base in bases:
        dirs.append(os.path.join(base, ".libs"))
        dirs.append(base)
    return dirs


def preload(verbose: bool = False) -> bool:
    """预加载 OR-Tools 原生库；返回是否可以安全地使用 CP-SAT。"""
    global PRELOADED, QT_LOADED_FIRST
    if PRELOADED:
        return True
    if not sys.platform.startswith("win"):
        PRELOADED = True
        return True
    if any(name.startswith("PyQt5") for name in sys.modules):
        # 已经晚了：Qt 先占了 DLL，CP-SAT 用起来会崩
        QT_LOADED_FIRST = True
        return False

    for directory in _candidate_dirs():
        if not os.path.isdir(directory):
            continue
        try:
            os.add_dll_directory(directory)  # 句柄随进程存活，无需保存
        except (AttributeError, OSError):
            pass
        loaded = 0
        for name in _DLL_NAMES:
            path = os.path.join(directory, name)
            if not os.path.exists(path):
                continue
            try:
                ctypes.CDLL(path)
                loaded += 1
            except OSError:
                pass
        if loaded:
            PRELOADED = True
            if verbose:
                print(f"[cpsat] 预加载 {loaded} 个原生库: {directory}")
            return True
    return False


def status() -> str:
    """一句话状态，供日志 / 排障使用。"""
    if not any(name.startswith("PyQt5") for name in sys.modules):
        return "未导入 PyQt5"
    if PRELOADED:
        return "已预加载 OR-Tools（Qt 之后可用 CP-SAT）"
    if QT_LOADED_FIRST:
        return "PyQt5 先于 OR-Tools 加载，CP-SAT 已禁用（请让 main.py 先调用 preload()）"
    return "未预加载 OR-Tools"
