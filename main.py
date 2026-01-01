import sys
import random
import pandas as pd
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton, QFileDialog,
    QLabel, QTextEdit, QTableWidget, QTableWidgetItem, QMessageBox
)

class SeatAssigner(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("课堂座位分配系统")
        self.resize(800, 600)

        layout = QVBoxLayout()

        # 文件选择按钮
        self.file_btn = QPushButton("选择学生名单 Excel 文件")
        self.file_btn.clicked.connect(self.load_file)
        layout.addWidget(self.file_btn)

        # 显示文件路径
        self.file_label = QLabel("未选择文件")
        layout.addWidget(self.file_label)

        # 输入不可毗邻名单
        self.input_label = QLabel("请输入不可毗邻名单（格式：张三,李四;王五,赵六）：")
        layout.addWidget(self.input_label)
        self.forbidden_input = QTextEdit()
        layout.addWidget(self.forbidden_input)

        # 生成按钮
        self.generate_btn = QPushButton("生成座位表")
        self.generate_btn.clicked.connect(self.generate_seats)
        layout.addWidget(self.generate_btn)

        # 表格展示结果
        self.table = QTableWidget()
        layout.addWidget(self.table)

        self.setLayout(layout)
        self.file_path = None

    def load_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "请选择学生名单 Excel 文件", "", "Excel 文件 (*.xlsx *.xls)"
        )
        if file_path:
            self.file_path = file_path
            self.file_label.setText(f"已选择文件: {file_path}")

    def generate_seats(self):
        if not self.file_path:
            QMessageBox.warning(self, "错误", "请先选择 Excel 文件")
            return

        df = pd.read_excel(self.file_path)
        df = df.sort_values(by="排名")
        student_rank = df["姓名"].tolist()
        student_num = len(student_rank)

        # 排座位逻辑
        if student_num <= 10:
            random.shuffle(student_rank)
            shuffled_rank = student_rank
        else:
            group_size = 5
            groups = [student_rank[i:i + group_size] for i in range(0, student_num, group_size)]
            for g in groups:
                random.shuffle(g)
            shuffled_rank = [s for g in groups for s in g]

        # 首尾交替，两两配对
        pairs = []
        for i in range(len(shuffled_rank)//2):
            pairs.append([shuffled_rank[i], shuffled_rank[-(i+1)]])
        if len(shuffled_rank) % 2 != 0:
            pairs.append([shuffled_rank[len(shuffled_rank)//2], "空位"])

        # 分组
        group_count = 4
        balanced_groups = [[] for _ in range(group_count)]
        for idx, pair in enumerate(pairs):
            group_idx = idx % group_count
            balanced_groups[group_idx].append(pair)

        # 转矩阵
        max_len = max(len(g) for g in balanced_groups)
        seat_matrix = [["" for _ in range(group_count*2)] for _ in range(max_len)]
        for i in range(group_count):
            for j in range(len(balanced_groups[i])):
                seat_matrix[j][i*2]   = balanced_groups[i][j][0]
                seat_matrix[j][i*2+1] = balanced_groups[i][j][1]

        # 展示到表格
        self.table.setRowCount(max_len)
        self.table.setColumnCount(group_count*2)
        self.table.setHorizontalHeaderLabels(
            [f"组{i+1}-座位1" for i in range(group_count)] +
            [f"组{i+1}-座位2" for i in range(group_count)]
        )
        for r in range(max_len):
            for c in range(group_count*2):
                self.table.setItem(r, c, QTableWidgetItem(seat_matrix[r][c]))

        # 保存 Excel
        data = {}
        for i in range(group_count):
            col1, col2 = [], []
            for j in range(max_len):
                col1.append(seat_matrix[j][i*2])
                col2.append(seat_matrix[j][i*2+1])
            data[f"组{i+1}-座位1"] = col1
            data[f"组{i+1}-座位2"] = col2

        output_df = pd.DataFrame(data)
        output_df.to_excel("seat_groups.xlsx", index=False)
        QMessageBox.information(self, "完成", "排座位结果已保存到 seat_groups.xlsx")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = SeatAssigner()
    window.show()
    sys.exit(app.exec_())
