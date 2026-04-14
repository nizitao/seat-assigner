import sys
import os
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QFont
from ui import SeatAssignerUI
from logic import SeatAssignerLogic


def resource_path(relative_path: str) -> str:
    """ 获取资源绝对路径，用于兼容 PyInstaller 打包前后的环境 """
    if hasattr(sys, '_MEIPASS'):
        meipass_path = sys._MEIPASS  # type: ignore
        return os.path.join(meipass_path, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei", 9))

    try:
        style_path = resource_path("style.qss")
        with open(style_path, encoding="utf-8") as f:
            app.setStyleSheet(f.read())
    except Exception as e:
        print(f"样式加载失败: {e}")

    ui = SeatAssignerUI()
    logic = SeatAssignerLogic(ui)
    ui.show()
    sys.exit(app.exec_())