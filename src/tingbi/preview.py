"""Native brush preview frames with bounded fallback geometry."""

import math
from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QPainterPath, QPainterPathStroker, QPolygonF
from .curves import smooth_samples
from .render import painter_path

MAX_PREVIEW_POINTS = 256


class NativeFrames:
    """Each published frame is a real Krita brush stroke and its commit result."""

    def __init__(self, canvas, form, profile, anchor=None):
        from .model import Form
        self.canvas = canvas
        self.profile = profile
        self.anchor = anchor
        self.form = form if anchor is not None else None
        self.original = form if anchor is not None else Form(
            'polyline',family='original',label='原始轨迹',vertices=list(profile.points))
        self.image = None
        self.paint_count = 0

    def render(self, form):
        from . import runtime
        from .render import replace_stroke, native_canvas_image
        controller=runtime.controller()
        was_replaying=controller._replaying if controller else False
        try:
            if controller:controller._replaying=True
            if self.anchor is None or self.form != form:
                result=replace_stroke(form,self.canvas,self.profile,self.anchor,interactive=True)
                if not result.ok:raise RuntimeError(result.message)
                self.anchor=result.anchor
                self.form=form
                self.paint_count+=1
                self.image=None
            if self.image is None:
                self.image=native_canvas_image(self.canvas)
            return self.image
        finally:
            if controller:controller._replaying=was_replaying

    def finish(self, form):
        from .render import Outcome
        try:
            self.render(form)
            return Outcome(True,anchor=self.anchor)
        except RuntimeError as error:
            return Outcome(False,message=str(error),anchor=self.anchor)

    def rollback(self):
        return self.finish(self.original)


def stroke_path(form, profile, width, scale=1.0):
    pressures = profile.pressures or (1.0,)
    if max(pressures) - min(pressures) < 0.005:
        stroker = QPainterPathStroker()
        stroker.setWidth(max(0.1, width * pressures[0]))
        stroker.setCapStyle(Qt.RoundCap)
        stroker.setJoinStyle(Qt.RoundJoin)
        return stroker.createStroke(painter_path(form))
    samples = smooth_samples(
        form, profile, scale=max(scale, 1.0), max_points=MAX_PREVIEW_POINTS
    )
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    for x, y, pressure in samples:
        radius = max(0.15, width * 0.5 * pressure)
        path.addEllipse(QPointF(x, y), radius, radius)
    for a, b in zip(samples, samples[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < 1e-9:
            continue
        nx, ny = -dy / length, dx / length
        ar, br = max(0.15, width * 0.5 * a[2]), max(0.15, width * 0.5 * b[2])
        # Same winding as addEllipse: overlaps paint once, with no dark seams.
        path.addPolygon(
            QPolygonF(
                [
                    QPointF(a[0] + nx * ar, a[1] + ny * ar),
                    QPointF(a[0] - nx * ar, a[1] - ny * ar),
                    QPointF(b[0] - nx * br, b[1] - ny * br),
                    QPointF(b[0] + nx * br, b[1] + ny * br),
                ]
            )
        )
        path.closeSubpath()
    return path
