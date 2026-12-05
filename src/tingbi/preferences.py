"""Exactly two preferences: enabled shape families and recognition sensitivity."""

from PyQt5.QtCore import QObject, pyqtSignal
from krita import Krita
from .model import FAMILIES


class Preferences(QObject):
    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        app = Krita.instance()
        raw = app.readSetting("Tingbi", "shapes", "")
        if raw:
            self.shapes = set(raw.split(",")) & set(FAMILIES)
        elif app.readSetting("Tingbi", "initialized", ""):
            self.shapes = set()
        else:
            # Import only the previous shape choices; no hidden legacy switches.
            self.shapes = set(FAMILIES)
            migration = {
                "allow_line": ["line"],
                "allow_arc": ["arc"],
                "allow_curve": ["curve"],
                "allow_ellipse": ["circle", "ellipse"],
                "allow_rect": ["rect", "square"],
                "allow_polygon": ["triangle", "polygon"],
            }
            for old, families in migration.items():
                if app.readSetting("QuickShape", old, "true").lower() in ("false", "0"):
                    self.shapes.difference_update(families)
        try:
            self.sensitivity = max(
                0, min(100, int(app.readSetting("Tingbi", "sensitivity", "50")))
            )
        except ValueError:
            self.sensitivity = 50

    @property
    def delay_ms(self):
        return round(620 - self.sensitivity * 3.4)

    def update(self, shapes=None, sensitivity=None):
        if shapes is not None:
            self.shapes = set(shapes) & set(FAMILIES)
        if sensitivity is not None:
            self.sensitivity = max(0, min(100, int(sensitivity)))
        app = Krita.instance()
        app.writeSetting("Tingbi", "shapes", ",".join(sorted(self.shapes)))
        app.writeSetting("Tingbi", "sensitivity", str(self.sensitivity))
        app.writeSetting("Tingbi", "initialized", "true")
        self.changed.emit()
