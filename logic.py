import random
import pandas as pd
import math
import numpy as np
import os
from typing import List, Tuple, Any, Optional, Callable
from PyQt5.QtWidgets import (
    QFileDialog, QMessageBox, QTableWidgetItem, QListWidgetItem
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QColor


# ==================== 优化算法基类 ====================
class OptimizationAlgorithm:
    """优化算法基类"""
    
    def __init__(self, students: List[str], forbidden_pairs: List[Tuple[str, str]], rows: int, cols: int):
        self.students = students
        self.forbidden_pairs = forbidden_pairs
        self.rows = rows
        self.cols = cols
        self.total_seats = rows * cols
        
    def get_neighbors(self, solution: List[str]) -> List[List[str]]:
        """生成邻域解（抽象方法，应由子类实现）
        
        Args:
            solution: 当前解，座位安排的列表
            
        Returns:
            List[List[str]]: 邻域解列表
        """
        raise NotImplementedError
    
    def fitness(self, solution: List[str]) -> float:
        """计算适应度/目标值（抽象方法，应由子类实现）
        
        Args:
            solution: 当前解，座位安排的列表
            
        Returns:
            float: 适应度值（遗传算法中越高越好，模拟退火中越低越好）
        """
        raise NotImplementedError
    
    def solve(self, progress_callback: Optional[Callable[[float], None]] = None) -> List[str]:
        """执行算法（抽象方法，应由子类实现）
        
        Args:
            progress_callback: 可选的进度回调函数
            
        Returns:
            List[str]: 优化后的座位安排
        """
        raise NotImplementedError
    
    def _get_adjacent_seats(self, idx: int) -> List[int]:
        """获取相邻座位索引
        
        Args:
            idx: 当前座位索引
            
        Returns:
            List[int]: 相邻座位索引列表
        """
        row, col = idx // self.cols, idx % self.cols
        adjacent = []
        # 左右相邻
        if col > 0:
            adjacent.append(idx - 1)
        if col < self.cols - 1:
            adjacent.append(idx + 1)
        # 前后相邻
        if row > 0:
            adjacent.append(idx - self.cols)
        if row < self.rows - 1:
            adjacent.append(idx + self.cols)
        return adjacent


# ==================== 遗传算法 (GA) ====================
class GeneticAlgorithm(OptimizationAlgorithm):
    """遗传算法实现"""
    
    def __init__(self, students: List[str], forbidden_pairs: List[Tuple[str, str]], rows: int, cols: int, 
                 pop_size: int = 100, generations: int = 200, mutation_rate: float = 0.1, elite_count: int = 2):
        super().__init__(students, forbidden_pairs, rows, cols)
        self.pop_size = pop_size
        self.generations = generations
        self.mutation_rate = mutation_rate
        self.elite_count = elite_count
        
    def _create_individual(self):
        """创建个体（学生排列 + 空位填充在最后一排）"""
        # 空位放在最后一排
        seats = self.students.copy()
        while len(seats) < self.total_seats:
            seats.append("空位")
        # 交换：学生和最后一排的空位位置互换，确保空位在最后
        last_row_start = (self.rows - 1) * self.cols
        empty_positions = []
        student_positions = []
        for i, s in enumerate(seats):
            if s == "空位":
                empty_positions.append(i)
            else:
                student_positions.append(i)
        # 交换：将空位移到最后
        for i, emp_pos in enumerate(empty_positions):
            if emp_pos < last_row_start:
                # 找一个学生位置交换
                swap_pos = student_positions[i % len(student_positions)]
                seats[emp_pos], seats[swap_pos] = seats[swap_pos], seats[emp_pos]
                student_positions.remove(swap_pos)
                student_positions.append(emp_pos)
        random.shuffle(seats)
        return seats
    
    def _is_last_row(self, idx):
        """判断座位是否在最后一排"""
        row = idx // self.cols
        return row == self.rows - 1
    
    def fitness(self, solution):
        """计算适应度：惩罚禁止配对 + 奖励空位在最后一排"""
        penalty = 0
        # 惩罚禁止配对相邻
        for i, student in enumerate(solution):
            if student == "空位":
                continue
            adjacent = self._get_adjacent_seats(i)
            for adj_idx in adjacent:
                if adj_idx < len(solution) and solution[adj_idx] != "空位":
                    pair = frozenset([student, solution[adj_idx]])
                    if pair in self.forbidden_pairs:
                        penalty += 1
        # 奖励空位在最后一排
        empty_bonus = sum(1 for i, s in enumerate(solution) if s == "空位" and self._is_last_row(i))
        return -penalty + empty_bonus * 2  # 适应度越高越好
    
    def _selection(self, population, fitnesses):
        """轮盘赌选择"""
        total_fitness = sum(fitnesses)
        if total_fitness <= 0:
            return random.choice(population)
        probs = [f / total_fitness for f in fitnesses]
        return random.choices(population, weights=probs, k=1)[0]
    
    def _crossover(self, parent1, parent2):
        """顺序交叉 (OX)，确保空位在最后"""
        size = len(parent1)
        start, end = sorted(random.sample(range(size), 2))
        
        child1 = [None] * size
        child2 = [None] * size
        
        # 复制中间段
        child1[start:end+1] = parent1[start:end+1]
        child2[start:end+1] = parent2[start:end+1]
        
        # 填充剩余位置
        def fill_child(child, parent):
            parent_idx = 0
            for i in range(size):
                if child[i] is None:
                    while parent_idx < len(parent) and parent[parent_idx] in child:
                        parent_idx += 1
                    if parent_idx < len(parent):
                        child[i] = parent[parent_idx]
                        parent_idx += 1
            return child
        
        child1, child2 = fill_child(child1, parent2), fill_child(child2, parent1)
        
        # 确保空位在最后一排
        child1 = self._ensure_empty_at_last_row(child1)
        child2 = self._ensure_empty_at_last_row(child2)
        
        return child1, child2
    
    def _ensure_empty_at_last_row(self, solution):
        """确保空位都在最后一排"""
        last_row_start = (self.rows - 1) * self.cols
        
        # 找出当前空位位置和非空位置
        empty_positions = [i for i, s in enumerate(solution) if s == "空位"]
        student_positions = [i for i, s in enumerate(solution) if s != "空位"]
        
        # 将空位移到最后
        for i, emp_pos in enumerate(empty_positions):
            if emp_pos < last_row_start:
                # 从后面找一个学生位置来交换
                target_swap = last_row_start + i if i < self.cols else student_positions[0]
                if target_swap < len(solution) and solution[target_swap] != "空位":
                    solution[emp_pos], solution[target_swap] = solution[target_swap], solution[emp_pos]
        
        return solution
    
    def _mutate(self, individual):
        """交换变异（只交换学生，不移动空位）"""
        if random.random() < self.mutation_rate:
            # 只在学生位置之间交换，不影响空位
            valid_positions = [i for i in range(len(individual)) if individual[i] != "空位"]
            if len(valid_positions) >= 2:
                idx1, idx2 = random.sample(valid_positions, 2)
                individual[idx1], individual[idx2] = individual[idx2], individual[idx1]
        return individual
    
    def solve(self, progress_callback=None):
        """执行遗传算法"""
        # 初始化种群
        population = [self._create_individual() for _ in range(self.pop_size)]
        best_solution = None
        best_fitness = float('-inf')
        
        for gen in range(self.generations):
            # 计算适应度
            fitnesses = [self.fitness(ind) for ind in population]
            
            # 记录最佳解
            gen_best_idx = fitnesses.index(max(fitnesses))
            if fitnesses[gen_best_idx] > best_fitness:
                best_fitness = fitnesses[gen_best_idx]
                best_solution = population[gen_best_idx].copy()
            
            if progress_callback:
                progress_callback((gen + 1) / self.generations * 100)
            
            # 精英保留
            elite_indices = np.argsort(fitnesses)[-self.elite_count:]
            new_population = [population[i].copy() for i in elite_indices]
            
            # 生成新个体
            while len(new_population) < self.pop_size:
                parent1 = self._selection(population, fitnesses)
                parent2 = self._selection(population, fitnesses)
                child1, child2 = self._crossover(parent1, parent2)
                new_population.append(self._mutate(child1))
                if len(new_population) < self.pop_size:
                    new_population.append(self._mutate(child2))
            
            population = new_population
        
        return best_solution


# ==================== 模拟退火算法 (SA) ====================
class SimulatedAnnealing(OptimizationAlgorithm):
    """模拟退火算法实现"""
    
    def __init__(self, students: List[str], forbidden_pairs: List[Tuple[str, str]], rows: int, cols: int,
                 initial_temp: float = 1000, final_temp: float = 1, cooling_rate: float = 0.995,
                 iterations_per_temp: int = 100):
        super().__init__(students, forbidden_pairs, rows, cols)
        self.initial_temp = initial_temp
        self.final_temp = final_temp
        self.cooling_rate = cooling_rate
        self.iterations_per_temp = iterations_per_temp
        
    def _is_last_row(self, idx):
        """判断座位是否在最后一排"""
        row = idx // self.cols
        return row == self.rows - 1
    
    def fitness(self, solution):
        """计算目标值（越小越好）"""
        penalty = 0
        # 惩罚禁止配对相邻
        for i, student in enumerate(solution):
            if student == "空位":
                continue
            adjacent = self._get_adjacent_seats(i)
            for adj_idx in adjacent:
                if adj_idx < len(solution) and solution[adj_idx] != "空位":
                    pair = frozenset([student, solution[adj_idx]])
                    if pair in self.forbidden_pairs:
                        penalty += 1
        # 奖励空位在最后一排
        empty_bonus = sum(1 for i, s in enumerate(solution) if s == "空位" and self._is_last_row(i))
        return penalty - empty_bonus * 2
    
    def _generate_neighbor(self, solution):
        """生成邻域解（交换两个学生）"""
        neighbor = solution.copy()
        n = len(neighbor)
        
        # 找到有效位置（排除空位）
        valid_positions = [i for i in range(n) if neighbor[i] != "空位"]
        
        if len(valid_positions) < 2:
            return neighbor
        
        # 随机交换两个学生
        idx1, idx2 = random.sample(valid_positions, 2)
        neighbor[idx1], neighbor[idx2] = neighbor[idx2], neighbor[idx1]
        
        return neighbor
    
    def _acceptance_probability(self, current_cost, new_cost, temperature):
        """Metropolis接受准则"""
        if new_cost < current_cost:
            return 1.0
        delta = new_cost - current_cost
        return math.exp(-delta / temperature)
    
    def solve(self, progress_callback=None):
        """执行模拟退火算法"""
        # 初始化：空位放在最后一排
        current_solution = self.students.copy()
        while len(current_solution) < self.total_seats:
            current_solution.append("空位")
        # 确保空位在最后一排
        last_row_start = (self.rows - 1) * self.cols
        empty_positions = [i for i, s in enumerate(current_solution) if s == "空位"]
        student_positions = [i for i, s in enumerate(current_solution) if s != "空位"]
        for i, emp_pos in enumerate(empty_positions):
            if emp_pos < last_row_start:
                swap_pos = student_positions[i % len(student_positions)]
                current_solution[emp_pos], current_solution[swap_pos] = current_solution[swap_pos], current_solution[emp_pos]
                student_positions.remove(swap_pos)
                student_positions.append(emp_pos)
        # 只对学生位置进行 shuffle，保持空位在最后一排
        student_vals = [current_solution[i] for i in student_positions]
        random.shuffle(student_vals)
        for idx, pos in enumerate(student_positions):
            current_solution[pos] = student_vals[idx]
        
        current_cost = self.fitness(current_solution)
        best_solution = current_solution.copy()
        best_cost = current_cost
        
        temperature = self.initial_temp
        iteration = 0
        total_iterations = int(math.log(self.final_temp / self.initial_temp, 
                                         1 / self.cooling_rate)) * self.iterations_per_temp
        
        while temperature > self.final_temp:
            for _ in range(self.iterations_per_temp):
                # 生成邻域解
                neighbor = self._generate_neighbor(current_solution)
                neighbor_cost = self.fitness(neighbor)
                
                # 决定是否接受
                if self._acceptance_probability(current_cost, neighbor_cost, temperature) > random.random():
                    current_solution = neighbor
                    current_cost = neighbor_cost
                
                # 更新最优解
                if current_cost < best_cost:
                    best_solution = current_solution.copy()
                    best_cost = current_cost
                
                iteration += 1
            
            temperature *= self.cooling_rate
            
            if progress_callback:
                progress = 100 * (1 - temperature / self.initial_temp)
                progress_callback(progress)
        
        return best_solution


# ==================== 后台优化线程 ====================
class OptimizationThread(QThread):
    """后台优化线程"""
    progress = pyqtSignal(float)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)
    
    def __init__(self, algorithm_type: str, students: List[str], forbidden_pairs: List[Tuple[str, str]], rows: int, cols: int):
        super().__init__()
        self.algorithm_type = algorithm_type
        self.students = students
        self.forbidden_pairs = forbidden_pairs
        self.rows = rows
        self.cols = cols
        
    def run(self):
        try:
            if self.algorithm_type == "GA":
                algo = GeneticAlgorithm(self.students, self.forbidden_pairs, 
                                        self.rows, self.cols)
            else:  # SA
                algo = SimulatedAnnealing(self.students, self.forbidden_pairs,
                                         self.rows, self.cols)
            
            result = algo.solve(progress_callback=self.progress.emit)
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


# ==================== 座位分配逻辑 ====================
class SeatAssignerLogic:
    def __init__(self, ui: Any):
        self.ui = ui
        self.file_path = None
        self.forbidden_selected = set()
        self.students = []
        self.optimization_thread = None
        self.current_matrix = None  # 存储当前座位矩阵
        self.current_rows = 0
        self.current_cols = 0

        self.ui.file_btn.clicked.connect(self.load_file)
        self.ui.generate_btn.clicked.connect(self.generate_seats)
        self.ui.student_list.itemChanged.connect(self._on_list_item_changed)
        self.ui.theme_btn.toggled.connect(self.toggle_theme)
        self.ui.save_btn.clicked.connect(self.save_seats)

    def toggle_theme(self, dark_mode: bool):
        """切换深色/浅色主题"""
        if dark_mode:
            # 切换到深色主题
            self.ui.theme_btn.setText("☀️ 浅色模式")
            style_path = os.path.join(os.path.dirname(__file__), "style_dark.qss")
        else:
            # 切换到浅色主题
            self.ui.theme_btn.setText("🌙 深色模式")
            style_path = os.path.join(os.path.dirname(__file__), "style.qss")
        
        try:
            with open(style_path, encoding="utf-8") as f:
                self.ui.styleSheetObj = f.read()
                self.ui.setStyleSheet(self.ui.styleSheetObj)
        except Exception as e:
            QMessageBox.warning(self.ui, "警告", f"加载主题失败: {str(e)}")

    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(self.ui, "选择 Excel 文件", "", "Excel (*.xlsx *.xls)")
        if not path:
            return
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

    def _on_list_item_changed(self, item: QListWidgetItem):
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
            self.students = df[col_name].dropna().tolist()

            total_students = len(self.students)
            
            # 从UI的spinbox获取行数和列数
            rows = self.ui.rows_spinbox.value()
            cols = self.ui.cols_spinbox.value()
            
            # 检查座位数是否足够
            total_seats = rows * cols
            if total_students > total_seats:
                QMessageBox.warning(self.ui, "警告", 
                    f"学生人数 ({total_students}) 超过座位数 ({total_seats})！\n"
                    f"请增加行数或列数，或减少学生人数。")
                return

            # 构建禁止配对列表
            forbidden_list = list(self.forbidden_selected)
            forbidden_pairs_list: List[Tuple[str, str]] = []
            for i in range(len(forbidden_list)):
                for j in range(i + 1, len(forbidden_list)):
                    forbidden_pairs_list.append((forbidden_list[i], forbidden_list[j]))

            # 获取选中的算法
            algorithm = self.ui.algorithm_combo.currentText().split()[0]

            # 显示进度
            self.ui.progress_bar.setVisible(True)
            self.ui.progress_bar.setValue(0)
            self.ui.generate_btn.setEnabled(False)

            # 创建并启动优化线程
            self.optimization_thread = OptimizationThread(
                algorithm, self.students.copy(), forbidden_pairs_list, rows, cols
            )
            self.optimization_thread.progress.connect(self._on_progress)
            self.optimization_thread.finished.connect(lambda result: self._on_optimization_finished(result, rows, cols))
            self.optimization_thread.error.connect(self._on_optimization_error)
            self.optimization_thread.start()

        except Exception as e:
            QMessageBox.critical(self.ui, "错误", f"生成失败: {str(e)}")
            self.ui.generate_btn.setEnabled(True)

    def _on_progress(self, value: float):
        self.ui.progress_bar.setValue(int(value))

    def _on_optimization_finished(self, result: List[str], rows: int, cols: int):
        """优化完成，构建座位矩阵"""
        self.ui.progress_bar.setVisible(False)
        self.ui.generate_btn.setEnabled(True)

        # 将一维结果转换为二维矩阵
        matrix = []
        for r in range(rows):
            row_data = result[r * cols: (r + 1) * cols]
            matrix.append(row_data)

        # 保存当前座位矩阵
        self.current_matrix = matrix
        self.current_rows = rows
        self.current_cols = cols

        group_count = 4
        self._fill_table(matrix, group_count)

        # 计算约束违反数
        penalty = 0
        forbidden_list = list(self.forbidden_selected)
        for i in range(len(forbidden_list)):
            for j in range(i + 1, len(forbidden_list)):
                pair = frozenset([forbidden_list[i], forbidden_list[j]])
                # 检查是否相邻
                for r, row in enumerate(matrix):
                    for c, student in enumerate(row):
                        if student == forbidden_list[i]:
                            # 检查相邻
                            adjacent = [(r, c-1), (r, c+1), (r-1, c), (r+1, c)]
                            for ar, ac in adjacent:
                                if 0 <= ar < rows and 0 <= ac < cols:
                                    if matrix[ar][ac] == forbidden_list[j]:
                                        penalty += 1

        if penalty == 0:
            QMessageBox.information(self.ui, "成功", f"座位表已生成！（{self.ui.algorithm_combo.currentText()}）")
        else:
            QMessageBox.warning(self.ui, "提示", 
                f"座位表已生成！（{self.ui.algorithm_combo.currentText()}）\n"
                f"注意：有 {penalty} 对禁止毗邻的学生可能仍相邻，算法已尽量优化。")

    def _on_optimization_error(self, error_msg: str):
        self.ui.progress_bar.setVisible(False)
        self.ui.generate_btn.setEnabled(True)
        QMessageBox.critical(self.ui, "错误", f"优化失败: {error_msg}")

    def save_seats(self):
        """保存座位表到Excel文件"""
        if not self.current_matrix:
            QMessageBox.warning(self.ui, "警告", "请先生成座位表！")
            return
        
        # 获取文件名
        file_name, _ = QFileDialog.getSaveFileName(
            self.ui, "保存座位表", "seat_assignment.xlsx", "Excel文件 (*.xlsx)"
        )
        
        if not file_name:
            return
        
        try:
            # 生成Excel数据
            data = {}
            rows, cols = len(self.current_matrix), len(self.current_matrix[0])
            
            # 按列保存（而不是按分组）
            for c in range(cols):
                column_name = f"列{c+1}"
                column_data = []
                for r in range(rows):
                    val = self.current_matrix[r][c]
                    # 将None转换为"空位"
                    column_data.append("空位" if val is None else str(val))
                data[column_name] = column_data
            
            # 保存为Excel
            df = pd.DataFrame(data)
            df.to_excel(file_name, index=False)
            
            QMessageBox.information(self.ui, "成功", f"座位表已保存到:\n{file_name}")
            
        except Exception as e:
            QMessageBox.critical(self.ui, "错误", f"保存失败: {str(e)}")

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
        light_colors = ['#bee3f8', '#fed7d7', '#c6f6d5', '#fed7d7']  # 浅色主题中的亮背景色
        
        for r in range(rows):
            for c in range(cols):
                val = matrix[r][c]
                # 将None转换为"空位"
                display_val = "空位" if val is None else str(val)
                item = QTableWidgetItem(display_val)
                item.setTextAlignment(Qt.AlignCenter)
                
                # 为深色主题添加CSS属性以便特殊样式生效
                if val is not None and val in self.forbidden_selected:
                    # 同时设置传统样式和CSS属性
                    item.setForeground(QColor("#c0392b"))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                    item.setData(Qt.UserRole, "banned")  # 用于CSS选择器
                elif display_val == "空位":
                    item.setForeground(QColor("#95a5a6"))
                    item.setData(Qt.UserRole, "empty")  # 用于CSS选择器
                
                # 根据当前主题设置合适的背景色
                try:
                    # 检查当前是否是深色主题（通过按钮文本判断）
                    if hasattr(self.ui, 'theme_btn') and self.ui.theme_btn.text() == "☀️ 浅色模式":
                        # 深色模式：使用更柔和的背景色
                        bg_color_index = (c // 2) % 4
                        item.setBackground(QColor(light_colors[bg_color_index]))
                    else:
                        # 浅色模式：使用亮的背景色
                        bg_color_index = (c // 2) % 4
                        item.setBackground(QColor(colors[bg_color_index]))
                except:
                    # 如果出错，使用默认背景色
                    bg_color_index = (c // 2) % 4
                    item.setBackground(QColor(colors[bg_color_index]))
                
                table.setItem(r, c, item)
        table.resizeColumnsToContents()

    def _export_excel(self, matrix, group_count):
        data = {}
        rows = len(matrix)
        for i in range(group_count):
            left_col = []
            right_col = []
            for r in range(rows):
                # 将None转换为"空位"
                left_val = matrix[r][i*2]
                right_val = matrix[r][i*2+1]
                left_col.append("空位" if left_val is None else str(left_val))
                right_col.append("空位" if right_val is None else str(right_val))
            data[f"第{i+1}组-左"] = left_col
            data[f"第{i+1}组-右"] = right_col
        pd.DataFrame(data).to_excel("seat_groups.xlsx", index=False)
