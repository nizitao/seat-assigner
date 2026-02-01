def f(s):
    return ''.join('O' if c == 'M' else 'M' for c in s)

t, k = map(int, input().split())
res = []
for _ in range(t):
    n = int(input())
    s = input().strip()
    if k == 0:
        res.append("YES")
    else:
        cur = s
        keys = []
        while len(cur) > 0:
            if cur[-1] == 'M':
                keys.append('M')
                cur = cur[:-1]
            else:
                keys.append('O')
                cur = f(cur[:-1])
        keys.reverse()
        res.append("YES")
        res.append(''.join(keys))

print('\n'.join(res))

