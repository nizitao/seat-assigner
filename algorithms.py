# -*- coding: utf-8 -*-
"""座位优化算法。

关键修复（相对旧版）
--------------------
1. **禁止毗邻约束原本完全失效**：旧版 ``fitness()`` 用
   ``frozenset([a, b]) in list_of_tuples`` 判断，两个类型永不相等，
   惩罚恒为 0，算法其实在纯随机排座。现在统一用 ``frozenset`` 集合。
2. **惩罚重复计数**：旧版对每个座位遍历四邻，同一对相邻学生被计两次，
   导致目标函数权重翻倍且与 UI 统计口径不一致。现在只计「右 / 下」两个方向。
3. **GA 轮盘赌在负适应度下退化**：旧版 ``total_fitness <= 0`` 时直接随机选，
   种群多样性瞬间丢失。改用锦标赛选择，与适应度正负无关。
4. **空位约束失效 + 越界**：旧版 ``_ensure_empty_at_last_row`` 用错误的索引
   交换逻辑，且学生数超过座位数时 ``_create_individual`` 会产出超长解。
   现在空位作为固定后缀，解长度恒等于 ``rows * cols``。
5. **重名学生互相污染**：旧版用姓名做键，重名会被当成同一人。现在内部全部
   使用学生索引，只有展示时才映射回姓名。
6. 进度回调统一为 0~100；找到零冲突解可提前收敛返回；支持协作式取消。
7. **每周轮换推演**：给定每次换座的行 / 列位移（末排末列绕回），目标函数
   改为「所有推演周内的违规总数」，因此生成的初始座位在整轮换周期内都不会
   把禁止配对凑到一起。每周布局 = 上一周再做一次「旋转 + 空位后靠」，
   邻接关系按周预计算（见 ``_week_neighbor_map``），fitness 里不搬矩阵。
8. **约束满足型求解**：新增 ``AdjacencyIndex``（稀疏加权索引，代价 O(|pairs|)、
   交换增量 O(度数)）、``TabuSolver``（构造式初始解 + 冲突导向禁忌搜索，
   零依赖）、``CPSATSolver`` / ``HybridSolver``（OR-Tools 可选，只用来判可行性，
   证明 INFEASIBLE 才退回禁忌搜索）。GA / SA 保留供对比，见文件末尾 ``SOLVERS``。
"""

from __future__ import annotations

import math
import os
import random
import sys
import time
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from PyQt5.QtCore import QThread, pyqtSignal

EMPTY = "空位"

ProgressCallback = Optional[Callable[[float], None]]
CancelCheck = Optional[Callable[[], bool]]


# ================================================================== 轮换工具
def rotation_weeks(
    rows: int,
    cols: int,
    row_shift: int,
    col_shift: int,
    requested: int,
) -> int:
    """实际需要推演的周数：取「请求周数」与「轮换周期」的较小值。

    位移 (dr, dc) 的平移置换，周期是行、列两个子周期的 lcm；
    超过周期后布局开始重复，多算没有意义。
    """
    if rows <= 0 or cols <= 0:
        return 1
    dr = row_shift % rows
    dc = col_shift % cols
    if dr == 0 and dc == 0:
        return 1
    period_r = rows // math.gcd(dr, rows) if dr else 1
    period_c = cols // math.gcd(dc, cols) if dc else 1
    period = period_r * period_c // math.gcd(period_r, period_c)
    return max(1, min(int(requested), period))


def rotate_solution(
    solution: Sequence[int],
    rows: int,
    cols: int,
    row_shift: int,
    col_shift: int,
    step: int = 1,
) -> List[int]:
    """纯旋转 ``step`` 步后的布局（向后 / 向右为正，越界绕回）。

    空位跟着一起转 —— 这只是中间结果，对外展示 / 优化请用 ``week_layout``。
    """
    if rows <= 0 or cols <= 0:
        return list(solution)
    dr = (row_shift % rows) * step
    dc = (col_shift % cols) * step
    total = rows * cols
    out = [-1] * total
    for idx, s in enumerate(solution[:total]):
        r, c = divmod(idx, cols)
        nr = (r + dr) % rows
        nc = (c + dc) % cols
        out[nr * cols + nc] = s
    return out


def _one_step_permutation(
    rows: int,
    cols: int,
    row_shift: int,
    col_shift: int,
    n_empty: int,
) -> List[int]:
    """单步换座：基准座位 -> 换一次后的座位（旋转一格，空位压到末尾）。"""
    total = rows * cols
    # 用座位号当「人」，尾部当空位，旋转后看它们落到哪
    probe = list(range(total - n_empty)) + [-1] * n_empty
    rotated = rotate_solution(probe, rows, cols, row_shift, col_shift, 1)

    perm = [0] * total
    for pos, base_idx in enumerate(v for v in rotated if v >= 0):
        perm[base_idx] = pos  # 压实：按换座后的行序填到最前面
    for j in range(n_empty):
        # 空位的基准座位就是尾部那 n_empty 个，统一映射到末尾
        perm[total - n_empty + j] = total - n_empty + j
    return perm


def week_permutation(
    rows: int,
    cols: int,
    row_shift: int,
    col_shift: int,
    step: int,
    n_empty: int,
) -> List[int]:
    """第 ``step + 1`` 周：基准座位号 -> 该周座位号 的固定映射。

    逐周复合单步映射 —— 每周都在**上一周的实际排法**上再换一次座位，
    而不是「相对第一周整体转 step 格」，否则换到第三周看起来会跳着走。
    单步规则：整体旋转一格，学生按换座后的顺序压实到前面，空位一律推末尾
    （即空位由后面的人补上，中间不留空洞）。

    基准布局的空位固定在后缀（算法保证），所以这个映射只与几何有关、
    与具体排法无关；优化、界面、导出都用它。
    """
    total = rows * cols
    n_empty = max(0, min(int(n_empty), total))
    one = _one_step_permutation(rows, cols, row_shift, col_shift, n_empty)

    perm = list(range(total))
    for _ in range(max(0, int(step))):
        perm = [one[p] for p in perm]
    return perm


def _one_step_compressed(
    rows: int,
    cols: int,
    row_shift: int,
    col_shift: int,
    student_seats: Sequence[int],
) -> List[int]:
    """单步换座在「紧凑座位空间」里的置换：第 i 个座位 -> 换座后的第 j 个座位。"""
    total = rows * cols
    if not student_seats or total <= 0:
        return []
    probe = [-1] * total
    for i, seat in enumerate(student_seats):
        probe[seat] = i
    rotated = rotate_solution(probe, rows, cols, row_shift, col_shift, 1)
    one = [0] * len(student_seats)
    pos = 0
    for v in rotated:
        if v >= 0:
            one[v] = pos
            pos += 1
    return one


def masked_week_permutation(
    rows: int,
    cols: int,
    row_shift: int,
    col_shift: int,
    step: int,
    student_seats: Sequence[int],
) -> List[int]:
    """第 ``step + 1`` 周：紧凑座位序号 -> 该周紧凑座位序号。

    与 ``week_permutation`` 的差别：禁用座位始终空缺，学生按换座后的行序
    压实到可排座座位上，不会占到被排除的座位。
    """
    n = len(student_seats)
    if n == 0:
        return []
    one = _one_step_compressed(rows, cols, row_shift, col_shift, student_seats)
    perm = list(range(n))
    for _ in range(max(0, int(step))):
        perm = [one[p] for p in perm]
    return perm


def week_layout(
    solution: Sequence[int],
    rows: int,
    cols: int,
    row_shift: int,
    col_shift: int,
    step: int = 1,
    n_empty: Optional[int] = None,
    blocked_seats: Optional[Sequence[int]] = None,
) -> List[int]:
    """第 ``step`` 周的真实座位表：旋转 + 空位后靠。

    要求 ``solution`` 的空位在后缀（GA / SA 生成的解都满足）。
    传入 ``blocked_seats`` 时走「禁用座位固定为空」的版本：学生只在可排座
    座位之间轮换，被排除的座位每周都保持空缺。
    """
    total = rows * cols
    if total <= 0:
        return list(solution)
    base = list(solution[:total])
    base += [-1] * (total - len(base))
    if blocked_seats:
        blocked = {int(s) for s in blocked_seats}
        n = sum(1 for v in base if v >= 0)
        seats = [s for s in range(total) if s not in blocked][:n]
        perm = masked_week_permutation(rows, cols, row_shift, col_shift, step, seats)
        out = [-1] * total
        for i, seat in enumerate(seats):
            out[seats[perm[i]]] = base[seat]
        return out
    if n_empty is None:
        n_empty = sum(1 for v in base if v < 0)
    perm = week_permutation(rows, cols, row_shift, col_shift, step, n_empty)
    out = [-1] * total
    for base_idx, cell in enumerate(perm):
        out[cell] = base[base_idx]
    return out


# ====================================================================== 基类
class OptimizationAlgorithm:
    """座位优化算法基类。

    内部表示：``solution`` 是长度为 ``rows * cols`` 的学生索引列表，
    空位用 ``-1`` 占位；内部实际只使用前 ``n_students`` 个「紧凑座位」，
    其物理位置由 ``student_seats`` 给出。索引而非姓名，避免重名冲突。

    ``blocked_seats`` 中的座位永不安排学生（UI 的「不为某个座位安排人员」）：
    它们被排除在紧凑座位之外，轮换时也保持空缺；各求解器看到的座位空间
    仍是 0..n-1，因此邻域 / 增量的实现不需要区分是否禁用。
    轮换参数 ``row_shift`` / ``col_shift`` 为**每次换座**的位移（排 / 列，
    正为向后、向右），``weeks`` 为推演周数（含初始的第 1 周）。
    """

    def __init__(
        self,
        n_students: int,
        forbidden_pairs: Set[frozenset],
        rows: int,
        cols: int,
        row_shift: int = 0,
        col_shift: int = 0,
        weeks: int = 1,
        blocked_seats: Iterable[int] = (),
    ):
        total = rows * cols
        self.rows = rows
        self.cols = cols
        self.total_seats = total
        blocked: Set[int] = set()
        for seat in blocked_seats:
            seat = int(seat)
            if 0 <= seat < total:
                blocked.add(seat)
        self.blocked_seats = frozenset(blocked)
        # 可排座座位（物理编号，行优先）；禁用座位不在其中
        self.assignable_seats = [s for s in range(total) if s not in blocked]
        if n_students > len(self.assignable_seats):
            raise ValueError(
                f"学生人数 ({n_students}) 超过可用座位数 ({len(self.assignable_seats)})"
            )
        self.n_students = n_students
        self.forbidden_pairs = set(forbidden_pairs)
        # 内部座位编号 i 对应物理座位 student_seats[i]；学生只会落在这里
        self.student_seats = self.assignable_seats[:n_students]
        self.n_empty = total - n_students

        # 位移归一化到 [0, rows) / [0, cols)；周数按轮换周期截断
        self.row_shift = row_shift % rows if rows else 0
        self.col_shift = col_shift % cols if cols else 0
        self.weeks = rotation_weeks(rows, cols, self.row_shift, self.col_shift, weeks)
        # 按周预计算「右 / 下」邻座（只计右、下，避免成对重复计数）
        self._week_neighbors: List[List[List[int]]] = [
            self._week_neighbor_map(k) for k in range(self.weeks)
        ]

    # ---------------------------------------------------------------- 邻接
    def _week_neighbor_map(self, step: int) -> List[List[int]]:
        """第 step 周布局下，每个内部座位（0..n-1）的「右 / 下」邻座。

        内部座位 i 对应物理座位 ``student_seats[i]``；置换来自
        ``masked_week_permutation``（旋转 + 学生压实到可排座座位），
        因此禁用座位永远不参与邻接，也不必每轮搬矩阵。
        """
        seats = self.student_seats
        n = len(seats)
        if n == 0 or self.rows <= 0 or self.cols <= 0:
            return []
        perm = masked_week_permutation(
            self.rows, self.cols, self.row_shift, self.col_shift, step, seats
        )
        inv = [0] * n
        for i, j in enumerate(perm):
            inv[j] = i
        cell_to_seat = {seat: i for i, seat in enumerate(seats)}
        maps: List[List[int]] = []
        for i in range(n):
            cell = seats[perm[i]]
            r, c = divmod(cell, self.cols)
            nbrs: List[int] = []
            if c < self.cols - 1:  # 右邻
                j = cell_to_seat.get(cell + 1)
                if j is not None:
                    nbrs.append(inv[j])
            if r < self.rows - 1:  # 下邻
                j = cell_to_seat.get(cell + self.cols)
                if j is not None:
                    nbrs.append(inv[j])
            maps.append(nbrs)
        return maps

    # ---------------------------------------------------------------- 构造
    def _random_solution(self) -> List[int]:
        """随机解：学生索引洗牌后放前面，空位固定在尾部。"""
        students = list(range(self.n_students))
        random.shuffle(students)
        return students + [-1] * self.n_empty

    def to_physical_solution(self, solution: Sequence[int]) -> List[int]:
        """内部紧凑解 -> 物理座位解：按 ``student_seats`` 落座，其余为 -1。"""
        out = [-1] * self.total_seats
        for i, seat in enumerate(self.student_seats):
            if i < len(solution):
                u = solution[i]
                if u >= 0:
                    out[seat] = u
        return out

    # ---------------------------------------------------------------- 评估
    def conflicts(
        self,
        solution: Sequence[int],
        week: Optional[int] = None,
    ) -> List[Tuple[int, int]]:
        """返回违反禁止毗邻约束的座位对（去重）。

        ``week=None`` 统计全部推演周；给 ``week`` 只看该周。
        座位对用**原始座位号**（第 1 周坐标）。
        """
        bad: List[Tuple[int, int]] = []
        if not self.forbidden_pairs:
            return bad
        weeks = range(self.weeks) if week is None else [week]
        n = min(len(solution), self.total_seats)
        for k in weeks:
            nbmap = self._week_neighbors[k]
            for idx in range(n):
                a = solution[idx]
                if a < 0:
                    continue
                for nidx in nbmap[idx]:
                    if nidx >= n:
                        continue
                    b = solution[nidx]
                    if b < 0:
                        continue
                    if frozenset((a, b)) in self.forbidden_pairs:
                        bad.append((idx, nidx))
        return bad

    def fitness(self, solution: Sequence[int]) -> int:
        """代价函数：全部推演周内的违规对数之和，越小越好。"""
        return len(self.conflicts(solution))

    # ---------------------------------------------------------------- 接口
    def solve(
        self,
        progress_callback: ProgressCallback = None,
        cancel_check: CancelCheck = None,
    ) -> List[int]:
        raise NotImplementedError


# ====================================================================== GA
class GeneticAlgorithm(OptimizationAlgorithm):
    """遗传算法：锦标赛选择 + 顺序交叉(OX) + 交换变异 + 精英保留。"""

    def __init__(
        self,
        n_students: int,
        forbidden_pairs: Set[frozenset],
        rows: int,
        cols: int,
        pop_size: int = 80,
        generations: int = 200,
        mutation_rate: float = 0.25,
        elite_count: int = 4,
        tournament_k: int = 3,
        row_shift: int = 0,
        col_shift: int = 0,
        weeks: int = 1,
        blocked_seats: Iterable[int] = (),
    ):
        super().__init__(
            n_students,
            forbidden_pairs,
            rows,
            cols,
            row_shift,
            col_shift,
            weeks,
            blocked_seats=blocked_seats,
        )
        self.pop_size = max(8, pop_size)
        self.generations = max(1, generations)
        self.mutation_rate = mutation_rate
        self.elite_count = min(elite_count, self.pop_size)
        self.tournament_k = max(2, tournament_k)

    # 适应度：越高越好，取负代价
    def _score(self, solution: Sequence[int]) -> int:
        return -self.fitness(solution)

    def _select(self, population: List[List[int]], scores: List[int]) -> List[int]:
        """锦标赛选择：对适应度正负不敏感，不会像轮盘赌那样退化。"""
        contenders = random.sample(range(len(population)), self.tournament_k)
        best = max(contenders, key=lambda i: scores[i])
        return population[best]

    def _crossover(self, p1: Sequence[int], p2: Sequence[int]) -> List[int]:
        """顺序交叉（OX）。只在学生区间内操作，空位后缀保持不动。"""
        n = self.n_students
        if n < 2:
            return list(p1)
        start, end = sorted(random.sample(range(n), 2))
        child: List[Optional[int]] = [None] * n
        child[start:end + 1] = p1[start:end + 1]
        taken = set(x for x in child[start:end + 1] if x is not None)
        fill = [x for x in p2[:n] if x not in taken]
        fi = 0
        for i in range(n):
            if child[i] is None:
                child[i] = fill[fi]
                fi += 1
        return [x for x in child if x is not None] + [-1] * self.n_empty

    def _mutate(self, individual: List[int]) -> List[int]:
        """交换变异：只在学生区间内交换，空位不动。"""
        n = self.n_students
        if n < 2 or random.random() >= self.mutation_rate:
            return individual
        i, j = random.sample(range(n), 2)
        individual[i], individual[j] = individual[j], individual[i]
        return individual

    def solve(
        self,
        progress_callback: ProgressCallback = None,
        cancel_check: CancelCheck = None,
    ) -> List[int]:
        population = [self._random_solution() for _ in range(self.pop_size)]
        best = list(population[0])
        best_cost = self.fitness(best)

        for gen in range(self.generations):
            if cancel_check and cancel_check():
                break
            scores = [self._score(ind) for ind in population]
            gen_best = max(range(len(population)), key=lambda i: scores[i])
            cost = -scores[gen_best]
            if cost < best_cost:
                best_cost = cost
                best = list(population[gen_best])

            if progress_callback:
                progress_callback((gen + 1) / self.generations * 100)

            if best_cost == 0:  # 已满足全部约束，提前收敛
                break

            elite_idx = sorted(range(len(population)), key=lambda i: scores[i], reverse=True)
            new_pop = [list(population[i]) for i in elite_idx[: self.elite_count]]

            while len(new_pop) < self.pop_size:
                child = self._crossover(
                    self._select(population, scores),
                    self._select(population, scores),
                )
                new_pop.append(self._mutate(child))

            population = new_pop

        if progress_callback:
            progress_callback(100)
        return best


# ====================================================================== SA
class SimulatedAnnealing(OptimizationAlgorithm):
    """模拟退火：邻域交换 + Metropolis 准则 + 几何降温。"""

    def __init__(
        self,
        n_students: int,
        forbidden_pairs: Set[frozenset],
        rows: int,
        cols: int,
        initial_temp: float = 60.0,
        final_temp: float = 0.05,
        cooling_rate: float = 0.97,
        iterations_per_temp: int = 60,
        row_shift: int = 0,
        col_shift: int = 0,
        weeks: int = 1,
        blocked_seats: Iterable[int] = (),
    ):
        super().__init__(
            n_students,
            forbidden_pairs,
            rows,
            cols,
            row_shift,
            col_shift,
            weeks,
            blocked_seats=blocked_seats,
        )
        self.initial_temp = initial_temp
        self.final_temp = final_temp
        self.cooling_rate = cooling_rate
        self.iterations_per_temp = max(1, iterations_per_temp)

    def _neighbor(self, solution: List[int]) -> List[int]:
        n = self.n_students
        if n < 2:
            return list(solution)
        nb = list(solution)
        i, j = random.sample(range(n), 2)
        nb[i], nb[j] = nb[j], nb[i]
        return nb

    @staticmethod
    def _accept(delta: float, temperature: float) -> bool:
        if delta <= 0:
            return True
        if temperature <= 0:
            return False
        return random.random() < math.exp(-delta / temperature)

    def solve(
        self,
        progress_callback: ProgressCallback = None,
        cancel_check: CancelCheck = None,
    ) -> List[int]:
        current = self._random_solution()
        current_cost = self.fitness(current)
        best = list(current)
        best_cost = current_cost

        temp = self.initial_temp
        # 预估降温总步数，用于进度条
        if 0 < self.cooling_rate < 1 and temp > self.final_temp:
            total_steps = math.log(self.final_temp / temp) / math.log(self.cooling_rate)
        else:
            total_steps = 1.0
        step = 0

        while temp > self.final_temp:
            if cancel_check and cancel_check():
                break
            for _ in range(self.iterations_per_temp):
                candidate = self._neighbor(current)
                cand_cost = self.fitness(candidate)
                if self._accept(cand_cost - current_cost, temp):
                    current, current_cost = candidate, cand_cost
                    if current_cost < best_cost:
                        best, best_cost = list(current), current_cost
                if best_cost == 0:
                    break
            step += 1
            if progress_callback:
                progress_callback(min(99.0, step / max(total_steps, 1.0) * 100))
            if best_cost == 0:
                break
            temp *= self.cooling_rate

        if progress_callback:
            progress_callback(100)
        return best


# ============================================================== 稀疏邻接索引
class AdjacencyIndex:
    """稀疏加权邻接索引：代价 O(|forbidden_pairs|)，交换增量 O(度数)。

    为什么需要它：``fitness()`` 每次都扫 ``weeks × seats`` 个座位对并现场
    构造 frozenset 查表，丢掉了「只有几十到上百条禁止边」这一结构信息。
    这里把「座位对 × 周数」一次性折叠成 ``w``，之后每次评估只碰禁止配对列表。

    ``w[s][t]`` = 座位 s 与 t 在多少个推演周里相邻（**对称**存储）。
    必须带权：同一对学生在多个周相邻要重复计罚，否则与 ``fitness`` /
    ``verify_layout`` 的口径不一致 —— 这是最容易踩的坑。

    前提：解的空位固定在后缀（GA / SA / TS 都满足），所以只有前缀
    ``range(n_students)`` 可能坐人，后缀座位不参与约束。
    """

    def __init__(
        self,
        algo: OptimizationAlgorithm,
        forbidden_pairs: Optional[Set[frozenset]] = None,
    ):
        self.rows = algo.rows
        self.cols = algo.cols
        self.total_seats = algo.total_seats
        self.n_students = algo.n_students
        self.n_seats = algo.n_students

        src = algo.forbidden_pairs if forbidden_pairs is None else set(forbidden_pairs)
        self.pairs: List[Tuple[int, int]] = [tuple(sorted(p)) for p in src]

        w: List[Dict[int, int]] = [dict() for _ in range(self.n_seats)]
        for nbmap in algo._week_neighbors:
            for s in range(self.n_seats):
                row_s = w[s]
                for t in nbmap[s]:
                    if t >= self.n_seats or t == s:  # 邻座是空位 → 该周无此边
                        continue
                    row_s[t] = row_s.get(t, 0) + 1
                    w[t][s] = w[t].get(s, 0) + 1
        self.w = w
        self.w_degree = [sum(row.values()) for row in w]

        padj: List[Set[int]] = [set() for _ in range(self.n_students)]
        for a, b in self.pairs:
            padj[a].add(b)
            padj[b].add(a)
        self.padj: List[Tuple[int, ...]] = [tuple(sorted(x)) for x in padj]

        # 反查表：裁剪候选时避免反复 divmod
        self._seat_col = [i % self.cols for i in range(self.total_seats)]
        self._seat_row = [i // self.cols for i in range(self.total_seats)]

    # ---------------------------------------------------------------- 转换
    def to_pos(self, solution: Sequence[int]) -> List[int]:
        """座位→学生 转 学生→座位（pos[u] = 学生 u 的座位号）。"""
        pos = [-1] * self.n_students
        for seat in range(min(self.n_students, len(solution))):
            u = solution[seat]
            if u >= 0:
                pos[u] = seat
        return pos

    def to_solution(self, pos: Sequence[int]) -> List[int]:
        """学生→座位 转 座位→学生；空位留在后缀。"""
        sol = [-1] * self.total_seats
        for u, seat in enumerate(pos):
            if 0 <= seat < self.total_seats:
                sol[seat] = u
        return sol

    # ---------------------------------------------------------------- 评估
    def cost(self, pos: Sequence[int]) -> int:
        """加权违规总数，口径与 ``fitness`` / ``verify_layout`` 一致。"""
        total = 0
        w = self.w
        for a, b in self.pairs:
            sa = pos[a]
            sb = pos[b]
            if sa < 0 or sb < 0:
                continue
            k = w[sa].get(sb)
            if k:
                total += k
        return total

    def conflict_weight(self, pos: Sequence[int]) -> int:
        return self.cost(pos)

    def conflict_edges(self, pos: Sequence[int]) -> List[Tuple[int, int]]:
        """当前有冲突的禁止配对（学生索引对，不含权重）。"""
        bad: List[Tuple[int, int]] = []
        w = self.w
        for a, b in self.pairs:
            sa = pos[a]
            sb = pos[b]
            if sa < 0 or sb < 0:
                continue
            if w[sa].get(sb):
                bad.append((a, b))
        return bad

    def _local_cost(self, pos: Sequence[int], students) -> int:
        total = 0
        w = self.w
        padj = self.padj
        for u in students:
            for v in padj[u]:
                if u >= v:  # 每条边只算一次
                    continue
                su = pos[u]
                sv = pos[v]
                if su < 0 or sv < 0:
                    continue
                k = w[su].get(sv)
                if k:
                    total += k
        return total

    def delta(
        self,
        pos: List[int],
        si: int,
        sj: int,
        occupant: Sequence[int],
    ) -> int:
        """交换座位 si / sj 上两名学生后的代价增量（只重算相关边）。

        ``occupant[seat]`` 给出座位上的学生（与 ``solution`` 同一份数组）。
        **注意：内部会临时交换 pos，返回时 pos 已被交换** —— 调用方要么把它
        当作已接受的一步，要么自己再交换回来（禁忌搜索里是后者）。
        """
        a = occupant[si]
        b = occupant[sj]
        if a < 0 or b < 0 or a == b:
            return 0
        padj = self.padj
        affected = {a, b}
        affected.update(padj[a])
        affected.update(padj[b])

        before = self._local_cost(pos, affected)
        pos[a], pos[b] = pos[b], pos[a]  # 临时交换（不还原）
        after = self._local_cost(pos, affected)
        return after - before


# ====================================================================== 禁忌搜索
class TabuSolver(OptimizationAlgorithm):
    """构造式初始解 + 冲突导向禁忌搜索（零新依赖，默认推荐）。

    * 构造式初始解：按禁止邻居度数降序放学生（DSATUR 思路），每个学生
      挑「与已放禁止邻居冲突权重最小」的空座位；构造失败退化为随机解。
    * 邻域：85% 的候选只从当前冲突边的端点里选，其余随机；
      每步采样 ~40 个交换，用 ``AdjacencyIndex.delta`` 取增量最小的。
    * 禁忌期 7 + 随机 0~5 步；能刷新历史最优则无视禁忌（aspiration）。
    * 多重启（≤30 次）+ 时间预算（默认 2s）；预算到或取消即返回历史最优。
    """

    def __init__(
        self,
        n_students: int,
        forbidden_pairs: Set[frozenset],
        rows: int,
        cols: int,
        row_shift: int = 0,
        col_shift: int = 0,
        weeks: int = 1,
        time_budget: float = 2.0,
        max_restarts: int = 30,
        sample_size: int = 40,
        tenure_base: int = 7,
        tenure_jitter: int = 5,
        stagnation_limit: int = 250,
        conflict_bias: float = 0.85,
        blocked_seats: Iterable[int] = (),
    ):
        super().__init__(
            n_students,
            forbidden_pairs,
            rows,
            cols,
            row_shift,
            col_shift,
            weeks,
            blocked_seats=blocked_seats,
        )
        self.time_budget = max(0.05, float(time_budget))
        self.max_restarts = max(1, int(max_restarts))
        self.sample_size = max(4, int(sample_size))
        self.tenure_base = max(1, int(tenure_base))
        self.tenure_jitter = max(0, int(tenure_jitter))
        self.stagnation_limit = max(20, int(stagnation_limit))
        self.conflict_bias = min(1.0, max(0.0, float(conflict_bias)))
        self.index = AdjacencyIndex(self)
        self.infeasible = False

    # ---------------------------------------------------------------- 构造
    def _construct_pos(self) -> List[int]:
        idx = self.index
        n = self.n_students
        pos = [-1] * n
        if n == 0:
            return pos
        # 度数大的先放；同度打散，多重启才有不同起点
        order = sorted(range(n), key=lambda u: (-len(idx.padj[u]), random.random()))
        free = list(range(n))
        risk = [0] * n
        for u in order:
            best_s = -1
            best_key = None
            for s in free:
                key = (risk[s], idx.w_degree[s], random.random())
                if best_key is None or key < best_key:
                    best_key = key
                    best_s = s
            pos[u] = best_s
            free.remove(best_s)
            row = idx.w[best_s]
            for f in idx.padj[u]:
                if pos[f] >= 0:  # 已放下的邻居在放置时已计过
                    continue
                for t, k in row.items():
                    risk[t] += k
        return pos

    # ---------------------------------------------------------------- 进度
    def _pct(self, start: float, lo: float = 5.0, hi: float = 99.0) -> float:
        if self.time_budget <= 0:
            return hi
        frac = (time.monotonic() - start) / self.time_budget
        return min(hi, lo + (hi - lo) * max(0.0, frac))

    # ---------------------------------------------------------------- 主循环
    def solve(
        self,
        progress_callback: ProgressCallback = None,
        cancel_check: CancelCheck = None,
    ) -> List[int]:
        self.infeasible = False
        idx = self.index
        n = self.n_students

        if n <= 1 or not idx.pairs:
            sol = idx.to_solution(self._construct_pos()) if n else [-1] * self.total_seats
            if progress_callback:
                progress_callback(100.0)
            return sol

        start = time.monotonic()
        deadline = start + self.time_budget
        best_cost = 1 << 30
        best_sol: Optional[List[int]] = None
        cancelled = False

        for restart in range(self.max_restarts):
            if cancel_check and cancel_check():
                cancelled = True
                break
            if restart:
                if best_cost == 0 or time.monotonic() >= deadline:
                    break
            if restart and random.random() < 0.3:
                occ = self._random_solution()
                pos = idx.to_pos(occ)
            else:
                pos = self._construct_pos()
                occ = idx.to_solution(pos)

            cost = idx.cost(pos)
            if cost < best_cost:
                best_cost = cost
                best_sol = list(occ)
                if best_cost == 0:
                    break

            tabu: Dict[Tuple[int, int], int] = {}
            it = 0
            improve_at = 0
            restart_best = cost

            while True:
                if cancel_check and cancel_check():
                    cancelled = True
                    break
                if it - improve_at > self.stagnation_limit:
                    break  # 停滞 → 重启
                if time.monotonic() >= deadline:
                    break
                it += 1
                if progress_callback and it % 32 == 0:
                    progress_callback(self._pct(start))

                edges = idx.conflict_edges(pos)
                if not edges:
                    cost = 0
                    break
                pool = tuple({u for edge in edges for u in edge})

                move = None
                move_delta = 0
                for _ in range(self.sample_size):
                    if random.random() < self.conflict_bias:
                        a = pool[random.randrange(len(pool))]
                    else:
                        a = random.randrange(n)
                    b = random.randrange(n)
                    if a == b:
                        continue
                    si, sj = pos[a], pos[b]
                    d = idx.delta(pos, si, sj, occ)
                    pos[a], pos[b] = si, sj  # delta 把 pos 换过了，这里还原
                    if move is not None and d >= move_delta:
                        continue
                    is_tabu = tabu.get((a, sj), -1) > it or tabu.get((b, si), -1) > it
                    if is_tabu and cost + d >= restart_best:
                        continue  # 禁忌且刷新不了最优 → aspiration 不适用
                    move, move_delta = (a, b, si, sj), d

                if move is None:
                    break
                a, b, si, sj = move
                pos[a], pos[b] = sj, si
                occ[si], occ[sj] = b, a
                cost += move_delta

                tenure = self.tenure_base + random.randrange(self.tenure_jitter + 1)
                tabu[(a, sj)] = it + tenure
                tabu[(b, si)] = it + tenure

                if cost < restart_best:
                    restart_best = cost
                    improve_at = it
                    if cost < best_cost:
                        best_cost = cost
                        best_sol = list(occ)
                        if best_cost == 0:
                            break

            if cancelled or best_cost == 0:
                break

        if progress_callback:
            progress_callback(100.0)
        if best_sol is None:
            best_sol = self._random_solution()
        return best_sol


# ====================================================================== CP-SAT
_CP_MODEL = None
_CP_TRIED = False
_CP_BLOCKED = False


def _cp_safe_to_load() -> bool:
    """PyQt5 若已先加载，必须先由 ``cpsat_boot.preload()`` 预加载原生库。

    否则 CP-SAT 的 ``Solve()`` 会段错误（见 ``cpsat_boot`` 模块说明）。
    检测到「Qt 先加载且未预加载」时宁可禁用 CP-SAT，也不能让进程崩掉。
    """
    if not any(name.startswith("PyQt5") for name in sys.modules):
        return True
    try:
        import cpsat_boot  # noqa: WPS433 - 可选模块
    except Exception:  # noqa: BLE001
        return False
    return bool(getattr(cpsat_boot, "PRELOADED", False))


def _cp_model_module():
    """惰性导入 OR-Tools 的 cp_model；不可用时返回 None，不抛异常。"""
    global _CP_MODEL, _CP_TRIED, _CP_BLOCKED
    if not _CP_TRIED:
        _CP_TRIED = True
        if not _cp_safe_to_load():
            _CP_BLOCKED = True
            _CP_MODEL = None
            return _CP_MODEL
        try:
            from ortools.sat.python import cp_model  # type: ignore

            _CP_MODEL = cp_model
        except Exception:  # noqa: BLE001 - 可选依赖，缺失即退化
            _CP_MODEL = None
    return _CP_MODEL


def cp_available() -> bool:
    """OR-Tools 是否可用（供 UI / 测试判断是否走精确判定）。"""
    return _cp_model_module() is not None


def cp_block_reason() -> str:
    """CP-SAT 不可用的原因；空字符串表示可用。"""
    if cp_available():
        return ""
    if _CP_BLOCKED:
        return "PyQt5 先于 OR-Tools 加载，CP-SAT 已停用（main.py 需先调用 cpsat_boot.preload()）"
    return "未安装 OR-Tools（pip install ortools）"


def _scaled_progress(callback: ProgressCallback, lo: float, hi: float) -> ProgressCallback:
    """把子求解器的 0~100 映射到 [lo, hi]，保持整条进度单调。"""
    if callback is None:
        return None
    span = hi - lo

    def _cb(value: float):
        callback(min(hi, lo + span * max(0.0, float(value)) / 100.0))

    return _cb


def _make_cancel_callback(cp, cancel_check: CancelCheck):
    """兼容新旧版 OR-Tools 的「取到解就检查取消」回调。

    * 9.15+：``CpSolverSolutionCallback`` / ``OnSolutionCallback`` / ``StopSearch``
    * 旧版：``CpSolverCallback`` / ``on_solution_callback``（无 StopSearch，
      此时只能靠时间上限退出）
    """
    if cancel_check is None:
        return None
    if hasattr(cp, "CpSolverSolutionCallback"):
        base = cp.CpSolverSolutionCallback
        hook = "OnSolutionCallback" if hasattr(base, "OnSolutionCallback") else "on_solution_callback"
        stopper = "StopSearch" if hasattr(base, "StopSearch") else None
    elif hasattr(cp, "CpSolverCallback"):
        base = cp.CpSolverCallback
        hook = "on_solution_callback"
        stopper = None
    else:
        return None

    class _CancelProbe(base):  # type: ignore[misc, valid-type]
        def __init__(self):
            super().__init__()

        def _probe(self):
            if stopper and cancel_check():
                getattr(self, stopper)()

    setattr(_CancelProbe, hook, lambda self: self._probe())
    return _CancelProbe()


class CPSATSolver(OptimizationAlgorithm):
    """CP-SAT **只做硬约束可行性判定**，不用来最小化违规数。

    实测（40 座 / 120 对禁止配对 / 6 周）：软优化模型上万变量、
    两万多约束，松弛下界极弱，几秒只得 20 多处违规；而硬约束 0.2s 级就能
    证明 INFEASIBLE。所以「最小违规」交给禁忌搜索，CP-SAT 只回答「有没有」。
    """

    def __init__(
        self,
        n_students: int,
        forbidden_pairs: Set[frozenset],
        rows: int,
        cols: int,
        row_shift: int = 0,
        col_shift: int = 0,
        weeks: int = 1,
        time_limit: float = 1.0,
        workers: int = 0,
        time_budget: float = 2.0,
        blocked_seats: Iterable[int] = (),
    ):
        super().__init__(
            n_students,
            forbidden_pairs,
            rows,
            cols,
            row_shift,
            col_shift,
            weeks,
            blocked_seats=blocked_seats,
        )
        self.time_limit = max(0.05, float(time_limit))
        # 单线程在 120 对 / 6 周的实例上 3s 都证不出 INFEASIBLE，
        # 4 线程 0.4s 就证完了 —— 默认给足并行度。
        self.workers = int(workers) if workers and workers > 0 else min(8, os.cpu_count() or 1)
        self.time_budget = max(0.05, float(time_budget))
        self.index = AdjacencyIndex(self)
        self.available = cp_available()
        self.infeasible = False

    # ---------------------------------------------------------------- 建模
    def _build_model(self, cp, soft: bool = False):
        n = self.n_students
        idx = self.index
        model = cp.CpModel()
        x = [[model.NewBoolVar(f"x_{u}_{s}") for s in range(n)] for u in range(n)]
        neg = [[x[u][s].Not() for s in range(n)] for u in range(n)]
        for u in range(n):
            model.AddExactlyOne(x[u])
        for s in range(n):
            model.AddExactlyOne([x[u][s] for u in range(n)])

        # 座位对（只取 s<t 的无序对，权重即相邻周数）
        seat_pairs: List[Tuple[int, int, int]] = []
        for s in range(n):
            for t, k in idx.w[s].items():
                if t > s:
                    seat_pairs.append((s, t, k))

        if soft:
            # 软约束版：y 为「这对学生占住这对相邻座位」的指示变量，
            # 目标 sum(k*y) —— 系数 k 把多周重复计罚还原成 verify 口径。
            ys = []
            for pi, (a, b) in enumerate(idx.pairs):
                for s, t, k in seat_pairs:
                    y = model.NewBoolVar(f"y_{pi}_{s}_{t}")
                    model.Add(y >= x[a][s] + x[b][t] - 1)
                    model.Add(y >= x[a][t] + x[b][s] - 1)
                    ys.append((k, y))
            model.Minimize(sum(k * y for k, y in ys))
        else:
            for (a, b) in idx.pairs:
                for s, t, _k in seat_pairs:
                    model.AddBoolOr([neg[a][s], neg[b][t]])
                    model.AddBoolOr([neg[a][t], neg[b][s]])
        return model, x

    # ---------------------------------------------------------------- 判定
    def feasible(
        self,
        time_limit: Optional[float] = None,
        cancel_check: CancelCheck = None,
    ) -> Optional[List[int]]:
        """判定是否存在零冲突解。

        返回零冲突解；INFEASIBLE 返回 None 并置 ``self.infeasible = True``；
        未安装 OR-Tools 或超时（UNKNOWN）也返回 None（``infeasible`` 保持 False）。
        """
        cp = _cp_model_module()
        if cp is None or self.n_students == 0:
            return None
        self.infeasible = False
        model, x = self._build_model(cp, soft=False)
        solver = cp.CpSolver()
        solver.parameters.max_time_in_seconds = float(
            self.time_limit if time_limit is None else time_limit
        )
        solver.parameters.num_search_workers = self.workers
        if hasattr(solver.parameters, "stop_after_first_solution"):
            solver.parameters.stop_after_first_solution = True

        cb = _make_cancel_callback(cp, cancel_check)
        status = solver.Solve(model, cb) if cb is not None else solver.Solve(model)

        if status in (cp.OPTIMAL, cp.FEASIBLE):
            n = self.n_students
            pos = [-1] * n
            for u in range(n):
                for s in range(n):
                    if solver.Value(x[u][s]):
                        pos[u] = s
                        break
            return self.index.to_solution(pos)
        if status == cp.INFEASIBLE:
            self.infeasible = True
        return None

    # ---------------------------------------------------------------- 接口
    def _make_tabu(self) -> TabuSolver:
        return TabuSolver(
            self.n_students,
            self.forbidden_pairs,
            self.rows,
            self.cols,
            row_shift=self.row_shift,
            col_shift=self.col_shift,
            weeks=self.weeks,
            time_budget=self.time_budget,
            blocked_seats=self.blocked_seats,
        )

    def solve(
        self,
        progress_callback: ProgressCallback = None,
        cancel_check: CancelCheck = None,
    ) -> List[int]:
        self.infeasible = False
        if self.available and self.n_students:
            if progress_callback:
                progress_callback(5.0)
            sol = self.feasible(cancel_check=cancel_check)
            if sol is not None:
                if progress_callback:
                    progress_callback(100.0)
                return sol
            fallback_cb = _scaled_progress(progress_callback, 10.0, 100.0)
        else:
            fallback_cb = _scaled_progress(progress_callback, 5.0, 100.0)
        return self._make_tabu().solve(fallback_cb, cancel_check)


class HybridSolver(CPSATSolver):
    """CP-SAT 判可行性 → 不可行再禁忌搜索（UI 的「CPSAT 精确判定」用它）。

    流程：``feasible(≈1s)`` —— 可行直接返回零冲突解；证明 INFEASIBLE 则
    置 ``self.infeasible = True`` 并退回 ``TabuSolver`` 求最少违规。
    未安装 OR-Tools（或原生库加载被阻塞）时**自动退化为纯禁忌搜索**。
    """

    def __init__(
        self,
        n_students: int,
        forbidden_pairs: Set[frozenset],
        rows: int,
        cols: int,
        row_shift: int = 0,
        col_shift: int = 0,
        weeks: int = 1,
        cp_time_limit: float = 1.0,
        time_budget: float = 2.0,
        workers: int = 0,
        blocked_seats: Iterable[int] = (),
    ):
        super().__init__(
            n_students,
            forbidden_pairs,
            rows,
            cols,
            row_shift,
            col_shift,
            weeks,
            time_limit=cp_time_limit,
            workers=workers,
            time_budget=time_budget,
            blocked_seats=blocked_seats,
        )
        self.cp_time_limit = max(0.05, float(cp_time_limit))

    def solve(
        self,
        progress_callback: ProgressCallback = None,
        cancel_check: CancelCheck = None,
    ) -> List[int]:
        self.infeasible = False
        if not self.available:
            tabu_cb = _scaled_progress(progress_callback, 1.0, 100.0)
            return self._make_tabu().solve(tabu_cb, cancel_check)

        if progress_callback:
            progress_callback(2.0)
        sol = self.feasible(self.cp_time_limit, cancel_check)
        if sol is not None:
            if progress_callback:
                progress_callback(100.0)
            return sol

        tabu_cb = _scaled_progress(progress_callback, 10.0, 100.0)
        return self._make_tabu().solve(tabu_cb, cancel_check)


# 算法分发表：``OptimizationThread`` 与测试都从这里取，避免二元 if/else
SOLVERS: Dict[str, type] = {
    "GA": GeneticAlgorithm,
    "SA": SimulatedAnnealing,
    "TS": TabuSolver,
    "CPSAT": HybridSolver,
}


# ====================================================================== 线程
class OptimizationThread(QThread):
    """后台优化线程。

    注意：自定义信号**不能**叫 ``finished`` —— 那会覆盖 ``QThread.finished``，
    让线程的清理链路被截断（旧版就是这么写的）。这里改名为 ``result``，
    ``QThread.finished`` 留给外部做 wait() / deleteLater()。
    """

    progress = pyqtSignal(float)
    result = pyqtSignal(list)
    error = pyqtSignal(str)
    # 求解器是否**证明**了「不存在零冲突解」（未证明 / 未安装 OR-Tools 时为 False）
    infeasible = pyqtSignal(bool)

    def __init__(
        self,
        algorithm_type: str,
        n_students: int,
        forbidden_pairs: Set[frozenset],
        rows: int,
        cols: int,
        row_shift: int = 0,
        col_shift: int = 0,
        weeks: int = 1,
        blocked_seats: Iterable[int] = (),
        time_budget: Optional[float] = None,
    ):
        super().__init__()
        self.algorithm_type = algorithm_type
        self.n_students = n_students
        self.forbidden_pairs = forbidden_pairs
        self.rows = rows
        self.cols = cols
        self.row_shift = row_shift
        self.col_shift = col_shift
        self.weeks = weeks
        self.blocked_seats = tuple(blocked_seats)
        self.time_budget = time_budget
        self._stop = False
        self.solution: Optional[List[int]] = None

    def stop(self):
        """请求协作式取消（算法在下一轮循环检查）"""
        self._stop = True

    def run(self):
        try:
            # 显式分发（原先只有 GA/SA 二元 if/else，新增求解器必须改这里）
            cls = SOLVERS.get(self.algorithm_type)
            if cls is None:
                raise ValueError(f"未知算法类型：{self.algorithm_type}")
            kwargs = {}
            # 只有支持时间预算的求解器才注入；自动更新用它把单次耗时压到亚秒级
            if self.time_budget is not None and self.algorithm_type in ("TS", "CPSAT"):
                kwargs["time_budget"] = float(self.time_budget)
            solver = cls(
                self.n_students,
                self.forbidden_pairs,
                self.rows,
                self.cols,
                row_shift=self.row_shift,
                col_shift=self.col_shift,
                weeks=self.weeks,
                blocked_seats=self.blocked_seats,
                **kwargs,
            )
            solution = solver.solve(
                progress_callback=self.progress.emit,
                cancel_check=lambda: self._stop,
            )
            # 求解器内部用紧凑座位编号，这里统一换成物理座位再交给 UI
            self.solution = solver.to_physical_solution(solution)
            if not self._stop:
                # 先发可行性结论再发解：队列投递保序，_on_result 能读到该标记
                self.infeasible.emit(bool(getattr(solver, "infeasible", False)))
                self.result.emit(self.solution)
        except Exception as exc:  # noqa: BLE001 - 交给 UI 层统一提示
            self.error.emit(str(exc))


# ====================================================================== 校验
def verify_layout(
    solution: Sequence[int],
    forbidden_pairs: Set[frozenset],
    rows: int,
    cols: int,
) -> List[Tuple[int, int]]:
    """独立校验（不依赖算法内部状态），返回违规座位对。"""
    total = rows * cols
    bad: List[Tuple[int, int]] = []
    if not forbidden_pairs:
        return bad
    for idx in range(total):
        a = solution[idx] if idx < len(solution) else -1
        if a < 0:
            continue
        r, c = divmod(idx, cols)
        nbrs = []
        if c < cols - 1:
            nbrs.append(idx + 1)
        if r < rows - 1:
            nbrs.append(idx + cols)
        for nidx in nbrs:
            b = solution[nidx] if nidx < len(solution) else -1
            if b < 0:
                continue
            if frozenset((a, b)) in forbidden_pairs:
                bad.append((idx, nidx))
    return bad
