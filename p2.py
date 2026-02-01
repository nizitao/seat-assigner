from collections import Counter
N, K = map(int, input().split())
moves = []
for _ in range(K):
    x, y, z = map(int, input().split())
    moves.append((x - 1, y - 1, z - 1))
size = 1 << N
F = [0] * size
G = [0] * size
move_count = Counter(moves)
for (p, q, r), w in move_count.items():
    mask0 = (1 << q) | (1 << r)
    mask1 = mask0 | (1 << p)
    G[mask0] += w
    G[mask1] -= w
for b in range(N):
    bit = 1 << b
    for mask in range(size):
        if (mask & bit) == 0:
            G[mask] += G[mask | bit]
F = G[:]
max_score = max(F)
count = 0
for score in F:
    if score == max_score:
        count += 1
print(max_score, count)