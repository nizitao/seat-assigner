import random
import pandas as pd
import math
import numpy as np
from PyQt5.QtWidgets import (
    QFileDialog, QMessageBox, QTableWidgetItem, QListWidgetItem
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QColor


# ==================== 优化算法基类 ====================
class OptimizationAlgorithm:
    """优化算法基类"""
    
    def __init__(self, students, forbidden_pairs, rows, cols):
        self.students = students
        self.forbidden_pairs = forbidden_pairs
        self.rows = rows
        self.cols = cols
        self.total_seats = rows * cols
        
    def get_neighbors(self, solution):
        """生成邻域解"""
        raise NotImplementedError
    
    def fitness(self, solution):
        """计算适应度/目标值"""
        raise NotImplementedError
    
    def solve(self):
        """执行算法"""
        raise NotImplementedError
    
    def _get_adjacent_seats(self, idx):
        """获取相邻座位"""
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
    
    def __init__(self, students, forbidden_pairs, rows, cols, 
                 pop_size=100, generations=200, mutation_rate=0.1, elite_count=2):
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
    
    def __init__(self, students, forbidden_pairs, rows, cols,
                 initial_temp=1000, final_temp=1, cooling_rate=0.995,
                 iterations_per_temp=100):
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
    
    def __init__(self, algorithm_type, students, forbidden_pairs, rows, cols):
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
    def __init__(self, ui):
        self.ui = ui
        self.file_path = None
        self.forbidden_selected = set()
        self.students = []
        self.optimization_thread = None

        self.ui.file_btn.clicked.connect(self.load_file)
        self.ui.generate_btn.clicked.connect(self.generate_seats)
        self.ui.student_list.itemChanged.connect(self._on_list_item_changed)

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
            self.students = df[col_name].dropna().tolist()

            total_students = len(self.students)
            group_count = 4
            per_row_capacity = group_count * 2

            # 计算座位矩阵尺寸
            rows = math.ceil(total_students / per_row_capacity)
            cols = per_row_capacity

            # 构建禁止配对集合
            forbidden_pairs = set()
            forbidden_list = list(self.forbidden_selected)
            for i in range(len(forbidden_list)):
                for j in range(i + 1, len(forbidden_list)):
                    forbidden_pairs.add(frozenset([forbidden_list[i], forbidden_list[j]]))

            # 获取选中的算法
            algorithm = self.ui.algorithm_combo.currentText().split()[0]

            # 显示进度
            self.ui.progress_bar.setVisible(True)
            self.ui.progress_bar.setValue(0)
            self.ui.generate_btn.setEnabled(False)

            # 创建并启动优化线程
            self.optimization_thread = OptimizationThread(
                algorithm, self.students.copy(), forbidden_pairs, rows, cols
            )
            self.optimization_thread.progress.connect(self._on_progress)
            self.optimization_thread.finished.connect(lambda result: self._on_optimization_finished(result, rows, cols))
            self.optimization_thread.error.connect(self._on_optimization_error)
            self.optimization_thread.start()

        except Exception as e:
            QMessageBox.critical(self.ui, "错误", f"生成失败: {str(e)}")
            self.ui.generate_btn.setEnabled(True)

    def _on_progress(self, value):
        self.ui.progress_bar.setValue(int(value))

    def _on_optimization_finished(self, result, rows, cols):
        """优化完成，构建座位矩阵"""
        self.ui.progress_bar.setVisible(False)
        self.ui.generate_btn.setEnabled(True)

        # 将一维结果转换为二维矩阵
        matrix = []
        for r in range(rows):
            row_data = result[r * cols: (r + 1) * cols]
            matrix.append(row_data)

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

    def _on_optimization_error(self, error_msg):
        self.ui.progress_bar.setVisible(False)
        self.ui.generate_btn.setEnabled(True)
        QMessageBox.critical(self.ui, "错误", f"优化失败: {error_msg}")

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
