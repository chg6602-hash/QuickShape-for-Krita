"""Controller ownership, coalescing and cancellation in Krita's Qt runtime."""

import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch, Mock

try:
    import krita
    from PyQt5.QtCore import QObject, pyqtSignal, QEvent, QPoint, QPointF, Qt
    from PyQt5.QtGui import QTransform, QKeyEvent
    from PyQt5.QtWidgets import QWidget, QApplication
except ImportError:
    NATIVE = False
else:
    NATIVE = True
    from tingbi.controller import Controller, Capture
    from tingbi.model import Form, FAMILIES
    from tingbi.stroke_input import StrokeBuffer
    from tingbi.render import Outcome


@unittest.skipUnless(NATIVE, "Requires Krita's Python/Qt runtime")
class HoldControllerTests(unittest.TestCase):
    def setUp(self):
        class Prefs(QObject):
            changed = pyqtSignal()
            shapes = set(FAMILIES)
            sensitivity = 50
            delay_ms = 450
            enabled = True

        self.canvas = QWidget()
        self.canvas.setAttribute(Qt.WA_DontShowOnScreen)
        self.canvas.resize(900, 700)
        self.owner = Controller(Prefs())
        self.data = StrokeBuffer()
        for i in range(70):
            self.data.append((100 + i * 5, 200 + 0.5 * (i % 2)), 0.2 + i / 100)
        self.document = Mock()
        self.stroke = Capture(
            self.canvas,
            self.document,
            "layer",
            QTransform(),
            0,
            True,
            self.canvas.mapToGlobal(QPoint()),
            self.data,
            (445, 200.5),
            0,
        )
        self.owner.capture = self.stroke
        self.stack = ExitStack()
        self.stack.enter_context(
            patch.object(self.owner, "context_valid", return_value=True)
        )
        self.finish = self.stack.enter_context(
            patch("tingbi.controller.finish_source_stroke")
        )
        self.history = self.stack.enter_context(patch("tingbi.controller.History"))
        self.history.return_value.token.return_value = 0
        self.history.return_value.cursor.return_value = 1
        self.replace = self.stack.enter_context(
            patch("tingbi.controller.replace_stroke")
        )
        self.replace.side_effect = lambda form, canvas, profile, anchor: Outcome(
            True, anchor=SimpleNamespace(profile=profile)
        )
        self.editor = self.stack.enter_context(patch("tingbi.controller.EditSession"))
        self.preview = self.stack.enter_context(patch("tingbi.controller.Preview"))
        self.preview.return_value.rendering=False
        self.preview.return_value.active=True
        self.preview.return_value.finish.side_effect=lambda form:Outcome(True,anchor=SimpleNamespace(profile=self.stroke.profile))
        self.preview.return_value.rollback.return_value=Outcome(True,anchor=SimpleNamespace(profile=None))

    def tearDown(self):
        self.owner.shutdown()
        self.canvas.close()
        self.canvas.deleteLater()
        self.stack.close()
        QApplication.processEvents()

    def event(self, kind, point=(500, 260), pressure=0.6):
        origin = self.canvas.mapToGlobal(QPoint())
        return SimpleNamespace(
            type=lambda: kind,
            globalPosF=lambda: QPointF(origin) + QPointF(*point),
            pressure=lambda: pressure,
            timestamp=lambda: 5000,
        )

    def latch(self):
        self.owner.accept_hold()
        self.owner.update_timer.stop()
        self.owner.flush_hold()

    def test_real_hold_timer_restarts_on_motion(self):
        from PyQt5.QtCore import QEventLoop, QTimer, QElapsedTimer
        self.owner.preferences.delay_ms = 160
        self.owner.move(self.event(QEvent.TabletMove,(465,201)))
        loop = QEventLoop()
        timer = QElapsedTimer()
        self.owner.timer.timeout.connect(loop.quit)
        self.assertEqual(self.owner.timer.interval(),160)
        def move():
            self.owner.move(self.event(QEvent.TabletMove,(480,201)))
            timer.start()
        QTimer.singleShot(80, move)
        QTimer.singleShot(800, loop.quit)
        loop.exec_()
        self.assertTrue(timer.isValid())
        self.assertGreaterEqual(timer.elapsed(),150)
        self.assertTrue(self.stroke.samples_frozen)
        self.finish.assert_not_called()

    def test_disable_before_timeout_skips_recognition(self):
        self.owner.preferences.enabled = False
        self.owner.accept_hold()
        self.finish.assert_not_called()
        self.assertFalse(self.stroke.samples_frozen)
        self.assertFalse(self.owner.eventFilter(self.canvas,self.event(QEvent.TabletMove)))

    def test_timer_latch_ends_source_and_delegates_native_preview(self):
        self.latch()
        self.finish.assert_not_called()
        self.assertTrue(self.stroke.samples_frozen)
        self.assertTrue(self.stroke.preview_ready)
        self.assertIsNone(self.stroke.live_anchor)
        self.assertFalse(self.stroke.released)
        self.assertEqual(self.replace.call_count, 0)
        self.preview.return_value.begin_outline.assert_called_once()
        self.editor.assert_not_called()

    def test_many_moves_coalesce_and_keep_source_profile_frozen(self):
        self.latch()
        profile = self.stroke.profile
        size = len(self.data.points)
        for i in range(100):
            self.assertTrue(
                self.owner.eventFilter(
                    self.canvas, self.event(QEvent.TabletMove, (500 + i, 260 + i))
                )
            )
        self.assertEqual(self.replace.call_count, 0)
        self.assertEqual(len(self.data.points), size)
        self.assertIs(self.stroke.profile, profile)
        self.owner.update_timer.stop()
        self.owner.flush_hold()
        self.assertEqual(self.replace.call_count, 0)
        self.preview.return_value.begin_outline.assert_called_once()
        self.assertEqual(
            self.stroke.current.vertices[0], self.stroke.candidates[0].vertices[0]
        )

    def test_release_is_consumed_and_drift_does_not_resize(self):
        self.latch()
        self.owner.eventFilter(self.canvas, self.event(QEvent.TabletMove))
        self.owner.update_timer.stop()
        self.owner.flush_hold()
        fitted = self.stroke.current
        self.assertFalse(
            self.owner.eventFilter(
                self.canvas, self.event(QEvent.TabletRelease, (507, 267), 0)
            )
        )
        self.owner.update_timer.stop()
        self.owner.flush_hold()
        self.assertEqual(self.stroke.current, fitted)
        self.replace.assert_called_once()
        self.preview.return_value.finish.assert_not_called()
        self.editor.assert_called_once()
        self.assertIsNone(self.owner.held_tablet)

    def test_fast_release_before_first_flush_still_corrects_once(self):
        self.owner.accept_hold()
        self.owner.eventFilter(
            self.canvas, self.event(QEvent.TabletRelease, pressure=0)
        )
        self.owner.update_timer.stop()
        self.owner.flush_hold()
        self.assertEqual(self.replace.call_count, 1)
        self.editor.assert_called_once()

    def test_duplicate_mouse_events_do_not_end_tablet_gesture(self):
        self.latch()
        for kind in (
            QEvent.MouseButtonPress,
            QEvent.MouseMove,
            QEvent.MouseButtonRelease,
        ):
            self.assertTrue(self.owner.eventFilter(self.canvas, self.event(kind)))
        self.assertIs(self.owner.capture, self.stroke)
        self.assertFalse(self.stroke.released)

    def test_mouse_hold_ends_mouse_source_and_owns_drag_until_release(self):
        self.stroke.tablet = False
        self.latch()
        self.finish.assert_not_called()
        before = self.stroke.current.vertices[0]
        self.assertTrue(
            self.owner.eventFilter(self.canvas, self.event(QEvent.MouseMove))
        )
        self.assertEqual(self.stroke.current.vertices[0], before)
        self.assertFalse(
            self.owner.eventFilter(self.canvas, self.event(QEvent.MouseButtonRelease))
        )
        self.owner.update_timer.stop()
        self.owner.flush_hold()
        self.editor.assert_called_once()

    def test_context_invalidation_still_consumes_physical_release(self):
        self.latch()
        self.owner.invalidate()
        self.assertTrue(
            self.owner.eventFilter(self.canvas, self.event(QEvent.TabletMove))
        )
        self.assertFalse(
            self.owner.eventFilter(self.canvas, self.event(QEvent.TabletRelease))
        )
        self.assertIsNone(self.owner.held_tablet)
        self.assertEqual(self.replace.call_count, 0)

    def test_failed_replacement_does_not_restart_freehand_trail(self):
        self.replace.side_effect = None
        self.replace.return_value = Outcome(False)
        self.preview.return_value.finish.side_effect=None
        self.preview.return_value.finish.return_value=Outcome(False)
        self.latch()
        self.owner.eventFilter(self.canvas, self.event(QEvent.TabletRelease))
        self.owner.update_timer.stop()
        self.owner.flush_hold()
        self.assertTrue(self.stroke.failed)
        self.editor.assert_not_called()

    def test_escape_restores_original_and_owns_until_physical_release(self):
        self.latch()
        self.assertTrue(
            self.owner.eventFilter(
                self.canvas, QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier)
            )
        )
        self.owner.update_timer.stop()
        self.owner.flush_hold()
        self.assertTrue(self.stroke.cancelled)
        self.assertEqual(self.stroke.current.family, "original")
        self.assertEqual(
            tuple(self.stroke.current.vertices), self.stroke.profile.points
        )
        self.replace.assert_not_called()
        self.preview.return_value.cancel.assert_called_once()
        self.assertFalse(
            self.owner.eventFilter(self.canvas, self.event(QEvent.TabletRelease))
        )
        self.editor.assert_not_called()

    def test_pressed_pen_moves_even_when_driver_reports_zero_pressure(self):
        self.latch()
        event=self.event(QEvent.TabletMove,(590,340),0)
        event.buttons=lambda:Qt.LeftButton
        before=self.stroke.current
        self.assertTrue(self.owner.eventFilter(self.canvas,event))
        self.assertNotEqual(self.stroke.current,before)

    def test_physical_release_remains_owned_during_native_render(self):
        self.latch()
        self.owner._replaying=True
        try:
            self.assertTrue(self.owner.eventFilter(self.canvas,self.event(QEvent.TabletMove)))
            self.assertFalse(self.owner.eventFilter(self.canvas,self.event(QEvent.TabletRelease,pressure=0)))
            self.assertTrue(self.stroke.released)
            self.assertIsNone(self.owner.held_tablet)
        finally:self.owner._replaying=False

    def test_internal_source_release_bypasses_physical_capture(self):
        self.latch();self.owner._source_release=True
        try:
            self.assertFalse(self.owner.eventFilter(self.canvas,self.event(QEvent.TabletRelease,pressure=0)))
            self.assertFalse(self.stroke.released)
        finally:self.owner._source_release=False

    def test_cache_preparation_defers_pending_flush_and_release(self):
        self.latch();self.preview.return_value.rendering=True
        self.owner.eventFilter(self.canvas,self.event(QEvent.TabletRelease,pressure=0))
        self.owner.update_timer.stop();self.owner.flush_hold()
        self.editor.assert_not_called();self.preview.return_value.finish.assert_not_called()
        self.assertIs(self.owner.pending_hold,self.stroke)
        self.preview.return_value.rendering=False
        self.owner.update_timer.stop();self.owner.flush_hold()
        self.editor.assert_called_once()

    def test_unrecognized_stroke_keeps_native_freehand_input(self):
        with patch("tingbi.controller.recognition.recognize", return_value=[]):
            self.owner.accept_hold()
        self.assertFalse(self.stroke.samples_frozen)
        self.assertIsNone(self.owner.held_tablet)
        self.finish.assert_not_called()

    def test_tab_cannot_reactivate_cancelled_hold(self):
        self.latch()
        self.owner.cancel_hold()
        original = self.stroke.current
        self.owner.eventFilter(
            self.canvas, QKeyEvent(QEvent.KeyPress, Qt.Key_Tab, Qt.NoModifier)
        )
        self.assertEqual(self.stroke.current, original)

    def test_zero_pressure_moves_and_small_jitter_do_not_resize(self):
        self.latch()
        before = self.stroke.current
        self.owner.eventFilter(self.canvas, self.event(QEvent.TabletMove, (447, 201)))
        self.owner.eventFilter(
            self.canvas, self.event(QEvent.TabletMove, (800, 600), 0)
        )
        self.assertEqual(self.stroke.current, before)
        self.assertEqual(self.replace.call_count, 0)

    def test_new_stroke_invalidates_retiring_hold_overlay(self):
        self.latch()
        self.owner.eventFilter(self.canvas, self.event(QEvent.TabletRelease))
        self.owner.update_timer.stop()
        self.owner.flush_hold()
        self.assertIsNotNone(self.owner.handoff_preview)
        self.owner.invalidate()
        self.assertIsNone(self.owner.handoff_preview)
        self.preview.return_value.cancel.assert_called_once()

    def test_history_changed_before_release(self):
        self.latch()
        self.owner.eventFilter(self.canvas,self.event(QEvent.TabletRelease))
        self.history.return_value.token.return_value = 5
        self.owner.flush_hold()
        self.replace.assert_not_called()

    def test_no_history_on_ordinary_release(self):
        self.owner.eventFilter(self.canvas,self.event(QEvent.TabletRelease))
        self.history.assert_not_called()
        self.replace.assert_not_called()

    def test_exception_in_timer(self):
        self.history.side_effect = RuntimeError("test")
        self.owner.accept_hold()
        self.assertIsNone(self.owner.capture)
        self.replace.assert_not_called()
