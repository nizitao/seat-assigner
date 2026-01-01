import sys
import random
import pandas as pd
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton, QFileDialog,
    QLabel, QTextEdit, QTableWidget, QTableWidgetItem, QMessageBox
)
from PyQt5.QtCore import Qt, QMargins
from PyQt5.QtGui import QFont, QPalette, QColor


class SeatAssigner(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("课堂座位分配系统")
        self.resize(900, 700)

        # 设置应用样式
        self.setStyleSheet("""
            QWidget {
                background-color: #f5f7fa;
                font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
            }

            QPushButton {
                background-color: #4a6ee0;
                color: white;
                border: none;
                padding: 10px 15px;
                border-radius: 8px;
                font-weight: bold;
                font-size: 12px;
                min-height: 25px;
            }

            QPushButton:hover {
                background-color: #3a5ed0;
            }

            QPushButton:pressed {
                background-color: #2a4ec0;
            }

            QPushButton:disabled {
                background-color: #cccccc;
                color: #666666;
            }

            QLabel {
                color: #333333;
                font-size: 12px;
                padding: 5px 0px;
            }

            QTextEdit {
                border: 2px solid #e1e5eb;
                border-radius: 8px;
                padding: 8px;
                font-size: 12px;
                background-color: white;
                selection-background-color: #4a6ee0;
            }

            QTextEdit:focus {
                border-color: #4a6ee0;
            }

            QTableWidget {
                background-color: white;
                border: 2px solid #e1e5eb;
                border-radius: 8px;
                gridline-color: #e1e5eb;
                font-size: 11px;
            }

            QTableWidget::item {
                padding: 8px;
                border-bottom: 1px solid #f0f0f0;
            }

            QTableWidget::item:selected {
                background-color: #e3eaf9;
                color: #333333;
            }

            QHeaderView::section {
                background-color: #4a6ee0;
                color: white;
                padding: 10px;
                border: none;
                font-weight: bold;
                font-size: 11px;
            }

            QMessageBox {
                background-color: white;
            }

            QMessageBox QPushButton {
                min-width: 80px;
            }
        """)

        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # 标题
        title_label = QLabel("课堂座位分配系统")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setStyleSheet("""
            QLabel {
                font-size: 24px;
                font-weight: bold;
                color: #2c3e50;
                padding: 10px;
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #4a6ee0, stop:1 #6a8ef0);
                border-radius: 10px;
                color: white;
                margin: 5px;
            }
        """)
        title_label.setMinimumHeight(50)
        layout.addWidget(title_label)

        # 文件选择区域
        file_section = QWidget()
        file_layout = QVBoxLayout()
        file_layout.setContentsMargins(10, 10, 10, 10)

        file_title = QLabel("📁 学生名单导入")
        file_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #2c3e50;")
        file_layout.addWidget(file_title)

        self.file_btn = QPushButton("选择学生名单 Excel 文件")
        self.file_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                font-size: 13px;
                padding: 12px;
            }
            QPushButton:hover {
                background-color: #219653;
            }
        """)
        self.file_btn.clicked.connect(self.load_file)
        file_layout.addWidget(self.file_btn)

        self.file_label = QLabel("未选择文件")
        self.file_label.setStyleSheet("""
            QLabel {
                background-color: #f8f9fa;
                border: 1px dashed #dee2e6;
                border-radius: 6px;
                padding: 8px;
                color: #6c757d;
                font-size: 11px;
            }
        """)
        self.file_label.setMinimumHeight(30)
        file_layout.addWidget(self.file_label)

        file_section.setLayout(file_layout)
        file_section.setStyleSheet("""
            QWidget {
                background-color: white;
                border-radius: 10px;
                border: 1px solid #e1e5eb;
            }
        """)
        layout.addWidget(file_section)

        # 不可毗邻名单区域
        forbidden_section = QWidget()
        forbidden_layout = QVBoxLayout()
        forbidden_layout.setContentsMargins(10, 10, 10, 10)

        forbidden_title = QLabel("🚫 不可毗邻名单设置")
        forbidden_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #2c3e50;")
        forbidden_layout.addWidget(forbidden_title)

        input_info = QLabel("请输入不可毗邻的学生组合（格式：张三,李四;王五,赵六）")
        input_info.setStyleSheet("color: #7f8c8d; font-size: 11px;")
        forbidden_layout.addWidget(input_info)

        self.forbidden_input = QTextEdit()
        self.forbidden_input.setPlaceholderText("例如：张三,李四;王五,赵六\n多个组合用分号分隔，同一组合用逗号分隔")
        self.forbidden_input.setMaximumHeight(80)
        forbidden_layout.addWidget(self.forbidden_input)

        forbidden_section.setLayout(forbidden_layout)
        forbidden_section.setStyleSheet("""
            QWidget {
                background-color: white;
                border-radius: 10px;
                border: 1px solid #e1e5eb;
            }
        """)
        layout.addWidget(forbidden_section)

        # 生成按钮
        self.generate_btn = QPushButton("🎯 生成座位表")
        self.generate_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                font-size: 14px;
                padding: 15px;
                min-height: 30px;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
        """)
        self.generate_btn.clicked.connect(self.generate_seats)
        layout.addWidget(self.generate_btn)

        # 结果表格区域
        table_section = QWidget()
        table_layout = QVBoxLayout()
        table_layout.setContentsMargins(10, 10, 10, 10)

        table_title = QLabel("📊 座位分配结果")
        table_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #2c3e50;")
        table_layout.addWidget(table_title)

        self.table = QTableWidget()
        self.table.setAlternatingRowColors(True)
        table_layout.addWidget(self.table)

        table_section.setLayout(table_layout)
        table_section.setStyleSheet("""
            QWidget {
                background-color: white;
                border-radius: 10px;
                border: 1px solid #e1e5eb;
            }
        """)
        layout.addWidget(table_section)

        self.setLayout(layout)
        self.file_path = None

    def load_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "请选择学生名单 Excel 文件", "", "Excel 文件 (*.xlsx *.xls)"
        )
        if file_path:
            self.file_path = file_path
            # 显示简短的文件名
            short_path = file_path.split('/')[-1] if '/' in file_path else file_path
            self.file_label.setText(f"已选择: {short_path}")
            self.file_label.setStyleSheet("""
                QLabel {
                    background-color: #d4edda;
                    border: 1px solid #c3e6cb;
                    border-radius: 6px;
                    padding: 8px;
                    color: #155724;
                    font-size: 11px;
                }
            """)

    def generate_seats(self):
        if not self.file_path:
            QMessageBox.warning(self, "错误", "请先选择 Excel 文件")
            return

        try:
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
            for i in range(len(shuffled_rank) // 2):
                pairs.append([shuffled_rank[i], shuffled_rank[-(i + 1)]])
            if len(shuffled_rank) % 2 != 0:
                pairs.append([shuffled_rank[len(shuffled_rank) // 2], "空位"])

            # 分组
            group_count = 4
            balanced_groups = [[] for _ in range(group_count)]
            for idx, pair in enumerate(pairs):
                group_idx = idx % group_count
                balanced_groups[group_idx].append(pair)

            # 转矩阵
            max_len = max(len(g) for g in balanced_groups)
            seat_matrix = [["" for _ in range(group_count * 2)] for _ in range(max_len)]
            for i in range(group_count):
                for j in range(len(balanced_groups[i])):
                    seat_matrix[j][i * 2] = balanced_groups[i][j][0]
                    seat_matrix[j][i * 2 + 1] = balanced_groups[i][j][1]

            # 美化表格显示
            self.table.setRowCount(max_len)
            self.table.setColumnCount(group_count * 2)

            # 设置表头
            headers = []
            for i in range(group_count):
                headers.extend([f"第{i + 1}组-左", f"第{i + 1}组-右"])
            self.table.setHorizontalHeaderLabels(headers)

            # 填充数据并设置样式
            for r in range(max_len):
                for c in range(group_count * 2):
                    item = QTableWidgetItem(seat_matrix[r][c])
                    # 为不同组设置不同的背景色
                    group_color = c // 2
                    colors = ['#e8f4fd', '#fde8e8', '#e8f8e8', '#f8f2e8']
                    if seat_matrix[r][c]:  # 非空单元格
                        item.setBackground(QColor(colors[group_color]))
                    else:  # 空单元格
                        item.setBackground(QColor('#f8f9fa'))
                    item.setTextAlignment(Qt.AlignCenter)
                    self.table.setItem(r, c, item)

            # 调整列宽
            self.table.resizeColumnsToContents()

            # 保存 Excel
            data = {}
            for i in range(group_count):
                col1, col2 = [], []
                for j in range(max_len):
                    col1.append(seat_matrix[j][i * 2])
                    col2.append(seat_matrix[j][i * 2 + 1])
                data[f"第{i + 1}组-左"] = col1
                data[f"第{i + 1}组-右"] = col2

            output_df = pd.DataFrame(data)
            output_df.to_excel("seat_groups.xlsx", index=False)

            # 美化成功消息框
            msg = QMessageBox()
            msg.setWindowTitle("完成")
            msg.setText("🎉 座位分配完成！")
            msg.setInformativeText(f"成功为 {student_num} 名学生分配座位\n结果已保存到 seat_groups.xlsx")
            msg.setIcon(QMessageBox.Information)
            msg.exec_()

        except Exception as e:
            QMessageBox.critical(self, "错误", f"处理文件时出现错误：{str(e)}")


if __name__ == "__main__":
    app = QApplication(sys.argv)

    # 设置应用程序字体
    font = QFont("Microsoft YaHei", 9)
    app.setFont(font)

    window = SeatAssigner()
    window.show()
    sys.exit(app.exec_())