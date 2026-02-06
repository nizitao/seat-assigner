import sys
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QFont
from ui import SeatAssignerUI
from logic import SeatAssignerLogic


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei", 9))
    with open("style.qss", encoding="utf-8") as f:
        app.setStyleSheet(f.read())
    ui = SeatAssignerUI()
    logic = SeatAssignerLogic(ui)
    ui.show()
    sys.exit(app.exec_())
