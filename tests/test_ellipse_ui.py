"""Run with Krita's script runner to exercise actual Qt mouse/tablet events."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

try:
    import krita
    from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt5.QtGui import QMouseEvent, QTabletEvent, QColor
    from PyQt5.QtWidgets import QApplication, QWidget
except ImportError:
    NATIVE = False
else:
    NATIVE = True
    from tingbi.ui import EditSession
    from tingbi.editing import handles
    from tingbi.model import Form
    from tingbi.math2d import distance
    from tingbi.stroke_input import PressureProfile


@unittest.skipUnless(NATIVE, "Requires Krita's Python/Qt runtime")
class EllipseUiTests(unittest.TestCase):
    def setUp(self):
        self.window = QWidget()
        self.window.setAttribute(Qt.WA_DontShowOnScreen)
        self.window.resize(900, 800)
        self.canvas = QWidget(self.window)
        self.canvas.setGeometry(20, 40, 850, 740)
        self.window.show()
        QApplication.processEvents()
        self.revisions = []
        self.form = Form("ellipse", center=(400.25, 330.75), rx=120, ry=60, angle=0.32)
        points = self.form.outline()
        self.anchor = SimpleNamespace(
            profile=PressureProfile(tuple(points), tuple(1.0 for _ in points))
        )

        def begin(preview, form, profile, anchor=None):
            preview.active = True
            preview.profile = profile
            preview.scale = 1.0
            preview.brush_width = 8
            preview.color = QColor("black")

        self.preview_patch = patch(
            "tingbi.ui.Preview.begin", autospec=True, side_effect=begin
        )
        self.preview_patch.start()
        self.addCleanup(self.preview_patch.stop)
        self.editor = EditSession(self, self.canvas, self.form, [self.form])

    def revise(self, form, canvas):
        self.revisions.append(form)
        return True

    def finish_edit(self):
        self.editor.close()

    def tearDown(self):
        self.editor.close()
        self.window.close()
        self.window.deleteLater()
        QApplication.processEvents()

    def grip(self, key):
        return next(g for g in self.editor.grips if g.key == key)

    def event(self, grip, kind, point, tablet=False, source=None,receiver=None):
        origin = self.canvas.mapToGlobal(QPoint())
        global_pos = QPointF(origin) + QPointF(*point)
        top_left = grip.mapToGlobal(QPoint())
        local = global_pos - QPointF(top_left)
        release = kind in (QEvent.MouseButtonRelease, QEvent.TabletRelease)
        move = kind in (QEvent.MouseMove, QEvent.TabletMove)
        buttons = Qt.NoButton if release else Qt.LeftButton
        button = Qt.NoButton if move else Qt.LeftButton
        if tablet:
            event = QTabletEvent(
                kind,
                local,
                global_pos,
                QTabletEvent.Stylus,
                QTabletEvent.Pen,
                0 if release else 0.5,
                0,
                0,
                0,
                0,
                0,
                Qt.NoModifier,
                123,
                button,
                buttons,
            )
        else:
            event = QMouseEvent(
                kind,
                local,
                local,
                global_pos,
                button,
                buttons,
                Qt.NoModifier,
                Qt.MouseEventNotSynthesized if source is None else source,
            )
        QApplication.sendEvent(receiver or grip, event)

    def click(self, grip, point, tablet=False):
        self.event(
            grip,
            QEvent.TabletPress if tablet else QEvent.MouseButtonPress,
            point,
            tablet,
        )
        self.event(
            grip,
            QEvent.TabletRelease if tablet else QEvent.MouseButtonRelease,
            point,
            tablet,
        )

    def double_click(self):
        grip = self.grip("center")
        point = self.editor.form.center
        self.click(grip, point)
        self.event(grip, QEvent.MouseButtonDblClick, point)
        self.event(grip, QEvent.MouseButtonRelease, point)
        QApplication.processEvents()

    def drag(self, key, delta, tablet=False, offset=(0, 0), move=True):
        grip = self.grip(key)
        origin = dict(handles(self.editor.form))[key]
        start = (origin[0] + offset[0], origin[1] + offset[1])
        target = (start[0] + delta[0], start[1] + delta[1])
        self.event(
            grip,
            QEvent.TabletPress if tablet else QEvent.MouseButtonPress,
            start,
            tablet,
        )
        if move:
            self.event(
                grip, QEvent.TabletMove if tablet else QEvent.MouseMove, target, tablet
            )
        self.event(
            grip,
            QEvent.TabletRelease if tablet else QEvent.MouseButtonRelease,
            target,
            tablet,
        )
        QApplication.processEvents()
        return (origin[0] + delta[0], origin[1] + delta[1])

    def test_default_session_has_four_axis_grips_and_uses_opposite_anchor(self):
        pairs = {
            "radius_x": "radius_x_neg",
            "radius_x_neg": "radius_x",
            "radius_y": "radius_y_neg",
            "radius_y_neg": "radius_y",
        }
        self.assertEqual(len(self.editor.grips), 5)
        self.assertFalse(self.editor.center_anchor)
        for key, opposite in pairs.items():
            before = dict(handles(self.editor.form))
            target = self.drag(key, (40, 30))
            after = dict(handles(self.editor.form))
            self.assertLess(distance(after[key], target), 1e-8)
            self.assertLess(distance(after[opposite], before[opposite]), 1e-8)
        self.assertEqual(len(self.revisions), 4)

    def test_double_click_toggles_twice_without_revision_or_grip_recreation(self):
        grip = self.grip("center")
        self.double_click()
        self.assertTrue(self.editor.center_anchor)
        self.assertTrue(grip.center_anchor)
        from tingbi.i18n import tr
        self.assertIn(tr("圆心基准已启用"), grip.toolTip())
        self.assertIs(grip, self.grip("center"))
        self.double_click()
        self.assertFalse(self.editor.center_anchor)
        self.assertFalse(grip.center_anchor)
        self.assertEqual(self.revisions, [])
        self.assertEqual(self.editor.form, self.form)

    def test_circle_center_double_click_switches_anchor_both_ways(self):
        self.editor.close()
        circle = Form("ellipse", family="circle", center=self.form.center, rx=92, ry=92)
        self.editor = EditSession(self, self.canvas, circle, [circle])
        QApplication.processEvents()
        self.double_click()
        self.assertTrue(self.editor.center_anchor)
        self.double_click()
        self.assertFalse(self.editor.center_anchor)
        self.assertEqual(self.revisions, [])

    def test_center_mode_survives_commits_and_moving_center(self):
        self.double_click()
        for key in ("radius_x", "radius_y", "radius_x_neg", "radius_y_neg"):
            center = self.editor.form.center
            self.drag(key, (45, -25))
            self.assertEqual(self.editor.form.center, center)
            self.assertTrue(self.grip("center").center_anchor)
        self.drag("center", (30, 40))
        self.assertEqual(self.editor.form.center, (430.25, 370.75))
        self.assertTrue(self.editor.center_anchor)
        self.double_click()
        center = self.editor.form.center
        self.drag("radius_x", (30, 10))
        self.assertGreater(distance(self.editor.form.center, center), 1)

    def test_clicks_and_small_jitter_do_not_commit_or_move_shape(self):
        for grip in self.editor.grips:
            point = dict(handles(self.form))[grip.key]
            self.click(grip, (point[0] + 3, point[1] - 2))
        self.drag("center", (1, 1))
        self.assertEqual(self.revisions, [])
        self.assertEqual(self.editor.form, self.form)

    def test_drag_preserves_grab_offset_and_handles_fast_release(self):
        target = self.drag("radius_x_neg", (-40, 25), offset=(4, -3), move=False)
        self.assertLess(
            distance(dict(handles(self.editor.form))["radius_x_neg"], target), 1e-8
        )
        self.assertEqual(len(self.revisions), 1)

    def test_pen_double_tap_and_synthetic_mouse_do_not_toggle_twice(self):
        grip = self.grip("center")
        point = self.form.center
        with patch("tingbi.ui.time.monotonic", return_value=10):
            self.click(grip, point, tablet=True)
        with patch("tingbi.ui.time.monotonic", return_value=10.1):
            self.click(grip, point, tablet=True)
            self.assertTrue(self.editor.center_anchor)
            for kind in (
                QEvent.MouseButtonPress,
                QEvent.MouseButtonRelease,
                QEvent.MouseButtonDblClick,
                QEvent.MouseButtonRelease,
            ):
                self.event(grip, kind, point, source=Qt.MouseEventSynthesizedByQt)
            self.assertTrue(self.editor.center_anchor)
        with patch("tingbi.ui.time.monotonic", return_value=10.2):
            self.click(grip, point, tablet=True)
            self.click(grip, point, tablet=True)
        self.assertFalse(self.editor.center_anchor)
        self.assertEqual(self.revisions, [])

    def test_pen_taps_far_apart_in_time_do_not_toggle(self):
        grip = self.grip("center")
        for when in (10, 12):
            with patch("tingbi.ui.time.monotonic", return_value=when):
                self.click(grip, self.form.center, tablet=True)
        self.assertFalse(self.editor.center_anchor)
        self.assertEqual(self.revisions, [])

    def test_pen_drag_commits_once_and_keeps_opposite(self):
        before = dict(handles(self.form))
        target = self.drag("radius_y_neg", (35, -60), tablet=True, offset=(-3, 2))
        after = dict(handles(self.editor.form))
        self.assertLess(distance(after["radius_y_neg"], target), 1e-8)
        self.assertLess(distance(after["radius_y"], before["radius_y"]), 1e-8)
        self.assertEqual(len(self.revisions), 1)

    def test_closed_session_ignores_deferred_drag_commit(self):
        grip = self.grip("radius_x")
        p = dict(handles(self.form))["radius_x"]
        self.event(grip, QEvent.MouseButtonPress, p)
        self.event(grip, QEvent.MouseButtonRelease, (p[0] + 40, p[1]))
        self.editor.close()
        QApplication.processEvents()
        self.assertEqual(self.revisions, [])

    def test_new_session_resets_to_opposite_anchor(self):
        self.double_click()
        self.editor.close()
        self.editor = EditSession(self, self.canvas, self.form, [self.form])
        self.assertFalse(self.editor.center_anchor)
        self.assertFalse(self.grip("center").center_anchor)

    def test_center_pin_only_applies_to_ellipses_when_switching_candidates(self):
        self.double_click()
        line = Form("line", vertices=[(200, 200), (500, 400)])
        self.editor.apply(line, None)
        self.assertFalse(self.grip("center").center_anchor)
        self.assertIsNone(self.grip("center").toggle_anchor)
        self.editor.apply(self.form, None)
        self.assertTrue(self.grip("center").center_anchor)

    def test_handles_follow_drag_without_recreation_or_accumulated_offset(self):
        grip = self.grip("center")
        start = self.form.center
        self.event(grip, QEvent.MouseButtonPress, start)
        for dx in (20, 40, 60, 80):
            self.event(grip, QEvent.MouseMove, (start[0] + dx, start[1] + 30))
            self.assertEqual(grip.point, (start[0] + dx, start[1] + 30))
            self.assertIs(grip, self.grip("center"))
        self.assertEqual(self.revisions, [])
        self.event(grip, QEvent.MouseButtonRelease, (start[0] + 80, start[1] + 30))
        QApplication.processEvents()
        self.assertEqual(self.editor.form.center, (start[0] + 80, start[1] + 30))
        self.assertEqual(len(self.revisions), 1)
        self.assertIs(grip, self.grip("center"))

    def test_pen_release_drift_keeps_last_displayed_geometry(self):
        grip = self.grip("radius_y")
        origin = dict(handles(self.form))["radius_y"]
        target = (origin[0] + 40, origin[1] + 30)
        self.event(grip, QEvent.TabletPress, origin, tablet=True)
        self.event(grip, QEvent.TabletMove, target, tablet=True)
        displayed = self.editor.drag_form
        self.event(
            grip, QEvent.TabletRelease, (target[0] + 5, target[1] + 4), tablet=True
        )
        QApplication.processEvents()
        self.assertEqual(self.editor.form, displayed)

    def test_pen_drag_keeps_capture_when_events_arrive_at_canvas_and_window(self):
        grip=self.grip('radius_x_neg')
        origin=grip.point
        self.event(grip,QEvent.TabletPress,origin,tablet=True,receiver=self.canvas)
        for dx in (-30,-60,-90):
            self.event(grip,QEvent.TabletMove,(origin[0]+dx,origin[1]+20),tablet=True,receiver=self.window)
            self.assertAlmostEqual(grip.point[0],origin[0]+dx)
            self.assertAlmostEqual(grip.point[1],origin[1]+20)
        displayed=self.editor.drag_form
        self.event(grip,QEvent.TabletRelease,(origin[0]-87,origin[1]+23),tablet=True,receiver=self.canvas)
        QApplication.processEvents()
        self.assertEqual(self.editor.form,displayed)
        self.assertEqual(len(self.revisions),1)

    def test_pen_tip_near_grip_edge_uses_larger_hit_target(self):
        grip=self.grip('center');origin=grip.point
        self.event(grip,QEvent.TabletPress,(origin[0]+12,origin[1]),tablet=True,receiver=self.canvas)
        self.event(grip,QEvent.TabletMove,(origin[0]+52,origin[1]+30),tablet=True,receiver=self.window)
        self.event(grip,QEvent.TabletRelease,(origin[0]+52,origin[1]+30),tablet=True,receiver=self.window)
        QApplication.processEvents()
        self.assertEqual(self.editor.form.center,(origin[0]+40,origin[1]+30))


if __name__ == "__main__":
    unittest.main()
