def flip(s):
    # 将 M 变为 O，O 变为 M
    return ''.join('O' if c == 'M' else 'M' for c in s)

t, k = map(int, input().split())
results = []
for _ in range(t):
    n = int(input())
    s = input().strip()
    if k == 0:
        results.append("YES")
    else:
        # 构造按键序列
        cur = s
        keystrokes = []
        while len(cur) > 0:
            if cur[-1] == 'M':
                keystrokes.append('M')
                cur = cur[:-1]
            else:
                keystrokes.append('O')
                cur = flip(cur[:-1])
        keystrokes.reverse()
        results.append("YES")
        results.append(''.join(keystrokes))

print('\n'.join(results))

