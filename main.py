import sys
import os
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QFont
from ui import SeatAssignerUI
from logic import SeatAssignerLogic


def resource_path(relative_path: str) -> str:
    """ 获取资源绝对路径，兼容 PyInstaller 打包前后的环境 """
    try:
        # PyInstaller 打包后的临时解压目录
        # 使用安全的方式访问 _MEIPASS 属性
        meipass_path = sys._MEIPASS  # type: ignore[attr-defined]
        if isinstance(meipass_path, str):
            return os.path.join(meipass_path, relative_path)
    except AttributeError:
        pass
    # 普通开发环境目录
    return os.path.join(os.path.abspath("."), relative_path)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei", 9))

    # --- 关键修改点 ---
    try:
        style_path = resource_path("style.qss")
        with open(style_path, encoding="utf-8") as f:
            app.setStyleSheet(f.read())
    except Exception as e:
        print(f"样式加载失败: {e}")
    # -----------------

    ui = SeatAssignerUI()
    logic = SeatAssignerLogic(ui)
    ui.show()
    sys.exit(app.exec_())