"""Transactional replacement of one native brush stroke, with bounded work."""

from dataclasses import dataclass
import traceback
from PyQt5.QtCore import QEvent, QEventLoop, QTimer, QPoint, QPointF, QRectF
from PyQt5.QtGui import QIcon, QPainterPath, QTransform, QEnterEvent, QCursor
from PyQt5.QtWidgets import QApplication
from krita import Krita
from .coordinates import CanvasTransform
from .curves import smooth_samples
from .history import History, groups
from .i18n import message
from .limits import render_error
from .stroke_input import PressureProfile
from .tablet import active_canvas, paint_stroke, stroke_api

MAX_PREVIEW_PIXELS = 16_000_000


def preview_style(canvas, anchor):
    app = Krita.instance()
    window = app.activeWindow()
    view = window.activeView() if window else None
    doc = app.activeDocument()
    node = doc.activeNode() if doc else None
    transform = CanvasTransform.current(canvas)
    if (
        not view
        or not node
        or not transform
        or doc != anchor.document
        or node.uniqueId() != anchor.layer_uid
        or transform.matrix != anchor.matrix
        or active_canvas() != canvas
    ):
        raise RuntimeError("画布、图层或视图已改变")
    return (
        transform.scale,
        view.brushSize() * transform.scale,
        view.foregroundColor().colorForCanvas(view.canvas()),
        view.paintingOpacity(),
    )


def canvas_image(canvas):
    """Capture the visible, color-managed viewport, never a document-sized layer."""
    if canvas.inherits("QOpenGLWidget"):
        from PyQt5 import sip
        from PyQt5.QtWidgets import QOpenGLWidget

        image = sip.cast(canvas, QOpenGLWidget).grabFramebuffer()
    else:
        image = canvas.grab().toImage()
    if image.isNull():
        raise RuntimeError("无法缓存当前画布")
    pixels = image.width() * image.height()
    if pixels > MAX_PREVIEW_PIXELS:
        factor = (MAX_PREVIEW_PIXELS / pixels) ** 0.5
        from PyQt5.QtCore import Qt

        image = image.scaled(
            max(1, int(image.width() * factor)),
            max(1, int(image.height() * factor)),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation,
        )
    return image


def native_canvas_image(canvas):
    """Read the actual managed canvas, excluding the transient brush cursor."""
    inside = canvas.underMouse()
    try:
        QApplication.sendEvent(canvas, QEvent(QEvent.Leave))
        doc = Krita.instance().activeDocument()
        if doc:
            doc.waitForDone()
        settle(0)
        return canvas_image(canvas)
    finally:
        if inside:
            position = QPointF(canvas.mapFromGlobal(QCursor.pos()))
            window_position = position + QPointF(canvas.mapTo(canvas.window(), QPoint()))
            QApplication.sendEvent(canvas,QEnterEvent(position,window_position,QPointF(QCursor.pos())))


def preview_background(canvas, anchor=None):
    """Cache the canvas without this stroke, then restore its exact redo command.

    The caller covers the viewport with its previous frame during this one-time
    transaction. All pointer-motion frames leave both pixels and history alone.
    """
    from . import runtime

    app = Krita.instance()
    doc = app.activeDocument()
    view = app.activeWindow().activeView() if app.activeWindow() else None
    node = doc.activeNode() if doc else None
    transform = CanvasTransform.current(canvas)
    if not node or not view or not transform or active_canvas() != canvas:
        raise RuntimeError("活动画布已经切换")
    if anchor and (
        doc != anchor.document
        or node.uniqueId() != anchor.layer_uid
        or transform.matrix != anchor.matrix
    ):
        raise RuntimeError("画布、图层或视图已改变")
    doc.waitForDone()
    history = History(doc)
    source = history.token(history.cursor())
    if anchor:
        span = anchor.group.locate(history)
        start = span[0] if span and span[1] == history.cursor() else -1
    else:
        start = history.cursor() - 1
    if start < 0 or source is None or history.token(start) is None:
        raise RuntimeError("原笔画的撤销记录已经变化")
    controller = runtime.controller()
    replaying = controller._replaying if controller else False
    was_busy = groups.busy
    pointer_inside = canvas.underMouse()
    try:
        if controller:
            controller._replaying = True
        groups.busy = True
        QApplication.sendEvent(canvas, QEvent(QEvent.Leave))
        history.goto(start)
        doc.refreshProjection()
        doc.waitForDone()
        settle(16)
        image = canvas_image(canvas)
    finally:
        try:
            redo = history.find(source)
            if redo is None:
                raise RuntimeError("原笔画历史已失效")
            history.goto(redo)
            doc.refreshProjection()
            doc.waitForDone()
        finally:
            try:
                if pointer_inside:
                    position = QPointF(canvas.mapFromGlobal(QCursor.pos()))
                    window_position = position + QPointF(
                        canvas.mapTo(canvas.window(), QPoint())
                    )
                    QApplication.sendEvent(
                        canvas,
                        QEnterEvent(position, window_position, QPointF(QCursor.pos())),
                    )
            finally:
                groups.busy = was_busy
                if controller:
                    controller._replaying = replaying
    return (
        image,
        transform.scale,
        view.brushSize() * transform.scale,
        view.foregroundColor().colorForCanvas(view.canvas()),
        view.paintingOpacity(),
        (doc, node.uniqueId(), transform.matrix, history.token(start)),
    )


def settle(ms=30):
    wait = QEventLoop()
    QTimer.singleShot(ms, wait.quit)
    wait.exec_(QEventLoop.ExcludeUserInputEvents)


def painter_path(form):
    path = QPainterPath()
    if form.kind == "ellipse":
        path.addEllipse(QPointF(), form.rx, form.ry)
        mapping = QTransform()
        mapping.translate(*form.center)
        mapping.rotateRadians(form.angle)
        return mapping.map(path)
    if form.kind in ("arc", "elliptic_arc"):
        import math

        ry = form.rx if form.kind == "arc" else form.ry
        box = QRectF(-form.rx, -ry, 2 * form.rx, 2 * ry)
        start = form.angle if form.kind == "arc" else form.start
        path.arcMoveTo(box, -math.degrees(start))
        path.arcTo(box, -math.degrees(start), -math.degrees(form.sweep))
        mapping = QTransform()
        mapping.translate(*form.center)
        if form.kind == "elliptic_arc":
            mapping.rotateRadians(form.angle)
        return mapping.map(path)
    elif form.controls:
        path.moveTo(QPointF(*form.controls[0][0]))
        for _, b, c, d in form.controls:
            path.cubicTo(QPointF(*b), QPointF(*c), QPointF(*d))
    elif form.vertices:
        path.moveTo(QPointF(*form.vertices[0]))
        for point in form.vertices[1:]:
            path.lineTo(QPointF(*point))
        if form.closed:
            path.closeSubpath()
    return path


@dataclass
class EditAnchor:
    document: object
    layer_uid: object
    matrix: object
    profile: object
    group: object
    base_layer_uid: object = None


@dataclass
class Outcome:
    ok: bool
    message: str = ""
    anchor: object = None


def paint_cached_raster(doc, layer, raster):
    """Undoable raster merge keeps the preview's brush texture and phase."""
    bounds, image = raster
    from PyQt5.QtGui import QImage
    if image.isNull() or image.size() != bounds.size():
        raise RuntimeError('椭圆纹理图像无效')
    image = image.convertToFormat(QImage.Format_ARGB32)
    name, label = layer.name(), layer.colorLabel()
    parent = layer.parentNode()
    original_uid = layer.uniqueId()
    existing = [node.uniqueId() for node in parent.childNodes()]
    stamp = doc.createNode(name, 'paintlayer')
    if not parent.addChildNode(stamp, layer):
        raise RuntimeError('无法创建椭圆提交图层')
    data = image.constBits().asstring(image.byteCount())
    if stamp.setPixelData(data, bounds.x(), bounds.y(), bounds.width(), bounds.height()) is False:
        raise RuntimeError('无法写入椭圆纹理')
    doc.setActiveNode(stamp)
    doc.waitForDone()
    merged = stamp.mergeDown()
    if merged is None:
        # Qt 5 LibKis can return the detached upper node's now-null sibling
        # even when the merge succeeded. Resolve the resulting image node.
        if doc.nodeByUniqueID(stamp.uniqueId()) is not None:
            raise RuntimeError('无法合并椭圆纹理')
        merged = doc.nodeByUniqueID(original_uid)
        if merged is None:
            created = [node for node in parent.childNodes()
                       if all(node.uniqueId() != uid for uid in existing)]
            merged = created[0] if len(created) == 1 else None
        if merged is None:
            raise RuntimeError('无法确定合并后的椭圆图层')
    merged.setName(name)
    merged.setColorLabel(label)
    doc.setActiveNode(merged)
    return merged


def replace_stroke(form, canvas, profile=None, anchor=None, interactive=False, raster=None):
    app = Krita.instance()
    window = app.activeWindow()
    view = window.activeView() if window else None
    doc = app.activeDocument()
    layer = doc.activeNode() if doc else None

    def failure(text):
        text = message(text)
        if view:
            view.showFloatingMessage(text, QIcon(), 2400, 1)
        return Outcome(False, text)

    if not layer or not view:
        return failure("请先打开画布")
    if (
        layer.type() != "paintlayer"
        or layer.locked()
        or not layer.visible()
        or layer.paintAbility() != "PAINT"
    ):
        return failure("请在可见且未锁定的颜料图层上绘制")
    if raster is not None and (
        layer.blendingMode() != 'normal' or layer.opacity() != 255
        or layer.childNodes() or layer.inheritAlpha() or layer.alphaLocked()
        or layer.animated() or bool(layer.layerStyleToAsl())
        or layer.colorProfile() != doc.colorProfile()
    ):
        return failure("图层设置已改变，请重新开始椭圆调整")
    transform = CanvasTransform.current(canvas)
    if not transform or not transform.usable():
        return failure("无法确定画布坐标，已保留原笔画")
    if anchor:
        if (
            doc != anchor.document
            or layer.uniqueId() != anchor.layer_uid
            or transform.matrix != anchor.matrix
        ):
            return failure("画布、图层或视图已改变，请重新绘制")
        profile = anchor.profile
    if profile is None:
        outline = form.outline()
        if form.closed:
            outline += outline[:1]
        profile = PressureProfile(tuple(outline), tuple(1.0 for _ in outline))
    path = transform.path_to_image(painter_path(form))
    bounds = path.boundingRect()
    error = render_error(
        (bounds.left(), bounds.top(), bounds.right(), bounds.bottom()),
        (doc.width(), doc.height()),
        view.brushSize(),
    )
    if error or path.isEmpty():
        return failure(error or "形状路径为空")
    try:
        stroke_api()
        if active_canvas() != canvas:
            return failure("活动画布已经切换，已保留原笔画")
        if app.readSetting("", "useCumulativeUndoRedo", "false").lower() in (
            "true",
            "1",
        ):
            return failure("请关闭 Krita 累计撤销后使用；已保留原笔画")
        history = History(doc)
        samples = smooth_samples(form, profile, scale=transform.scale) if raster is None else None
    except (RuntimeError, ValueError) as error:
        return failure(str(error) + "；已保留原笔画")
    doc.waitForDone()
    source = history.token(history.cursor())
    if anchor:
        span = anchor.group.locate(history)
        start = span[0] if span and span[1] == history.cursor() else -1
    else:
        start = history.cursor() - 1
    if start < 0 or source is None:
        return failure("原笔画的撤销记录已经变化")
    before = history.token(start)
    uid = layer.uniqueId()
    original_uid = getattr(anchor, "base_layer_uid", None) or uid
    if before is None:
        return failure("无法标识原笔画的撤销位置")
    groups.busy = True
    undone = False
    try:
        if interactive:
            history.goto(start, wait_ms=0)
        else:
            history.goto(start)
        undone = True
        current = doc.activeNode()
        target = doc.nodeByUniqueID(original_uid)
        if target is None:
            raise RuntimeError("目标图层已关闭")
        if not current or current.uniqueId() != target.uniqueId():
            doc.setActiveNode(target)
            settle(30)
        if raster is not None:
            target = paint_cached_raster(doc, target, raster)
            uid = target.uniqueId()
        elif interactive:
            paint_stroke(canvas, samples, profile, interactive=True)
        else:
            paint_stroke(canvas, samples, profile)
        uid = target.uniqueId()
        doc.waitForDone()
        settle(0 if interactive else 30)
        start = history.find(before)
        if start is None:
            raise RuntimeError("撤销历史锚点失效")
        group = groups.register(history, start, history.cursor(),
                                before_layer_uid=original_uid, after_layer_uid=uid)
        doc.refreshProjection()
        return Outcome(
            True, anchor=EditAnchor(doc, uid, transform.matrix, profile, group, original_uid)
        )
    except Exception:
        print("[停笔成型] 笔画修正失败\n" + traceback.format_exc())
        if undone and app.activeDocument() == doc:
            try:
                doc.waitForDone()
                settle()
                redo = history.find(source)
                if redo is not None:
                    history.goto(redo)
                    return failure("修正失败，已恢复原笔画")
                base = history.find(before)
                if base is not None:
                    history.goto(base)
                    restored = doc.nodeByUniqueID(original_uid)
                    if restored is None:
                        raise RuntimeError("原图层无法恢复")
                    doc.setActiveNode(restored)
                    paint_stroke(
                        canvas,
                        [
                            (p[0], p[1], v)
                            for p, v in zip(profile.points, profile.pressures)
                        ],
                        profile,
                    )
                    doc.waitForDone()
                    return failure("修正失败，已按原轨迹恢复笔画")
            except Exception:
                print("[停笔成型] 恢复笔画失败\n" + traceback.format_exc())
        return failure("修正失败，请检查当前笔画")
    finally:
        groups.busy = False
