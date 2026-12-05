"""Subpixel analytic conics and length-mapped pressure for one native stroke."""

import bisect
import math
from . import math2d as g
from .stroke_input import pressure_path, simplify_samples, _signed_area

MAX_STROKE_POINTS = 4096


def smooth_samples(shape, profile, scale=1.0, max_points=MAX_STROKE_POINTS):
    """Return canvas-space (x, y, pressure), without integer quantization.

    Sampling accuracy is measured in document pixels, independent of view zoom.
    Conic samples are evaluated on the analytic curve, never on a 64-gon.
    """
    if shape.kind not in ("ellipse", "arc", "elliptic_arc"):
        return simplify_samples(
            pressure_path(shape, profile, step=1.5 * scale, max_points=max_points),
            position_error=0.03 * scale,
            pressure_error=0.005,
        )
    rx, ry = shape.rx, shape.rx if shape.kind == "arc" else shape.ry
    if rx <= 0 or ry <= 0:
        raise ValueError("曲线半径无效")
    cx, cy = shape.center
    rotation = 0.0 if shape.kind == "arc" else shape.angle
    co, si = math.cos(rotation), math.sin(rotation)

    def point(theta):
        u, v = rx * math.cos(theta), ry * math.sin(theta)
        return cx + co * u - si * v, cy + si * u + co * v

    if shape.kind == "ellipse":
        if profile.points:
            x, y = profile.points[0][0] - cx, profile.points[0][1] - cy
            start = math.atan2((-si * x + co * y) / ry, (co * x + si * y) / rx)
        else:
            start = 0.0
        sweep = -math.tau if _signed_area(list(profile.points)) < 0 else math.tau
    else:
        start, sweep = (
            shape.start if shape.kind == "elliptic_arc" else shape.angle
        ), shape.sweep
        if profile.points and g.distance(
            profile.points[0], point(start + sweep)
        ) < g.distance(profile.points[0], point(start)):
            start, sweep = start + sweep, -sweep
    # A conic's second derivative has norm <= max(rx,ry). This angular
    # subdivision bounds chord error to 0.03 image pixels before the hard cap.
    delta = min(0.15, math.sqrt(8 * 0.03 * scale / max(rx, ry)))
    segments = min(max_points - 1, max(8, int(math.ceil(abs(sweep) / delta))))
    table = [point(start + sweep * i / segments) for i in range(segments + 1)]
    cumulative = [0.0]
    for a, b in zip(table, table[1:]):
        cumulative.append(cumulative[-1] + g.distance(a, b))
    total = cumulative[-1]
    if total <= 1e-12:
        raise ValueError("曲线长度不足")
    # Retain all angular subdivisions, including high-curvature ellipse tips.
    # Uniform arc-length samples alone can skip those tips on thin ellipses.
    count = min(
        max_points - segments + 1, max(2, int(math.ceil(total / (1.5 * scale))) + 1)
    )
    fractions = sorted(
        set([c / total for c in cumulative] + [i / (count - 1) for i in range(count)])
    )
    pressures = profile.at(fractions)
    samples = []
    for f, p in zip(fractions, pressures):
        length = f * total
        right = min(segments, bisect.bisect_right(cumulative, length))
        left = max(0, right - 1)
        span = cumulative[right] - cumulative[left]
        t = (length - cumulative[left]) / span if span > 1e-12 else 0.0
        theta = start + sweep * (left + t) / segments
        x, y = point(theta)
        samples.append((x, y, p))
    if shape.closed:
        samples[-1] = (*samples[0][:2], samples[-1][2])
    return samples
