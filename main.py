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

# 6. 输出到 Excel（保存到同目录 seat_groups.xlsx）
max_len = max(len(g) for g in balanced_groups)
data = {}
for i in range(group_count):
    col1, col2 = [], []
    for j in range(max_len):
        if j < len(balanced_groups[i]):
            col1.append(balanced_groups[i][j][0])
            col2.append(balanced_groups[i][j][1])
        else:
            col1.append("")
            col2.append("")
    data[f"组{i+1}-座位1"] = col1
    data[f"组{i+1}-座位2"] = col2

output_df = pd.DataFrame(data)
output_df.to_excel("seat_groups.xlsx", index=False)

print("排座位结果已保存到 seat_groups.xlsx")
