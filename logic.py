# logic.py
import random
import pandas as pd
from PyQt5.QtWidgets import QFileDialog, QMessageBox, QTableWidgetItem
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor


class SeatAssignerLogic:
    def __init__(self, ui):
        self.ui = ui
        self.file_path = None

        # 绑定信号
        self.ui.file_btn.clicked.connect(self.load_file)
        self.ui.generate_btn.clicked.connect(self.generate_seats)

    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self.ui, "选择 Excel 文件", "", "Excel (*.xlsx *.xls)"
        )
        if path:
            self.file_path = path
            name = path.split("/")[-1]
            self.ui.file_label.setText(f"已选择: {name}")

    def generate_seats(self):
        if not self.file_path:
            QMessageBox.warning(self.ui, "错误", "请先选择 Excel 文件")
            return

        try:
            df = pd.read_excel(self.file_path)
            df = df.sort_values(by="排名")
            student_rank = df["姓名"].tolist()
            student_num = len(student_rank)

            # ===== 1. 分组并洗牌 =====
            if student_num <= 10:
                random.shuffle(student_rank)
                shuffled = student_rank
            else:
                group_size = 5
                groups = [
                    student_rank[i:i + group_size]
                    for i in range(0, student_num, group_size)
                ]
                for g in groups:
                    random.shuffle(g)
                shuffled = [s for g in groups for s in g]

            # ===== 2. 首尾配对 =====
            pairs = []
            for i in range(len(shuffled) // 2):
                pairs.append([shuffled[i], shuffled[-(i + 1)]])
            if len(shuffled) % 2:
                pairs.append([shuffled[len(shuffled) // 2], "空位"])

            # ===== 3. 均匀分到 4 组 =====
            group_count = 4
            balanced_groups = [[] for _ in range(group_count)]
            for idx, pair in enumerate(pairs):
                balanced_groups[idx % group_count].append(pair)

            # ===== 4. 转成矩阵 =====
            max_len = max(len(g) for g in balanced_groups)
            seat_matrix = [["" for _ in range(group_count * 2)] for _ in range(max_len)]

            for i in range(group_count):
                for j in range(len(balanced_groups[i])):
                    seat_matrix[j][i * 2] = balanced_groups[i][j][0]
                    seat_matrix[j][i * 2 + 1] = balanced_groups[i][j][1]

            self._fill_table(seat_matrix, group_count)

            QMessageBox.information(
                self.ui, "完成",
                f"成功为 {student_num} 名学生分配座位"
            )

        except Exception as e:
            QMessageBox.critical(self.ui, "错误", str(e))

    def _fill_table(self, seat_matrix, group_count):
        table = self.ui.table
        rows = len(seat_matrix)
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
                item = QTableWidgetItem(seat_matrix[r][c])
                item.setTextAlignment(Qt.AlignCenter)
                item.setBackground(QColor(colors[c // 2]))
                table.setItem(r, c, item)

        table.resizeColumnsToContents()
