"""Bounded pressure capture and geometric/pressure resampling."""

import bisect
import math
from dataclasses import dataclass
from . import math2d as g
from .limits import MAX_POINTS


class StrokeBuffer:
    def __init__(self):
        self.points, self.pressures = [], []
        self.tablet = (2, 1, 0)  # Qt Stylus, Pen, device identity

    def append(self, point, pressure=1.0):
        if not all(math.isfinite(v) for v in (*point, pressure)):
            return
        pressure = max(0.0, min(1.0, pressure))
        if self.points and g.distance(point, self.points[-1]) < 0.5:
            # Keep pressure changes at the same location without unbounded data.
            self.pressures[-1] = pressure
            return
        if len(self.points) >= MAX_POINTS:
            self.points[:] = self.points[::2]
            self.pressures[:] = self.pressures[::2]
        self.points.append(point)
        self.pressures.append(pressure)

    def profile(self):
        return PressureProfile(tuple(self.points), tuple(self.pressures), self.tablet)


@dataclass(frozen=True)
class PressureProfile:
    points: tuple
    pressures: tuple
    tablet: tuple = (2, 1, 0)
    timestamp: int = 0

    def at(self, fractions):
        if not self.points:
            return [1.0] * len(fractions)
        cumulative = [0.0]
        for a, b in zip(self.points, self.points[1:]):
            cumulative.append(cumulative[-1] + g.distance(a, b))
        total = cumulative[-1]
        if total <= 1e-9:
            return [self.pressures[-1]] * len(fractions)
        result = []
        for fraction in fractions:
            length = max(0.0, min(1.0, fraction)) * total
            right = min(len(cumulative) - 1, bisect.bisect_right(cumulative, length))
            left = max(0, right - 1)
            span = cumulative[right] - cumulative[left]
            t = (length - cumulative[left]) / span if span > 1e-9 else 0.0
            result.append(self.pressures[left] * (1 - t) + self.pressures[right] * t)
        return result


def _signed_area(points):
    return sum(
        a[0] * b[1] - a[1] * b[0] for a, b in zip(points, points[1:] + points[:1])
    )


def aligned_outline(shape, source):
    outline = shape.outline(ellipse_samples=192)
    if len(outline) < 2 or not source:
        return outline
    if not shape.closed:
        if g.distance(source[0], outline[-1]) < g.distance(source[0], outline[0]):
            outline.reverse()
        return outline
    if _signed_area(outline) * _signed_area(list(source)) < 0:
        outline.reverse()
    start = source[0]
    best = None
    for i, a in enumerate(outline):
        b = outline[(i + 1) % len(outline)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        den = dx * dx + dy * dy
        t = (
            max(0.0, min(1.0, ((start[0] - a[0]) * dx + (start[1] - a[1]) * dy) / den))
            if den
            else 0.0
        )
        q = (a[0] + t * dx, a[1] + t * dy)
        candidate = (g.distance(start, q), i, q)
        if best is None or candidate[0] < best[0]:
            best = candidate
    _, i, q = best
    return [q] + outline[i + 1 :] + outline[: i + 1] + [q]


def pressure_path(shape, profile, step=4.0, max_points=96):
    outline = aligned_outline(shape, profile.points)
    if len(outline) < 2:
        return []
    cumulative = [0.0]
    for a, b in zip(outline, outline[1:]):
        cumulative.append(cumulative[-1] + g.distance(a, b))
    total = cumulative[-1]
    count = min(max_points, max(2, int(math.ceil(total / step)) + 1))
    fractions = set(i / (count - 1) for i in range(count))
    if shape.kind in ("rect", "polygon", "polyline", "curve") and total > 1e-9:
        # Uniform sampling alone clips polygon corners. Reserve every exact
        # vertex while keeping the same hard sample/undo budget.
        corners = set(c / total for c in cumulative[1:-1]) - {0.0, 1.0}
        if len(corners) + 2 > max_points:
            raise ValueError("撤销次数不足以保留全部图形顶点")
        count = max(count, len(corners) + 2)
        fractions = set(i / (count - 1) for i in range(count))
        reserved = {0.0, 1.0}
        for fraction in sorted(corners):
            replace = min(fractions - reserved, key=lambda f: abs(f - fraction))
            fractions.remove(replace)
            fractions.add(fraction)
            reserved.add(fraction)
    fractions = sorted(fractions)
    points = []
    for f in fractions:
        length = f * total
        right = min(len(outline) - 1, bisect.bisect_right(cumulative, length))
        left = max(0, right - 1)
        span = cumulative[right] - cumulative[left]
        t = (length - cumulative[left]) / span if span > 1e-9 else 0.0
        points.append(
            tuple(outline[left][i] * (1 - t) + outline[right][i] * t for i in (0, 1))
        )
    pressure = profile.at(fractions)
    return [(p[0], p[1], v) for p, v in zip(points, pressure)]


def simplify_samples(samples, position_error=0.35, pressure_error=0.015):
    """Keep pressure extrema, but merge straight linear-pressure intervals."""
    keep = {0, len(samples) - 1}
    pending = [(0, len(samples) - 1)]
    while pending:
        first, last = pending.pop()
        if last - first < 2:
            continue
        a, b = samples[first], samples[last]
        dx, dy = b[0] - a[0], b[1] - a[1]
        den = dx * dx + dy * dy
        worst = (0, None)
        for i in range(first + 1, last):
            p = samples[i]
            t = (
                max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / den))
                if den
                else (i - first) / (last - first)
            )
            distance = math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)
            error = max(
                distance / position_error,
                abs(p[2] - (a[2] * (1 - t) + b[2] * t)) / pressure_error,
            )
            if error > worst[0]:
                worst = error, i
        if worst[0] > 1:
            index = worst[1]
            keep.add(index)
            pending.extend([(first, index), (index, last)])
    return [samples[i] for i in sorted(keep)]


class HoldLatch:
    """Micro drift cannot discard an accepted shape; deliberate resuming can."""

    def __init__(self, anchor, radius=24.0, grace_ms=120.0):
        self.anchor, self.radius, self.grace_ms = anchor, radius, grace_ms
        self.resume_since = None

    def should_resume(self, point, now_ms):
        distance = g.distance(point, self.anchor)
        if distance <= self.radius:
            self.resume_since = None
            return False
        if distance > self.radius * 4:
            return True
        if self.resume_since is None:
            self.resume_since = now_ms
            return False
        return now_ms - self.resume_since >= self.grace_ms
