#!/usr/bin/env python3
# 课堂座位分配系统 - 网页版（修复版）
"""
修复排座位功能的问题：
1. 优化按钮触发逻辑
2. 增强参数验证
3. 改进算法执行
4. 提高结果展示稳定性
"""

import streamlit as st
import pandas as pd
import numpy as np
import random
import math
from io import BytesIO
import base64
from typing import List, Tuple, Optional, Callable
import time
import sys

# ==================== 优化算法基类 ====================
class OptimizationAlgorithm:
    """优化算法基类"""
    
    def __init__(self, students: List[str], forbidden_pairs: List[Tuple[str, str]], rows: int, cols: int):
        self.students = students
        self.forbidden_pairs = forbidden_pairs
        self.rows = rows
        self.cols = cols
        self.total_seats = rows * cols
        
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
        
    def _create_individual(self) -> List[str]:
        """创建个体（学生排列 + 空位填充在最后一排）"""
        # 空位放在最后一排
        seats = self.students.copy()
        while len(seats) < self.total_seats:
            seats.append("空位")
        random.shuffle(seats)
        return self._ensure_empty_at_last_row(seats)
    
    def _is_last_row(self, idx: int) -> bool:
        """判断座位是否在最后一排"""
        row = idx // self.cols
        return row == self.rows - 1
    
    def fitness(self, solution: List[str]) -> float:
        """计算适应度：惩罚禁止配对 + 奖励空位在最后一排"""
        penalty = 0
        # 惩罚禁止配对相邻
        for i, student in enumerate(solution):
            if student == "空位":
                continue
            for adj_idx in self._get_adjacent_seats(i):
                if adj_idx < len(solution) and solution[adj_idx] != "空位":
                    pair = frozenset([student, solution[adj_idx]])
                    if pair in self.forbidden_pairs:
                        penalty += 1
        # 奖励空位在最后一排
        empty_bonus = 0
        for i, student in enumerate(solution):
            if student == "空位" and self._is_last_row(i):
                empty_bonus += 1
        return -penalty + empty_bonus * 2  # 适应度越高越好
    
    def _selection(self, population: List[List[str]], fitnesses: List[float]) -> List[str]:
        """轮盘赌选择"""
        total_fitness = sum(max(f, 0) for f in fitnesses)
        if total_fitness <= 0:
            return random.choice(population)
        
        r = random.uniform(0, total_fitness)
        for i, f in enumerate(fitnesses):
            r -= max(f, 0)
            if r <= 0:
                return population[i]
        return population[-1]
    
    def _crossover(self, parent1: List[str], parent2: List[str]) -> Tuple[List[str], List[str]]:
        """顺序交叉 (OX)，确保空位在最后"""
        size = len(parent1)
        p1, p2 = random.sample(range(size), 2)
        start, end = min(p1, p2), max(p1, p2)
        
        # 初始化子代
        child1 = [None] * size
        child2 = [None] * size
        
        # 复制片段
        child1[start:end] = parent1[start:end]
        child2[start:end] = parent2[start:end]
        
        # 填充剩余位置
        def fill_child(child: List[Optional[str]], parent: List[str]) -> List[str]:
            parent_idx = 0
            for i in range(size):
                if child[i] is None:
                    while True:
                        val = parent[parent_idx % size]
                        if val not in child:
                            child[i] = val
                            break
                        parent_idx += 1
                else:
                    pass
            # 处理 None 值
            for i in range(size):
                if child[i] is None:
                    child[i] = "空位"
            return [c if c is not None else "空位" for c in child]
        
        child1 = fill_child(child1, parent2)
        child2 = fill_child(child2, parent1)
        
        # 确保空位在最后
        child1 = self._ensure_empty_at_last_row(child1)
        child2 = self._ensure_empty_at_last_row(child2)
        
        return child1, child2
    
    def _ensure_empty_at_last_row(self, solution: List[str]) -> List[str]:
        """确保空位都在最后一排"""
        n = len(solution)
        last_row_start = (self.rows - 1) * self.cols
        
        # 找出当前空位位置
        empty_positions = [i for i, s in enumerate(solution) if s == "空位"]
        
        # 找出最后一排的非空位置
        non_empty_last_row = []
        for i in range(last_row_start, min(self.total_seats, n)):
            if solution[i] != "空位":
                non_empty_last_row.append(i)
        
        # 交换空位和非空位
        for empty_idx, non_empty_idx in zip(empty_positions, non_empty_last_row):
            solution[empty_idx], solution[non_empty_idx] = solution[non_empty_idx], solution[empty_idx]
        
        return solution
    
    def _mutate(self, individual: List[str]) -> List[str]:
        """交换变异（只交换学生，不移动空位）"""
        if random.random() < self.mutation_rate:
            # 只在学生位置之间交换，不影响空位
            valid_positions = [i for i in range(len(individual)) if individual[i] != "空位"]
            if len(valid_positions) >= 2:
                i, j = random.sample(valid_positions, 2)
                individual[i], individual[j] = individual[j], individual[i]
        return individual
    
    def solve(self, progress_callback: Optional[Callable[[float], None]] = None) -> List[str]:
        """执行遗传算法"""
        # 初始化进度
        if progress_callback:
            progress_callback(0.01)  # 1% 算法开始
        
        # 初始化种群 - 添加进度反馈
        population = []
        for i in range(self.pop_size):
            population.append(self._create_individual())
            
            # 每生成10个个体更新一次进度
            if progress_callback and i % 10 == 9:
                init_progress = (i + 1) / self.pop_size * 0.04  # 4%分配给种群初始化
                progress_callback(0.01 + init_progress)
        
        if progress_callback:
            progress_callback(0.05)  # 5% 种群初始化完成
        
        best_solution = None
        best_fitness = float('-inf')
        
        for gen in range(self.generations):
            # 计算适应度
            fitnesses = [self.fitness(ind) for ind in population]
            
            # 更新最佳解
            for i, f in enumerate(fitnesses):
                if f > best_fitness:
                    best_fitness = f
                    best_solution = population[i].copy()
            
            # 选择精英
            elite_indices = np.argsort(fitnesses)[-self.elite_count:]
            new_population = [population[i] for i in elite_indices]
            
            # 生成下一代
            while len(new_population) < self.pop_size:
                # 选择父母
                parent1 = self._selection(population, fitnesses)
                parent2 = self._selection(population, fitnesses)
                
                # 交叉
                child1, child2 = self._crossover(parent1, parent2)
                
                # 变异
                child1 = self._mutate(child1)
                child2 = self._mutate(child2)
                
                new_population.extend([child1, child2])
            
            population = new_population[:self.pop_size]
            
            # 更新进度 - 定期更新避免过多UI刷新
            if progress_callback and gen % max(1, self.generations // 20) == 0:  # 每5%更新一次
                current_progress = (gen + 1) / self.generations * 0.85  # 85%分配给算法迭代
                progress_callback(0.05 + current_progress)  # 5%起始 + 85%迭代 + 10%后处理
        
        # 算法迭代完成
        if progress_callback:
            progress_callback(0.86)  # 86% 算法迭代完成
        
        if best_solution is None:
            result = self._create_individual()
        else:
            result = self._ensure_empty_at_last_row(best_solution)
        
        # 最终处理完成
        if progress_callback:
            progress_callback(0.90)  # 90% 最终处理完成
        
        return result


# ==================== 模拟退火算法 (SA) ====================
class SimulatedAnnealing(OptimizationAlgorithm):
    """模拟退火算法实现"""
    
    def __init__(self, students: List[str], forbidden_pairs: List[Tuple[str, str]], rows: int, cols: int,
                 initial_temp: float = 1000.0, final_temp: float = 1.0, 
                 cooling_rate: float = 0.995, iterations_per_temp: int = 100):
        super().__init__(students, forbidden_pairs, rows, cols)
        self.initial_temp = initial_temp
        self.final_temp = final_temp
        self.cooling_rate = cooling_rate
        self.iterations_per_temp = iterations_per_temp
    
    def _is_last_row(self, idx: int) -> bool:
        """判断座位是否在最后一排"""
        row = idx // self.cols
        return row == self.rows - 1
    
    def fitness(self, solution: List[str]) -> float:
        """计算目标值（越小越好）"""
        penalty = 0
        # 惩罚禁止配对相邻
        for i, student in enumerate(solution):
            if student == "空位":
                continue
            for adj_idx in self._get_adjacent_seats(i):
                if adj_idx < len(solution) and solution[adj_idx] != "空位":
                    pair = frozenset([student, solution[adj_idx]])
                    if pair in self.forbidden_pairs:
                        penalty += 1
        # 奖励空位在最后一排
        empty_bonus = 0
        for i, student in enumerate(solution):
            if student == "空位" and self._is_last_row(i):
                empty_bonus += 1
        return penalty - empty_bonus * 2
    
    def _generate_neighbor(self, solution: List[str]) -> List[str]:
        """生成邻域解（交换两个学生）"""
        neighbor = solution.copy()
        n = len(neighbor)
        
        # 找到有效位置（排除空位）
        valid_positions = [i for i in range(n) if neighbor[i] != "空位"]
        if len(valid_positions) >= 2:
            i, j = random.sample(valid_positions, 2)
            neighbor[i], neighbor[j] = neighbor[j], neighbor[i]
        
        return neighbor
    
    def _acceptance_probability(self, current_cost: float, new_cost: float, temperature: float) -> float:
        """Metropolis接受准则"""
        if new_cost < current_cost:
            return 1.0
        return math.exp(-(new_cost - current_cost) / max(temperature, 1e-10))
    
    def _ensure_empty_at_last_row(self, solution: List[str]) -> List[str]:
        """确保空位都在最后一排"""
        n = len(solution)
        last_row_start = (self.rows - 1) * self.cols
        
        # 找出当前空位位置
        empty_positions = [i for i, s in enumerate(solution) if s == "空位"]
        
        # 找出最后一排的非空位置
        non_empty_last_row = []
        for i in range(last_row_start, min(self.total_seats, n)):
            if solution[i] != "空位":
                non_empty_last_row.append(i)
        
        # 交换空位和非空位
        for empty_idx, non_empty_idx in zip(empty_positions, non_empty_last_row):
            solution[empty_idx], solution[non_empty_idx] = solution[non_empty_idx], solution[empty_idx]
        
        return solution
    
    def solve(self, progress_callback: Optional[Callable[[float], None]] = None) -> List[str]:
        """执行模拟退火算法"""
        # 初始化进度
        if progress_callback:
            progress_callback(0.01)  # 1% 算法开始
        
        # 初始化：空位放在最后一排
        current_solution = self.students.copy()
        while len(current_solution) < self.total_seats:
            current_solution.append("空位")
        random.shuffle(current_solution)
        
        # 确保空位在最后
        current_solution = self._ensure_empty_at_last_row(current_solution)
        
        if progress_callback:
            progress_callback(0.05)  # 5% 初始化完成
        
        best_solution = current_solution.copy()
        current_cost = self.fitness(current_solution)
        best_cost = current_cost
        
        temperature = self.initial_temp
        iteration = 0
        total_iterations = int((math.log(self.final_temp / self.initial_temp) / math.log(self.cooling_rate)) * self.iterations_per_temp)
        
        # 计算进度更新频率
        progress_update_freq = max(1, total_iterations // 100)
        
        while temperature > self.final_temp:
            for i in range(self.iterations_per_temp):
                # 生成邻域解
                neighbor = self._generate_neighbor(current_solution)
                neighbor_cost = self.fitness(neighbor)
                
                # 决定是否接受新解
                if self._acceptance_probability(current_cost, neighbor_cost, temperature) > random.random():
                    current_solution = neighbor
                    current_cost = neighbor_cost
                    
                    # 更新最佳解
                    if neighbor_cost < best_cost:
                        best_solution = neighbor.copy()
                        best_cost = neighbor_cost
                
                iteration += 1
                
                # 定期更新进度
                if progress_callback and iteration % progress_update_freq == 0:
                    current_progress = iteration / total_iterations * 0.85  # 85%分配给算法迭代
                    progress_callback(0.05 + current_progress)  # 5%起始 + 85%迭代 + 10%后处理
            
            temperature *= self.cooling_rate
        
        # 算法迭代完成
        if progress_callback:
            progress_callback(0.86)  # 86% 算法迭代完成
        
        result = self._ensure_empty_at_last_row(best_solution)
        
        # 最终处理完成
        if progress_callback:
            progress_callback(0.90)  # 90% 最终处理完成
        
        return result


# ==================== Streamlit Web 应用 ====================
def create_seating_chart_html(matrix: List[List[str]], rows: int, cols: int) -> str:
    """创建座位表的HTML表示"""
    html = """
    <style>
    .seating-chart {
        display: grid;
        grid-template-columns: repeat({cols}, 1fr);
        grid-gap: 10px;
        margin: 20px auto;
        max-width: 800px;
    }
    .seat {
        padding: 15px;
        border-radius: 8px;
        text-align: center;
        font-weight: bold;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        transition: all 0.3s ease;
        min-height: 60px;
        display: flex;
        align-items: center;
        justify-content: center;
    }
    .seat-student {
        background-color: #4CAF50;
        color: white;
    }
    .seat-empty {
        background-color: #9E9E9E;
        color: white;
        font-style: italic;
    }
    .seat-restricted {
        background-color: #FF5722;
        color: white;
        border: 2px solid #FF9800;
    }
    .classroom-title {
        text-align: center;
        font-size: 24px;
        font-weight: bold;
        margin-bottom: 10px;
        color: #333;
    }
    .seat:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 8px rgba(0,0,0,0.2);
    }
    </style>
    """
    
    html = html.replace("{cols}", str(cols))
    html += '<div class="classroom-title">教室座位安排</div>'
    html += '<div class="seating-chart">'
    
    for r in range(rows):
        for c in range(cols):
            seat_text = matrix[r][c]
            if seat_text == "空位":
                seat_class = "seat-empty"
                text_display = "空位"
            elif seat_text == "禁止配对":
                seat_class = "seat-restricted"
                text_display = "禁止配对"
            else:
                seat_class = "seat-student"
                text_display = seat_text
            
            html += f'<div class="{seat_class} seat">{text_display}</div>'
    
    html += "</div>"
    
    # 添加图例
    html += """
    <div style="margin: 20px auto; text-align: center;">
        <div style="display: inline-block; margin: 5px 10px;">
            <div style="width: 20px; height: 20px; background-color: #4CAF50; display: inline-block; vertical-align: middle; margin-right: 5px;"></div>
            <span>学生座位</span>
        </div>
        <div style="display: inline-block; margin: 5px 10px;">
            <div style="width: 20px; height: 20px; background-color: #9E9E9E; display: inline-block; vertical-align: middle; margin-right: 5px;"></div>
            <span>空位</span>
        </div>
        <div style="display: inline-block; margin: 5px 10px;">
            <div style="width: 20px; height: 20px; background-color: #FF5722; display: inline-block; vertical-align: middle; margin-right: 5px;"></div>
            <span>禁止配对</span>
        </div>
    </div>
    """
    
    return html


def get_table_download_link(df: pd.DataFrame, filename: str = "座位安排.xlsx") -> str:
    """生成Excel下载链接"""
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=True, index_label="行/列")
    excel_data = output.getvalue()
    b64 = base64.b64encode(excel_data).decode()
    href = f'<a href="data:application/vnd.openpyxl-officedocument.spreadsheetml.sheet;base64,{b64}" download="{filename}" style="text-decoration: none; color: white; background-color: #007bff; padding: 10px 15px; border-radius: 5px; display: inline-block;">下载 Excel 文件</a>'
    return href


def load_css():
    """加载CSS样式"""
    css_file = "style.css"
    try:
        with open(css_file, 'r', encoding='utf-8') as f:
            css_content = f.read()
        css = f"""
        <style>
        {css_content}
        </style>
        """
    except FileNotFoundError:
        # 备用CSS
        css = """
        <style>
        body { background-color: #ffffff; color: #333333; }
        .stApp { background-color: #ffffff; }
        .stSidebar { background-color: #f8f9fa; color: #333333; }
        .info-box { background-color: #f8f9fa; border: 1px solid #dee2e6; padding: 15px; border-radius: 10px; }
        </style>
        """
    return css


def assign_seats_core_algorithm(students: List[str], forbidden_pairs: List[Tuple[str, str]], 
                                rows: int, cols: int, algorithm: str, algorithm_params: dict,
                                progress_callback=None, progress_placeholder=None) -> List[List[str]]:
    """核心座位分配算法封装"""
    try:
        # 设置禁止配对（转换为frozenset）
        forbidden_set = [frozenset(pair) for pair in forbidden_pairs]
        
        # 执行算法
        if algorithm == "GA 遗传算法":
            algo = GeneticAlgorithm(
                students, forbidden_set, rows, cols,
                pop_size=algorithm_params.get('pop_size', 100),
                generations=algorithm_params.get('generations', 200),
                mutation_rate=algorithm_params.get('mutation_rate', 0.1),
                elite_count=2
            )
        else:  # SA 模拟退火
            algo = SimulatedAnnealing(
                students, forbidden_set, rows, cols,
                initial_temp=algorithm_params.get('initial_temp', 1000.0),
                cooling_rate=algorithm_params.get('cooling_rate', 0.995),
                final_temp=1.0,
                iterations_per_temp=100
            )
        
        # 使用进度回调
        if progress_placeholder:
            progress_placeholder.info("正在准备算法参数...")
        
        # 模拟初始化进度
        if progress_callback:
            progress_callback(0.05)  # 5% 初始化开始
        
        time.sleep(0.3)
        
        if progress_placeholder:
            progress_placeholder.info("正在初始化算法引擎...")
        
        # 模拟初始化完成
        if progress_callback:
            progress_callback(0.15)  # 15% 初始化完成
        
        time.sleep(0.2)
        
        if progress_placeholder:
            progress_placeholder.info("正在执行优化计算...")
        
        # 执行算法
        result = algo.solve(progress_callback)
        
        # 算法完成后更新进度
        if progress_callback:
            progress_callback(0.9)  # 90% 算法完成，准备后处理
        
        if progress_placeholder:
            progress_placeholder.info("算法优化完成，正在生成座位表...")
        
        time.sleep(0.3)
        
        # 转换为二维矩阵
        matrix = []
        for r in range(rows):
            row = []
            for c in range(cols):
                idx = r * cols + c
                if idx < len(result):
                    row.append(result[idx])
                else:
                    row.append("空位")
            matrix.append(row)
        
        # 后处理进度
        if progress_callback:
            progress_callback(0.95)  # 95% 矩阵转换完成
        
        time.sleep(0.2)
        
        # 标记禁止配对相邻情况
        for r in range(rows):
            for c in range(cols):
                student = matrix[r][c]
                if student != "空位":
                    # 检查四周
                    directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]
                    for dr, dc in directions:
                        nr, nc = r + dr, c + dc
                        if 0 <= nr < rows and 0 <= nc < cols:
                            neighbor = matrix[nr][nc]
                            if neighbor != "空位" and frozenset([student, neighbor]) in forbidden_set:
                                matrix[r][c] = "禁止配对"
                                matrix[nr][nc] = "禁止配对"
        
        # 最终进度更新
        if progress_callback:
            progress_callback(1.0)  # 100% 处理完成
        
        if progress_placeholder:
            progress_placeholder.info("座位安排完成！")
        
        return matrix
    
    except Exception as e:
        if progress_placeholder:
            progress_placeholder.error(f"算法执行失败: {str(e)}")
        raise e


def display_seating_results(matrix: List[List[str]], rows: int, cols: int, students: List[str]) -> None:
    """显示座位安排结果"""
    # 显示座位表
    st.header("座位安排结果")
    
    # HTML可视化
    st.markdown(create_seating_chart_html(matrix, rows, cols), unsafe_allow_html=True)
    
    # 统计信息
    col1, col2 = st.columns(2)
    with col1:
        st.metric("学生人数", len(students))
        st.metric("座位总数", rows * cols)
    with col2:
        empty_seats = sum(cell == "空位" for row in matrix for cell in row)
        restricted_pairs = sum(cell == "禁止配对" for row in matrix for cell in row) // 2
        st.metric("空余座位", empty_seats)
        st.metric("冲突配对", restricted_pairs)
    
    if restricted_pairs > 0:
        st.warning(f"仍有 {restricted_pairs} 对禁止配对学生相邻，建议重新分配或调整参数。")
    else:
        st.success("所有禁止配对的学生都已成功分开！")


def get_excel_data(matrix: List[List[str]]) -> pd.DataFrame:
    """将座位矩阵转换为Excel数据格式"""
    data = []
    for r in range(len(matrix)):
        row_data = {"排号": f"第{r+1}排"}
        for c in range(len(matrix[r])):
            row_data[f"第{c+1}列"] = matrix[r][c]
        data.append(row_data)
    
    df_output = pd.DataFrame(data)
    df_output.set_index("排号", inplace=True)
    return df_output


def main():
    st.set_page_config(
        page_title="课堂座位分配系统",
        page_icon=None,
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # 初始化session状态
    # 初始化座位分配状态
    if 'seats_assigned' not in st.session_state:
        st.session_state.seats_assigned = False
    if 'seating_matrix' not in st.session_state:
        st.session_state.seating_matrix = None
    if 'assign_triggered' not in st.session_state:
        st.session_state.assign_triggered = False
    if 'selected_students' not in st.session_state:
        st.session_state.selected_students = []
    if 'forbidden_pairs' not in st.session_state:
        st.session_state.forbidden_pairs = []
    if 'search_processed' not in st.session_state:
        st.session_state.search_processed = False
    
    # 加载CSS样式
    css = load_css()
    st.markdown(css, unsafe_allow_html=True)
    
    # 初始化变量
    uploaded_file = None
    algorithm_params = {}
    
    # 侧边栏设置
    with st.sidebar:
        st.header("设置")
        
        # 算法选择
        algorithm = st.selectbox(
            "优化算法",
            ["SA 模拟退火", "GA 遗传算法"],
            help="模拟退火（SA）适合精细优化，遗传算法（GA）适合大规模搜索"
        )
        
        # 行列数设置
        col1, col2 = st.columns(2)
        with col1:
            rows = st.number_input("行数", min_value=2, max_value=20, value=5, step=1)
        with col2:
            cols = st.number_input("列数", min_value=2, max_value=10, value=5, step=1)
        
        # 算法参数
        st.subheader("算法参数")
        if algorithm == "GA 遗传算法":
            pop_size = st.slider("种群大小", 20, 500, 100)
            generations = st.slider("迭代次数", 50, 1000, 200)
            mutation_rate = st.slider("变异率", 0.01, 0.5, 0.1, 0.01)
            algorithm_params = {
                'pop_size': pop_size,
                'generations': generations,
                'mutation_rate': mutation_rate
            }
        else:
            initial_temp = st.slider("初始温度", 100.0, 5000.0, 1000.0, 100.0)
            cooling_rate = st.slider("降温速率", 0.9, 0.999, 0.995, 0.001)
            algorithm_params = {
                'initial_temp': initial_temp,
                'cooling_rate': cooling_rate
            }
        
        # 文件上传
        st.subheader("数据上传")
        uploaded_file = st.file_uploader("上传学生名单 Excel 文件", type=["xlsx", "xls"])
        
        # 重置上次的文件跟踪
        if 'last_uploaded_file_name' not in st.session_state:
            st.session_state.last_uploaded_file_name = None
        
        # 检测文件变化并重置相关session状态
        if uploaded_file is not None:
            current_file_name = uploaded_file.name
            if st.session_state.last_uploaded_file_name != current_file_name:
                # 文件发生变化，重置相关session状态
                if 'students_loaded' in st.session_state:
                    del st.session_state.students_loaded
                if 'students_df' in st.session_state:
                    del st.session_state.students_df
                if 'students_list' in st.session_state:
                    del st.session_state.students_list
                if 'selected_students' in st.session_state:
                    del st.session_state.selected_students
                if 'forbidden_pairs' in st.session_state:
                    del st.session_state.forbidden_pairs
                if 'seats_assigned' in st.session_state:
                    del st.session_state.seats_assigned
                if 'seating_matrix' in st.session_state:
                    del st.session_state.seating_matrix
                
                st.session_state.last_uploaded_file_name = current_file_name
                st.rerun()
        
        # 排座位按钮
        st.subheader("核心操作")
        assign_button = st.button("排座位", type="primary", 
                                  help="根据当前设置分配座位，使用选定的优化算法生成最佳座位安排",
                                  key="assign_seats_btn")
        
        if assign_button:
            st.session_state.assign_triggered = True
            st.info("已触发座位分配，请查看主内容区...")
    
    # 主内容区
    tab1, tab2, tab3 = st.tabs(["座位安排", "学生管理", "关于"])
    
    with tab1:
        # 验证文件上传
        if uploaded_file is None and not st.session_state.get('seats_assigned', False):
            st.info("请在左侧上传学生名单Excel文件开始使用")
            st.markdown("""
            <div class="info-box">
            <h4>使用说明:</h4>
            <ol>
            <li>上传包含学生名单的Excel文件（需要"姓名"列）</li>
            <li>在左侧设置行数、列数和算法参数</li>
            <li>选择禁止相邻的学生组合</li>
            <li>点击"排座位"按钮</li>
            <li>查看结果并下载Excel文件</li>
            </ol>
            </div>
            """, unsafe_allow_html=True)
            
        elif uploaded_file is not None:
            try:
                # 读取Excel文件
                df = pd.read_excel(uploaded_file)
                
                # 获取学生姓名列
                col_name = "姓名" if "姓名" in df.columns else df.columns[0]
                students = df[col_name].astype(str).dropna().tolist()
                
                if not students:
                    st.warning("Excel文件中没有找到学生数据")
                    return
                
                # 存储学生数据到session（用于tab2显示）
                st.session_state.students_df = df
                st.session_state.students_list = students
                st.session_state.students_loaded = True
                
                st.success(f"成功加载 {len(students)} 名学生")
                
                # 显示学生列表
                col1, col2 = st.columns(2)
                
                with col1:
                    st.subheader("学生名单")
                    if not st.session_state.get('selected_students'):
                        st.session_state.selected_students = students.copy()
                    
                    selected_students = st.multiselect(
                        "选择要安排座位的学生（默认全选）",
                        options=students,
                        default=st.session_state.get('selected_students', students),
                        help="选择需要安排座位的学生，未选中的学生将不参与分配"
                    )
                    
                    if selected_students:
                        st.session_state.selected_students = selected_students
                        st.info(f"已选中 {len(selected_students)} 名学生")
                
                with col2:
                    st.subheader("禁止配对设置")
                    if 'forbidden_pairs' not in st.session_state:
                        st.session_state.forbidden_pairs = []
                    
                    # 添加禁止配对
                    col_help1, col_help2 = st.columns(2)
                    with col_help1:
                        student1 = st.selectbox("学生1", options=selected_students, key="student1_select")
                    with col_help2:
                        student2 = st.selectbox("学生2", options=[s for s in selected_students if s != student1], key="student2_select")
                    
                    col_btn1, col_btn2 = st.columns(2)
                    with col_btn1:
                        if st.button("添加禁止配对", type="secondary"):
                            pair = (student1, student2)
                            if pair not in st.session_state.forbidden_pairs and (student2, student1) not in st.session_state.forbidden_pairs:
                                st.session_state.forbidden_pairs.append(pair)
                                st.success(f"已添加禁止配对: {student1} ↔ {student2}")
                    
                    # 显示禁止配对列表
                    if st.session_state.forbidden_pairs:
                        st.subheader("当前禁止配对列表")
                        for i, pair in enumerate(st.session_state.forbidden_pairs):
                            col_disp1, col_disp2 = st.columns([3, 1])
                            with col_disp1:
                                st.text(f"{pair[0]} ↔ {pair[1]}")
                            with col_disp2:
                                if st.button("删除", key=f"delete_pair_{i}"):
                                    st.session_state.forbidden_pairs.pop(i)
                                    st.rerun()
                    else:
                        st.info("尚未设置任何禁止配对")
                
                # 验证参数
                if len(selected_students) > rows * cols:
                    st.error(f"选中的学生人数 ({len(selected_students)}) 超过座位总数 ({rows * cols})，请调整行数和列数。")
                    return
                
                # 检测是否需要执行座位分配
                need_assign_seats = False
                
                # 检查侧边栏触发
                if st.session_state.assign_triggered:
                    st.session_state.assign_triggered = False
                    need_assign_seats = True
                
                # 检查本地按钮触发
                col_btn_start, col_btn_status = st.columns([1, 2])
                with col_btn_start:
                    if st.button("开始分配座位", type="primary", key="local_assign_btn"):
                        need_assign_seats = True
                
                # 执行座位分配
                if need_assign_seats and len(selected_students) > 0:
                    # 创建进度显示容器
                    progress_container = st.container()
                    
                    with progress_container:
                        st.subheader("座位分配进度")
                        
                        # 创建进度条和状态文本
                        progress_bar = st.progress(0)
                        progress_status = st.empty()
                        progress_details = st.empty()
                        
                        # 阶段说明
                        phases = [
                            "初始化算法参数",
                            "生成初始种群" if algorithm == "GA 遗传算法" else "设置初始状态",
                            "执行优化计算",
                            "调整座位安排",
                            "生成最终结果"
                        ]
                        
                        current_phase = 0
                        total_phases = len(phases)
                        
                        def update_progress_with_phase(progress: float, phase_name: str = None):
                            # 计算总体进度
                            phase_progress = progress / total_phases
                            overall_progress = (current_phase + phase_progress) / total_phases
                            
                            # 更新进度条
                            progress_bar.progress(overall_progress)
                            
                            # 更新状态显示
                            if phase_name:
                                progress_status.markdown(f"**阶段 {current_phase + 1}/{total_phases}: {phase_name}**")
                                progress_details.text(f"当前进度: {int(progress * 100)}%")
                            
                            # 显示总体进度
                            return overall_progress
                        
                        # 执行核心算法
                        try:
                            # 阶段1：初始化
                            update_progress_with_phase(0.1, phases[0])
                            progress_details.text("准备算法环境...")
                            time.sleep(0.3)  # 短暂延迟让用户看到进度变化
                            
                            # 使用自定义进度回调
                            def enhanced_progress_callback(progress: float):
                                # 映射到阶段2-4
                                if progress < 0.3:
                                    phase_idx = 1  # 阶段2
                                    phase_progress = progress / 0.3
                                elif progress < 0.7:
                                    phase_idx = 2  # 阶段3
                                    phase_progress = (progress - 0.3) / 0.4
                                else:
                                    phase_idx = 3  # 阶段4
                                    phase_progress = (progress - 0.7) / 0.3
                                
                                nonlocal current_phase
                                if current_phase != phase_idx:
                                    current_phase = phase_idx
                                
                                update_progress_with_phase(phase_progress, phases[phase_idx])
                            
                            # 执行算法
                            matrix = assign_seats_core_algorithm(
                                students=selected_students,
                                forbidden_pairs=st.session_state.forbidden_pairs,
                                rows=rows,
                                cols=cols,
                                algorithm=algorithm,
                                algorithm_params=algorithm_params,
                                progress_callback=enhanced_progress_callback,
                                progress_placeholder=progress_details
                            )
                            
                            # 阶段5：生成最终结果
                            current_phase = 4
                            update_progress_with_phase(1.0, phases[4])
                            time.sleep(0.5)  # 短暂停顿显示完成状态
                            
                            # 保存结果到session
                            st.session_state.seating_matrix = matrix
                            st.session_state.seats_assigned = True
                            
                            # 显示完成状态后清除进度显示
                            progress_status.success("座位分配完成！")
                            time.sleep(0.8)  # 显示完成状态
                            
                            # 清除进度显示
                            progress_bar.empty()
                            progress_status.empty()
                            progress_details.empty()
                            
                        except Exception as e:
                            st.error(f"座位分配失败: {str(e)}")
                            return
                
                # 显示已有的或新的座位安排
                if st.session_state.seats_assigned and st.session_state.seating_matrix:
                    matrix = st.session_state.seating_matrix
                    
                    # 显示结果
                    display_seating_results(matrix, rows, cols, selected_students)
                    
                    # 添加下载功能
                    st.markdown("---")
                    
                    # 生成Excel数据
                    df_output = get_excel_data(matrix)
                    
                    # 提供下载链接
                    download_filename = f"座位安排_{len(selected_students)}人_{algorithm}.xlsx"
                    download_link = get_table_download_link(df_output, download_filename)
                    
                    # 下载区域
                    st.subheader("下载座位表")
                    col_dl1, col_dl2, col_dl3 = st.columns([1, 2, 1])
                    with col_dl1:
                        download_clicked = st.button("下载座位表", type="primary",
                                                    help="下载当前座位安排为Excel文件",
                                                    key="download_seating_btn")
                    with col_dl2:
                        st.info("座位分配已完成，可以下载Excel文件用于打印或存档。")
                    with col_dl3:
                        st.markdown(download_link, unsafe_allow_html=True)
                    
                    # 显示Excel预览
                    st.subheader("Excel预览")
                    st.dataframe(df_output, width='stretch')
                    
            except Exception as e:
                st.error(f"处理文件时发生错误: {str(e)}")
                st.info("请确保上传的是有效的Excel文件，包含学生姓名列")
        
        # 显示之前的座位安排（如果存在）
        elif st.session_state.seats_assigned and st.session_state.seating_matrix:
            matrix = st.session_state.seating_matrix
            
            st.warning("⚠️ 没有上传文件，但显示上次的座位安排结果")
            st.info("请上传新文件以重新分配座位")
            
            display_seating_results(matrix, 5, 5, ["上次的学生名单"])
    
    with tab2:
        st.header("学生管理")
        
        # 显示上传的学生数据
        if 'students_loaded' in st.session_state and st.session_state.students_loaded:
            st.subheader("当前学生名单")
            
            # 显示学生数据表
            df = st.session_state.students_df
            students = st.session_state.students_list
            
            # 显示基本信息横幅
            st.info(f"✅ 已成功加载 {len(students)} 名学生数据")
            
            # 分页显示学生
            st.subheader("学生列表")
            
            # 使用选项卡显示不同视图
            student_view_tab1, student_view_tab2, student_view_tab3 = st.tabs(["表格视图", "列表视图", "数据分析"])
            
            with student_view_tab1:
                # 表格视图
                st.markdown("### 完整数据表")
                st.dataframe(df, height=350, width='stretch')
            
            with student_view_tab2:
                # 列表视图
                st.markdown("### 学生姓名列表")
                cols = 3
                
                # 正确分组逻辑
                chunk_size = (len(students) + cols - 1) // cols  # 向上取整
                student_groups = []
                for i in range(0, len(students), chunk_size):
                    student_groups.append(students[i:i + chunk_size])
                
                list_cols = st.columns(cols)
                for idx, col in enumerate(list_cols):
                    with col:
                        if idx < len(student_groups):
                            for student in student_groups[idx]:
                                st.markdown(f"• {student}")
            
            with student_view_tab3:
                # 数据分析
                st.markdown("### 数据统计")
                
                stat_col1, stat_col2, stat_col3 = st.columns(3)
                with stat_col1:
                    st.metric("学生总数", len(students))
                with stat_col2:
                    if len(df.columns) > 1:
                        st.metric("数据列数", len(df.columns))
                    else:
                        st.metric("数据列数", "1列")
                with stat_col3:
                    missing_count = df.isnull().sum().sum()
                    st.metric("缺失数据", f"{missing_count}处")
                
                # 数据类型分析
                if len(df.columns) > 1:
                    st.markdown("#### 各列数据类型")
                    data_types = df.dtypes.astype(str).tolist()
                    col_names = df.columns.tolist()
                    
                    type_df = pd.DataFrame({
                        "列名": col_names,
                        "数据类型": data_types,
                        "非空值数量": [df[col].count() for col in col_names]
                    })
                    st.dataframe(type_df, width='stretch')
            
            st.markdown("---")
            
            # 学生搜索功能
            st.subheader("学生搜索")
            col_search1, col_search2 = st.columns([3, 1])
            with col_search1:
                search_term = st.text_input("搜索学生姓名", placeholder="输入学生姓名关键词", key="student_search_input")
            with col_search2:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.button("搜索", type="primary"):
                    st.session_state.search_processed = True
            
            if search_term and (st.session_state.get('search_processed', False) or search_term.strip() != ""):
                st.session_state.search_processed = False
                search_results = [s for s in students if search_term.lower() in s.lower()]
                if search_results:
                    st.success(f"找到 {len(search_results)} 个匹配结果")
                    
                    result_cols = 2
                    
                    # 正确分组逻辑
                    result_chunk_size = (len(search_results) + result_cols - 1) // result_cols  # 向上取整
                    result_groups = []
                    for i in range(0, len(search_results), result_chunk_size):
                        result_groups.append(search_results[i:i + result_chunk_size])
                    
                    result_display_cols = st.columns(result_cols)
                    for idx, col in enumerate(result_display_cols):
                        with col:
                            if idx < len(result_groups):
                                for student in result_groups[idx]:
                                    st.info(f"• {student}")
                elif search_term.strip() != "":
                    st.warning(f"未找到包含 '{search_term}' 的学生")
            
            # 数据下载功能
            st.markdown("---")
            st.subheader("数据下载")
            col_download1, col_download2 = st.columns([2, 3])
            with col_download1:
                if st.button("下载当前学生数据", key="download_current_data", type="primary"):
                    try:
                        output = BytesIO()
                        with pd.ExcelWriter(output, engine='openpyxl') as writer:
                            df.to_excel(writer, index=False)
                        excel_data = output.getvalue()
                        b64 = base64.b64encode(excel_data).decode()
                        href = f'<a href="data:application/vnd.openpyxl-officedocument.spreadsheetml.sheet;base64,{b64}" download="当前学生名单.xlsx" style="text-decoration: none; color: white; background-color: #007bff; padding: 10px 15px; border-radius: 5px; display: inline-block; margin-top: 10px;">点击下载Excel文件</a>'
                        st.markdown("已生成下载链接：", unsafe_allow_html=True)
                        st.markdown(href, unsafe_allow_html=True)
                        st.success("下载链接已生成！点击上方按钮下载")
                    except Exception as e:
                        st.error(f"生成下载文件时出错: {str(e)}")
            
            with col_download2:
                st.markdown("""
                **下载功能说明**:
                - 下载格式: Excel (.xlsx)
                - 包含完整学生数据
                - 保持原有列格式
                - 可用于备份或分享
                """)
        else:
            # 没有上传数据时显示示例
            st.markdown("""
            ### 文件格式要求
            请准备包含学生名单的Excel文件，格式如下：
            
            | 姓名 | 学号 | 性别 | 备注 |
            |------|------|------|------|
            | 张三 | 001  | 男   |      |
            | 李四 | 002  | 女   |      |
            | 王五 | 003  | 男   |      |
            
            **注意**: 第一列需要包含学生姓名，列名可以是"姓名"或任意名称
            """)
            
            # 示例文件下载
            example_data = {
                "姓名": ["张三", "李四", "王五", "赵六", "钱七", "孙八", "周九", "吴十", "郑十一", "王十二"],
                "学号": ["001", "002", "003", "004", "005", "006", "007", "008", "009", "010"],
                "性别": ["男", "女", "男", "男", "女", "男", "女", "男", "女", "男"]
            }
            example_df = pd.DataFrame(example_data)
            
            st.subheader("学生管理功能说明")
            st.info("请先上传学生名单Excel文件，上传后学生数据将在此页面显示，并支持搜索、查看和下载。")
            
            st.subheader("示例文件")
            st.dataframe(example_df, width='stretch')
            
            # 提供示例文件下载
            example_output = BytesIO()
            with pd.ExcelWriter(example_output, engine='openpyxl') as writer:
                example_df.to_excel(writer, index=False)
            example_excel = example_output.getvalue()
            b64_example = base64.b64encode(example_excel).decode()
            
            href_example = f"""
            <a href="data:application/vnd.openpyxl-officedocument.spreadsheetml.sheet;base64,{b64_example}" 
               download="学生名单示例.xlsx">
               下载示例文件
            </a>
            """
            st.markdown(href_example, unsafe_allow_html=True)
    
    with tab3:
        st.header("关于课堂座位分配系统")
        st.markdown("""
        ### 系统特性
        
        1. **智能算法**: 采用遗传算法(GA)和模拟退火算法(SA)优化座位安排
        
        2. **禁止配对**: 可设置不允许相邻的学生组合
        
        3. **灵活配置**: 可调整行数、列数和各种算法参数
        
        4. **实时可视化**: 动态显示座位安排结果
        
        5. **Excel集成**: 支持Excel文件导入和导出
        
        6. **主题切换**: 支持浅色/深色模式
        
        7. **响应式设计**: 适配不同屏幕尺寸
        
        ### 使用流程
        
        1. 上传包含学生名单的Excel文件
        2. 设置教室的行数和列数
        3. 选择优化算法和参数
        4. 设置禁止配对学生
        5. 点击"排座位"按钮开始分配
        6. 查看结果并下载Excel文件
        
        ### 技术架构
        
        - **前端**: Streamlit + CSS
        - **算法**: 遗传算法 + 模拟退火算法
        - **数据处理**: Pandas + NumPy
        - **文件格式**: Excel (.xlsx, .xls)
        - **部署**: 本地服务器或云平台
        
        ### 应用场景
        
        - 教室座位安排
        - 考场座位分配
        - 会议座位规划
        - 活动座位布置
        
        ### 版本信息
        
        - 版本: 1.1.0 (修复版)
        - 更新: 2026年4月4日
        - 状态: 稳定可用
        
        ### 注意事项
        
        1. 确保Excel文件包含学生姓名列
        2. 学生人数不应超过座位总数
        3. 禁止配对设置有助于改善分配效果
        4. 可尝试不同算法参数以获得更好结果
        5. 结果可下载为Excel文件用于打印或存档
        """)
        
        # 重置按钮
        if st.button("重置所有设置", type="secondary"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()


if __name__ == "__main__":
    main()