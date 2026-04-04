line = input().split()
N = int(line[0])
K = int(line[1])
Q = int(input())
b = [[0] * (N + 1) for _ in range(N + 1)]
pv = [[0] * (N + 1) for _ in range(N + 1)]

cx = 0
for _ in range(Q):
    line = input().split()
    r = int(line[0])
    c = int(line[1])
    v = int(line[2])
    du = v - b[r][c]

    b[r][c] = v
    mo = max(1, r - K + 1)
    xo = min(r, N - K + 1)
    il = max(1, c - K + 1)
    al = min(c, N - K + 1)
    for i in range(mo, xo + 1):
        for j in range(il, al + 1):
            pv[i][j] += du
            if pv[i][j] > cx:
                cx = pv[i][j]

    print(cx)