# -*- coding: utf-8 -*-
"""程序入口"""

import sys

# 必须在导入 PyQt5 **之前**预加载 OR-Tools 原生库，否则 CP-SAT 的 Solve()
# 会段错误（详见 cpsat_boot 模块说明）。这一行不要往下挪。
import cpsat_boot

cpsat_boot.preload()

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QFont  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from logic import SeatAssignerLogic  # noqa: E402
from theme import ThemeManager  # noqa: E402
from ui import SeatAssignerUI  # noqa: E402


def main() -> int:
    # 高分屏缩放
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei", 9))

    theme = ThemeManager(app)
    theme.apply()

    ui = SeatAssignerUI(palette_getter=lambda: theme.palette)
    logic = SeatAssignerLogic(ui, theme)
    # 退出前取消并等待后台线程，避免线程仍在跑时进程销毁
    app.aboutToQuit.connect(logic.shutdown)
    ui.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
