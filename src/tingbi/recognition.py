"""Independent, normalized least-squares shape recognizer. No Qt dependency."""

import math
from dataclasses import replace
from . import math2d as m
from .model import Form, rectangle


def _circle(points):
    result = m.least_squares(
        [[2 * x, 2 * y, 1] for x, y in points], [x * x + y * y for x, y in points]
    )
    if result is None:
        return None
    x, y, offset = result
    square = offset + x * x + y * y
    return ((x, y), math.sqrt(square)) if square > 1e-10 else None


def _ellipse(points):
    coefficients = m.least_squares(
        [[x * x, x * y, y * y, x, y] for x, y in points], [1] * len(points)
    )
    if coefficients is None:
        return None
    a, b, c, d, e = coefficients
    center = m.solve([[2 * a, b], [b, 2 * c]], [-d, -e])
    if center is None:
        return None
    x, y = center
    constant = 1 - (a * x * x + b * x * y + c * y * y + d * x + e * y)
    eigen_small = (a + c - math.hypot(a - c, b)) / 2
    eigen_large = (a + c + math.hypot(a - c, b)) / 2
    if min(eigen_small, eigen_large, constant) <= 1e-8:
        return None
    orientation = 0.5 * math.atan2(b, a - c) + math.pi / 2
    return Form(
        "ellipse",
        center=(x, y),
        rx=math.sqrt(constant / eigen_small),
        ry=math.sqrt(constant / eigen_large),
        angle=orientation,
    )


def _box(points):
    # Search orientations of the convex hull edges, independently of sample density.
    ordered = sorted(set(points))

    def half(seq):
        chain = []
        for p in seq:
            while len(chain) >= 2:
                a, b = chain[-2:]
                if (b[0] - a[0]) * (p[1] - b[1]) - (b[1] - a[1]) * (p[0] - b[0]) > 0:
                    break
                chain.pop()
            chain.append(p)
        return chain

    hull = half(ordered)[:-1] + half(reversed(ordered))[:-1]
    best = None
    for a, b in zip(hull, hull[1:] + hull[:1]):
        angle = math.atan2(b[1] - a[1], b[0] - a[0])
        co, si = math.cos(angle), math.sin(angle)
        xs = [x * co + y * si for x, y in points]
        ys = [-x * si + y * co for x, y in points]
        lowx, highx, lowy, highy = min(xs), max(xs), min(ys), max(ys)
        area = (highx - lowx) * (highy - lowy)
        if best is None or area < best[0]:
            u, v = (lowx + highx) / 2, (lowy + highy) / 2
            best = area, rectangle(
                (u * co - v * si, u * si + v * co), highx - lowx, highy - lowy, angle
            )
    return best[1] if best else None


def _polygon(points, closed):
    if closed:
        center = m.centroid(points)
        cut = max(range(len(points)), key=lambda i: m.distance(center, points[i]))
        ring = points[cut:] + points[:cut]
        far = max(range(len(ring)), key=lambda i: m.distance(ring[0], ring[i]))
        result = (
            m.simplify(ring[: far + 1], 0.025)[:-1]
            + m.simplify(ring[far:] + [ring[0]], 0.025)[:-1]
        )
    else:
        result = m.simplify(points, 0.025)
    n = len(result)
    if not (3 if closed else 2) <= n <= 8:
        return None
    # Reject rounded sides by comparing their interior points with their chords.
    edges = list(zip(result, result[1:] + (result[:1] if closed else [])))
    if not edges:
        return None
    if max(min(m.segment_distance(p, a, b) for a, b in edges) for p in points) > 0.043:
        return None
    family = "triangle" if closed and n == 3 else "polygon"
    return Form(
        "polygon" if closed else "polyline",
        family=family,
        label=(
            "三角形"
            if family == "triangle"
            else ("四边形" if closed and n == 4 else ("多边形" if closed else "折线"))
        ),
        vertices=result,
    )


def _curve(points):
    # A single cubic is deliberate: a scribble needs many segments and is rejected.
    first, last = points[0], points[-1]
    rows, targets_x, targets_y = [], [], []
    for i, p in enumerate(points):
        t = i / (len(points) - 1)
        u = 1 - t
        rows.append([3 * u * u * t, 3 * u * t * t])
        targets_x.append(p[0] - u**3 * first[0] - t**3 * last[0])
        targets_y.append(p[1] - u**3 * first[1] - t**3 * last[1])
    x = m.least_squares(rows, targets_x)
    y = m.least_squares(rows, targets_y)
    if x is None or y is None:
        return None
    controls = (first, (x[0], y[0]), (x[1], y[1]), last)
    return Form("curve", vertices=[first, last], controls=[controls])


def _chord_frame(points):
    a, b = points[0], points[-1]
    width = m.distance(a, b)
    if width < 1e-5:
        return None
    center = m.interpolate(a, b, 0.5)
    ux, uy = (b[0] - a[0]) / width, (b[1] - a[1]) / width
    local = [
        (
            (x - center[0]) * ux + (y - center[1]) * uy,
            -(x - center[0]) * uy + (y - center[1]) * ux,
        )
        for x, y in points
    ]
    return center, width / 2, math.atan2(uy, ux), local


def _arc_sweep(angles):
    steps = [
        math.atan2(math.sin(b - a), math.cos(b - a)) for a, b in zip(angles, angles[1:])
    ]
    sweep = sum(steps)
    if 0.28 < abs(sweep) < 6.1 and sum(abs(v) for v in steps) < abs(sweep) * 1.22:
        return sweep
    return None


def _endpoint_arc(points):
    """Fit a circle constrained to pass through both gesture endpoints."""
    frame = _chord_frame(points)
    if frame is None:
        return None
    center, half, rotation, local = frame
    denominator = 2 * sum(y * y for x, y in local)
    if denominator < 1e-10:
        return None
    offset = sum(y * (x * x + y * y - half * half) for x, y in local) / denominator
    radius = math.hypot(half, offset)
    if radius > 8:
        return None
    cx, cy = (
        center[0] - math.sin(rotation) * offset,
        center[1] + math.cos(rotation) * offset,
    )
    angles = [math.atan2(y - cy, x - cx) for x, y in points]
    sweep = _arc_sweep(angles)
    if sweep is None:
        return None
    return Form("arc", center=(cx, cy), rx=radius, angle=angles[0], sweep=sweep)


def _half_ellipse(points):
    """A one-parameter elliptic U: preserve its chord, direction and depth."""
    frame = _chord_frame(points)
    if frame is None:
        return None
    center, half, rotation, local = frame
    if half < 0.025:
        return None
    if sum(abs(x) > half * 1.06 for x, y in local) > len(points) * 0.08:
        return None
    if sum(max(0, a[0] - b[0]) for a, b in zip(local, local[1:])) > half * 0.35:
        return None
    side = 1 if sum(y for x, y in local) >= 0 else -1
    area = sum(abs(y) for x, y in local)
    if area < 1e-6 or sum(max(0, -side * y) for x, y in local) > area * 0.035:
        return None
    rows = [(math.sqrt(max(0, 1 - (x / half) ** 2)), y * side) for x, y in local]
    denominator = sum(f * f for f, y in rows)
    if denominator < 1e-8:
        return None
    height = sum(f * y for f, y in rows) / denominator
    if not 0.07 * half < height < 8 * half:
        return None
    return Form(
        "elliptic_arc",
        family="arc",
        label="椭圆弧",
        center=center,
        rx=half,
        ry=height,
        angle=rotation,
        start=side * math.pi,
        sweep=-side * math.pi,
    )


def _open_ellipse(points):
    """Only admit a bounded conic with a consistently traversed visible arc."""
    fitted = _ellipse(points)
    if (
        fitted is None
        or fitted.ry < 0.015
        or fitted.rx > 3
        or fitted.rx / fitted.ry > 12
    ):
        return None
    if fitted.rx / fitted.ry < 1.12:
        return None
    co, si = math.cos(fitted.angle), math.sin(fitted.angle)
    angles = [
        math.atan2(
            (-si * (x - fitted.center[0]) + co * (y - fitted.center[1])) / fitted.ry,
            (co * (x - fitted.center[0]) + si * (y - fitted.center[1])) / fitted.rx,
        )
        for x, y in points
    ]
    sweep = _arc_sweep(angles)
    if sweep is None or abs(sweep) < 0.7:
        return None
    arc = replace(
        fitted,
        kind="elliptic_arc",
        family="arc",
        label="椭圆弧",
        start=angles[0],
        sweep=sweep,
    )
    first, last = arc.conic_at(arc.start), arc.conic_at(arc.start + sweep)
    if max(m.distance(first, points[0]), m.distance(last, points[-1])) > 0.035:
        return None
    # A similarity transform pins both endpoints, without changing eccentricity.
    source_chord = m.distance(first, last)
    target_chord = m.distance(points[0], points[-1])
    if min(source_chord, target_chord) < 1e-6:
        return None
    factor = target_chord / source_chord
    rotation = math.atan2(
        points[-1][1] - points[0][1], points[-1][0] - points[0][0]
    ) - math.atan2(last[1] - first[1], last[0] - first[0])
    co, si = math.cos(rotation), math.sin(rotation)
    x, y = arc.center[0] - first[0], arc.center[1] - first[1]
    return replace(
        arc,
        center=(
            points[0][0] + factor * (co * x - si * y),
            points[0][1] + factor * (si * x + co * y),
        ),
        rx=arc.rx * factor,
        ry=arc.ry * factor,
        angle=arc.angle + rotation,
    )


def _error(form, points, closed):
    outline = form.outline(ellipse_samples=128)
    if len(outline) < 2:
        return 1e6
    edges = list(zip(outline, outline[1:] + (outline[:1] if form.closed else [])))
    rms = math.sqrt(
        sum(min(m.segment_distance(p, a, b) for a, b in edges) ** 2 for p in points)
        / len(points)
    )
    # A fitting circle extending far beyond a short gesture must not win.
    gesture_length = sum(m.distance(a, b) for a, b in zip(points, points[1:]))
    shape_length = sum(m.distance(a, b) for a, b in edges)
    error = rms + max(0, shape_length / max(gesture_length, 1e-9) - 1.18) * 0.08
    if not closed and not form.closed:
        error += 0.2 * (
            m.distance(points[0], outline[0]) + m.distance(points[-1], outline[-1])
        )
        if form.family == "arc":
            # One-way distance must not reward bulges outside the gesture.
            for axis in (0, 1):
                low, high = min(p[axis] for p in points), max(p[axis] for p in points)
                fitted_low, fitted_high = min(p[axis] for p in outline), max(
                    p[axis] for p in outline
                )
                error += 0.25 * (
                    max(0, low - fitted_low - 0.005)
                    + max(0, fitted_high - high - 0.005)
                )
            # Compare finite endpoint neighborhoods, rather than noisy last dabs.
            target = m.uniform(outline, 112)
            source_vectors = [
                (points[7][0] - points[0][0], points[7][1] - points[0][1]),
                (points[-1][0] - points[-8][0], points[-1][1] - points[-8][1]),
            ]
            fit_vectors = [
                (target[7][0] - target[0][0], target[7][1] - target[0][1]),
                (target[-1][0] - target[-8][0], target[-1][1] - target[-8][1]),
            ]
            for a, b in zip(source_vectors, fit_vectors):
                den = math.hypot(*a) * math.hypot(*b)
                if den > 1e-9:
                    error += 0.006 * (
                        1 - max(-1, min(1, (a[0] * b[0] + a[1] * b[1]) / den))
                    )
    return error


def recognize(points, allowed=None, sensitivity=50, axis_angle=0.0):
    """Rank valid, enabled interpretations; coordinates are canvas logical pixels."""
    from .model import FAMILIES

    allowed = set(FAMILIES) if allowed is None else set(allowed)
    if not allowed or points is None or len(points) < 7:
        return []
    sample = m.uniform(points, 112)
    if len(sample) < 7:
        return []
    xmin, xmax = min(p[0] for p in sample), max(p[0] for p in sample)
    ymin, ymax = min(p[1] for p in sample), max(p[1] for p in sample)
    size = math.hypot(xmax - xmin, ymax - ymin)
    if not math.isfinite(size) or size < 24:
        return []
    origin = ((xmin + xmax) / 2, (ymin + ymax) / 2)
    normalized = [
        ((p[0] - origin[0]) / size, (p[1] - origin[1]) / size) for p in sample
    ]
    closed = m.distance(normalized[0], normalized[-1]) < 0.16
    candidates = []
    if closed:
        ellipse = _ellipse(normalized)
        if ellipse:
            candidates.append(ellipse)
        circle = _circle(normalized)
        if circle:
            candidates.append(
                Form(
                    "ellipse",
                    family="circle",
                    center=circle[0],
                    rx=circle[1],
                    ry=circle[1],
                )
            )
        box = _box(normalized)
        if box:
            candidates.append(box)
            side = box.rx + box.ry
            candidates.append(rectangle(box.center, side, side, box.angle, True))
    else:
        center, angle = m.principal(normalized)
        ux, uy = math.cos(angle), math.sin(angle)
        positions = [
            (p[0] - center[0]) * ux + (p[1] - center[1]) * uy for p in normalized
        ]
        ends = [
            (center[0] + v * ux, center[1] + v * uy)
            for v in (min(positions), max(positions))
        ]
        if m.distance(ends[0], normalized[0]) > m.distance(ends[1], normalized[0]):
            ends.reverse()
        # A straight stroke can jitter, but deliberate retracing is not a line.
        travel = sum(abs(b - a) for a, b in zip(positions, positions[1:]))
        if "line" in allowed and abs(positions[-1] - positions[0]) >= 0.8 * travel:
            candidates.append(Form("line", vertices=ends))
        if "arc" in allowed:
            half, general = _half_ellipse(normalized), _open_ellipse(normalized)
            # Tiny residual gains do not justify distorting a regular half ellipse.
            if general is not None and (
                half is None
                or _error(general, normalized, False) + 0.003
                < _error(half, normalized, False)
            ):
                candidates.append(general)
            elif half is not None:
                candidates.append(half)
            candidates.append(_endpoint_arc(normalized))
        if "curve" in allowed:
            candidates.append(_curve(normalized))
    if allowed.intersection({"polygon", "triangle"}):
        candidates.append(_polygon(normalized, closed))
    threshold = 0.013 + 0.00055 * max(0, min(100, sensitivity))
    ranked = []
    for f in candidates:
        if f is None or f.family not in allowed:
            continue
        error = _error(f, normalized, closed)
        if not math.isfinite(error) or error > threshold:
            continue
        penalty = {
            "curve": 0.014,
            "polygon": 0.009,
            "polyline": 0.030,
            "rect": 0.003,
            "square": 0.0,
            "circle": 0.0,
            "ellipse": 0.003,
        }.get(f.family, 0)
        if f.kind == "polyline":
            penalty = 0.030
        if f.kind == "elliptic_arc":
            penalty = 0.004
        if f.kind == "polygon":
            penalty += max(0, len(f.vertices) - 4) * 0.003
        # Rank the original fit first so straightening a near-upright rectangle
        # does not make an unconstrained quadrilateral win instead.
        if f.kind == "rect":
            quarter = math.pi / 2
            upright = axis_angle + round((f.angle - axis_angle) / quarter) * quarter
            tolerance = math.radians(8 + 0.08 * max(0, min(100, sensitivity)))
            if abs(f.angle - upright) <= tolerance:
                f = rectangle(
                    f.center, 2 * f.rx, 2 * f.ry, upright, f.family == "square"
                )
                penalty -= 0.012
        f = replace(
            f,
            error=error,
            center=(origin[0] + size * f.center[0], origin[1] + size * f.center[1]),
            rx=f.rx * size,
            ry=f.ry * size,
            vertices=[
                (origin[0] + p[0] * size, origin[1] + p[1] * size) for p in f.vertices
            ],
            controls=[
                tuple(
                    (origin[0] + p[0] * size, origin[1] + p[1] * size) for p in control
                )
                for control in f.controls
            ],
        )
        ranked.append((error + penalty, f))
    ranked.sort(key=lambda pair: pair[0])
    return [f for _, f in ranked]
