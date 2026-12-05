"""Transactional replacement of one native brush stroke, with bounded work."""

from dataclasses import dataclass
import traceback
from PyQt5.QtCore import QEventLoop, QTimer, QPointF, QRectF
from PyQt5.QtGui import QIcon, QPainterPath, QTransform
from krita import Krita
from .coordinates import CanvasTransform
from .curves import smooth_samples
from .history import History, groups
from .limits import render_error
from .stroke_input import PressureProfile
from .tablet import active_canvas, paint_stroke, stroke_api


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


@dataclass
class Outcome:
    ok: bool
    message: str = ""
    anchor: object = None


def replace_stroke(form, canvas, profile=None, anchor=None):
    app = Krita.instance()
    window = app.activeWindow()
    view = window.activeView() if window else None
    doc = app.activeDocument()
    layer = doc.activeNode() if doc else None

    def failure(text):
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
        samples = smooth_samples(form, profile, scale=transform.scale)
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
    if before is None:
        return failure("无法标识原笔画的撤销位置")
    groups.busy = True
    undone = False
    try:
        history.goto(start)
        undone = True
        current = doc.activeNode()
        target = doc.nodeByUniqueID(uid)
        if target is None:
            raise RuntimeError("目标图层已关闭")
        if not current or current.uniqueId() != uid:
            doc.setActiveNode(target)
            settle(30)
        paint_stroke(canvas, samples, profile)
        doc.waitForDone()
        settle()
        start = history.find(before)
        if start is None:
            raise RuntimeError("撤销历史锚点失效")
        group = groups.register(history, start, history.cursor())
        doc.refreshProjection()
        return Outcome(
            True, anchor=EditAnchor(doc, uid, transform.matrix, profile, group)
        )
    except Exception:
        print("[停笔成形] 笔画修正失败\n" + traceback.format_exc())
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
                print("[停笔成形] 恢复笔画失败\n" + traceback.format_exc())
        return failure("修正失败，请检查当前笔画")
    finally:
        groups.busy = False
