"""Pen capture, release cancellation and theme colors for candidate controls."""

import unittest
from unittest.mock import patch

try:
    import krita
    from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
    from PyQt5.QtGui import QColor, QImage, QMouseEvent, QPalette, QTabletEvent
    from PyQt5.QtWidgets import QApplication, QWidget
    from tingbi.ui import EditSession
    from tingbi.model import Form
except ImportError:
    NATIVE = False
else:
    NATIVE = True


@unittest.skipUnless(NATIVE, "Requires Krita's Python/Qt runtime")
class CandidateBarTests(unittest.TestCase):
    def setUp(self):
        self.window = QWidget()
        self.window.setAttribute(Qt.WA_DontShowOnScreen)
        self.window.resize(900, 700)
        self.canvas = QWidget(self.window)
        self.canvas.setGeometry(20, 40, 850, 620)
        self.window.show()
        self.revisions = []
        self.forms = [Form('ellipse', center=(400, 300), rx=120, ry=60),
                      Form('line', vertices=[(200, 300), (600, 300)])]
        self.editor = EditSession(self, self.canvas, self.forms[0], self.forms)
        QApplication.processEvents()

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

    def center(self, button):
        return QPointF(button.mapToGlobal(button.rect().center()))

    def pen(self, receiver, kind, point):
        button = Qt.LeftButton
        local = point - QPointF(receiver.mapToGlobal(QPoint()))
        event = QTabletEvent(kind, local, point, QTabletEvent.Stylus,
                             QTabletEvent.Pen, 0 if kind==QEvent.TabletRelease else .5,
                             0, 0, 0, 0, 0, Qt.NoModifier, 7777, button,
                             Qt.NoButton if kind==QEvent.TabletRelease else button)
        QApplication.sendEvent(receiver, event)

    def tap(self, button, receiver=None):
        p = self.center(button)
        self.pen(receiver or button, QEvent.TabletPress, p)
        self.pen(receiver or button, QEvent.TabletRelease, p)
        QApplication.processEvents()

    def test_pen_tap_switches_once_when_events_arrive_at_canvas(self):
        button = self.editor.bar.buttons[1]
        self.tap(button, self.canvas)
        self.assertEqual(self.revisions, [self.forms[1]])
        self.assertTrue(button.isChecked())
        self.assertFalse(self.editor.bar.buttons[0].isChecked())

    def test_button_press_and_window_release_still_switch_once(self):
        button = self.editor.bar.buttons[1]
        p = self.center(button)
        self.pen(button, QEvent.TabletPress, p)
        self.assertTrue(button.isDown())
        self.pen(self.window, QEvent.TabletRelease, p)
        QApplication.processEvents()
        self.assertEqual(self.revisions, [self.forms[1]])
        self.assertFalse(button.isDown())

    def test_dragging_outside_cancels_and_does_not_choose_another_button(self):
        button = self.editor.bar.buttons[1]
        self.pen(self.canvas, QEvent.TabletPress, self.center(button))
        p = self.center(self.editor.bar.buttons[0])
        self.pen(self.window, QEvent.TabletMove, p)
        self.assertFalse(button.isDown())
        self.pen(self.window, QEvent.TabletRelease, p)
        QApplication.processEvents()
        self.assertEqual(self.revisions, [])

    def test_pen_generated_mouse_events_do_not_switch_twice(self):
        button = self.editor.bar.buttons[1]
        with patch('tingbi.pen.time.monotonic', return_value=10):
            self.tap(button)
            p = self.center(button)
            local = p - QPointF(button.mapToGlobal(QPoint()))
            for kind in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
                e = QMouseEvent(kind, local, local, p, Qt.LeftButton,
                                Qt.LeftButton if kind==QEvent.MouseButtonPress else Qt.NoButton,
                                Qt.NoModifier, Qt.MouseEventSynthesizedByQt)
                QApplication.sendEvent(button, e)
            QApplication.processEvents()
        self.assertEqual(self.revisions, [self.forms[1]])

    def test_pen_can_finish_editing_and_synthetic_mouse_does_not_leak(self):
        button = self.editor.bar.close_button
        point = self.center(button)
        self.pen(self.window, QEvent.TabletPress, point)
        self.pen(self.window, QEvent.TabletRelease, point)
        self.assertTrue(self.editor.closed)
        from tingbi.pen import router
        e = QMouseEvent(QEvent.MouseButtonPress, QPointF(), QPointF(), point,
                        Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
                        Qt.MouseEventSynthesizedByQt)
        self.assertTrue(router().eventFilter(self.canvas, e))

    def test_closed_editor_during_pen_contact_does_not_commit_a_choice(self):
        button = self.editor.bar.buttons[1]
        p = self.center(button)
        self.pen(self.canvas, QEvent.TabletPress, p)
        self.editor.close()
        self.pen(self.window, QEvent.TabletRelease, p)
        QApplication.processEvents()
        self.assertEqual(self.revisions, [])

    def test_selected_background_follows_orange_and_blue_palette_changes(self):
        bar = self.editor.bar
        for color in (QColor('#ffa000'), QColor('#308cc6')):
            palette = QPalette(bar.palette())
            palette.setColor(QPalette.Active, QPalette.Highlight, color)
            palette.setColor(QPalette.Active, QPalette.HighlightedText, QColor('white'))
            bar.setPalette(palette)
            for index in (0, 1):
                bar.select(index)
                button = bar.buttons[index]
                image = QImage(button.size(), QImage.Format_ARGB32_Premultiplied)
                image.fill(Qt.transparent)
                button.render(image)
                self.assertEqual(image.pixelColor(5, button.height()//2), color)
                other = bar.buttons[1-index]
                image = QImage(other.size(), QImage.Format_ARGB32_Premultiplied)
                image.fill(Qt.transparent)
                other.render(image)
                self.assertNotEqual(image.pixelColor(5, other.height()//2), color)

    def test_real_mouse_click_still_switches_candidates(self):
        button = self.editor.bar.buttons[1]
        p = self.center(button)
        local = p - QPointF(button.mapToGlobal(QPoint()))
        for kind in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
            event = QMouseEvent(kind, local, local, p, Qt.LeftButton,
                               Qt.LeftButton if kind==QEvent.MouseButtonPress else Qt.NoButton,
                               Qt.NoModifier)
            QApplication.sendEvent(button, event)
        QApplication.processEvents()
        self.assertEqual(self.revisions, [self.forms[1]])
