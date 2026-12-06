"""Preview compositing and one-time history transactions in native Qt."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock

try:
    import krita
    from PyQt5.QtCore import QPointF, Qt
    from PyQt5.QtGui import QColor, QImage, QPainter, QTransform
    from PyQt5.QtWidgets import QWidget
except ImportError:
    NATIVE = False
else:
    NATIVE = True
    from tingbi.preview import stroke_path
    from tingbi.model import Form
    from tingbi.stroke_input import PressureProfile
    from tingbi.ui import Preview
    from tingbi.render import preview_background, preview_style
    from tingbi import runtime


@unittest.skipUnless(NATIVE, "Requires Krita's Python/Qt runtime")
class PreviewTests(unittest.TestCase):
    def test_pressure_ribbon_composites_once_without_dark_joints(self):
        form = Form("line", vertices=[(20, 100), (220, 100)])
        profile = PressureProfile(tuple(form.vertices), (0.2, 1.0))
        path = stroke_path(form, profile, 30)
        image = QImage(260, 200, QImage.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 128))
        painter.drawPath(path)
        painter.end()
        self.assertTrue(
            all(image.pixelColor(x, 100).alpha() == 128 for x in range(20, 221))
        )
        self.assertLess(
            image.pixelColor(30, 110).alpha(), image.pixelColor(200, 110).alpha()
        )

    def test_closed_ellipse_has_clear_interior_and_continuous_stroke(self):
        form = Form("ellipse", center=(200, 160), rx=140, ry=70, angle=0.3)
        outline = form.outline()
        profile = PressureProfile(
            tuple(outline),
            tuple(0.3 + 0.7 * i / (len(outline) - 1) for i in range(len(outline))),
        )
        path = stroke_path(form, profile, 18)
        self.assertFalse(path.contains(QPointF(*form.center)))
        for point in form.outline(ellipse_samples=60):
            self.assertTrue(path.contains(QPointF(*point)))
        self.assertLess(path.elementCount(), 8000)

    def test_latest_frame_coalesces_and_translation_reuses_cached_geometry(self):
        canvas = QWidget()
        canvas.resize(800, 600)
        preview = Preview(canvas)
        form = Form("ellipse", center=(300, 250), rx=100, ry=50)
        points = form.outline()
        preview.profile = PressureProfile(tuple(points), tuple(1.0 for _ in points))
        preview.scale = 1
        preview.brush_width = 10
        preview.color = QColor("black")
        try:
            for i in range(100):
                preview.display(form.moved(i, 0))
            self.assertEqual(preview.frame_count, 0)
            preview.render_frame()
            self.assertEqual(preview.frame_count, 1)
            self.assertEqual(preview.form.center, (399, 250))
            with patch(
                "tingbi.ui.stroke_path",
                side_effect=AssertionError("translation rebuilt geometry"),
            ):
                preview.display(form.moved(130, 40))
                preview.render_frame()
            self.assertEqual(preview.form.center, (430, 290))
        finally:
            preview.cancel()
            canvas.close()

    def test_stale_retirement_cannot_hide_new_gesture(self):
        canvas = QWidget()
        preview = Preview(canvas)
        preview.retiring = True
        preview.generation = 3
        with patch.object(preview, "cancel") as cancel:
            preview._retired(2)
            cancel.assert_not_called()
        preview.cancel()
        canvas.close()

    def background_context(self):
        app = Mock()
        doc = Mock()
        node = Mock()
        view = Mock()
        canvas = QWidget()
        self.addCleanup(canvas.deleteLater)
        app.activeDocument.return_value = doc
        doc.activeNode.return_value = node
        app.activeWindow.return_value.activeView.return_value = view
        view.brushSize.return_value = 20
        view.paintingOpacity.return_value = 0.6
        view.foregroundColor.return_value.colorForCanvas.return_value = QColor("black")
        transform = SimpleNamespace(scale=1, matrix=QTransform())
        return app, doc, canvas, transform

    def test_background_capture_restores_exact_source_history_command(self):
        app, doc, canvas, transform = self.background_context()
        history = Mock()
        history.cursor.return_value = 4
        history.token.side_effect = lambda i: 100 + i
        history.find.return_value = 4
        controller = SimpleNamespace(_replaying=False)
        with patch("tingbi.render.Krita") as k, patch(
            "tingbi.render.History", return_value=history
        ), patch(
            "tingbi.render.CanvasTransform.current", return_value=transform
        ), patch(
            "tingbi.render.active_canvas", return_value=canvas
        ), patch(
            "tingbi.render.canvas_image",
            return_value=QImage(50, 50, QImage.Format_RGB32),
        ), patch(
            "tingbi.render.settle"
        ), patch.object(
            runtime, "owner", controller
        ):
            k.instance.return_value = app
            image, *style = preview_background(canvas)
        self.assertEqual(image.width(), 50)
        self.assertEqual([call.args[0] for call in history.goto.call_args_list], [3, 4])
        history.find.assert_called_once_with(104)
        self.assertFalse(controller._replaying)

    def test_capture_failure_still_restores_source_and_reentry_guard(self):
        app, doc, canvas, transform = self.background_context()
        history = Mock()
        history.cursor.return_value = 2
        history.token.return_value = 102
        history.find.return_value = 2
        controller = SimpleNamespace(_replaying=False)
        with patch("tingbi.render.Krita") as k, patch(
            "tingbi.render.History", return_value=history
        ), patch(
            "tingbi.render.CanvasTransform.current", return_value=transform
        ), patch(
            "tingbi.render.active_canvas", return_value=canvas
        ), patch(
            "tingbi.render.canvas_image", side_effect=RuntimeError("capture failed")
        ), patch(
            "tingbi.render.settle"
        ), patch.object(
            runtime, "owner", controller
        ):
            k.instance.return_value = app
            with self.assertRaises(RuntimeError):
                preview_background(canvas)
        self.assertEqual([call.args[0] for call in history.goto.call_args_list], [1, 2])
        self.assertFalse(controller._replaying)

    def test_cached_background_refreshes_brush_style_and_rejects_other_document(self):
        app, doc, canvas, transform = self.background_context()
        node = doc.activeNode()
        node.uniqueId.return_value = "layer"
        view = app.activeWindow().activeView()
        view.brushSize.return_value = 42
        anchor = SimpleNamespace(
            document=doc, layer_uid="layer", matrix=transform.matrix
        )
        with patch("tingbi.render.Krita") as k, patch(
            "tingbi.render.CanvasTransform.current", return_value=transform
        ), patch("tingbi.render.active_canvas", return_value=canvas), patch(
            "tingbi.render.canvas_image", side_effect=AssertionError("cache recaptured")
        ):
            k.instance.return_value = app
            scale, width, color, opacity = preview_style(canvas, anchor)
            self.assertEqual(width, 42)
            self.assertEqual(opacity, 0.6)
            app.activeDocument.return_value = Mock()
            with self.assertRaises(RuntimeError):
                preview_style(canvas, anchor)


@unittest.skipUnless(NATIVE, "Requires Krita's Python/Qt runtime")
class NativeFrameTests(unittest.TestCase):
    def test_last_frame_is_reused_on_release_and_failure_keeps_prior_anchor(self):
        from tingbi.preview import NativeFrames
        from tingbi.render import Outcome
        form=Form("line",vertices=[(20,20),(220,40)])
        profile=PressureProfile(tuple(form.vertices),(.3,.8))
        anchor=object();image=object();owner=SimpleNamespace(_replaying=False)
        with patch.object(runtime,"controller",return_value=owner),patch("tingbi.render.replace_stroke",return_value=Outcome(True,anchor=anchor)) as paint,patch("tingbi.render.native_canvas_image",return_value=image) as capture:
            frames=NativeFrames(object(),form,profile)
            self.assertIs(frames.render(form),image)
            self.assertTrue(frames.finish(form).ok)
            paint.assert_called_once();capture.assert_called_once()
            self.assertFalse(owner._replaying)
            paint.return_value=Outcome(False,message="blocked")
            self.assertFalse(frames.finish(form.moved(20,0)).ok)
            self.assertIs(frames.anchor,anchor);self.assertIs(frames.image,image)
            self.assertEqual(frames.form,form);self.assertFalse(owner._replaying)

    def test_existing_anchor_needs_no_replay_and_rollback_uses_original_shape(self):
        from tingbi.preview import NativeFrames
        from tingbi.render import Outcome
        form=Form("line",vertices=[(20,20),(220,40)])
        profile=PressureProfile(tuple(form.vertices),(.3,.8));anchor=object()
        with patch.object(runtime,"controller",return_value=None),patch("tingbi.render.replace_stroke",return_value=Outcome(True,anchor=anchor)) as paint,patch("tingbi.render.native_canvas_image",return_value=object()):
            frames=NativeFrames(object(),form,profile,anchor)
            frames.render(form);paint.assert_not_called()
            frames.render(form.moved(10,0));self.assertTrue(frames.rollback().ok)
            self.assertEqual(paint.call_args.args[0],form)
