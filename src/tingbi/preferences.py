"""Shared, persistent recognition settings for all Krita windows."""

from PyQt5.QtCore import QObject, pyqtSignal
from krita import Krita
from .model import FAMILIES

MIN_DELAY, MAX_DELAY = 100, 3000


def bounded(value, low, high, fallback):
    try:
        return max(low, min(high, int(value)))
    except (ValueError, TypeError, OverflowError):
        return fallback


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
        self.sensitivity = bounded(app.readSetting("Tingbi", "sensitivity", "50"), 0, 100, 50)
        # Preserve the former effective delay once, then keep the controls independent.
        prior = round(620 - self.sensitivity * 3.4)
        legacy = app.readSetting("QuickShape", "hold_delay_ms", str(prior))
        self.delay_ms = bounded(app.readSetting("Tingbi", "hold_delay_ms", legacy),
                                MIN_DELAY, MAX_DELAY, prior)
        self.enabled = app.readSetting("Tingbi", "enabled", "true").lower() not in (
            "false", "0", "off", "no")

    def update(self, shapes=None, sensitivity=None, *, enabled=None, delay_ms=None):
        if shapes is not None:
            self.shapes = set(shapes) & set(FAMILIES)
        if sensitivity is not None:
            self.sensitivity = bounded(sensitivity, 0, 100, self.sensitivity)
        if enabled is not None:
            self.enabled = bool(enabled)
        if delay_ms is not None:
            self.delay_ms = bounded(delay_ms, MIN_DELAY, MAX_DELAY, self.delay_ms)
        app = Krita.instance()
        app.writeSetting("Tingbi", "enabled", str(self.enabled).lower())
        app.writeSetting("Tingbi", "hold_delay_ms", str(self.delay_ms))
        app.writeSetting("Tingbi", "shapes", ",".join(sorted(self.shapes)))
        app.writeSetting("Tingbi", "sensitivity", str(self.sensitivity))
        app.writeSetting("Tingbi", "initialized", "true")
        self.changed.emit()
