import random
import pandas as pd
from PyQt5.QtWidgets import (
    QFileDialog, QMessageBox, QTableWidgetItem, QListWidgetItem
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor


class SeatAssignerLogic:
    def __init__(self, ui):
        self.ui = ui
        self.file_path = None
        self.forbidden_selected = set()
        # 信号连接 
        self.ui.file_btn.clicked.connect(self.load_file)
        self.ui.generate_btn.clicked.connect(self.generate_seats)
        # 连接列表项变化信号（处理勾选） 
        self.ui.student_list.itemChanged.connect(self._on_list_item_changed)
    # =====================
    # 导入 Excel 并刷新列表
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
        self._populate_student_list()
    # =====================
    # 填充左侧列表
    # =====================
    def _populate_student_list(self):
        self.ui.student_list.clear()
        self.forbidden_selected.clear()
        try:
            df = pd.read_excel(self.file_path)            # 假设Excel有名为"姓名"的列，如果没有则取第一列 
            col_name = "姓名" if "姓名" in df.columns else df.columns[0]
            names = df[col_name].tolist()
            for name in names:
                item = QListWidgetItem(str(name))
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)  # 启用复选框
                item.setCheckState(Qt.Unchecked)
                self.ui.student_list.addItem(item)
        except Exception as e:
            QMessageBox.warning(self.ui, "读取错误", f"读取Excel失败: {str(e)}")
    # =====================
    # 监听勾选状态
    # =====================
    def _on_list_item_changed(self, item):
        name = item.text()
        if item.checkState() == Qt.Checked:
            self.forbidden_selected.add(name)
            item.setBackground(QColor("#fee2e2"))
        else:
            self.forbidden_selected.discard(name)
            item.setBackground(QColor("transparent"))
    # =====================
    # 生成座位表（核心逻辑）
    # =====================
    def generate_seats(self):
        if not self.file_path:
            QMessageBox.warning(self.ui, "错误", "请先选择 Excel 文件")
            return

        try:
            # 1. 准备学生名单数据
            df = pd.read_excel(self.file_path)
            col_name = "姓名" if "姓名" in df.columns else df.columns[0]
            all_students = [str(n) for n in df[col_name].tolist()]

            # 分离“被标记学生”和“普通学生”
            forbidden_pool = [s for s in all_students if s in self.forbidden_selected]
            normal_pool = [s for s in all_students if s not in self.forbidden_selected]
            student_rank = df["姓名"].tolist()
            student_num = len(student_rank)

            random.shuffle(forbidden_pool)
            random.shuffle(normal_pool)

            # 2. 建立矩阵（固定 8 列，即 4 组 x 2 人）
            cols = 8
            # 计算所需行数，并确保至少有 7 行以容纳固定空位
            rows = max(7, (len(all_students) + 2 + cols - 1) // cols)
            matrix = [["" for _ in range(cols)] for _ in range(rows)]

            # 3. 设置固定空位：(4A, 7) 和 (4B, 7)
            # A/B 列索引：第4组对应索引 6 和 7；第7行对应索引 6
            fixed_coords = [(6, 6), (6, 7)]
            for r, c in fixed_coords:
                matrix[r][c] = "空位"

            # 4. 获取除固定空位外的所有可用坐标，并打乱增加随机性
            available_coords = [
                (r, c) for r in range(rows) for c in range(cols)
                if (r, c) not in fixed_coords
            ]
            random.shuffle(available_coords)

            # 冲突检测函数：检查周围 4x4 范围内是否已有标记学生
            def is_safe(r, c):
                # 检查半径为 3 的网格范围
                for dr in range(-3, 4):
                    for dc in range(-3, 4):
                        nr, nc = r + dr, c + dc
                        if 0 <= nr < rows and 0 <= nc < cols:
                            if matrix[nr][nc] in self.forbidden_selected:
                                return False
                return True

            # 5. 优先放置标记学生
            placed_forbidden = 0
            remaining_after_forbidden = []

            for r, c in available_coords:
                if placed_forbidden < len(forbidden_pool) and is_safe(r, c):
                    matrix[r][c] = forbidden_pool[placed_forbidden]
                    placed_forbidden += 1
                else:
                    remaining_after_forbidden.append((r, c))

            # 如果标记学生太多放不下，弹出警告
            if placed_forbidden < len(forbidden_pool):
                QMessageBox.warning(self.ui, "约束冲突", "标记学生过多，无法完全满足 4x4 间距。")
                normal_pool.extend(forbidden_pool[placed_forbidden:])
                random.shuffle(normal_pool)

            # 6. 填充普通学生
            for r, c in remaining_after_forbidden:
                if normal_pool:
                    matrix[r][c] = normal_pool.pop()
                elif matrix[r][c] == "":
                    matrix[r][c] = "空位"

            # 7. 显示与导出 
            self._fill_table(matrix, 4)
            self._export_excel(matrix, 4)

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
        cols = len(matrix[0])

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
                # 视觉标记
                if val in self.forbidden_selected:
                    item.setForeground(QColor("#c0392b"))  # 红色
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                elif val == "空位":
                    item.setForeground(QColor("#95a5a6"))  # 灰色

                item.setBackground(QColor(colors[(c // 2) % 4]))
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
