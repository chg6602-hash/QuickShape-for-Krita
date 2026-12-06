"""Replay an entire fitted pressure path as ONE ordinary Krita brush stroke.

No per-segment paintLine calls: a new stroke would reset dab spacing and paint
opacity, producing dark joints. All positions remain floating point.
"""

import ctypes
from pathlib import Path
from PyQt5 import sip
from PyQt5.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PyQt5.QtGui import QTabletEvent, QEnterEvent, QMouseEvent
from PyQt5.QtWidgets import QApplication, QComboBox
from krita import Krita
from . import runtime

_last_timestamp = 100
_stroke_api = None


def stroke_api():
    """Bind the existing native tool proxy through exported pointer getters."""
    global _stroke_api
    if _stroke_api is None:
        if ctypes.sizeof(ctypes.c_void_p) != 8:
            raise RuntimeError("连续压感需要 64 位 Krita")
        signatures = {
            "view": (
                "_ZNK13KisMainWindow11viewManagerEv",
                [ctypes.c_void_p],
                ctypes.c_void_p,
            ),
            "canvas": (
                "_ZNK14KisViewManager10canvasBaseEv",
                [ctypes.c_void_p],
                ctypes.c_void_p,
            ),
            "widget": (
                "_ZNK10KisCanvas212canvasWidgetEv",
                [ctypes.c_void_p],
                ctypes.c_void_p,
            ),
            "proxy": (
                "_ZNK10KisCanvas29toolProxyEv",
                [ctypes.c_void_p],
                ctypes.c_void_p,
            ),
            "event": (
                "_ZN12KisToolProxy12forwardEventENS_11ActionStateEN7KisTool10ToolActionEP6QEventS4_",
                [
                    ctypes.c_void_p,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                ],
                ctypes.c_bool,
            ),
        }
        try:
            lib = ctypes.CDLL(
                str(Path(QCoreApplication.applicationDirPath()) / "libkritaui.dll")
            )
            result = {"library": lib}
            for name, (symbol, args, result_type) in signatures.items():
                fn = getattr(lib, symbol)
                fn.argtypes = args
                fn.restype = result_type
                result[name] = fn
        except (OSError, AttributeError) as exc:
            raise RuntimeError("当前 Krita 缺少连续笔刷接口") from exc
        _stroke_api = result
    return _stroke_api


def active_canvas():
    from PyQt5.QtWidgets import QWidget

    app = Krita.instance()
    window = app.activeWindow()
    if window is None:
        return None
    api = stroke_api()
    manager = api["view"](int(sip.unwrapinstance(window.qwindow())))
    native_canvas = api["canvas"](manager) if manager else None
    widget = api["widget"](native_canvas) if native_canvas else None
    return sip.wrapinstance(widget, QWidget) if widget else None


def finish_source_stroke(canvas, point, profile, tablet=True):
    """End Krita's source stroke while the physical pointer remains pressed.

    Use the normal canvas dispatcher so its input action also leaves drawing
    mode. The controller owns and consumes the remainder of this gesture.
    """
    position = QPointF(*point)
    global_position = position + QPointF(canvas.mapToGlobal(QPoint()))
    if tablet:
        device, pointer, identity = profile.tablet
        event = QTabletEvent(
            QEvent.TabletRelease,
            position,
            global_position,
            device,
            pointer,
            0.0,
            0,
            0,
            0.0,
            0.0,
            0,
            Qt.NoModifier,
            identity,
            Qt.LeftButton,
            Qt.NoButton,
        )
    else:
        event = QMouseEvent(
            QEvent.MouseButtonRelease,
            position,
            global_position,
            Qt.LeftButton,
            Qt.NoButton,
            Qt.NoModifier,
        )
    event.setTimestamp(profile.timestamp & 0xFFFFFFFF)
    event.setAccepted(False)
    QApplication.sendEvent(canvas, event)


def paint_stroke(canvas, samples, profile, interactive=False):
    global _last_timestamp
    if len(samples) < 2:
        raise ValueError("连续笔画采样不足")
    app = Krita.instance()
    controller = runtime.controller()
    was_replaying = controller._replaying if controller else False
    origin = QPointF(canvas.mapToGlobal(QPoint(0, 0)))
    # Qt input timestamps have their own epoch; QElapsedTimer's absolute
    # reference is not interchangeable with a tablet event timestamp.
    timestamp = max(profile.timestamp, _last_timestamp)
    device, pointer, identity = profile.tablet
    api = stroke_api()
    proxy = None
    previous_tool = (
        controller.tools.current() if controller else "KritaShape/KisToolBrush"
    )
    switched = previous_tool != "KritaShape/KisToolBrush"
    pressed = False
    smoothing = None
    smoothing_index = 0

    def send(kind, sample, down):
        nonlocal timestamp
        timestamp += 4
        position = QPointF(sample[0], sample[1])
        # Krita's Qt 5 dispatcher requires the active drawing button on tablet
        # moves as well as presses. NoButton moves are treated as hover events.
        event = QTabletEvent(
            kind,
            position,
            position + origin,
            device,
            pointer,
            sample[2] if down else 0.0,
            0,
            0,
            0.0,
            0.0,
            0,
            Qt.NoModifier,
            identity,
            Qt.LeftButton,
            Qt.LeftButton if down else Qt.NoButton,
        )
        event.setTimestamp(timestamp & 0xFFFFFFFF)
        event.setAccepted(False)
        event_pointer = int(sip.unwrapinstance(event))
        phase = (
            0 if kind == QEvent.TabletPress else 1 if kind == QEvent.TabletMove else 2
        )
        accepted = api["event"](proxy, phase, 0, event_pointer, event_pointer)
        if kind == QEvent.TabletPress and not accepted:
            raise RuntimeError("笔刷未能开始连续笔画")
        # Qt's accepted flag is also used for tablet-to-mouse synthesis; it
        # does not report whether Krita painted the event. Native history is
        # verified by the caller after the complete stroke has finished.

    try:
        if controller:
            controller._replaying = True
        if not interactive or switched:
            app.action("KritaShape/KisToolBrush").trigger()
        if not interactive:
            canvas.setFocus(Qt.OtherFocusReason)
        for widget in QApplication.allWidgets():
            if (
                isinstance(widget, QComboBox)
                and widget.parentWidget() is not None
                and widget.parentWidget().objectName()
                == "KritaShape/KisToolBrushoption widget"
            ):
                owner = widget.parentWidget()
                while owner is not None and owner is not canvas.window():
                    owner = owner.parentWidget()
                if owner is None:
                    continue
                smoothing = widget
                smoothing_index = widget.currentIndex()
                widget.setCurrentIndex(0)
                break
        start = QPointF(samples[0][0], samples[0][1])
        window_offset = QPointF(canvas.mapTo(canvas.window(), QPoint(0, 0)))
        QApplication.sendEvent(
            canvas, QEnterEvent(start, start + window_offset, start + origin)
        )
        native_window = int(sip.unwrapinstance(app.activeWindow().qwindow()))
        view_manager = api["view"](native_window)
        native_canvas = api["canvas"](view_manager) if view_manager else None
        proxy = api["proxy"](native_canvas) if native_canvas else None
        if not proxy:
            raise RuntimeError("当前画布没有可用笔刷")
        # The source pen is already in proximity. Re-entering proximity here
        # resets Krita's active-input state and can discard all move events.
        pressed = True
        send(QEvent.TabletPress, samples[0], True)
        # Direct native continuation bypasses shortcut matching and compression.
        for sample in samples[1:]:
            send(QEvent.TabletMove, sample, True)
        send(QEvent.TabletRelease, samples[-1], False)
        pressed = False
    finally:
        if pressed:
            # Always terminate a partially replayed stroke before recovery.
            try:
                send(QEvent.TabletRelease, samples[-1], False)
            except RuntimeError:
                pass
        if smoothing is not None:
            try:
                smoothing.setCurrentIndex(smoothing_index)
            except RuntimeError:
                pass
        if switched:
            previous = app.action(previous_tool)
            if previous is not None:
                previous.trigger()
        if controller:
            controller._replaying = was_replaying
        _last_timestamp = timestamp
