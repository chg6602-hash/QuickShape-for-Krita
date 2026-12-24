"""Observe an ordinary stroke, latch a fit, and replace only its own command."""

import time
from PyQt5 import sip


def guarded(fn):
    def run(self, *args):
        try:
            return fn(self, *args)
        except Exception:
            traceback.print_exc()
            try:
                self.invalidate()
            except Exception:
                traceback.print_exc()
            return False
    return run

import math
import traceback
from dataclasses import dataclass, replace
from PyQt5.QtCore import QObject, QEvent, QPoint, QPointF, QTimer, Qt
from PyQt5.QtWidgets import QApplication, QWidget
from krita import Krita
from . import recognition
from .coordinates import CanvasTransform
from .history import History, groups
from .math2d import distance
from .model import Form
from .render import replace_stroke
from .stroke_input import StrokeBuffer
from .editing import HoldAdjustment
from .tablet import finish_source_stroke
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
    profile: object = None
    candidates: object = None
    index: int = 0
    timestamp: int = 0
    adjustments: object = None
    pointer: tuple = None
    current: object = None
    samples_frozen: bool = False
    released: bool = False
    live_anchor: object = None
    applied: object = None
    failed: bool = False
    preview_ready: bool = False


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
        self.handoff_preview = None
        self._replaying = False
        self._observing = False
        self._source_release = False
        self.held_tablet = None
        self.pending_hold = None
        self.revision = 0
        self.actions = set()
        self.windows = {}
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.accept_hold)
        self.update_timer = QTimer(self)
        self.update_timer.setSingleShot(True)
        self.update_timer.timeout.connect(self.flush_hold)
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
        self.update_timer.stop()
        self.pending_hold = None
        self.capture = None
        self._clear_preview()
        self.finish_edit()

    def finish_edit(self):
        editor, self.editor = self.editor, None
        self.anchor = None
        if editor:
            editor.close()

    def _clear_preview(self):
        for preview in (self.preview, self.handoff_preview):
            if preview is None:
                continue
            try:
                preview.cancel()
                preview.deleteLater()
            except RuntimeError:
                pass
        self.preview = None
        self.handoff_preview = None

    def shutdown(self):
        self.held_tablet = None
        self.invalidate()
        QApplication.instance().removeEventFilter(self)

    @guarded
    def eventFilter(self, watched, event):
        # Return before asking Qt about widgets for unrelated events. Qt can
        # re-enter this application filter while its UI lazily creates objects.
        kind = event.type()
        if kind not in INPUT or self._source_release:
            return False
        # Suppress drag samples only. Krita must receive the real release.
        if self.held_tablet is not None and kind in PRESSES | MOVES | RELEASES:
            matches = (kind in TABLET) == self.held_tablet
            if matches and kind in RELEASES:
                self.held_tablet = None
                self.end(event)
                return False
            if matches and kind in PRESSES:
                self.held_tablet = None
                self.invalidate()
            else:
                if matches and self.capture and kind in MOVES:
                    self.move(event)
                return True
        if not self.preferences.enabled:
            return False
        if self._replaying:
            if kind==QEvent.KeyPress and event.key()==Qt.Key_Escape:
                if self.capture:self.cancel_hold()
                elif self.editor:self.editor.cancel_drag()
                return True
            return kind==QEvent.KeyPress
        if self._observing:return False
        self._observing = True
        try:
            if kind == QEvent.KeyPress:
                if event.key() == Qt.Key_Escape and (self.capture or self.editor):
                    if self.capture and self.capture.samples_frozen:
                        self.cancel_hold()
                    elif self.editor:
                        self.editor.cancel_drag()
                    else:
                        self.invalidate()
                    return True
                if (
                    self.capture
                    and self.capture.samples_frozen
                    and self.capture.candidates
                    and not self.capture.cancelled
                    and not self.capture.failed
                    and event.key() in (Qt.Key_Tab, Qt.Key_Backtab)
                ):
                    stroke = self.capture
                    step = -1 if event.key() == Qt.Key_Backtab else 1
                    stroke.index = (stroke.index + step) % len(stroke.candidates)
                    stroke.current = stroke.adjustments[stroke.index].at(stroke.pointer)
                    self.queue_hold(stroke)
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
            print("[停笔成型] 输入处理异常\n" + traceback.format_exc())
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
        if not self.preferences.enabled:
            return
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
        baseline = None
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
        stroke.timestamp = int(event.timestamp()) if hasattr(event, "timestamp") else 0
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
        stroke.timestamp = (
            int(event.timestamp()) if hasattr(event, "timestamp") else stroke.timestamp
        )
        if stroke.samples_frozen:
            if (
                not stroke.cancelled
                and not stroke.failed
                and (self._pressure(event, stroke)>0 or
                     (hasattr(event,'buttons') and bool(event.buttons() & Qt.LeftButton)))
            ):
                stroke.pointer = point
                form = stroke.adjustments[stroke.index].at(point)
                if form != stroke.current:
                    stroke.current = form
                    self.queue_hold(stroke)
            return
        stroke.data.append(point, self._pressure(event, stroke))
        if distance(point, stroke.anchor) > 6:
            stroke.anchor = point
            self.timer.start(self.preferences.delay_ms)

    @guarded
    def accept_hold(self):
        stroke = self.capture
        if (not self.preferences.enabled or not stroke or stroke.samples_frozen
                or not self.context_valid(stroke)):
            return
        inverse, ok = stroke.matrix.inverted()
        origin, unit = inverse.map(QPointF()), inverse.map(QPointF(1, 0))
        axis_angle = (
            math.atan2(unit.y() - origin.y(), unit.x() - origin.x()) if ok else 0
        )
        candidates = recognition.recognize(
            stroke.data.points,
            self.preferences.shapes,
            self.preferences.sensitivity,
            axis_angle,
        )
        if not candidates:
            return
        stroke.candidates = candidates
        stroke.profile = replace(stroke.data.profile(), timestamp=stroke.timestamp)
        stroke.pointer = stroke.data.points[-1]
        stroke.adjustments = [
            HoldAdjustment(form, stroke.pointer) for form in candidates
        ]
        stroke.current = candidates[0]
        history = History(stroke.document)
        row = history.cursor()
        if row < 0:
            return
        stroke.baseline = history.token(row)
        if stroke.baseline is None:
            return
        stroke.samples_frozen = True  # input samples frozen, source still open
        self.held_tablet = stroke.tablet
        self.queue_hold(stroke)

    def context_valid(self, stroke):
        if sip.isdeleted(stroke.canvas) or not stroke.canvas.isVisible():
            return False
        app = Krita.instance()
        doc = app.activeDocument()
        if doc is None or doc != stroke.document:
            return False
        node = doc.activeNode()
        if doc != stroke.document or node is None or node.uniqueId() != stroke.layer:
            return False
        transform = CanvasTransform.current(stroke.canvas)
        return transform is not None and transform.matrix == stroke.matrix

    def queue_hold(self, stroke):
        self.pending_hold = stroke
        if not self.update_timer.isActive():
            self.update_timer.start(0)

    def cancel_hold(self):
        stroke = self.capture
        stroke.cancelled = True
        stroke.current = Form(
            "polyline",
            family="original",
            label="原始轨迹",
            vertices=list(stroke.profile.points),
        )
        self.pending_hold = stroke
        self.update_timer.start(0)

    def end(self, event):
        stroke = self.capture
        if not stroke or (event.type() in TABLET) != stroke.tablet:
            return
        self.timer.stop()
        self.capture = None
        self.held_tablet = None
        if not stroke.samples_frozen:
            return
        stroke.released = True
        if stroke.failed or (stroke.cancelled and not self.pending_hold):
            return
        self.pending_hold = stroke
        self.update_timer.start(35)

    @guarded
    def flush_hold(self):
        stroke = self.pending_hold
        if stroke is None or stroke.failed:
            return
        if self._replaying or (self.preview is not None and self.preview.rendering):
            self.update_timer.start(16)
            return
        self.pending_hold = None
        if stroke.cancelled or not self.context_valid(stroke):
            self._clear_preview()
            return
        form = stroke.current
        if not stroke.released:
            if not stroke.preview_ready:
                self.preview = Preview(stroke.canvas)
                self.preview.begin_outline()
                stroke.preview_ready = True
            self.preview.display(form, stroke.pointer)
            return
        revision = self.revision
        self._replaying = True
        try:
            stroke.document.waitForDone()
            if revision != self.revision or not self.context_valid(stroke):
                self._clear_preview()
                return
            history = History(stroke.document)
            row = history.cursor()
            if row < 1 or history.token(row - 1) != stroke.baseline:
                self._clear_preview()
                return
            result = replace_stroke(form, stroke.canvas, stroke.profile, stroke.live_anchor)
            if not result.ok or revision != self.revision:
                stroke.failed = True
                self._clear_preview()
                return
            self.anchor = stroke.live_anchor = result.anchor
            stroke.applied = form
            self.editor = EditSession(self, stroke.canvas, form, self.hold_candidates(stroke))
            if self.preview:
                self.preview.retire(delete=True)
                self.handoff_preview, self.preview = self.preview, None
        finally:
            self._replaying = False

    def hold_candidates(self, stroke):
        form = stroke.current
        candidates = [form] + [
            adjustment.at(stroke.pointer)
            for i, adjustment in enumerate(stroke.adjustments)
            if i != stroke.index
        ]
        candidates.append(
            Form(
                "polyline",
                label="原始轨迹",
                family="original",
                vertices=list(stroke.profile.points),
            )
        )
        return candidates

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
