"""Cached brush pixels must follow geometry without replay or feedback blur."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
try:
    import krita
    from PyQt5.QtCore import QRect, QRectF, Qt
    from PyQt5.QtGui import QColor, QImage, QPainter, QTransform
except ImportError:
    NATIVE = False
else:
    NATIVE = True
    from tingbi.raster_preview import BrushSprite, RasterFrames
    from tingbi.model import Form
    from tingbi.render import Outcome


@unittest.skipUnless(NATIVE, "Requires Krita's native Qt runtime")
class RasterPreviewTests(unittest.TestCase):
    def sprite(self):
        image=QImage(240,80,QImage.Format_ARGB32);image.fill(0)
        painter=QPainter(image)
        painter.fillRect(20,30,200,20,QColor(0,80,220,128));painter.end()
        background=QImage(800,500,QImage.Format_ARGB32);background.fill(QColor('white'))
        key=(None,20,.5,None,255,QTransform())
        return BrushSprite(Form('line',vertices=[(20,40),(220,40)]),image,QRect(0,0,240,80),background,QTransform(),QRectF(0,0,800,500),30,key,None,None,0,None)

    def test_translation_reuses_original_texture_and_opacity(self):
        cache=self.sprite();before=cache.image.copy()
        moved=cache.form.moved(100,80)
        frame=cache.frame(moved,(800,500))
        self.assertEqual(frame.pixelColor(150,120),QColor(127,167,237))
        self.assertEqual(frame.pixelColor(50,40),QColor('white'))
        self.assertEqual(cache.image,before)

    def test_line_stretch_keeps_width_and_joins_do_not_darkening(self):
        cache=self.sprite()
        frame=cache.frame(Form('line',vertices=[(20,40),(620,40)]),(800,500))
        for x in (25,150,350,615):
            self.assertEqual(frame.pixelColor(x,40),QColor(127,167,237))
            self.assertEqual(frame.pixelColor(x,55),QColor('white'))
        self.assertEqual(cache.frame(cache.form,(800,500)),cache.frame(cache.form,(800,500)))

    def test_rotated_line_maps_endpoints_with_unchanged_width(self):
        cache=self.sprite()
        frame=cache.frame(Form('line',vertices=[(300,100),(300,400)]),(800,500))
        self.assertEqual(frame.pixelColor(300,250),QColor(127,167,237))
        self.assertEqual(frame.pixelColor(315,250),QColor('white'))

    def test_render_only_reads_cache_and_finish_replays_once(self):
        engine=RasterFrames.__new__(RasterFrames)
        engine.canvas=SimpleNamespace(width=lambda:800,height=lambda:500)
        engine.profile=object();engine.anchor=None;engine.image=None
        engine.cache=self.sprite();engine.committed_form=None;engine.paint_count=0
        form=engine.cache.form.moved(50,20);final=QImage(8,8,QImage.Format_ARGB32)
        with patch('tingbi.raster_preview.replace_stroke',return_value=Outcome(True,anchor=object())) as replay,patch('tingbi.raster_preview.native_canvas_image',return_value=final),patch('tingbi.runtime.controller',return_value=None):
            for i in range(100):engine.render(engine.cache.form.moved(i,20))
            replay.assert_not_called()
            self.assertTrue(engine.rollback().ok);replay.assert_not_called()
            self.assertTrue(engine.finish(form).ok);self.assertTrue(engine.finish(form).ok)
            replay.assert_called_once();self.assertEqual(engine.paint_count,1)
            self.assertIs(engine.render(form),final)

    def test_repeated_back_and_forth_never_resamples_a_previous_frame(self):
        cache=self.sprite();expected=cache.frame(cache.form,(800,500))
        for i in range(100):
            cache.frame(cache.form.moved(i*.21,i*.13),(800,500))
        self.assertEqual(cache.frame(cache.form,(800,500)),expected)


    def test_translucent_texture_moves_without_dragging_background_pixels(self):
        cache=self.sprite()
        painter=QPainter(cache.background)
        painter.fillRect(80,0,90,500,QColor('red'))
        painter.fillRect(170,0,130,500,QColor('black'));painter.end()
        expected=cache.background.copy();painter=QPainter(expected)
        painter.drawImage(QRectF(100,80,240,80),cache.image);painter.end()
        self.assertEqual(cache.frame(cache.form.moved(100,80),(800,500)),expected)

    def test_ellipse_patch_edges_have_no_dark_overlap_or_white_gaps(self):
        import math
        from PyQt5.QtGui import QPen
        from tingbi.render import painter_path
        form=Form('ellipse',center=(230,210),rx=120,ry=70)
        image=QImage(500,420,QImage.Format_ARGB32);image.fill(0)
        painter=QPainter(image);painter.setPen(QPen(QColor(0,80,220,128),14));painter.drawPath(painter_path(form));painter.end()
        background=QImage(800,500,QImage.Format_ARGB32);background.fill(QColor('white'))
        cache=BrushSprite(form,image,QRect(0,0,500,420),background,QTransform(),QRectF(0,0,800,500),20,(None,14,.5,None,255,None),None,None,0,None)
        target=Form('ellipse',center=(300,220),rx=170,ry=105,angle=.4)
        frame=cache.frame(target,(800,500))
        for i in range(96):
            x,y=target.conic_at(math.tau*i/96)
            self.assertIn(frame.pixelColor(round(x),round(y)).red(),range(125,132),i)

    def test_cache_preparation_blocks_reentrant_ui_flush(self):
        from PyQt5.QtWidgets import QWidget
        from tingbi.ui import Preview
        canvas=QWidget();canvas.resize(800,500);preview=Preview(canvas)
        cache=self.sprite();engine=SimpleNamespace(cache=cache,render=lambda form:cache.background)
        def prepare(*args):
            self.assertTrue(preview.rendering)
            return engine
        try:
            with patch('tingbi.ui.canvas_image',return_value=cache.background),patch('tingbi.ui.RasterFrames',side_effect=prepare):
                preview.begin(cache.form,object())
                self.assertFalse(preview.rendering)
        finally:preview.cancel();preview.deleteLater();canvas.close()


    def test_non_normal_blending_falls_back_before_sprite_preparation(self):
        from tingbi.raster_preview import CacheUnavailable, style_key
        node=Mock();node.blendingMode.return_value='multiply';node.opacity.return_value=255
        app=Mock();app.activeDocument.return_value.activeNode.return_value=node
        with patch('tingbi.raster_preview.Krita') as api,patch('tingbi.raster_preview.Preset') as preset:
            api.instance.return_value=app;preset.return_value.toXML.return_value='<paintop/>'
            with self.assertRaises(CacheUnavailable):style_key(object())

    def test_failed_final_replay_keeps_cached_frame_and_original_anchor(self):
        engine=RasterFrames.__new__(RasterFrames)
        engine.canvas=object();engine.profile=object();engine.anchor=object()
        engine.image=object();engine.committed_form=None;engine.paint_count=0
        before=engine.anchor;image=engine.image
        with patch('tingbi.raster_preview.replace_stroke',return_value=Outcome(False,message='changed')),patch('tingbi.runtime.controller',return_value=None):
            result=engine.finish(Form('line',vertices=[(10,20),(30,40)]))
            self.assertFalse(result.ok);self.assertIs(engine.anchor,before);self.assertIs(engine.image,image)
            self.assertEqual(engine.paint_count,0)


    def test_changed_vertex_topology_does_not_reuse_unrelated_sprite(self):
        cache=self.sprite()
        anchor=SimpleNamespace(document=None,layer_uid=None,group=SimpleNamespace(start_token=0))
        form=Form('line',vertices=[(20,40),(80,100),(220,40)])
        with patch('tingbi.raster_preview.History',side_effect=AssertionError('should reject topology first')):
            self.assertFalse(cache.matches(object(),form,None,anchor,cache.key))


    def test_ellipse_commit_uses_preview_raster_and_rebinds_cached_layer(self):
        from dataclasses import replace
        cache=self.sprite();cache.form=Form('ellipse',center=(120,40),rx=100,ry=30);cache.__post_init__()
        engine=RasterFrames.__new__(RasterFrames)
        engine.canvas=object();engine.profile=None;engine.anchor=None
        engine.cache=cache;engine.image=None;engine.committed_form=None;engine.paint_count=0
        target=replace(cache.form,angle=1.2,center=(220,180))
        new_anchor=SimpleNamespace(layer_uid='merged')
        with patch('tingbi.raster_preview.replace_stroke',return_value=Outcome(True,anchor=new_anchor)) as replay,patch('tingbi.raster_preview.native_canvas_image',return_value=object()),patch('tingbi.runtime.controller',return_value=None):
            self.assertTrue(engine.finish(target).ok)
            self.assertIn('raster',replay.call_args.kwargs)
            self.assertEqual(cache.layer_uid,'merged')
            self.assertTrue(engine.finish(target).ok);replay.assert_called_once()

    def test_ellipse_rotation_and_reshape_commit_matches_preview_compositor(self):
        import math
        from dataclasses import replace
        from PyQt5.QtGui import QPen
        from tingbi.render import painter_path
        form=Form('ellipse',center=(230,210),rx=120,ry=65,angle=.2)
        image=QImage(500,420,QImage.Format_ARGB32);image.fill(0)
        painter=QPainter(image)
        painter.setPen(QPen(QColor(80,20,180,160),13));painter.drawPath(painter_path(form))
        painter.fillRect(310,210,18,13,QColor('red'));painter.end()
        background=QImage(800,500,QImage.Format_ARGB32);background.fill(QColor('white'))
        cache=BrushSprite(form,image,QRect(0,0,500,420),background,QTransform(),QRectF(0,0,800,500),20,(None,14,.5,None,255,None),None,None,0,None)
        for angle in (-2.2,-.7,.8,2.5):
            for scale in (1,1.4):
                target=replace(form,angle=angle,rx=form.rx*scale,ry=form.ry*.85 if scale!=1 else form.ry,center=(350,230))
                expected=cache.frame(target,(800,500))
                bounds,raster=cache.raster(target)
                actual=background.copy();painter=QPainter(actual)
                painter.drawImage(QRectF(bounds),raster);painter.end()
                # Alpha roundtrips may differ by one code value, never position.
                for y in range(500):
                    for x in range(800):
                        a,b=actual.pixelColor(x,y),expected.pixelColor(x,y)
                        self.assertLessEqual(max(abs(a.red()-b.red()),abs(a.green()-b.green()),abs(a.blue()-b.blue())),1,(angle,scale,x,y))


    def test_invalid_ellipse_raster_fails_before_changing_the_document(self):
        engine=RasterFrames.__new__(RasterFrames)
        engine.canvas=object();engine.profile=None;engine.anchor=object()
        engine.cache=SimpleNamespace(raster=Mock(side_effect=RuntimeError('too large')))
        engine.image=object();engine.committed_form=None;engine.paint_count=0
        with patch('tingbi.raster_preview.replace_stroke') as replay,patch('tingbi.runtime.controller',return_value=None):
            result=engine.finish(Form('ellipse',center=(100,100),rx=90,ry=50))
            self.assertFalse(result.ok);self.assertEqual(result.message,'too large')
            replay.assert_not_called()


    def test_native_merge_null_return_resolves_result_and_preserves_metadata(self):
        from tingbi.render import paint_cached_raster
        image=QImage(8,8,QImage.Format_ARGB32);image.fill(QColor(30,70,190,128))
        layer=Mock();layer.name.return_value='paint';layer.colorLabel.return_value=4;layer.uniqueId.return_value='old'
        merged=Mock();merged.uniqueId.return_value='new'
        parent=Mock();layer.parentNode.return_value=parent
        parent.childNodes.side_effect=[[layer],[merged]]
        stamp=Mock();stamp.mergeDown.return_value=None;stamp.uniqueId.return_value='stamp'
        doc=Mock();doc.createNode.return_value=stamp;doc.nodeByUniqueID.return_value=None
        self.assertIs(paint_cached_raster(doc,layer,(QRect(20,30,8,8),image)),merged)
        merged.setName.assert_called_once_with('paint');merged.setColorLabel.assert_called_once_with(4)
        doc.setActiveNode.assert_called_with(merged)
