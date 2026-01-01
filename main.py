import random
import pandas as pd
import tkinter as tk
from tkinter import filedialog

# 1. 弹出窗口让用户选择 Excel 文件
root = tk.Tk()
root.withdraw()  # 隐藏主窗口
file_path = filedialog.askopenfilename(
    title="请选择学生名单 Excel 文件",
    filetypes=[("Excel 文件", "*.xlsx *.xls")]
)

if not file_path:
    print("未选择文件，程序退出。")
    exit()

# 2. 读取 Excel
df = pd.read_excel(file_path)
df = df.sort_values(by="排名")   # 按排名排序
student_rank = df["姓名"].tolist()
student_num = len(student_rank)

# 3. 排座位逻辑
if student_num <= 10:
    random.shuffle(student_rank)
    shuffled_rank = student_rank
else:
    group_size = 5
    groups = [student_rank[i:i + group_size] for i in range(0, student_num, group_size)]
    for g in groups:
        random.shuffle(g)
    shuffled_rank = [s for g in groups for s in g]

# 4. 首尾交替，两两配对
pairs = []
for i in range(len(shuffled_rank)//2):
    pairs.append([shuffled_rank[i], shuffled_rank[-(i+1)]])
if len(shuffled_rank) % 2 != 0:
    pairs.append([shuffled_rank[len(shuffled_rank)//2], "空位"])

# 5. 横向分配到 4 个组（逐行填充）
group_count = 4
balanced_groups = [[] for _ in range(group_count)]
for idx, pair in enumerate(pairs):
    group_idx = idx % group_count
    balanced_groups[group_idx].append(pair)

# 6. 用户输入不可毗邻名单
print("请输入不可毗邻的学生对，每对用逗号分隔，多个对用分号分隔。")
print("例如：张三,李四;王五,赵六")
raw_input = input("不可毗邻名单：").strip()

forbidden_pairs = []
if raw_input:
    for pair_str in raw_input.split(";"):
        names = [n.strip() for n in pair_str.split(",") if n.strip()]
        if len(names) == 2:
            forbidden_pairs.append(tuple(names))

# 将 balanced_groups 转换为二维矩阵形式，方便检查
max_len = max(len(g) for g in balanced_groups)
seat_matrix = [["" for _ in range(group_count*2)] for _ in range(max_len)]

for i in range(group_count):
    for j in range(len(balanced_groups[i])):
        seat_matrix[j][i*2]   = balanced_groups[i][j][0]
        seat_matrix[j][i*2+1] = balanced_groups[i][j][1]

# 检查某个位置周围是否有冲突
def has_conflict(matrix, r, c, forbidden_pairs):
    person = matrix[r][c]
    if not person or person == "空位":
        return False
    directions = [(-1,-1),(-1,0),(-1,1),
                  (0,-1),        (0,1),
                  (1,-1),(1,0),(1,1)]
    for dr, dc in directions:
        nr, nc = r+dr, c+dc
        if 0 <= nr < len(matrix) and 0 <= nc < len(matrix[0]):
            neighbor = matrix[nr][nc]
            if neighbor and neighbor != "空位":
                if (person, neighbor) in forbidden_pairs or (neighbor, person) in forbidden_pairs:
                    return True
    return False

# 微调：发现冲突就尝试交换
def resolve_conflicts(matrix, forbidden_pairs):
    rows, cols = len(matrix), len(matrix[0])
    for r in range(rows):
        for c in range(cols):
            if has_conflict(matrix, r, c, forbidden_pairs):
                # 找一个安全位置交换
                for rr in range(rows):
                    for cc in range(cols):
                        if not has_conflict(matrix, rr, cc, forbidden_pairs):
                            # 尝试交换
                            matrix[r][c], matrix[rr][cc] = matrix[rr][cc], matrix[r][c]
                            if not has_conflict(matrix, r, c, forbidden_pairs) and not has_conflict(matrix, rr, cc, forbidden_pairs):
                                return  # 简单处理：一次交换后退出
                            else:
                                # 冲突未解决，换回
                                matrix[r][c], matrix[rr][cc] = matrix[rr][cc], matrix[r][c]

# 调用冲突解决
if forbidden_pairs:
    resolve_conflicts(seat_matrix, forbidden_pairs)

# 7. 再转回 DataFrame 输出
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

print("排座位结果已保存到 seat_groups.xlsx（已处理不可毗邻约束）")
