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
import os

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
        total_fitness = sum(fitnesses)
        if total_fitness <= 0:
            return random.choice(population)
        probs = [f / total_fitness for f in fitnesses]
        return random.choices(population, weights=probs, k=1)[0]
    
    def _crossover(self, parent1: List[str], parent2: List[str]) -> Tuple[List[str], List[str]]:
        """顺序交叉 (OX)，确保空位在最后"""
        size = len(parent1)
        start, end = sorted(random.sample(range(size), 2))
        
        child1: List[Optional[str]] = [None] * size
        child2: List[Optional[str]] = [None] * size
        
        # 复制片段
        child1[start:end] = parent1[start:end]
        child2[start:end] = parent2[start:end]
        
        # 填充剩余位置
        def fill_child(child: List[Optional[str]], parent: List[str]) -> List[str]:
            parent_idx = 0
            for i in range(size):
                if child[i] is None:
                    while parent_idx < len(parent) and parent[parent_idx] in child:
                        parent_idx += 1
                    if parent_idx < len(parent):
                        child[i] = parent[parent_idx]
                        parent_idx += 1
            # 处理 None 值
            for i in range(size):
                if child[i] is None:
                    child[i] = "空位"
            return [c if c is not None else "空位" for c in child]
        
        child1 = self._ensure_empty_at_last_row(fill_child(child1, parent2))
        child2 = self._ensure_empty_at_last_row(fill_child(child2, parent1))
        return child1, child2
    
    def _ensure_empty_at_last_row(self, solution: List[str]) -> List[str]:
        """确保空位都在最后一排"""
        last_row_start = (self.rows - 1) * self.cols
        
        # 找出当前空位位置和非空位置
        empty_positions = [i for i, s in enumerate(solution) if s == "空位"]
        non_empty_last_row = [i for i in range(last_row_start, self.total_seats) if solution[i] != "空位"]
        
        # 交换空位和非空位
        for empty_idx, non_empty_idx in zip(empty_positions, non_empty_last_row):
            if empty_idx < last_row_start and non_empty_idx >= last_row_start:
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
        # 初始化种群
        population = [self._create_individual() for _ in range(self.pop_size)]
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
            new_population = [population[i].copy() for i in elite_indices]
            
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
                
                new_population.append(child1)
                if len(new_population) < self.pop_size:
                    new_population.append(child2)
            
            population = new_population
            
            # 更新进度
            if progress_callback:
                progress_callback((gen + 1) / self.generations)
        
        return best_solution if best_solution is not None else population[0]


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
        delta = new_cost - current_cost
        return math.exp(-delta / temperature)
    
    def solve(self, progress_callback: Optional[Callable[[float], None]] = None) -> List[str]:
        """执行模拟退火算法"""
        # 初始化：空位放在最后一排
        current_solution = self.students.copy()
        while len(current_solution) < self.total_seats:
            current_solution.append("空位")
        random.shuffle(current_solution)
        
        # 确保空位在最后
        current_solution = self._ensure_empty_at_last_row(current_solution)
        current_cost = self.fitness(current_solution)
        best_solution = current_solution.copy()
        best_cost = current_cost
        
        temperature = self.initial_temp
        iteration = 0
        total_iterations = int(math.log(self.final_temp / self.initial_temp) / math.log(self.cooling_rate)) * self.iterations_per_temp
        
        while temperature > self.final_temp:
            for _ in range(self.iterations_per_temp):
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
                if progress_callback:
                    progress = (total_iterations - iteration) / total_iterations
                    progress_callback(1.0 - progress)
            
            # 降低温度
            temperature *= self.cooling_rate
        
        return best_solution
    
    def _ensure_empty_at_last_row(self, solution: List[str]) -> List[str]:
        """确保空位都在最后一排"""
        last_row_start = (self.rows - 1) * self.cols
        
        # 找出当前空位位置和非空位置
        empty_positions = [i for i, s in enumerate(solution) if s == "空位"]
        non_empty_last_row = [i for i in range(last_row_start, self.total_seats) if solution[i] != "空位"]
        
        # 交换空位和非空位
        for empty_idx, non_empty_idx in zip(empty_positions, non_empty_last_row):
            if empty_idx < last_row_start and non_empty_idx >= last_row_start:
                solution[empty_idx], solution[non_empty_idx] = solution[non_empty_idx], solution[empty_idx]
        
        return solution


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
    """.format(cols=cols)
    
    html += '<div class="classroom-title">📚 教室座位安排</div>'
    html += '<div class="seating-chart">'
    
    for r in range(rows):
        for c in range(cols):
            value = matrix[r][c]
            if value == "空位":
                seat_class = "seat seat-empty"
                display_value = "空位"
            elif value == "禁止配对":
                seat_class = "seat seat-restricted"
                display_value = "⚠️禁止"
            else:
                seat_class = "seat seat-student"
                display_value = value
            
            html += f'<div class="{seat_class}">📝 {display_value}</div>'
    
    html += '</div>'
    return html


def get_table_download_link(df: pd.DataFrame, filename: str = "座位安排.xlsx") -> str:
    """生成Excel下载链接"""
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False)
    excel_data = output.getvalue()
    b64 = base64.b64encode(excel_data).decode()
    href = f'<a href="data:application/vnd.openpyxl-officedocument.spreadsheetml.sheet;base64,{b64}" download="{filename}">📥 下载 Excel 文件</a>'
    return href


def main():
    st.set_page_config(
        page_title="课堂座位分配系统",
        page_icon=":mortar_board:",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # 初始化session状态
    if 'theme' not in st.session_state:
        st.session_state.theme = "浅色模式"
    
    # 在侧边栏添加主题选择
    with st.sidebar:
        st.header("设置")
        
        # 算法选择
        algorithm = st.selectbox(
            "优化算法",
            ["GA 遗传算法", "SA 模拟退火"],
            help="遗传算法（GA）适合大规模搜索，模拟退火（SA）适合精细优化"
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
        else:
            initial_temp = st.slider("初始温度", 100.0, 5000.0, 1000.0, 100.0)
            cooling_rate = st.slider("降温速率", 0.9, 0.999, 0.995, 0.001)
        
        # 文件上传
        st.subheader("数据上传")
        uploaded_file = st.file_uploader("上传学生名单 Excel 文件", type=["xlsx", "xls"])
        
        # 主题切换
        st.subheader("界面主题")
        theme = st.radio("选择主题", ["浅色模式", "深色模式"], index=0 if st.session_state.theme == "浅色模式" else 1, key="theme_selector")
    
    # 当主题选择改变时更新session状态
    if st.session_state.theme_selector != st.session_state.theme:
        st.session_state.theme = st.session_state.theme_selector
        st.rerun()
    
    # 使用session_state中的主题
    theme = st.session_state.theme
    
    # 动态应用CSS样式
    if theme == "深色模式":
        css = """
        <style>
        /* 整体页面样式 */
        .stApp {
            background-color: #1e1e1e !important;
            color: #ffffff !important;
        }
        
        /* 标题样式 */
        .main-header {
            text-align: center;
            padding: 20px;
            background: linear-gradient(135deg, #2d3436 0%, #636e72 100%);
            color: #dfe6e9;
            border-radius: 10px;
            margin-bottom: 30px;
            border: 1px solid #636e72;
        }
        
        /* 按钮样式 */
        .stButton>button {
            width: 100%;
            border-radius: 8px;
            height: 45px;
            font-weight: bold;
            background-color: #374151 !important;
            color: white !important;
            border: 1px solid #4b5563 !important;
        }
        .stButton>button:hover {
            background-color: #4b5563 !important;
        }
        
        /* 进度条样式 */
        .stProgress > div > div > div > div {
            background-color: #6366f1 !important;
        }
        
        /* 侧边栏样式 */
        .css-1d391kg, .sidebar .sidebar-content {
            background-color: #2d3748 !important;
            border-right: 1px solid #4a5568 !important;
        }
        
        /* 输入框样式 */
        .stTextInput>div>div>input,
        .stNumberInput>div>div>input,
        .stSlider>div>div>div,
        .stSelectbox>div>div>div {
            background-color: #374151 !important;
            color: white !important;
            border-color: #4b5563 !important;
        }
        
        /* 标签样式 */
        .stRadio>div,
        .stCheckbox>div,
        .stSelectbox>div,
        .stSlider>div {
            color: #e5e7eb !important;
        }
        
        /* 信息框样式 */
        .info-box {
            background-color: #374151;
            padding: 15px;
            border-radius: 8px;
            margin: 10px 0;
            border-left: 4px solid #6366f1;
            color: #e5e7eb;
        }
        
        /* 表格单元格样式 */
        .stDataFrame, .stTable {
            background-color: #374151 !important;
            color: white !important;
        }
        
        /* 标签页样式 */
        .stTabs [data-baseweb="tab-list"] {
            background-color: #374151 !important;
            border-bottom: 1px solid #4b5563 !important;
        }
        .stTabs [data-baseweb="tab"] {
            color: #d1d5db !important;
        }
        .stTabs [aria-selected="true"] {
            background-color: #4b5563 !important;
        }
        
        /* 警告、成功、错误信息样式 */
        .stAlert {
            background-color: #374151 !important;
            color: #e5e7eb !important;
            border: 1px solid #4b5563 !important;
        }
        
        </style>
        """
    else:
        # 浅色主题CSS
        css = """
        <style>
        /* 重置所有样式，确保从深色模式切换回浅色模式 */
        .stApp {
            background-color: white !important;
            color: black !important;
        }
        
        .main-header {
            text-align: center;
            padding: 20px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border-radius: 10px;
            margin-bottom: 30px;
        }
        .stButton>button {
            width: 100%;
            border-radius: 8px;
            height: 45px;
            font-weight: bold;
            background-color: #f0f2f6 !important;
            color: black !important;
            border: 1px solid #d0d7de !important;
        }
        .stButton>button:hover {
            background-color: #d0d7de !important;
        }
        
        .stProgress > div > div > div > div {
            background-color: #764ba2;
        }
        .sidebar .sidebar-content {
            background-color: #f8f9fa;
        }
        .info-box {
            background-color: #e8f4fd;
            padding: 15px;
            border-radius: 8px;
            margin: 10px 0;
            border-left: 4px solid #2196F3;
        }
        
        /* 重置输入框样式 */
        .stTextInput>div>div>input,
        .stNumberInput>div>div>input,
        .stSlider>div>div>div,
        .stSelectbox>div>div>div {
            background-color: white !important;
            color: black !important;
            border-color: #d0d7de !important;
        }
        
        /* 重置标签样式 */
        .stRadio>div,
        .stCheckbox>div,
        .stSelectbox>div,
        .stSlider>div {
            color: black !important;
        }
        
        /* 重置表格样式 */
        .stDataFrame, .stTable {
            background-color: white !important;
            color: black !important;
        }
        
        /* 标签页样式 */
        .stTabs [data-baseweb="tab-list"] {
            background-color: #f8f9fa !important;
            border-bottom: 1px solid #d0d7de !important;
        }
        .stTabs [data-baseweb="tab"] {
            color: black !important;
        }
        .stTabs [aria-selected="true"] {
            background-color: white !important;
        }
        
        /* 警告框样式 */
        .stAlert {
            background-color: #f8f9fa !important;
            color: black !important;
            border: 1px solid #d0d7de !important;
        }
        </style>
        """
    
    st.markdown(css, unsafe_allow_html=True)
    
    
    
    # 主内容区
    tab1, tab2, tab3 = st.tabs(["座位安排", "学生管理", "关于"])
    
    with tab1:
        if uploaded_file is not None:
            try:
                # 读取Excel文件
                df = pd.read_excel(uploaded_file)
                
                # 获取学生姓名列
                col_name = "姓名" if "姓名" in df.columns else df.columns[0]
                students = df[col_name].astype(str).dropna().tolist()
                
                if students:
                    st.success(f"成功加载 {len(students)} 名学生")
                    
                    # 显示学生列表
                    col1, col2 = st.columns(2)
                    
                    with col1:
                        st.subheader("学生名单")
                        selected_students = []
                        for student in students:
                            if st.checkbox(student, key=f"student_{student}"):
                                selected_students.append(student)
                    
                    with col2:
                        st.subheader("禁止毗邻配对")
                        if selected_students:
                            forbidden_pairs = []
                            st.write("选择禁止相邻的学生对：")
                            
                            for i in range(len(selected_students)):
                                for j in range(i + 1, len(selected_students)):
                                    if st.checkbox(
                                        f"{selected_students[i]} ❌ {selected_students[j]}",
                                        key=f"pair_{selected_students[i]}_{selected_students[j]}"
                                    ):
                                        forbidden_pairs.append((selected_students[i], selected_students[j]))
                            
                            if forbidden_pairs:
                                st.info(f"已设置 {len(forbidden_pairs)} 对禁止相邻组合")
                    
                    # 生成座位按钮
                    if st.button("开始分配座位", type="primary"):
                        if len(students) > rows * cols:
                            st.error(f"学生人数 ({len(students)}) 超过座位总数 ({rows * cols})，请调整行数和列数。")
                        else:
                            with st.spinner("正在优化座位安排..."):
                                progress_bar = st.progress(0)
                                
                                def update_progress(progress):
                                    progress_bar.progress(progress)
                                
                                # 设置禁止配对（转换为frozenset）
                                forbidden_set = [frozenset(pair) for pair in forbidden_pairs]
                                
                                # 执行算法
                                if algorithm == "GA 遗传算法":
                                    algo = GeneticAlgorithm(
                                        students, forbidden_set, rows, cols,
                                        pop_size=pop_size, generations=generations,
                                        mutation_rate=mutation_rate, elite_count=2
                                    )
                                else:
                                    algo = SimulatedAnnealing(
                                        students, forbidden_set, rows, cols,
                                        initial_temp=initial_temp, final_temp=1,
                                        cooling_rate=cooling_rate, iterations_per_temp=100
                                    )
                                
                                time.sleep(0.5)  # 模拟计算时间
                                result = algo.solve(update_progress)
                                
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
                                
                                # 显示座位表
                                st.header("座位安排结果")
                                
                                # HTML可视化
                                st.markdown(create_seating_chart_html(matrix, rows, cols), unsafe_allow_html=True)
                                
                                # 下载Excel
                                st.subheader("导出结果")
                                
                                data = []
                                for r in range(rows):
                                    row_data = {}
                                    for c in range(cols):
                                        row_data[f"第{c+1}列"] = matrix[r][c]
                                    data.append(row_data)
                                
                                df_output = pd.DataFrame(data)
                                df_output.index = [f"第{i+1}排" for i in range(rows)]
                                
                                # 提供下载链接
                                download_link = get_table_download_link(df_output, f"座位安排_{len(students)}人.xlsx")
                                st.markdown(download_link, unsafe_allow_html=True)
                                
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
                                    st.warning(f"⚠️ 仍有 {restricted_pairs} 对禁止配对学生相邻，建议重新分配或调整参数。")
                                
                else:
                    st.warning("Excel文件中没有找到学生数据")
                    
            except Exception as e:
                st.error(f"读取文件时发生错误: {str(e)}")
        else:
            st.info("👈 请在左侧上传学生名单Excel文件开始使用")
            st.markdown("""
            <div class="info-box">
            <h4>📋 使用说明:</h4>
            <ol>
            <li>上传包含学生名单的Excel文件（需要"姓名"列）</li>
            <li>在左侧设置行数、列数和算法参数</li>
            <li>选择禁止相邻的学生组合</li>
            <li>点击"开始分配座位"按钮</li>
            <li>查看结果并下载Excel文件</li>
            </ol>
            </div>
            """, unsafe_allow_html=True)
    
    with tab2:
        st.header("学生管理")
        st.markdown("""
        ### 文件格式要求
        请准备包含学生名单的Excel文件，格式如下：
        
        | 姓名 | 学号 | 性别 | 备注 |
        |------|------|------|------|
        | 张三 | 001  | 男   |      |
        | 李四 | 002  | 女   |      |
        | 王五 | 003  | 男   |      |
        
        **注意**: 第一列需要是学生姓名，列名可以是"姓名"或任意名称
        """)
        
        # 示例文件下载
        example_data = {
            "姓名": ["张三", "李四", "王五", "赵六", "钱七", "孙八", "周九", "吴十", "郑十一", "王十二"],
            "学号": ["001", "002", "003", "004", "005", "006", "007", "008", "009", "010"],
            "性别": ["男", "女", "男", "男", "女", "男", "女", "男", "女", "男"]
        }
        example_df = pd.DataFrame(example_data)
        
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
           download="students_example.xlsx">
           📥 下载示例文件
        </a>
        """
        st.markdown(href_example, unsafe_allow_html=True)
    
    with tab3:
        st.header("关于系统")
        st.markdown("""
        ### 🎓 课堂座位分配系统
        
        本系统使用人工智能算法优化课堂座位安排，解决学生之间的禁止毗邻问题。
        
        #### ✨ 主要功能
        - **智能优化**: 使用遗传算法（GA）或模拟退火算法（SA）自动分配座位
        - **禁止配对**: 可设置禁止相邻的学生组合
        - **可视化**: 直观的座位表显示
        - **导出功能**: 生成Excel格式的座位安排表
        - **响应式设计**: 支持不同设备和屏幕尺寸
        
        #### 🔧 技术特点
        - **算法选择**: 两种优化算法可选，适应不同需求
        - **参数调节**: 可调整算法参数以获得最佳结果
        - **实时进度**: 显示优化过程的实时进度
        - **暗黑模式**: 支持深色/浅色主题切换
        
        #### 🎯 应用场景
        - 课堂座位安排
        - 考场座位分配
        - 会议座位安排
        - 活动座位规划
        
        ---
        
        **版本**: 1.0.0  
        **更新日期**: 2026年4月4日  
        **技术支持**: 如有问题，请联系系统管理员
        """)
        
        # 显示当前状态
        st.subheader("系统信息")
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Python版本", sys.version.split()[0])
        with col2:
            st.metric("Pandas版本", pd.__version__)
        with col3:
            st.metric("算法类型", "GA/SA")


if __name__ == "__main__":
    main()