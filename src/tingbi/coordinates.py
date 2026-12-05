"""Krita coordinate matrices include zoom, pan, image DPI, rotation and mirror."""

import math
from PyQt5.QtCore import QPointF


class CanvasTransform:
    def __init__(self, canvas_widget, view):
        self.canvas = canvas_widget
        self.view = view
        inverse, self.invertible = view.flakeToCanvasTransform().inverted()
        self.matrix = inverse * view.flakeToImageTransform()
        origin = self.matrix.map(QPointF(0, 0))
        unit = self.matrix.map(QPointF(1, 0))
        factor = math.hypot(unit.x() - origin.x(), unit.y() - origin.y())
        self.scale = 1.0 / factor if factor > 0 else 0.0
        self.offset = (origin.x(), origin.y())
        self.scroll = (0, 0)

    @classmethod
    def current(cls, canvas_widget):
        from krita import Krita

        window = Krita.instance().activeWindow()
        view = window.activeView() if window else None
        if view is None or canvas_widget is None:
            return None
        if not all(
            hasattr(view, name)
            for name in ("flakeToCanvasTransform", "flakeToImageTransform")
        ):
            return None
        return cls(canvas_widget, view)

    def usable(self):
        return self.reason() is None

    def reason(self):
        if not self.invertible or not math.isfinite(self.scale) or self.scale <= 0:
            return "画布坐标变换无效"
        if not all(math.isfinite(v) for v in self.offset):
            return "画布位置无效"
        return None

    def to_image(self, point):
        value = self.matrix.map(QPointF(*point))
        return value.x(), value.y()

    def to_image_length(self, length):
        return length / self.scale

    def points_to_image(self, points):
        return [self.to_image(p) for p in points]

    def path_to_image(self, path):
        return self.matrix.map(path)
