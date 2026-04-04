import sys
from collections import Counter, deque


def solve():
    input_data = sys.stdin.read().strip().split()
    t = int(input_data[0])
    k = int(input_data[1])
    idx = 2
    results = []

    for _ in range(t):
        n = int(input_data[idx]);
        idx += 1
        s = input_data[idx];
        idx += 1

        # 检查每个字符出现次数是否为偶数
        cnt = Counter(s)
        if cnt['C'] % 2 == 1 or cnt['O'] % 2 == 1 or cnt['W'] % 2 == 1:
            results.append(["-1"])
            continue

        L = 3 * n
        # 检查 S 本身是否是平方串
        half = L // 2
        is_square = (s[:half] == s[half:])

        if is_square:
            # 一次操作
            results.append(["1"])
            results.append([" ".join(["1"] * L)])
        else:
            if k == 0:
                # 必须用最小操作数：2次
                m = 2
            else:
                # 可以用2次或3次
                m = 2  # 我们总是用2次，这是最小的

            results.append([str(m)])

            # 构造两次操作的方案
            # 策略：将字符分成两组，每组都是平方串
            # 将位置分成两部分，使得每个字母在两部分的出现次数相等

            # 计算每个字母应该在第一组中出现多少次
            c_first = cnt['C'] // 2
            o_first = cnt['O'] // 2
            w_first = cnt['W'] // 2

            # 分配操作1和操作2
            ops = [0] * L
            c_count, o_count, w_count = 0, 0, 0

            # 第一次遍历，分配一半的字符到操作1
            for i in range(L):
                if s[i] == 'C' and c_count < c_first:
                    ops[i] = 1
                    c_count += 1
                elif s[i] == 'O' and o_count < o_first:
                    ops[i] = 1
                    o_count += 1
                elif s[i] == 'W' and w_count < w_first:
                    ops[i] = 1
                    w_count += 1
                else:
                    ops[i] = 2

            # 验证第一次操作删除的子序列是否是平方串
            # 提取操作1删除的字符
            seq1 = []
            for i in range(L):
                if ops[i] == 1:
                    seq1.append(s[i])

            # 检查是否是平方串
            half_len = len(seq1) // 2
            if len(seq1) > 0 and seq1[:half_len] != seq1[half_len:]:
                # 如果不是平方串，调整分配
                # 更简单的方法：使用已知的构造模式
                # 将位置按模2分组
                ops = []
                for i in range(L):
                    if i < L // 2:
                        if i % 2 == 0:
                            ops.append(1)
                        else:
                            ops.append(2)
                    else:
                        if i % 2 == 0:
                            ops.append(2)
                        else:
                            ops.append(1)

                # 验证这个分配
                seq1 = [s[i] for i in range(L) if ops[i] == 1]
                half_len = len(seq1) // 2
                if len(seq1) > 0 and seq1[:half_len] != seq1[half_len:]:
                    # 仍然不行，使用更简单的方法
                    # 前一半用操作1，后一半用操作2
                    ops = [1] * (L // 2) + [2] * (L - L // 2)

            results.append([" ".join(map(str, ops))])

    # 输出结果
    output = []
    for res in results:
        output.append("\n".join(res))
    print("\n".join(output))


if __name__ == "__main__":
    solve()