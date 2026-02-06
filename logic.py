import random
import pandas as pd
from PyQt5.QtWidgets import (
    QFileDialog, QMessageBox, QTableWidgetItem, QListWidgetItem
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from itertools import zip_longest


class SeatAssignerLogic:
    def __init__(self, ui):
        self.ui = ui
        self.file_path = None
        self.forbidden_selected = set()

        self.ui.file_btn.clicked.connect(self.load_file)
        self.ui.generate_btn.clicked.connect(self.generate_seats)
        self.ui.student_list.itemChanged.connect(self._on_list_item_changed)

    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(self.ui, "选择 Excel 文件", "", "Excel (*.xlsx *.xls)")
        if not path: return
        self.file_path = path
        self.ui.file_label.setText(f"已选择: {path.split('/')[-1]}")
        self._populate_student_list()

    def _populate_student_list(self):
        self.ui.student_list.clear()
        self.forbidden_selected.clear()
        try:
            df = pd.read_excel(self.file_path)
            col_name = "姓名" if "姓名" in df.columns else df.columns[0]
            for name in df[col_name].tolist():
                item = QListWidgetItem(str(name))
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Unchecked)
                self.ui.student_list.addItem(item)
        except Exception as e:
            QMessageBox.warning(self.ui, "读取错误", f"错误: {str(e)}")

    def _on_list_item_changed(self, item):
        if item.checkState() == Qt.Checked:
            self.forbidden_selected.add(item.text())
            item.setBackground(QColor("#fee2e2"))
        else:
            self.forbidden_selected.discard(item.text())
            item.setBackground(QColor("transparent"))

    def generate_seats(self):
        if not self.file_path:
            QMessageBox.warning(self.ui, "警告", "请先加载学生名单！")
            return

        try:
            df = pd.read_excel(self.file_path)
            col_name = "姓名" if "姓名" in df.columns else df.columns[0]
            students = df[col_name].dropna().tolist()
            random.shuffle(students)

            group_count = 4  # 假设4大组
            # 改进点 1：计算每个位置的总数，确保覆盖所有学生
            # 每行可以坐 group_count * 2 (即8人)
            total_students = len(students)
            per_row_capacity = group_count * 2

            import math
            rows = math.ceil(total_students / per_row_capacity)

            # 改进点 2：用“空位”补齐，防止 zip_longest 或切片丢失数据
            full_seats_count = rows * per_row_capacity
            padded_students = students + ["空位"] * (full_seats_count - total_students)

            # 改进点 3：重新构建矩阵
            matrix = []
            for r in range(rows):
                # 每次取出一整行的人数 (8人)
                row_data = padded_students[r * per_row_capacity: (r + 1) * per_row_capacity]
                matrix.append(row_data)

            self._fill_table(matrix, group_count)
            QMessageBox.information(self.ui, "成功", f"座位表已生成！共安排 {total_students} 人。")

        except Exception as e:
            QMessageBox.critical(self.ui, "错误", f"生成失败: {str(e)}")

    def _fill_table(self, matrix, group_count):
        table = self.ui.table
        rows, cols = len(matrix), len(matrix[0])
        table.setRowCount(rows)
        table.setColumnCount(cols)
        headers = []
        for i in range(group_count):
            headers.extend([f"第{i + 1}组-A", f"第{i + 1}组-B"])
        table.setHorizontalHeaderLabels(headers)

        colors = ['#e8f4fd', '#fde8e8', '#e8f8e8', '#f8f2e8']
        for r in range(rows):
            for c in range(cols):
                val = matrix[r][c]
                item = QTableWidgetItem(str(val))
                item.setTextAlignment(Qt.AlignCenter)
                if val in self.forbidden_selected:
                    item.setForeground(QColor("#c0392b"))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                elif val == "空位":
                    item.setForeground(QColor("#95a5a6"))
                item.setBackground(QColor(colors[(c // 2) % 4]))
                table.setItem(r, c, item)
        table.resizeColumnsToContents()

    def _export_excel(self, matrix, group_count):
        data = {}
        for i in range(group_count):
            data[f"第{i+1}组-左"] = [matrix[r][i*2] for r in range(len(matrix))]
            data[f"第{i+1}组-右"] = [matrix[r][i*2+1] for r in range(len(matrix))]
        pd.DataFrame(data).to_excel("seat_groups.xlsx", index=False)