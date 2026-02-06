from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QPushButton, QLabel,
    QTextEdit, QTableWidget, QHBoxLayout
)
from PyQt5.QtCore import Qt


class SeatAssignerUI(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("课堂座位分配系统")
        self.resize(900, 700)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        self.title_label = QLabel("课堂座位分配系统")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setObjectName("titleLabel")
        layout.addWidget(self.title_label)

        self.file_btn = QPushButton("选择学生名单 Excel 文件")
        self.file_btn.setObjectName("fileButton")
        layout.addWidget(self.file_btn)

        self.file_label = QLabel("未选择文件")
        self.file_label.setObjectName("fileLabel")
        layout.addWidget(self.file_label)

        # 不可毗邻区域容器
        self.forbidden_container = QWidget()
        self.forbidden_layout = QHBoxLayout(self.forbidden_container)
        self.forbidden_layout.setContentsMargins(4, 4, 4, 4)
        self.forbidden_layout.setSpacing(6)

        self.forbidden_input = QTextEdit()
        self.forbidden_input.setPlaceholderText(
            "例如：张三,李四;王五,赵六"
        )
        self.forbidden_layout.addWidget(self.forbidden_input)

        layout.addWidget(self.forbidden_container)

        self.generate_btn = QPushButton("生成座位表")
        self.generate_btn.setObjectName("generateButton")
        layout.addWidget(self.generate_btn)

        self.table = QTableWidget()
        layout.addWidget(self.table)
