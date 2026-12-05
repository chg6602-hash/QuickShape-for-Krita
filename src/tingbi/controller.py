"""Observe an ordinary stroke, latch a fit, and replace only its own command."""

import time
import traceback
from dataclasses import dataclass, replace
from PyQt5.QtCore import QObject, QEvent, QPoint, QTimer, Qt
from PyQt5.QtWidgets import QApplication, QWidget
from krita import Krita
from . import recognition
from .coordinates import CanvasTransform
from .history import History, groups
from .math2d import distance
from .model import Form
from .render import replace_stroke
from .stroke_input import StrokeBuffer, HoldLatch
from .ui import Preview, EditSession

BRUSH = "KritaShape/KisToolBrush"
TABLET = {QEvent.TabletPress, QEvent.TabletMove, QEvent.TabletRelease}
PRESSES = {QEvent.MouseButtonPress, QEvent.TabletPress}
MOVES = {QEvent.MouseMove, QEvent.TabletMove}
RELEASES = {QEvent.MouseButtonRelease, QEvent.TabletRelease}
INPUT = PRESSES | MOVES | RELEASES | {QEvent.KeyPress}


@dataclass
class Capture:
    canvas: object
    document: object
    layer: object
    matrix: object
    baseline: object
    tablet: bool
    origin: object
    data: object
    anchor: tuple
    began: float
    cancelled: bool = False
    latch: object = None
    profile: object = None
    candidates: object = None
    index: int = 0


class Tools:
    """Track explicit tool actions, without inspecting the UI during pen input."""

    def __init__(self):
        self.names = {}
        self.window = None

    def remember(self, window, name):
        self.names[id(window)] = name
        self.window = window

    def current(self):
        return self.names.get(id(self.window), BRUSH)


class WindowWatch(QObject):
    """Observe only one main window; never lay out widgets recursively."""

    def __init__(self, owner, window):
        super().__init__(window)
        self.owner = owner
        self.window = window
        self.pending = False
        window.installEventFilter(self)

    def eventFilter(self, widget, event):
        kind = event.type()
        if kind == QEvent.WindowActivate:
            self.owner.tools.window = self.window
        elif kind in (QEvent.Resize, QEvent.Move) and not self.pending:
            self.pending = True
            QTimer.singleShot(0, self.refresh)
        return False

    def refresh(self):
        self.pending = False
        if self.owner.editor and not self.owner._replaying:
            self.owner.invalidate()


class Controller(QObject):
    def __init__(self, preferences):
        super().__init__()
        self.preferences = preferences
        self.tools = Tools()
        self.capture = None
        self.editor = None
        self.anchor = None
        self.preview = None
        self._replaying = False
        self._observing = False
        self.revision = 0
        self.actions = set()
        self.windows = {}
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.accept_hold)
        QApplication.instance().installEventFilter(self)
        self.preferences.changed.connect(self.invalidate)

    def attach_window(self):
        app = Krita.instance()
        window = app.activeWindow()
        if not window:
            return
        qwindow = window.qwindow()
        if qwindow not in self.windows:
            self.windows[qwindow] = WindowWatch(self, qwindow)
        self.tools.window = qwindow
        for action in app.actions():
            if action in self.actions:
                continue
            name = action.objectName()
            tool = (
                name.startswith("KritaShape/") or name.startswith("KisTool")
            ) and "Tool" in name
            if tool:
                self.actions.add(action)
                action.triggered.connect(
                    lambda checked=False, w=qwindow, n=name: self.tools.remember(w, n)
                )
            if tool or name in (
                "edit_undo",
                "edit_redo",
                "view_zoom_in",
                "view_zoom_out",
                "view_mirror_canvas",
            ):
                self.actions.add(action)
                action.triggered.connect(self._action)
        groups.attach()

    def _action(self, *unused):
        if not self._replaying:
            self.invalidate()

    def invalidate(self, *unused):
        self.revision += 1
        self.timer.stop()
        self.capture = None
        self._clear_preview()
        self.finish_edit()

    def finish_edit(self):
        editor, self.editor = self.editor, None
        self.anchor = None
        if editor:
            editor.close()

    def _clear_preview(self):
        if self.preview:
            try:
                self.preview.hide()
                self.preview.deleteLater()
            except RuntimeError:
                pass
        self.preview = None

    def shutdown(self):
        self.invalidate()
        QApplication.instance().removeEventFilter(self)

    def eventFilter(self, watched, event):
        # Return before asking Qt about widgets for unrelated events. Qt can
        # re-enter this application filter while its UI lazily creates objects.
        kind = event.type()
        if kind not in INPUT or self._replaying or self._observing:
            return False
        self._observing = True
        try:
            if kind == QEvent.KeyPress:
                if event.key() == Qt.Key_Escape and (self.capture or self.editor):
                    self.invalidate()
                    return True
                if (
                    self.capture
                    and self.capture.candidates
                    and event.key() in (Qt.Key_Tab, Qt.Key_Backtab)
                ):
                    stroke = self.capture
                    step = -1 if event.key() == Qt.Key_Backtab else 1
                    stroke.index = (stroke.index + step) % len(stroke.candidates)
                    self.preview.display(stroke.candidates[stroke.index])
                    return True
                if event.modifiers() & Qt.ControlModifier:
                    self.finish_edit()
            elif kind in PRESSES:
                self.begin(watched, event)
            elif kind in MOVES and self.capture and watched is self.capture.canvas:
                self.move(event)
            # Qt can deliver release to a window/another widget after the pen
            # leaves the canvas. End this capture without touching that receiver.
            elif kind in RELEASES and self.capture:
                self.end(event)
        except Exception:
            print("[停笔成形] 输入处理异常\n" + traceback.format_exc())
            self.invalidate()
        finally:
            self._observing = False
        return False

    def _point(self, event, stroke):
        point = (
            event.globalPosF() if hasattr(event, "globalPosF") else event.globalPos()
        )
        return point.x() - stroke.origin.x(), point.y() - stroke.origin.y()

    def _pressure(self, event, stroke):
        return float(event.pressure()) if stroke.tablet else 1.0

    def begin(self, widget, event):
        if not isinstance(widget, QWidget) or widget.metaObject().className() not in (
            "KisOpenGLCanvas2",
            "KisQPainterCanvas",
        ):
            return
        # Ignore Qt's duplicate mouse stream while handling a tablet gesture.
        if self.capture:
            return
        self.invalidate()
        if (
            not self.preferences.shapes
            or event.button() != Qt.LeftButton
            or event.modifiers() != Qt.NoModifier
        ):
            return
        if self.tools.current() != BRUSH:
            return
        app = Krita.instance()
        doc = app.activeDocument()
        node = doc.activeNode() if doc else None
        if (
            not node
            or node.type() != "paintlayer"
            or node.locked()
            or not node.visible()
        ):
            return
        transform = CanvasTransform.current(widget)
        if transform is None or not transform.usable():
            return
        try:
            history = History(doc)
            baseline = history.token(history.cursor())
        except RuntimeError:
            return
        stroke = Capture(
            widget,
            doc,
            node.uniqueId(),
            transform.matrix,
            baseline,
            event.type() in TABLET,
            widget.mapToGlobal(QPoint()),
            StrokeBuffer(),
            (0, 0),
            time.monotonic(),
        )
        if stroke.tablet:
            stroke.data.tablet = (
                int(event.device()),
                int(event.pointerType()),
                int(event.uniqueId()),
            )
        point = self._point(event, stroke)
        stroke.anchor = point
        stroke.data.append(point, self._pressure(event, stroke))
        self.capture = stroke
        self.timer.start(self.preferences.delay_ms)

    def move(self, event):
        stroke = self.capture
        if not stroke or (event.type() in TABLET) != stroke.tablet:
            return
        point = self._point(event, stroke)
        if stroke.latch:
            if not stroke.latch.should_resume(
                point, (time.monotonic() - stroke.began) * 1000
            ):
                return
            stroke.latch = None
            stroke.profile = None
            stroke.candidates = None
            stroke.index = 0
            self._clear_preview()
            stroke.anchor = point
            self.timer.start(self.preferences.delay_ms)
        stroke.data.append(point, self._pressure(event, stroke))
        if distance(point, stroke.anchor) > 6:
            stroke.anchor = point
            self.timer.start(self.preferences.delay_ms)

    def accept_hold(self):
        stroke = self.capture
        if not stroke:
            return
        candidates = recognition.recognize(
            stroke.data.points, self.preferences.shapes, self.preferences.sensitivity
        )
        if not candidates:
            return
        stroke.candidates = candidates
        stroke.profile = stroke.data.profile()
        stroke.latch = HoldLatch(stroke.data.points[-1], 24, 120)
        self.preview = Preview(stroke.canvas)
        self.preview.display(candidates[0])

    def end(self, event):
        stroke = self.capture
        if not stroke or (event.type() in TABLET) != stroke.tablet:
            return
        self.timer.stop()
        self.capture = None
        self._clear_preview()
        if not stroke.candidates:
            return
        stamp = int(event.timestamp()) if hasattr(event, "timestamp") else 0
        stroke.profile = replace(stroke.profile, timestamp=stamp)
        revision = self.revision
        QTimer.singleShot(60, lambda: self.commit(stroke, revision))

    def commit(self, stroke, revision):
        if revision != self.revision:
            return
        app = Krita.instance()
        doc = app.activeDocument()
        node = doc.activeNode() if doc else None
        if doc != stroke.document or node is None or node.uniqueId() != stroke.layer:
            return
        transform = CanvasTransform.current(stroke.canvas)
        if transform is None or transform.matrix != stroke.matrix:
            return
        try:
            history = History(doc)
            before = history.find(stroke.baseline)
            if before is None or history.cursor() != before + 1:
                return
        except RuntimeError:
            return
        form = stroke.candidates[stroke.index]
        candidates = [form] + [
            f for i, f in enumerate(stroke.candidates) if i != stroke.index
        ]
        candidates.append(
            Form(
                "polyline",
                label="原始轨迹",
                family="original",
                vertices=list(stroke.profile.points),
            )
        )
        self._replaying = True
        try:
            result = replace_stroke(form, stroke.canvas, stroke.profile)
            if result.ok:
                self.anchor = result.anchor
                self.editor = EditSession(self, stroke.canvas, form, candidates)
        finally:
            self._replaying = False

    def revise(self, form, canvas):
        if not self.anchor:
            return False
        self._replaying = True
        try:
            result = replace_stroke(form, canvas, anchor=self.anchor)
            if result.ok:
                self.anchor = result.anchor
            return result.ok
        finally:
            self._replaying = False
