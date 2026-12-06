"""Geometric handle operations, independently implemented for Tingbi."""

import math
from dataclasses import replace
from .math2d import centroid, distance
from .model import rectangle


class HoldAdjustment:
    """Resize a latched fit from its frozen pointer position, without refitting."""

    def __init__(self, form, pointer):
        self.form, self.pointer = form, pointer
        self.key = None
        if form.kind == "line" and len(form.vertices) == 2:
            index = min(range(2), key=lambda i: distance(form.vertices[i], pointer))
            self.key = str(index)
            self.handle = form.vertices[index]
        elif form.kind == "rect":
            index = min(range(4), key=lambda i: distance(form.vertices[i], pointer))
            self.key = str(index)
            self.handle = form.vertices[index]
        elif form.kind == "ellipse":
            co, si = math.cos(form.angle), math.sin(form.angle)
            x, y = pointer[0] - form.center[0], pointer[1] - form.center[1]
            parameter = math.atan2(
                (-si * x + co * y) / form.ry, (co * x + si * y) / form.rx
            )
            self.handle = form.conic_at(parameter)
            self.anchor = form.conic_at(parameter + math.pi)
        else:
            outline = form.outline()
            self.handle = outline[-1]
            self.anchor = (
                max(outline, key=lambda p: distance(p, pointer))
                if form.closed
                else outline[0]
            )

    def at(self, pointer):
        form = self.form
        dx, dy = pointer[0] - self.pointer[0], pointer[1] - self.pointer[1]
        if math.hypot(dx, dy) <= 6:
            return form
        target = self.handle[0] + dx, self.handle[1] + dy
        if self.key is not None:
            if form.kind == "line":
                anchor = form.vertices[1 - int(self.key)]
                vx, vy = target[0] - anchor[0], target[1] - anchor[1]
                if math.hypot(vx, vy) < 4:
                    if math.hypot(vx, vy) < 1e-9:
                        vx, vy = self.handle[0] - anchor[0], self.handle[1] - anchor[1]
                    angle = math.atan2(vy, vx)
                    target = anchor[0] + 4 * math.cos(angle), anchor[1] + 4 * math.sin(
                        angle
                    )
            return adjust(form, self.key, target)
        ax, ay = self.anchor
        ux, uy = self.handle[0] - ax, self.handle[1] - ay
        vx, vy = target[0] - ax, target[1] - ay
        length = math.hypot(ux, uy)
        if length < 1e-9:
            return form
        scale = max(4, math.hypot(vx, vy)) / length
        rotation = math.atan2(vy, vx) - math.atan2(uy, ux)
        if min(form.rx, form.ry) > 0:
            scale = max(scale, 2 / min(form.rx, form.ry))
        co, si = math.cos(rotation), math.sin(rotation)

        def mapped(p):
            x, y = p[0] - ax, p[1] - ay
            return ax + scale * (co * x - si * y), ay + scale * (si * x + co * y)

        return replace(
            form,
            center=mapped(form.center),
            rx=form.rx * scale,
            ry=form.ry * scale,
            angle=form.angle + rotation,
            vertices=[mapped(p) for p in form.vertices],
            controls=[tuple(mapped(p) for p in control) for control in form.controls],
        )


def handles(form):
    if form.kind == "ellipse":
        x, y = form.center
        c, s = math.cos(form.angle), math.sin(form.angle)
        return [
            ("center", form.center),
            ("radius_x", (x + c * form.rx, y + s * form.rx)),
            ("radius_y", (x - s * form.ry, y + c * form.ry)),
            ("radius_x_neg", (x - c * form.rx, y - s * form.rx)),
            ("radius_y_neg", (x + s * form.ry, y - c * form.ry)),
        ]
    if form.kind in ("arc", "elliptic_arc"):
        out = []
        for key, t in [("start", 0), ("bend", 0.5), ("end", 1)]:
            a = (form.angle if form.kind == "arc" else form.start) + form.sweep * t
            out.append(
                (
                    key,
                    form.conic_at(a),
                )
            )
        return [("center", form.center)] + out
    vertices = form.vertices
    if not vertices:
        return []
    return [("center", centroid(vertices))] + [
        (str(i), p) for i, p in enumerate(vertices)
    ]


def adjust(form, key, point, center_anchor=False):
    origin = dict(handles(form)).get(key)
    if origin is None:
        return form
    if key == "center":
        return form.moved(point[0] - origin[0], point[1] - origin[1])
    if form.kind == "ellipse":
        # Fix the opposite endpoint unless this edit session pins the center.
        anchor = (
            form.center
            if center_anchor
            else (
                2 * form.center[0] - origin[0],
                2 * form.center[1] - origin[1],
            )
        )
        dx, dy = point[0] - anchor[0], point[1] - anchor[1]
        length = math.hypot(dx, dy)
        radius = max(2, length / (1 if center_anchor else 2))
        # At the anchor retain the old direction instead of jumping to angle 0.
        if length < 1e-9:
            dx, dy = origin[0] - anchor[0], origin[1] - anchor[1]
        direction = math.atan2(dy, dx)
        offset = {
            "radius_x": 0,
            "radius_y": math.pi / 2,
            "radius_x_neg": math.pi,
            "radius_y_neg": -math.pi / 2,
        }[key]
        angle = direction - offset
        center = (
            form.center
            if center_anchor
            else (
                anchor[0] + radius * math.cos(direction),
                anchor[1] + radius * math.sin(direction),
            )
        )
        if form.family == "circle":
            return replace(form, center=center, rx=radius, ry=radius, angle=angle)
        return replace(
            form,
            center=center,
            angle=angle,
            **({"rx": radius} if key.startswith("radius_x") else {"ry": radius})
        )
    if form.kind == "arc":
        positions = dict(handles(form))
        positions[key] = point
        a, b, c = [positions[k] for k in ("start", "bend", "end")]
        # Work relative to an endpoint to avoid cancellation on large canvases.
        bx, by = b[0] - a[0], b[1] - a[1]
        cx, cy = c[0] - a[0], c[1] - a[1]
        determinant = 2 * (bx * cy - by * cx)
        if abs(determinant) < 1e-6:
            return form
        u = ((bx * bx + by * by) * cy - (cx * cx + cy * cy) * by) / determinant
        v = ((cx * cx + cy * cy) * bx - (bx * bx + by * by) * cx) / determinant
        center = (a[0] + u, a[1] + v)
        angles = [math.atan2(p[1] - center[1], p[0] - center[0]) for p in (a, b, c)]
        total = (angles[2] - angles[0]) % math.tau
        if (angles[1] - angles[0]) % math.tau > total:
            total -= math.tau
        return replace(
            form, center=center, rx=distance(center, a), angle=angles[0], sweep=total
        )
    if form.kind == "elliptic_arc":
        original = dict(handles(form))
        updated = dict(original)
        updated[key] = point
        a, b, c = [original[k] for k in ("start", "bend", "end")]
        na, nb, nc = [updated[k] for k in ("start", "bend", "end")]
        ux, uy = b[0] - a[0], b[1] - a[1]
        vx, vy = c[0] - a[0], c[1] - a[1]
        determinant = ux * vy - uy * vx
        if abs(determinant) < 1e-8:
            return form
        bu, bv = nb[0] - na[0], nb[1] - na[1]
        cu, cv = nc[0] - na[0], nc[1] - na[1]
        p, q = (bu * vy - cu * uy) / determinant, (-bu * vx + cu * ux) / determinant
        r, s = (bv * vy - cv * uy) / determinant, (-bv * vx + cv * ux) / determinant
        if abs(p * s - q * r) < 1e-6:
            return form

        def mapped(point):
            x, y = point[0] - a[0], point[1] - a[1]
            return na[0] + p * x + q * y, na[1] + r * x + s * y

        co, si = math.cos(form.angle), math.sin(form.angle)
        xx = co * co * form.rx**2 + si * si * form.ry**2
        xy = co * si * (form.rx**2 - form.ry**2)
        yy = si * si * form.rx**2 + co * co * form.ry**2
        nx = p * p * xx + 2 * p * q * xy + q * q * yy
        ny = r * r * xx + 2 * r * s * xy + s * s * yy
        cross = p * r * xx + (p * s + q * r) * xy + q * s * yy
        spread = math.hypot(nx - ny, 2 * cross)
        major, minor = (nx + ny + spread) / 2, (nx + ny - spread) / 2
        if minor < 1:
            return form
        rx, ry = math.sqrt(major), math.sqrt(minor)
        angle = 0.5 * math.atan2(2 * cross, nx - ny)
        center = mapped(form.center)
        x, y = na[0] - center[0], na[1] - center[1]
        co, si = math.cos(angle), math.sin(angle)
        start = math.atan2((-si * x + co * y) / ry, (co * x + si * y) / rx)
        return replace(
            form,
            center=center,
            rx=rx,
            ry=ry,
            angle=angle,
            start=start,
            sweep=form.sweep * (1 if p * s - q * r > 0 else -1),
        )
    index = int(key)
    vertices = list(form.vertices)
    if form.controls:
        control = list(form.controls[0])
        end = 0 if index == 0 else 3
        shift = (point[0] - control[end][0], point[1] - control[end][1])
        neighbor = 1 if end == 0 else 2
        control[neighbor] = (
            control[neighbor][0] + shift[0],
            control[neighbor][1] + shift[1],
        )
        control[end] = point
        vertices[index] = point
        return replace(form, vertices=vertices, controls=[tuple(control)])
    if form.kind == "rect":
        opposite = vertices[(index + 2) % 4]
        co, si = math.cos(form.angle), math.sin(form.angle)
        dx, dy = point[0] - opposite[0], point[1] - opposite[1]
        u, v = dx * co + dy * si, -dx * si + dy * co
        if form.family == "square":
            side = max(abs(u), abs(v), 4)
            u = math.copysign(side, u)
            v = math.copysign(side, v)
            point = (opposite[0] + u * co - v * si, opposite[1] + u * si + v * co)
        center = ((point[0] + opposite[0]) / 2, (point[1] + opposite[1]) / 2)
        return rectangle(
            center, max(4, abs(u)), max(4, abs(v)), form.angle, form.family == "square"
        )
    vertices[index] = point
    return replace(form, vertices=vertices)
