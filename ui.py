from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QPushButton, QLabel,
    QTableWidget, QHBoxLayout, QListWidget, QGroupBox, QSplitter,
    QComboBox, QProgressBar, QSpinBox, QFrame
)
from PyQt5.QtCore import Qt


class SeatAssignerUI(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("课堂座位智慧分配系统")
        self.resize(1000, 750)
        self._setup_ui()

    def _setup_ui(self):
        # 主布局
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # 1. 标题区
        self.title_label = QLabel("课堂座位智慧分配系统")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setObjectName("titleLabel")
        main_layout.addWidget(self.title_label)
        self.title_label.setFixedHeight(80)

        # 2. 顶部控制区（文件选择 + 算法选择 + 行数列数调节 + 生成按钮）
        control_layout = QHBoxLayout()

        self.file_btn = QPushButton("选择学生名单 Excel")
        self.file_btn.setObjectName("fileButton")
        self.file_btn.setFixedWidth(200)
        control_layout.addWidget(self.file_btn)

        self.file_label = QLabel("未选择文件")
        self.file_label.setObjectName("fileLabel")
        control_layout.addWidget(self.file_label)

        # 算法选择
        algo_label = QLabel("优化算法:")
        algo_label.setObjectName("algoLabel")
        control_layout.addWidget(algo_label)

        self.algorithm_combo = QComboBox()
        self.algorithm_combo.setObjectName("algorithmCombo")
        self.algorithm_combo.addItems([
            "GA 遗传算法",
            "SA 模拟退火"
        ])
        self.algorithm_combo.setFixedWidth(150)
        control_layout.addWidget(self.algorithm_combo)

        # 行数列数调节
        # 添加分隔线
        separator = QFrame()
        separator.setFrameShape(QFrame.VLine)
        separator.setFrameShadow(QFrame.Sunken)
        separator.setObjectName("separator")
        separator.setMaximumHeight(25)
        control_layout.addWidget(separator)

        rows_label = QLabel("行数:")
        rows_label.setObjectName("rowsLabel")
        control_layout.addWidget(rows_label)

        self.rows_spinbox = QSpinBox()
        self.rows_spinbox.setObjectName("rowsSpinbox")
        self.rows_spinbox.setFixedWidth(60)
        self.rows_spinbox.setMinimum(1)
        self.rows_spinbox.setMaximum(20)
        self.rows_spinbox.setValue(5)
        control_layout.addWidget(self.rows_spinbox)

        cols_label = QLabel("列数:")
        cols_label.setObjectName("colsLabel")
        control_layout.addWidget(cols_label)

        self.cols_spinbox = QSpinBox()
        self.cols_spinbox.setObjectName("colsSpinbox")
        self.cols_spinbox.setFixedWidth(60)
        self.cols_spinbox.setMinimum(1)
        self.cols_spinbox.setMaximum(20)
        self.cols_spinbox.setValue(8)
        control_layout.addWidget(self.cols_spinbox)

        control_layout.addStretch()

        self.generate_btn = QPushButton("生成座位表")
        self.generate_btn.setObjectName("generateButton")
        self.generate_btn.setFixedWidth(150)
        control_layout.addWidget(self.generate_btn)

        main_layout.addLayout(control_layout)

        # 3. 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("progressBar")
        self.progress_bar.setVisible(False)
        self.progress_bar.setMaximumHeight(20)
        main_layout.addWidget(self.progress_bar)

        # 4. 底部控制区（主题切换 + 保存按钮）
        bottom_control_layout = QHBoxLayout()
        
        self.theme_btn = QPushButton("深色模式")
        self.theme_btn.setObjectName("themeButton")
        self.theme_btn.setFixedWidth(120)
        self.theme_btn.setCheckable(True)  # 设置为可切换按钮
        bottom_control_layout.addWidget(self.theme_btn)

        bottom_control_layout.addStretch()

        self.save_btn = QPushButton("保存座位表")
        self.save_btn.setObjectName("saveButton")
        self.save_btn.setFixedWidth(150)
        bottom_control_layout.addWidget(self.save_btn)

        main_layout.addLayout(bottom_control_layout)

        # 5. 核心内容区（左右分栏）
        # content_layout = QHBoxLayout()  # 这个变量已不再需要

        # --- 左侧：学生名单/不可毗邻设置 ---
        self.left_group = QGroupBox("学生名单 (勾选设置不可毗邻)")
        left_layout = QVBoxLayout(self.left_group)
        left_layout.setContentsMargins(5, 15, 5, 5)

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

        # 6. 底部水印区
        footer_layout = QHBoxLayout()

        self.watermark_label = QLabel("© 2026 课堂座位智慧分配系统 | Powered by Nzt")
        self.watermark_label.setObjectName("watermarkLabel")
        self.watermark_label.setMaximumHeight(20)

        footer_layout.addWidget(self.watermark_label)
        footer_layout.setContentsMargins(0, 0, 10, 0)

        main_layout.addLayout(footer_layout)
