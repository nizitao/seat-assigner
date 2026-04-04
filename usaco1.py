import sys

def ceil_div(a, b):
    """Return ceil(a/b) for positive integers a, b."""
    return (a + b - 1) // b

def solve_one(A, B, c_A, c_B, f_A):
    # Already have enough chips of type A
    if A >= f_A:
        return 0

    d = f_A - A  # how many more A chips are needed

    # Compute the maximum of h(k) over k in [0, min(x, d-1)]
    def F(x):
        K = min(x, d - 1)
        # h(0)
        res = c_B * ceil_div(d, c_A)
        if K > 0:
            # h(K)
            res = max(res, c_B * ceil_div(d - K, c_A) + K)
            # Candidate from points where the remainder is zero
            D = d + c_A - 1
            t_low = ceil_div(D - K, c_A)
            t_high = D // c_A
            if c_B >= c_A:
                val = D + (c_B - c_A) * t_high
            else:
                val = D + (c_B - c_A) * t_low
            res = max(res, val)
        return res

    def feasible(x):
        """Return True if for every split of the x extra chips,
        Bessie can obtain at least f_A chips of type A."""
        return F(x) <= x + B

    # An upper bound that is certainly feasible:
    # For x >= d-1 we need x >= H_max - B, where H_max = F(d-1)
    H_max = F(d - 1)
    hi = max(d - 1, H_max - B) + 1  # +1 to make sure hi is feasible
    lo = 0
    # Binary search for the smallest feasible x
    while lo < hi:
        mid = (lo + hi) // 2
        if feasible(mid):
            hi = mid
        else:
            lo = mid + 1
    return lo

def main():
    data = sys.stdin.read().strip().split()
    if not data:
        return
    it = iter(data)
    T = int(next(it))
    out_lines = []
    for _ in range(T):
        A = int(next(it))
        B = int(next(it))
        c_A = int(next(it))
        c_B = int(next(it))
        f_A = int(next(it))
        out_lines.append(str(solve_one(A, B, c_A, c_B, f_A)))
    sys.stdout.write("\n".join(out_lines))

if __name__ == "__main__":
    main()