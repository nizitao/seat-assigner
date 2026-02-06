import random
import pandas as pd
from PyQt5.QtWidgets import (
    QFileDialog, QMessageBox,
    QPushButton, QTableWidgetItem
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor


class SeatAssignerLogic:
    def __init__(self, ui):
        self.ui = ui
        self.file_path = None
        self.forbidden_selected = set()

        self.ui.file_btn.clicked.connect(self.load_file)
        self.ui.generate_btn.clicked.connect(self.generate_seats)

    # =====================
    # 导入 Excel
    # =====================
    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self.ui, "选择 Excel 文件", "", "Excel (*.xlsx *.xls)"
        )
        if not path:
            return

        self.file_path = path
        name = path.split("/")[-1]
        self.ui.file_label.setText(f"已选择: {name}")

        self._build_forbidden_buttons()

    # =====================
    # forbidden 文本框 → 按钮
    # =====================
    def _build_forbidden_buttons(self):
        layout = self.ui.forbidden_layout

        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        df = pd.read_excel(self.file_path)
        names = df["姓名"].tolist()
        self.forbidden_selected.clear()

        for name in names:
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setProperty("class", "forbidden")
            btn.toggled.connect(
                lambda checked, n=name: self._toggle_forbidden(n, checked)
            )
            layout.addWidget(btn)

        layout.addStretch()

    def _toggle_forbidden(self, name, checked):
        if checked:
            self.forbidden_selected.add(name)
        else:
            self.forbidden_selected.discard(name)

    # =====================
    # 生成座位表（核心）
    # =====================
    def generate_seats(self):
        if not self.file_path:
            QMessageBox.warning(self.ui, "错误", "请先选择 Excel 文件")
            return

        try:
            df = pd.read_excel(self.file_path).sort_values("排名")
            student_rank = df["姓名"].tolist()
            student_num = len(student_rank)

            # ---- 1. 分组洗牌 ----
            if student_num <= 10:
                random.shuffle(student_rank)
                shuffled = student_rank
            else:
                groups = [
                    student_rank[i:i + 5]
                    for i in range(0, student_num, 5)
                ]
                for g in groups:
                    random.shuffle(g)
                shuffled = [s for g in groups for s in g]

            # ---- 2. 首尾配对 ----
            pairs = []
            for i in range(len(shuffled) // 2):
                pairs.append([shuffled[i], shuffled[-(i + 1)]])
            if len(shuffled) % 2:
                pairs.append([shuffled[len(shuffled)//2], "空位"])

            # ---- 3. 均匀分到 4 组 ----
            group_count = 4
            balanced = [[] for _ in range(group_count)]
            for i, pair in enumerate(pairs):
                balanced[i % group_count].append(pair)

            # ---- 4. 转成矩阵 ----
            max_len = max(len(g) for g in balanced)
            seat_matrix = [
                ["" for _ in range(group_count * 2)]
                for _ in range(max_len)
            ]

            for i in range(group_count):
                for j, pair in enumerate(balanced[i]):
                    seat_matrix[j][i * 2] = pair[0]
                    seat_matrix[j][i * 2 + 1] = pair[1]

            # ---- 5. 显示 + 导出 ----
            self._fill_table(seat_matrix, group_count)
            self._export_excel(seat_matrix, group_count)

            QMessageBox.information(
                self.ui, "完成",
                f"成功为 {student_num} 名学生分配座位\n"
                f"结果已导出为 seat_groups.xlsx"
            )

        except Exception as e:
            QMessageBox.critical(self.ui, "错误", str(e))

    # =====================
    # 填充表格
    # =====================
    def _fill_table(self, matrix, group_count):
        table = self.ui.table
        rows = len(matrix)
        cols = group_count * 2

        table.setRowCount(rows)
        table.setColumnCount(cols)

        headers = []
        for i in range(group_count):
            headers.extend([f"第{i + 1}组", f"第{i + 1}组"])
        table.setHorizontalHeaderLabels(headers)

        colors = ['#e8f4fd', '#fde8e8', '#e8f8e8', '#f8f2e8']

        for r in range(rows):
            for c in range(cols):
                item = QTableWidgetItem(matrix[r][c])
                item.setTextAlignment(Qt.AlignCenter)
                item.setBackground(QColor(colors[c // 2]))
                table.setItem(r, c, item)

        table.resizeColumnsToContents()

    # =====================
    # 导出 Excel
    # =====================
    def _export_excel(self, seat_matrix, group_count):
        data = {}
        rows = len(seat_matrix)

        for i in range(group_count):
            left_col, right_col = [], []
            for r in range(rows):
                left_col.append(seat_matrix[r][i * 2])
                right_col.append(seat_matrix[r][i * 2 + 1])

            data[f"第{i + 1}组"] = left_col
            data[f"第{i + 1}组"] = right_col

        df = pd.DataFrame(data)
        df.to_excel("seat_groups.xlsx", index=False)
