def bsearch(xs, t):
    lo, hi = 0, len(xs)
    while lo < hi:
        mid = (lo + hi) // 2
        if xs[mid] < t:
            lo = mid
        else:
            hi = mid
    return lo if lo < len(xs) and xs[lo] == t else -1
