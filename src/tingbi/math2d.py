"""Small, dependency-free numerical tools for Tingbi's new recognition engine."""

import math


def distance(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def interpolate(a, b, t):
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


def segment_distance(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    divisor = dx * dx + dy * dy
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / divisor if divisor else 0
    return distance(p, interpolate(a, b, min(1, max(0, t))))


def uniform(points, count=128):
    clean = []
    for p in points:
        if len(p) == 2 and all(math.isfinite(v) for v in p):
            q = tuple(map(float, p))
            if not clean or distance(clean[-1], q) > 1e-7:
                clean.append(q)
    if len(clean) < 2:
        return clean
    lengths = [0.0]
    for a, b in zip(clean, clean[1:]):
        lengths.append(lengths[-1] + distance(a, b))
    result, j = [], 1
    for i in range(count):
        target = lengths[-1] * i / (count - 1)
        while j < len(clean) - 1 and lengths[j] < target:
            j += 1
        t = (target - lengths[j - 1]) / (lengths[j] - lengths[j - 1])
        result.append(interpolate(clean[j - 1], clean[j], t))
    return result


def solve(matrix, values):
    """Pivoted elimination; singular fitting problems have no candidate."""
    n = len(values)
    rows = [list(row) + [float(value)] for row, value in zip(matrix, values)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda i: abs(rows[i][col]))
        if abs(rows[pivot][col]) < 1e-11:
            return None
        rows[col], rows[pivot] = rows[pivot], rows[col]
        div = rows[col][col]
        rows[col] = [v / div for v in rows[col]]
        for j in range(n):
            if j != col:
                factor = rows[j][col]
                rows[j] = [u - factor * v for u, v in zip(rows[j], rows[col])]
    return [row[-1] for row in rows]


def least_squares(rows, values):
    if not rows:
        return None
    n = len(rows[0])
    return solve(
        [[sum(r[i] * r[j] for r in rows) for j in range(n)] for i in range(n)],
        [sum(r[i] * v for r, v in zip(rows, values)) for i in range(n)],
    )


def simplify(points, tolerance):
    """Progressively insert the worst-fitting point into a polyline."""
    if len(points) < 3:
        return list(points)
    indices = [0, len(points) - 1]
    while len(indices) < 18:
        worst = (tolerance, None)
        for a, b in zip(indices, indices[1:]):
            for k in range(a + 1, b):
                error = segment_distance(points[k], points[a], points[b])
                if error > worst[0]:
                    worst = (error, k)
        if worst[1] is None:
            break
        indices.append(worst[1])
        indices.sort()
    return [points[i] for i in indices]


def centroid(points):
    return tuple(sum(p[i] for p in points) / len(points) for i in (0, 1))


def principal(points):
    center = centroid(points)
    xx = sum((p[0] - center[0]) ** 2 for p in points)
    yy = sum((p[1] - center[1]) ** 2 for p in points)
    xy = sum((p[0] - center[0]) * (p[1] - center[1]) for p in points)
    return center, 0.5 * math.atan2(2 * xy, xx - yy)


def cubic(a, b, c, d, t):
    u = 1 - t
    return tuple(
        u**3 * a[k] + 3 * u * u * t * b[k] + 3 * u * t * t * c[k] + t**3 * d[k]
        for k in (0, 1)
    )
