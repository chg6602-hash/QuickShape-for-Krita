"""Shape values shared by recognition, preview, editing and brush sampling."""

import math
from dataclasses import dataclass, field, replace
from .math2d import interpolate, segment_distance

FAMILIES = {
    "line": "直线",
    "arc": "圆弧",
    "curve": "平滑曲线",
    "circle": "圆",
    "ellipse": "椭圆",
    "rect": "矩形",
    "square": "正方形",
    "triangle": "三角形",
    "polygon": "多边形与折线",
}


@dataclass
class Form:
    kind: str
    label: str = ""
    family: str = ""
    vertices: list = field(default_factory=list)
    center: tuple = (0.0, 0.0)
    rx: float = 0.0
    ry: float = 0.0
    angle: float = 0.0
    sweep: float = 0.0
    controls: list = field(default_factory=list)
    error: float = 0.0
    start: float = 0.0  # parameter start; elliptic_arc.angle is axis rotation

    def __post_init__(self):
        if not self.family:
            self.family = self.kind
        if not self.label:
            self.label = FAMILIES.get(self.family, "折线")

    @property
    def closed(self):
        return self.kind in {"ellipse", "rect", "polygon"}

    def outline(self, ellipse_samples=192):
        if self.kind in {"ellipse", "arc", "elliptic_arc"}:
            start = (
                0
                if self.closed
                else (self.start if self.kind == "elliptic_arc" else self.angle)
            )
            extent = math.tau if self.closed else self.sweep
            n = max(16, int(ellipse_samples * abs(extent) / math.tau))
            return [
                self.conic_at(t)
                for t in (
                    start + extent * i / n for i in range(n if self.closed else n + 1)
                )
            ]
        if self.controls:
            out = []
            for control in self.controls:
                pending = [control]
                while pending:
                    a, b, c, d = pending.pop()
                    if (
                        max(segment_distance(b, a, d), segment_distance(c, a, d))
                        <= 0.005
                        or len(out) + len(pending) >= 4094
                    ):
                        out.append(a)
                        continue
                    ab, bc, cd = (
                        interpolate(a, b, 0.5),
                        interpolate(b, c, 0.5),
                        interpolate(c, d, 0.5),
                    )
                    abc, bcd = interpolate(ab, bc, 0.5), interpolate(bc, cd, 0.5)
                    midpoint = interpolate(abc, bcd, 0.5)
                    pending.extend([(midpoint, bcd, cd, d), (a, ab, abc, midpoint)])
            return out + [self.controls[-1][-1]]
        return list(self.vertices)

    def conic_at(self, parameter):
        rotation = 0.0 if self.kind == "arc" else self.angle
        co, si = math.cos(rotation), math.sin(rotation)
        x = self.rx * math.cos(parameter)
        y = (self.rx if self.kind == "arc" else self.ry) * math.sin(parameter)
        return self.center[0] + co * x - si * y, self.center[1] + si * x + co * y

    def moved(self, dx, dy):
        shift = lambda p: (p[0] + dx, p[1] + dy)
        return replace(
            self,
            center=shift(self.center),
            vertices=[shift(p) for p in self.vertices],
            controls=[tuple(shift(p) for p in c) for c in self.controls],
        )


def rectangle(center, width, height, rotation, square=False):
    co, si = math.cos(rotation), math.sin(rotation)
    corners = [
        (center[0] + u * co - v * si, center[1] + u * si + v * co)
        for u, v in [
            (-width / 2, -height / 2),
            (width / 2, -height / 2),
            (width / 2, height / 2),
            (-width / 2, height / 2),
        ]
    ]
    return Form(
        "rect",
        family="square" if square else "rect",
        center=center,
        rx=width / 2,
        ry=height / 2,
        angle=rotation,
        vertices=corners,
    )
