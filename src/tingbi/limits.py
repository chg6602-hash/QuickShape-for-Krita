"""Bound work before invoking Krita's brush engine; no image-sized buffers."""

import math

MAX_POINTS = 2048
MAX_RENDER_PIXELS = 8_000_000
MAX_RENDER_SIDE = 8192


def append_point(points, point):
    if not all(math.isfinite(v) for v in point):
        return
    if points and math.hypot(point[0] - points[-1][0], point[1] - points[-1][1]) < 0.5:
        return
    if len(points) >= MAX_POINTS:
        points[:] = points[::2]
    points.append(point)


def render_error(bounds, document_size, brush_size):
    if not all(math.isfinite(v) for v in (*bounds, *document_size, brush_size)):
        return "形状坐标无效，已保留原笔画"
    x0, y0, x1, y1 = bounds
    width, height = document_size
    if brush_size <= 0 or brush_size > 1024:
        return "自动修正支持不超过 1024 像素的笔刷，请减小笔刷尺寸"
    if x1 < 0 or y1 < 0 or x0 > width or y0 > height:
        return "识别出的形状位于画布外，已保留原笔画"
    w, h = x1 - x0 + 2 * brush_size + 4, y1 - y0 + 2 * brush_size + 4
    if w > MAX_RENDER_SIDE or h > MAX_RENDER_SIDE or w * h > MAX_RENDER_PIXELS:
        return "形状过大，已跳过自动修正以限制内存使用"
    if x0 < -width or y0 < -height or x1 > 2 * width or y1 > 2 * height:
        return "形状超出合理范围，已保留原笔画"
    return None
