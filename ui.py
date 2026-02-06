from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QPushButton, QLabel,
    QTableWidget, QHBoxLayout, QListWidget, QGroupBox, QSplitter
)
from PyQt5.QtCore import Qt


class SeatAssignerUI(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("课堂座位分配系统")
        self.resize(1000, 750)  # 稍微加宽一点以容纳分栏
        self._setup_ui()

    def _setup_ui(self):
        # 主布局
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # 1. 标题区
        self.title_label = QLabel("课堂座位分配系统")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setObjectName("titleLabel")
        main_layout.addWidget(self.title_label)
        self.title_label.setFixedHeight(80)

        # 2. 顶部控制区（文件选择 + 生成按钮）
        control_layout = QHBoxLayout()

        self.file_btn = QPushButton("选择学生名单 Excel")
        self.file_btn.setObjectName("fileButton")
        self.file_btn.setFixedWidth(200)
        control_layout.addWidget(self.file_btn)

        self.file_label = QLabel("未选择文件")
        self.file_label.setObjectName("fileLabel")
        control_layout.addWidget(self.file_label)

        control_layout.addStretch()  # 弹簧，把生成按钮推到右边

        self.generate_btn = QPushButton("生成座位表")
        self.generate_btn.setObjectName("generateButton")
        self.generate_btn.setFixedWidth(150)
        control_layout.addWidget(self.generate_btn)

        main_layout.addLayout(control_layout)

        # 3. 核心内容区（左右分栏）
        # 使用 GroupBox 增加视觉层次感
        content_layout = QHBoxLayout()

        # --- 左侧：学生名单/不可毗邻设置 ---
        self.left_group = QGroupBox("学生名单 (勾选设置不可毗邻)")
        left_layout = QVBoxLayout(self.left_group)
        left_layout.setContentsMargins(5, 15, 5, 5)  # 调整边距适应GroupTitle

        self.student_list = QListWidget()
        self.student_list.setObjectName("studentList")
        left_layout.addWidget(self.student_list)

        # --- 右侧：座位表展示 ---
        self.right_group = QGroupBox("座位生成结果")
        right_layout = QVBoxLayout(self.right_group)
        right_layout.setContentsMargins(5, 15, 5, 5)

        self.table = QTableWidget()
        self.table.setObjectName("seatTable")
        right_layout.addWidget(self.table)

        # 设置左右比例 (例如 1:3)
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.left_group)
        splitter.addWidget(self.right_group)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)

        main_layout.addWidget(splitter)