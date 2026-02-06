# ui.py
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QPushButton, QLabel,
    QTextEdit, QTableWidget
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

        # 标题
        self.title_label = QLabel("课堂座位分配系统")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setObjectName("titleLabel")
        layout.addWidget(self.title_label)

        # 文件区域
        self.file_btn = QPushButton("选择学生名单 Excel 文件")
        self.file_btn.setObjectName("fileButton")
        layout.addWidget(self.file_btn)

        self.file_label = QLabel("未选择文件")
        self.file_label.setObjectName("fileLabel")
        layout.addWidget(self.file_label)

        # 不可毗邻
        self.forbidden_input = QTextEdit()
        self.forbidden_input.setPlaceholderText(
            "例如：张三,李四;王五,赵六"
        )
        layout.addWidget(self.forbidden_input)

        # 生成按钮
        self.generate_btn = QPushButton("生成座位表")
        self.generate_btn.setObjectName("generateButton")
        layout.addWidget(self.generate_btn)

        # 结果表格
        self.table = QTableWidget()
        layout.addWidget(self.table)
