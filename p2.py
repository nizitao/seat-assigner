N, K = map(int, input().split())
cnt = [[[0] * N for _ in range(N)] for _ in range(N)]
for _ in range(K):
    x, y, z = map(int, input().split())
    x -= 1
    y -= 1
    z -= 1
    cnt[x][y][z] += 1
size = 1 << N
G = [0] * size
for p in range(N):
    for q in range(N):
        if q == p:
            continue
        for r in range(N):
            if r == p or r == q:
                continue
            w = cnt[p][q][r]
            if w == 0:
                continue
            mask0 = (1 << q) | (1 << r)
            mask1 = mask0 | (1 << p)
            G[mask0] += w
            G[mask1] -= w
for b in range(N):
    bit = 1 << b
    for mask in range(size):
        if (mask & bit) == 0:
            G[mask] += G[mask | bit]
max_score = max(G)
count = G.count(max_score)
print(max_score, count)
