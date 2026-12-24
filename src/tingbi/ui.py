"""Krita docker + native Qt controls; custom surfaces use QPalette exclusively."""

import time

from PyQt5.QtCore import QSignalBlocker, QEvent, QPoint, QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QPainter, QPalette, QPen, QColor, QPainterPath
from PyQt5.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSlider,
    QPushButton,
    QStyle,
    QStyleOptionButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from krita import DockWidget
from . import runtime
from .model import FAMILIES
from .i18n import tr
from .preferences import MIN_DELAY, MAX_DELAY
from .render import painter_path, canvas_image, preview_background, preview_style
from .preview import stroke_path, NativeFrames
from .raster_preview import RasterFrames, CacheUnavailable
from .editing import handles, adjust
from .pen import router


class ShapePanel(DockWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("tingbi_panel")
        self.options = runtime.controller().preferences
        body = QWidget(self)
        content = QVBoxLayout(body)
        content.setContentsMargins(10, 10, 10, 10)
        content.setSpacing(8)
        self.enabled_box = QCheckBox(body)
        self.enabled_box.setObjectName("tingbi_enabled")
        self.enabled_box.toggled.connect(lambda value: self.options.update(enabled=value))
        content.addWidget(self.enabled_box)

        def heading():
            row = QHBoxLayout()
            label = QLabel(body)
            label.setWordWrap(True)
            row.addWidget(label, 1)
            content.addLayout(row)
            return row, label

        row, self.delay_label = heading()
        self.delay = QSpinBox(body)
        self.delay.setObjectName("tingbi_hold_delay_ms")
        self.delay.setRange(MIN_DELAY, MAX_DELAY)
        self.delay.setSingleStep(25)
        self.delay.setKeyboardTracking(False)
        self.delay.setFocusPolicy(Qt.StrongFocus)
        self.delay.valueChanged.connect(lambda value: self.options.update(delay_ms=value))
        row.addWidget(self.delay)
        self.delay_label.setBuddy(self.delay)

        self.delay_slider = QSlider(Qt.Horizontal, body)
        self.delay_slider.setObjectName("tingbi_hold_slider")
        self.delay_slider.setRange(MIN_DELAY, MAX_DELAY)
        self.delay_slider.setSingleStep(25)
        self.delay_slider.setPageStep(100)
        self.delay_slider.valueChanged.connect(lambda value: self.options.update(delay_ms=value))
        content.addWidget(self.delay_slider)
        row, self.sense_label = heading()
        self.readout = QLabel(body)
        row.addWidget(self.readout)
        self.slider = QSlider(Qt.Horizontal, body)
        self.slider.setObjectName("tingbi_sensitivity")
        self.slider.setRange(0, 100)
        self.slider.valueChanged.connect(lambda value: self.options.update(sensitivity=value))
        self.sense_label.setBuddy(self.slider)
        content.addWidget(self.slider)
        extremes = QHBoxLayout()
        self.strict, self.lenient = QLabel(body), QLabel(body)
        extremes.addWidget(self.strict)
        extremes.addStretch()
        extremes.addWidget(self.lenient)
        content.addLayout(extremes)
        divider = QFrame(body)
        divider.setFrameShape(QFrame.HLine)
        content.addWidget(divider)
        self.shape_label = QLabel(body)
        self.shape_label.setWordWrap(True)
        content.addWidget(self.shape_label)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(7)
        self.checks = {}
        for key in FAMILIES:
            box = QCheckBox(body)
            box.setObjectName("tingbi_shape_" + key)
            box.toggled.connect(self._save_shapes)
            self.checks[key] = box
        content.addLayout(self.grid)
        self.hint = QLabel(body)
        self.hint.setWordWrap(True)
        content.addWidget(self.hint)
        content.addStretch()
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setWidget(body)
        self.setWidget(self.scroll_area)
        self._columns = 0
        self.scroll_area.viewport().installEventFilter(self)
        self._translate()
        self.options.changed.connect(self._sync)
        self._sync()

    def _save_shapes(self):
        self.options.update(shapes=[k for k, w in self.checks.items() if w.isChecked()])

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and hasattr(self, "_columns"):
            self._layout_shapes()
        return super().eventFilter(obj, event)

    def _layout_shapes(self):
        # Long translations and narrow docks get a single column. The last
        # option spans both columns so its label never squeezes the first four.
        boxes = list(self.checks.values())
        required = sum(max(b.sizeHint().width() for b in boxes[i:-1:2]) for i in (0, 1))
        columns = 2 if self.scroll_area.viewport().width() >= required + 32 else 1
        if self._columns == columns:
            return
        self._columns = columns
        while self.grid.count():
            self.grid.takeAt(0)
        for i, box in enumerate(boxes):
            span = columns if i == len(boxes) - 1 else 1
            self.grid.addWidget(box, i // columns, i % columns, 1, span)

    def _translate(self):
        self.setWindowTitle(tr("停笔成型"))
        self.enabled_box.setText(tr("启用停笔成型"))
        self.delay_label.setText(tr("停笔识别时间"))
        self.delay.setSuffix(" " + tr("毫秒"))
        for widget in (self.delay, self.delay_slider):
            widget.setAccessibleName(tr("停笔识别时间"))
            widget.setToolTip(tr("笔尖按住不动多久后识别形状"))
        self.sense_label.setText(tr("灵敏度"))
        self.slider.setAccessibleName(tr("灵敏度"))
        self.slider.setToolTip(tr("仅调节形状容差，不改变停笔时间。"))
        self.strict.setText(tr("严谨"))
        self.lenient.setText(tr("宽松"))
        self.shape_label.setText(tr("识别形状"))
        for key, box in self.checks.items():
            box.setText(tr(FAMILIES[key]))
        self._layout_shapes()

    def _sync(self):
        options = self.options
        for key, box in self.checks.items():
            with QSignalBlocker(box):
                box.setChecked(key in options.shapes)
        with QSignalBlocker(self.enabled_box):
            self.enabled_box.setChecked(options.enabled)
        for widget, value in ((self.delay, options.delay_ms), (self.delay_slider, options.delay_ms),
                              (self.slider, options.sensitivity)):
            with QSignalBlocker(widget):
                widget.setValue(value)
        self.readout.setText(str(options.sensitivity))
        if not options.enabled:
            hint = tr("识别已关闭，形状选择已保留。")
        elif not options.shapes:
            hint = tr("请至少勾选一种形状。")
        else:
            hint = "\n".join((
                tr("停笔后拖动调整，抬笔后编辑节点。"),
                tr("双击圆或椭圆圆心切换固定点"),
                tr("Tab 切换 · Esc 取消"),
            ))
        self.hint.setText(hint)

    def canvasChanged(self, canvas):
        pass


class RoundedSurface(QWidget):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(self.palette().color(QPalette.Mid), 1))
        painter.setBrush(self.palette().brush(QPalette.Window))
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7
        )


class CandidateButton(QPushButton):
    def paintEvent(self, event):
        if not self.isChecked():
            return super().paintEvent(event)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self.palette().brush(QPalette.Active, QPalette.Highlight))
        painter.drawRoundedRect(QRectF(self.rect()), 3, 3)
        option.palette.setBrush(
            QPalette.ButtonText,
            self.palette().brush(QPalette.Active, QPalette.HighlightedText),
        )
        self.style().drawControl(QStyle.CE_PushButtonLabel, option, painter, self)


class CandidateBar(RoundedSurface):
    def __init__(self, canvas, candidates, selected, choose, finish):
        super().__init__(canvas.window())
        self.setObjectName("tingbi_candidates")
        self.canvas = canvas
        self.buttons = {}
        self.setFocusPolicy(Qt.NoFocus)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 5, 6, 5)
        layout.setSpacing(3)
        self.choices = QGridLayout()
        self.choices.setContentsMargins(0, 0, 0, 0)
        self.choices.setSpacing(3)
        layout.addLayout(self.choices)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, form in enumerate(candidates):
            label = tr(form.label)
            button = CandidateButton(label, self)
            button.setCheckable(True)
            button.setFocusPolicy(Qt.NoFocus)
            button.setAccessibleName(tr("选择{}").format(label))
            button.setMinimumHeight(28)
            button.setMinimumWidth(
                max(44, button.fontMetrics().horizontalAdvance(label) + 20)
            )
            button.clicked.connect(lambda checked=False, index=i: choose(index))
            self.group.addButton(button, i)
            self.buttons[i] = button
        close = QToolButton(self)
        self.close_button = close
        close.setIcon(self.style().standardIcon(QStyle.SP_TitleBarCloseButton))
        close.setToolTip(tr("结束形状编辑"))
        close.setAccessibleName(tr("结束形状编辑"))
        close.setFocusPolicy(Qt.NoFocus)
        close.setAutoRaise(True)
        close.clicked.connect(finish)
        layout.addWidget(close, 0, Qt.AlignTop)
        self.select(selected)
        self.adjustSize()
        self.position()
        self.show()
        self.raise_()

    def tablet_button(self, global_point):
        for button in list(self.buttons.values()) + [self.close_button]:
            if (button.isVisible() and button.isEnabled() and
                    button.rect().contains(button.mapFromGlobal(global_point.toPoint()))):
                return button
        return None

    def select(self, index):
        self.group.setExclusive(False)
        for key, button in self.buttons.items():
            button.setChecked(key == index)
        self.group.setExclusive(True)

    def position(self):
        canvas = self.canvas
        # Wrap native buttons instead of shrinking text or overflowing the canvas.
        while self.choices.count():
            self.choices.takeAt(0)
        width = max(80, canvas.width() - 72)
        row = column = used = 0
        for button in self.buttons.values():
            needed = button.sizeHint().width() + 3
            if column and used + needed > width:
                row += 1
                column = used = 0
            self.choices.addWidget(button, row, column)
            button.show()
            column += 1
            used += needed
        self.choices.invalidate()
        self.layout().invalidate()
        self.layout().activate()
        self.adjustSize()
        offset = self.parentWidget().mapFromGlobal(canvas.mapToGlobal(QPoint()))
        self.move(
            offset.x() + max(0, (canvas.width() - self.width()) // 2), offset.y() + 12
        )
        self.raise_()


class Preview(QWidget):
    def __init__(self, canvas):
        super().__init__(canvas.window())
        self.canvas = canvas
        self.form = None
        self.pending_form = None
        self.cursor_point = None
        self.pending_cursor = None
        self.profile = None
        self.background = None
        self.cached = None
        self.path = QPainterPath()
        self.active = False
        self.native = None
        self.rendering = False
        self.last_error = None
        self.frozen = False
        self.generation = 0
        self.retiring = False
        self.frame_count = 0
        self.last_build_ms = 0.0
        self.frame_timer = QTimer(self)
        self.frame_timer.setSingleShot(True)
        self.frame_timer.setTimerType(Qt.PreciseTimer)
        self.frame_timer.timeout.connect(self.render_frame)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.NoFocus)

    def position(self):
        offset = self.parentWidget().mapFromGlobal(self.canvas.mapToGlobal(QPoint()))
        geometry = (offset.x(), offset.y(), self.canvas.width(), self.canvas.height())
        if self.geometry().getRect() != geometry:
            self.setGeometry(*geometry)

    def begin_outline(self):
        self.cancel()
        self.profile = None
        self.frozen = False
        self.active = True
        self.position()

    def begin(self, form, profile, anchor=None):
        self.generation += 1
        self.retiring = False
        self.frame_timer.stop()
        self.position()
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.background = canvas_image(self.canvas)
        self.frozen = True
        self.show()
        self.raise_()
        self.repaint()
        # Cache preparation pumps Qt while creating/undoing its scratch layer.
        # Held input can queue another flush; do not reenter or retire this UI.
        self.rendering = True
        try:
            try:
                self.native = RasterFrames(self.canvas,form,profile,anchor,self.cached)
                self.cached = self.native.cache
            except CacheUnavailable:
                self.cached = None
                self.native = NativeFrames(self.canvas,form,profile,anchor)
        finally:
            self.rendering = False
        self.profile = profile
        self.form = None
        self.path = QPainterPath()
        self.last_error = None
        self.frozen = False
        self.active = True
        self.display(form)
        self.render_frame()
        if self.last_error:
            raise RuntimeError(self.last_error)
        self.update()

    def finish(self, form):
        self.display(form)
        self.render_frame()
        if self.native:
            self.rendering = True
            try:
                result=self.native.finish(form)
            finally:
                self.rendering = False
            if result.ok:
                self.background=self.native.image
                self.form=form
                self.update()
            return result
        return None

    def rollback(self):
        if self.native:
            return self.native.rollback()
        return None

    def display(self, form, pointer=None):
        self.pending_form = form
        self.pending_cursor = pointer
        if not self.isVisible():
            self.position()
            self.show()
            self.raise_()
        if not self.frame_timer.isActive():
            self.frame_timer.start(16)

    def render_frame(self):
        self.frame_timer.stop()
        if self.rendering:
            return
        form = self.pending_form
        if (
            form is None
            or self.frozen
            or (form == self.form and self.cursor_point == self.pending_cursor)
        ):
            return
        began = time.perf_counter()
        if self.native is not None:
            self.rendering = True
            try:
                self.background = self.native.render(form)
                self.form = form
                self.cursor_point = self.pending_cursor
                self.last_error = None
                self.frame_count += 1
                self.last_build_ms = (time.perf_counter()-began)*1000
                self.update()
            except RuntimeError as error:
                self.last_error = str(error)
            finally:
                self.rendering = False
            if self.pending_form != form and not self.retiring:
                self.frame_timer.start(16)
            return
        previous = self.path.boundingRect()
        if self.cursor_point:
            previous = previous.united(
                QRectF(self.cursor_point[0] - 5, self.cursor_point[1] - 5, 10, 10)
            )
        if self.form is not None:
            dx, dy = (
                form.center[0] - self.form.center[0],
                form.center[1] - self.form.center[1],
            )
            translation = self.form.moved(dx, dy) == form
        else:
            translation = False
        if form == self.form:
            pass
        elif translation:
            self.path.translate(dx, dy)
        elif self.profile is not None:
            self.path = stroke_path(form, self.profile, self.brush_width, self.scale)
        else:
            self.path = painter_path(form)
        self.form = form
        self.cursor_point = self.pending_cursor
        self.frame_count += 1
        self.last_build_ms = (time.perf_counter() - began) * 1000
        dirty = previous.united(self.path.boundingRect()).adjusted(-4, -4, 4, 4)
        if self.cursor_point:
            dirty = dirty.united(
                QRectF(self.cursor_point[0] - 5, self.cursor_point[1] - 5, 10, 10)
            )
        self.update(dirty.toAlignedRect())

    def retire(self, delete=False):
        self.render_frame()
        self.retiring = True
        self.delete_on_retire = delete
        self.canvas.installEventFilter(self)
        self.canvas.update()
        generation = self.generation
        QTimer.singleShot(80, lambda: self._retired(generation))

    def eventFilter(self, watched, event):
        if watched is self.canvas and self.retiring and event.type() == QEvent.Paint:
            generation = self.generation
            QTimer.singleShot(16, lambda: self._retired(generation))
        return False

    def _retired(self, generation):
        from PyQt5 import sip
        if not sip.isdeleted(self) and generation == self.generation and self.retiring:
            delete = self.delete_on_retire
            self.cancel(preserve_cache=not delete)
            if delete:
                self.deleteLater()

    def cancel(self, preserve_cache=False):
        self.generation += 1
        self.retiring = False
        self.active = False
        self.frame_timer.stop()
        self.hide()
        self.background = None
        if not preserve_cache:
            self.cached = None
        self.pending_form = None
        self.cursor_point = None
        self.pending_cursor = None
        self.form = None
        self.native = None
        self.path = QPainterPath()
        try:
            self.canvas.removeEventFilter(self)
        except RuntimeError:
            pass

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self.background is not None:
            painter.drawImage(QRectF(self.rect()), self.background)
        if self.frozen or self.form is None:
            return
        if self.native is not None:
            return
        if self.profile is not None:
            painter.setPen(Qt.NoPen)
            painter.setBrush(self.color)
            painter.drawPath(self.path)
            if self.cursor_point:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(self.palette().color(QPalette.Text), 1))
                painter.drawEllipse(QPointF(*self.cursor_point), 3, 3)
            return
        painter.setPen(QPen(self.palette().color(QPalette.Base), 3, Qt.SolidLine))
        painter.drawPath(self.path)
        painter.setPen(QPen(self.palette().color(QPalette.Highlight), 1.5, Qt.DashLine))
        painter.drawPath(self.path)


class Grip(QWidget):
    def __init__(self, canvas, key, point, drag, release, toggle_anchor=None):
        super().__init__(canvas.window())
        self.canvas = canvas
        self.key = key
        self.drag = drag
        self.release = release
        self.toggle_anchor = toggle_anchor
        self.center_anchor = False
        self.down = False
        self.moved = False
        self.tablet_down = False
        self.last_tap = None
        self.ignore_mouse_until = 0.0
        self.resize(18, 18)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.SizeAllCursor)
        self.setAttribute(Qt.WA_TabletTracking,True)
        self.setToolTip(tr("移动形状" if key == "center" else "调整形状"))
        self.move_to(point)
        self.raise_()

    def move_to(self, point):
        self.point = point
        pos = self.parentWidget().mapFromGlobal(
            self.canvas.mapToGlobal(QPoint(round(point[0]), round(point[1])))
        )
        self.move(pos.x() - 9, pos.y() - 9)
        self.setVisible(
            self.down
            or self.canvas.rect()
            .adjusted(9, 9, -9, -9)
            .contains(QPoint(round(point[0]), round(point[1])))
        )

    def _point(self, event):
        global_pos = (
            event.globalPosF()
            if hasattr(event, "globalPosF")
            else QPointF(event.globalPos())
        )
        origin = self.canvas.mapToGlobal(QPoint())
        return global_pos.x() - origin.x(), global_pos.y() - origin.y()

    def set_center_anchor(self, enabled):
        self.center_anchor = enabled
        if self.toggle_anchor:
            self.setToolTip(
                tr("圆心基准已启用") + " · " + tr("双击取消，拖动移动形状")
                if enabled
                else tr("拖动移动形状，双击以圆心为缩放基准")
            )
            self.setAccessibleName(tr("圆心基准已启用" if enabled else "对侧顶点基准"))
        self.update()

    def _press(self, event):
        self.down = True
        self.moved = False
        self.press_point = self._point(event)
        self.grab_point = self.point
        self.last_target = self.point

    def _target(self, event):
        x, y = self._point(event)
        return (
            self.grab_point[0] + x - self.press_point[0],
            self.grab_point[1] + y - self.press_point[1],
        )

    def _move(self, event):
        point = self._point(event)
        dx, dy = point[0] - self.press_point[0], point[1] - self.press_point[1]
        if not self.moved and dx * dx + dy * dy < QApplication.startDragDistance() ** 2:
            return
        self.moved = True
        self.last_tap = None
        self.last_target = self._target(event)
        self.drag(self.key, self.last_target)

    def _release(self, event):
        if not self.moved and not self.tablet_down:
            self._move(event)
        self.down = False
        if self.moved:
            self.release(
                self.key, self.last_target if self.tablet_down else self._target(event)
            )
        elif self.tablet_down and self.toggle_anchor:
            # Accepted tablet events do not produce Qt mouse double-clicks.
            # Detect two stationary pen taps using the system interval/distance.
            now, point = time.monotonic(), self._point(event)
            previous, self.last_tap = self.last_tap, (now, point)
            if previous is not None:
                elapsed, before = now - previous[0], previous[1]
                distance2 = (point[0] - before[0]) ** 2 + (point[1] - before[1]) ** 2
                if (
                    elapsed <= QApplication.doubleClickInterval() / 1000
                    and distance2 <= QApplication.startDragDistance() ** 2
                ):
                    self.last_tap = None
                    self.toggle_anchor()

    def _synthetic_mouse(self, event):
        return self.tablet_down or (
            time.monotonic() < self.ignore_mouse_until
            and event.source() != Qt.MouseEventNotSynthesized
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if not self._synthetic_mouse(event):
                self.last_tap = None
                self._press(event)
            event.accept()

    def mouseMoveEvent(self, event):
        if self.down:
            if not self._synthetic_mouse(event):
                self._move(event)
            event.accept()

    def mouseReleaseEvent(self, event):
        if self.down and event.button() == Qt.LeftButton:
            if not self._synthetic_mouse(event):
                self._release(event)
            event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and not self._synthetic_mouse(event):
            self.down = False
            self.last_tap = None
            if self.toggle_anchor:
                self.toggle_anchor()
            else:
                self._press(event)
            event.accept()

    def tabletEvent(self, event):
        if event.type() == QEvent.TabletPress:
            self.tablet_down = True
            self._press(event)
        elif event.type() == QEvent.TabletMove and self.down and self.tablet_down:
            self._move(event)
        elif event.type() == QEvent.TabletRelease and self.down and self.tablet_down:
            self._release(event)
            self.tablet_down = False
        self.ignore_mouse_until = (
            time.monotonic() + QApplication.doubleClickInterval() / 1000
        )
        event.accept()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(self.palette().color(QPalette.Text), 1))
        painter.setBrush(
            self.palette().brush(
                QPalette.Highlight
                if self.key != "center" or self.center_anchor
                else QPalette.Base
            )
        )
        painter.drawRoundedRect(QRectF(3, 3, 12, 12), 3, 3)
        if self.key == "center":
            painter.setPen(
                QPen(
                    self.palette().color(
                        QPalette.HighlightedText
                        if self.center_anchor
                        else QPalette.Highlight
                    ),
                    2,
                )
            )
            painter.drawLine(7, 9, 11, 9)
            painter.drawLine(9, 7, 9, 11)
            if self.center_anchor:
                painter.setPen(QPen(self.palette().color(QPalette.Text), 1))
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(QRectF(0.5, 0.5, 17, 17))


class EditSession:
    def __init__(self, owner, canvas, form, candidates):
        self.owner = owner
        self.canvas = canvas
        self.form = form
        self.candidates = candidates
        self.closed = False
        self.busy = False
        self.center_anchor = False
        self.dragging = False
        self.drag_form = None
        self.grips = []
        self.preview = Preview(canvas)
        previous = getattr(owner, "preview", None)
        if previous is not None:
            self.preview.cached = previous.cached
        self.bar = CandidateBar(canvas, candidates, 0, self.choose, owner.finish_edit)
        self._grips()
        router().attach(self)

    def _grips(self):
        positions = handles(self.form)
        if [g.key for g in self.grips] == [key for key, point in positions]:
            for grip, (_, point) in zip(self.grips, positions):
                grip.move_to(point)
            return
        for grip in self.grips:
            grip.hide()
            grip.deleteLater()
        self.grips = [
            Grip(
                self.canvas,
                k,
                p,
                self.drag,
                self.release,
                (
                    self.toggle_center_anchor
                    if k == "center" and self.form.kind == "ellipse"
                    else None
                ),
            )
            for k, p in handles(self.form)
        ]
        for grip in self.grips:
            grip.set_center_anchor(
                self.center_anchor and grip.toggle_anchor is not None
            )

    def toggle_center_anchor(self):
        if self.busy or self.closed or self.form.kind != "ellipse":
            return
        self.center_anchor = not self.center_anchor
        for grip in self.grips:
            if grip.key == "center":
                grip.set_center_anchor(self.center_anchor)

    def choose(self, index):
        if self.busy or self.closed:
            return
        QTimer.singleShot(0, lambda: self.apply(self.candidates[index], index))

    def drag(self, key, point):
        if not self.busy and not self.closed:
            if not self.dragging:
                anchor = self.owner.anchor
                try:
                    self.preview.begin_outline()
                except Exception:
                    self.owner.finish_edit()
                    return
                self.dragging = True
                for grip in self.grips:
                    grip.raise_()
                self.bar.raise_()
            self.drag_form = adjust(self.form, key, point, self.center_anchor)
            self.preview.display(self.drag_form)
            for grip, (_, position) in zip(self.grips, handles(self.drag_form)):
                grip.move_to(position)

    def release(self, key, point):
        if not self.busy and not self.closed:
            form = adjust(self.form, key, point, self.center_anchor)
            self.preview.display(form)
            QTimer.singleShot(0, lambda: self.apply(form, None))

    def apply(self, form, index):
        if self.closed or self.busy:
            return
        if self.preview.rendering:
            QTimer.singleShot(16,lambda:self.apply(form,index))
            return
        self.busy = True
        try:
            if self.preview.active and self.preview.native is not None:
                result=self.preview.finish(form)
                accepted=result is not None and result.ok
                if accepted:self.owner.anchor=result.anchor
            else:
                accepted=self.owner.revise(form,self.canvas)
            if accepted:
                self.form = form
                self.bar.select(index)
                self._grips()
                self.dragging = False
                self.drag_form = None
                if self.preview.active:
                    self.preview.retire()
            else:
                self.owner.finish_edit()
        finally:
            self.busy = False

    def reposition(self):
        if not self.closed:
            self.bar.position()
            for grip, (_, point) in zip(
                self.grips, handles(self.drag_form or self.form)
            ):
                grip.move_to(point)

    def close(self):
        if self.closed:
            return
        self.closed = True
        router().detach(self)
        self.preview.cancel()
        for widget in [self.bar, self.preview] + self.grips:
            try:
                widget.hide()
                widget.deleteLater()
            except RuntimeError:
                pass
        self.grips = []

    def cancel_drag(self):
        if self.closed:return
        if self.preview.rendering:
            QTimer.singleShot(16,self.cancel_drag)
            return
        if self.preview.active and self.preview.native is not None:
            result=self.preview.rollback()
            if result and result.ok:self.owner.anchor=result.anchor
        self.owner.finish_edit()
