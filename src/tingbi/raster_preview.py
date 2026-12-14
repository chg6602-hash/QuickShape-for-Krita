"""Immutable native brush sprites; motion only transforms cached raster pixels."""

import math
from dataclasses import dataclass
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QImage, QPainter, QPainterPath, QPolygonF, QTransform
from krita import Krita, Preset
from .coordinates import CanvasTransform
from .history import History, groups
from .math2d import uniform
from .render import (Outcome, MAX_PREVIEW_PIXELS, native_canvas_image,
                     preview_background, replace_stroke, settle)
from .curves import smooth_samples
from .tablet import paint_stroke
from . import runtime


class CacheUnavailable(RuntimeError):
    """Use native frames when an isolated brush sprite cannot model the layer."""


def style_key(canvas):
    app = Krita.instance()
    view = app.activeWindow().activeView()
    node = app.activeDocument().activeNode()
    xml = Preset(view.currentBrushPreset()).toXML()
    eraser = app.action('erase_action')
    if (node.blendingMode() != 'normal' or node.opacity() != 255
            or view.currentBlendingMode() != 'normal' or node.childNodes()
            or node.inheritAlpha() or node.alphaLocked() or node.animated()
            or bool(node.layerStyleToAsl())
            or node.colorProfile() != app.activeDocument().colorProfile()
            or app.activeDocument().selection() is not None
            or app.activeDocument().colorModel() != 'RGBA'
            or app.activeDocument().colorDepth() != 'U8'
            or 'srgb' not in app.activeDocument().colorProfile().lower()
            or (eraser is not None and eraser.isChecked())
            or any(engine in xml for engine in ('colorsmudge', 'clonebrush', 'filterop', 'deformbrush'))):
        raise CacheUnavailable('此笔刷或图层需要原生逐帧混合')
    pending = list(app.activeDocument().rootNode().childNodes())
    while pending:
        candidate = pending.pop()
        if candidate.type() == 'clonelayer':
            raise CacheUnavailable('克隆引用需要保留原图层标识')
        pending.extend(candidate.childNodes())
    parent = node.parentNode()
    while parent is not None and parent.type() != 'root':
        if (parent.opacity() != 255 or parent.blendingMode() != 'normal'
                or parent.inheritAlpha()
                or any('mask' in child.type() for child in parent.childNodes())):
            raise CacheUnavailable('图层组需要原生混合')
        parent = parent.parentNode()
    transform = CanvasTransform.current(canvas)
    if not transform or not transform.usable():
        raise CacheUnavailable('画布变换不可用')
    extras = tuple(getattr(view, name)() if hasattr(view, name) else None
                   for name in ('paintingFlow', 'brushRotation', 'brushFade', 'patternSize',
                                'HDRExposure', 'HDRGamma', 'globalAlphaLock'))
    if extras[-1] or extras[4] not in (None, 0) or extras[5] not in (None, 1):
        raise CacheUnavailable('当前显示或透明度锁定需要原生混合')
    return (xml, view.brushSize(), view.paintingOpacity(),
            tuple(view.foregroundColor().components()), node.opacity(),
            transform.matrix, extras)


def path_points(form, count=96):
    if form.kind in ('ellipse', 'arc', 'elliptic_arc'):
        start = 0 if form.closed else (form.start if form.kind == 'elliptic_arc' else form.angle)
        extent = math.tau if form.closed else form.sweep
        return [form.conic_at(start + extent * i / count)
                for i in range(count if form.closed else count + 1)]
    if form.controls:
        return uniform(form.outline(), count + 1)
    return list(form.vertices)


def strip_edges(points, closed, width):
    """Shared cross sections partition the sprite without opacity overlaps."""
    tangents = []
    for a, b in zip(points, points[1:] + (points[:1] if closed else [])):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = max(1e-9, math.hypot(dx, dy))
        tangents.append((dx / length, dy / length))
    sections = []
    for i, (x, y) in enumerate(points):
        before = tangents[i - 1] if i or closed else tangents[0]
        after = tangents[i] if i < len(tangents) else tangents[-1]
        nx, ny = -before[1] - after[1], before[0] + after[0]
        length = math.hypot(nx, ny)
        if length < 1e-8:
            nx, ny, length = -after[1], after[0], 1
        nx, ny = nx / length, ny / length
        factor = min(2, 1 / max(.5, nx * -after[1] + ny * after[0]))
        sections.append(((x + nx * width * factor, y + ny * width * factor),
                         (x - nx * width * factor, y - ny * width * factor)))
    if closed:
        sections.append(sections[0])
    else:
        def cap(index, direction):
            tx, ty = tangents[0 if index == 0 else -1]
            return tuple((x + tx * width * direction, y + ty * width * direction)
                         for x, y in sections[index])
        first, last = cap(0, -1), cap(-1, 1)
        sections = [first] + sections + [last]
    return [QPolygonF([QPointF(*a), QPointF(*b), QPointF(*d), QPointF(*c)])
            for (a, b), (c, d) in zip(sections, sections[1:])]


def affine_map(source, target):
    """Stable full-image fallback for folded/very wide strips."""
    if source.kind in ('ellipse', 'rect') and min(source.rx, source.ry) > 0:
        def basis(form):
            co, si = math.cos(form.angle), math.sin(form.angle)
            return QTransform(form.rx * co, form.rx * si,
                              -form.ry * si, form.ry * co, *form.center)
        inverse, ok = basis(source).inverted()
        return inverse * basis(target) if ok else QTransform()
    a, b = source.outline()[0], source.outline()[-1]
    c, d = target.outline()[0], target.outline()[-1]
    u, v = b[0] - a[0], b[1] - a[1]
    x, y = d[0] - c[0], d[1] - c[1]
    length = u * u + v * v
    if length < 1e-9:
        return QTransform.fromTranslate(c[0] - a[0], c[1] - a[1])
    co, si = (x * u + y * v) / length, (y * u - x * v) / length
    return QTransform(co, si, -si, co,
                      c[0] - co * a[0] + si * a[1], c[1] - si * a[0] - co * a[1])


@dataclass
class BrushSprite:
    form: object
    image: object
    bounds: object
    background: object
    image_to_canvas: object
    document_rect: object
    width: float
    key: object
    document: object
    layer_uid: object
    baseline: object
    profile: object

    def __post_init__(self):
        self.points = path_points(self.form)
        self.quads = strip_edges(self.points, self.form.closed, self.width)
        self.clip = self.image_to_canvas.map(QPolygonF(self.document_rect))

    def matches(self, canvas, form, profile, anchor, key):
        if (self.form.kind != form.kind or len(path_points(form)) != len(self.points)
                or self.key != key or self.profile != profile
                or anchor is None or anchor.document != self.document
                or anchor.layer_uid != self.layer_uid or anchor.group.start_token != self.baseline):
            return False
        history = History(self.document)
        span = anchor.group.locate(history)
        return span is not None and span[1] == history.cursor()

    def frame(self, form, viewport_size):
        # Preview and commit share the same immutable texture and transform.
        frame = self.background.copy()
        painter = QPainter(frame)
        try:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.scale(frame.width() / viewport_size[0], frame.height() / viewport_size[1])
            self.paint(painter, form)
        finally:
            painter.end()
        return frame

    def raster(self, form):
        """Render the preview's transparent stroke in document coordinates."""
        canvas_to_image, ok = self.image_to_canvas.inverted()
        if not ok:
            raise RuntimeError('画布坐标变换不可用')
        # Include complete cap/scatter bounds for rigid transforms, as well as
        # all mesh cross sections for a changed ellipse aspect ratio.
        source = self.image_to_canvas.map(QPolygonF(QRectF(self.bounds)))
        region = affine_map(self.form, form).map(source).boundingRect()
        for quad in strip_edges(path_points(form), form.closed, self.width):
            region = region.united(quad.boundingRect())
        bounds = canvas_to_image.mapRect(region).adjusted(-2,-2,2,2).toAlignedRect()
        bounds = bounds.intersected(self.document_rect.toAlignedRect())
        if bounds.isEmpty() or bounds.width()*bounds.height() > MAX_PREVIEW_PIXELS:
            raise RuntimeError('椭圆纹理提交范围为空或超出缓存上限')
        image = QImage(bounds.size(), QImage.Format_ARGB32)
        if image.isNull():
            raise RuntimeError('无法分配椭圆纹理图像')
        image.fill(0)
        painter = QPainter(image)
        try:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.translate(-bounds.x(), -bounds.y())
            painter.setTransform(canvas_to_image * painter.transform())
            self.paint(painter, form)
        finally:
            painter.end()
        return bounds, image

    def paint(self, painter, form):
        clip = QPainterPath(); clip.addPolygon(self.clip); clip.closeSubpath()
        painter.setClipPath(clip)
        painter.setOpacity(self.key[4] / 255)
        dx, dy = form.center[0] - self.form.center[0], form.center[1] - self.form.center[1]
        if self.form.moved(dx, dy) == form:
            mapping = QTransform.fromTranslate(dx, dy)
            self._draw(painter, mapping)
            return
        if (form.kind == self.form.kind == 'ellipse'
                and abs(form.rx-self.form.rx) < 1e-8
                and abs(form.ry-self.form.ry) < 1e-8):
            self._draw(painter, affine_map(self.form, form))
            return
        points = path_points(form)
        wide = (form.kind in ('ellipse', 'arc', 'elliptic_arc') and
                min(self.form.rx, self.form.ry or self.form.rx, form.rx, form.ry or form.rx) <= self.width * 1.5)
        if len(points) != len(self.points) or wide:
            self._draw(painter, affine_map(self.form, form))
            return
        targets = strip_edges(points, form.closed, self.width)
        for source, target in zip(self.quads, targets):
            # Affine triangles agree at every shared edge point. Projective
            # quads can disagree between edge endpoints and split bristles.
            for indices in ((0, 1, 2), (0, 2, 3)):
                source_triangle = QPolygonF([source[i] for i in indices])
                target_triangle = QPolygonF([target[i] for i in indices])
                def basis(triangle):
                    a, b, c = triangle
                    return QTransform(b.x()-a.x(), b.y()-a.y(),
                                      c.x()-a.x(), c.y()-a.y(), a.x(), a.y())
                inverse, ok = basis(source_triangle).inverted()
                if not ok:
                    continue
                mapping = inverse * basis(target_triangle)
                painter.save()
                patch = QPainterPath(); patch.addPolygon(target_triangle); patch.closeSubpath()
                painter.setClipPath(patch, Qt.IntersectClip)
                self._draw(painter, mapping)
                painter.restore()
        return

    def _draw(self, painter, mapping):
        painter.save()
        painter.setTransform(self.image_to_canvas * mapping * painter.transform())
        painter.drawImage(QRectF(self.bounds), self.image)
        painter.restore()


def prepare_sprite(canvas, form, profile, anchor, key):
    """One real pressure stroke on an undoable temporary transparent layer.

    Undoing to the exact saved source command removes both the scratch stroke
    and layer. The user's original stroke remains untouched until final commit.
    """
    app = Krita.instance(); doc = app.activeDocument(); target = doc.activeNode()
    history = History(doc); source = history.token(history.cursor())
    background = preview_background(canvas, anchor)[0]
    busy = groups.busy; groups.busy = True
    try:
        scratch = doc.createNode('QuickShape brush preview cache', 'paintlayer')
        doc.rootNode().addChildNode(scratch, None)
        doc.setActiveNode(scratch); settle(0)
        transform = CanvasTransform.current(canvas)
        paint_stroke(canvas, smooth_samples(form, profile, scale=transform.scale), profile, interactive=True)
        doc.waitForDone()
        # Restoring a speed-sensitive preset can serialize a numeric setting
        # as an equivalent string. Cache the restored XML for subsequent edits.
        if 'id="speed"' in key[0]:
            restored = Preset(app.activeWindow().activeView().currentBrushPreset())
            key = (restored.toXML(),) + key[1:]
        if scratch.colorModel() != 'RGBA' or scratch.colorDepth() != 'U8' or 'srgb' not in scratch.colorProfile().lower():
            if not scratch.setColorSpace('RGBA', 'U8', 'sRGB-elle-V2-srgbtrc.icc'):
                raise CacheUnavailable('无法转换笔刷缓存颜色')
        bounds = scratch.bounds()
        if bounds.isEmpty() or bounds.width() * bounds.height() > MAX_PREVIEW_PIXELS:
            raise CacheUnavailable('笔刷缓存为空或超出缓存范围')
        data = bytes(scratch.pixelData(bounds.x(), bounds.y(), bounds.width(), bounds.height()))
        image = QImage(data, bounds.width(), bounds.height(), bounds.width() * 4, QImage.Format_ARGB32).copy()
        inverse, ok = transform.matrix.inverted()
        if image.isNull() or not ok:
            raise CacheUnavailable('无法读取笔刷纹理')
        baseline = anchor.group.start_token if anchor else history.token(history.find(source) - 1)
        return BrushSprite(form, image, bounds, background, inverse,
                           QRectF(0, 0, doc.width(), doc.height()),
                           max(4, app.activeWindow().activeView().brushSize() * transform.scale * 1.5),
                           key, doc, target.uniqueId(), baseline, profile)
    finally:
        try:
            row = history.find(source)
            if row is None:
                raise RuntimeError('原笔画历史已变化，无法结束笔刷缓存')
            history.goto(row)
            doc.setActiveNode(target); doc.refreshProjection(); doc.waitForDone()
        finally:
            groups.busy = busy


class RasterFrames:
    """Cached preview; ellipses commit the same raster, other shapes replay once."""
    def __init__(self, canvas, form, profile, anchor=None, cached=None):
        self.canvas, self.profile, self.anchor = canvas, profile, anchor
        self.original = form
        self.image = None
        self.paint_count = 0
        self.committed_form = None
        self.cache = None
        owner = runtime.controller(); replaying = owner._replaying if owner else False
        try:
            if owner:owner._replaying = True
            key = style_key(canvas)
            self.cache = cached if (cached is not None and cached.matches(canvas, form, profile, anchor, key)) else prepare_sprite(canvas, form, profile, anchor, key)
        finally:
            if owner:owner._replaying = replaying

    def render(self, form):
        if form != self.committed_form or self.image is None:
            self.image = self.cache.frame(form, (self.canvas.width(), self.canvas.height()))
        return self.image

    def finish(self, form):
        if form == self.committed_form:
            return Outcome(True, anchor=self.anchor)
        owner = runtime.controller(); replaying = owner._replaying if owner else False
        try:
            if owner:owner._replaying = True
            if form.kind == 'ellipse':
                result = replace_stroke(form, self.canvas, self.profile, self.anchor,
                                        interactive=True, raster=self.cache.raster(form))
            else:
                result = replace_stroke(form, self.canvas, self.profile, self.anchor, interactive=True)
            if result.ok:
                if form.kind == 'ellipse':
                    self.cache.layer_uid = result.anchor.layer_uid
                self.anchor = result.anchor
                self.committed_form = form
                self.paint_count += 1
                self.image = native_canvas_image(self.canvas)
            return result
        except (RuntimeError, ValueError) as error:
            return Outcome(False, message=str(error), anchor=self.anchor)
        finally:
            if owner:owner._replaying = replaying

    def rollback(self):
        # No motion frame ever changed the real source layer/history.
        return Outcome(True, anchor=self.anchor)
