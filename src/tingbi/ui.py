"""Krita docker + native Qt controls; custom surfaces use QPalette exclusively."""

from PyQt5.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QPainter, QPalette, QPen
from PyQt5.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSlider,
    QPushButton,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from krita import DockWidget
from . import runtime
from .model import FAMILIES
from .render import painter_path
from .editing import handles, adjust


class ShapePanel(DockWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("停笔成形")
        self.setObjectName("tingbi_panel")
        self.options = runtime.controller().preferences
        body = QWidget(self)
        content = QVBoxLayout(body)
        content.setContentsMargins(12, 12, 12, 12)
        content.setSpacing(12)
        content.addWidget(QLabel("识别形状"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(9)
        self.checks = {}
        for i, (key, label) in enumerate(FAMILIES.items()):
            box = QCheckBox(label, body)
            box.setObjectName("tingbi_shape_" + key)
            box.setChecked(key in self.options.shapes)
            box.toggled.connect(self._save_shapes)
            self.checks[key] = box
            grid.addWidget(box, i // 2, i % 2)
        content.addLayout(grid)
        divider = QFrame(body)
        divider.setFrameShape(QFrame.HLine)
        divider.setFrameShadow(QFrame.Sunken)
        content.addWidget(divider)
        heading = QHBoxLayout()
        heading.addWidget(QLabel("灵敏度"))
        heading.addStretch()
        self.readout = QLabel()
        self.readout.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        heading.addWidget(self.readout)
        content.addLayout(heading)
        self.slider = QSlider(Qt.Horizontal, body)
        self.slider.setObjectName("tingbi_sensitivity")
        self.slider.setRange(0, 100)
        self.slider.setValue(self.options.sensitivity)
        self.slider.setAccessibleName("识别灵敏度")
        self.slider.setToolTip(
            "较低：等待更久、形状要求更严格\n较高：更快成形、允许更不规则的笔画"
        )
        self.slider.valueChanged.connect(
            lambda value: self.options.update(sensitivity=value)
        )
        content.addWidget(self.slider)
        extremes = QHBoxLayout()
        extremes.addWidget(QLabel("严谨"))
        extremes.addStretch()
        extremes.addWidget(QLabel("宽松"))
        content.addLayout(extremes)
        self.hint = QLabel(
            "画完后保持笔尖停住，出现预览再抬笔。\nTab 切换形状 · Esc 取消\n取消所有勾选可暂停识别。",
            body,
        )
        self.hint.setWordWrap(True)
        content.addWidget(self.hint)
        content.addStretch()
        scroll = QScrollArea(self)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setWidget(scroll)
        self.options.changed.connect(self._sync)
        self._sync()

    def _save_shapes(self):
        self.options.update(shapes=[k for k, w in self.checks.items() if w.isChecked()])

    def _sync(self):
        for key, box in self.checks.items():
            box.blockSignals(True)
            box.setChecked(key in self.options.shapes)
            box.blockSignals(False)
        self.slider.blockSignals(True)
        self.slider.setValue(self.options.sensitivity)
        self.slider.blockSignals(False)
        self.readout.setText(str(self.options.sensitivity))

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
            button = QPushButton(form.label, self)
            button.setCheckable(True)
            button.setFocusPolicy(Qt.NoFocus)
            button.setAccessibleName("选择" + form.label)
            button.setMinimumHeight(28)
            button.setMinimumWidth(
                max(44, button.fontMetrics().horizontalAdvance(form.label) + 20)
            )
            button.clicked.connect(lambda checked=False, index=i: choose(index))
            self.group.addButton(button, i)
            self.buttons[i] = button
        close = QToolButton(self)
        close.setIcon(self.style().standardIcon(QStyle.SP_TitleBarCloseButton))
        close.setToolTip("结束形状编辑")
        close.setAccessibleName("结束形状编辑")
        close.setFocusPolicy(Qt.NoFocus)
        close.setAutoRaise(True)
        close.clicked.connect(finish)
        layout.addWidget(close, 0, Qt.AlignTop)
        self.select(selected)
        self.adjustSize()
        self.position()
        self.show()
        self.raise_()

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
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.NoFocus)

    def display(self, form):
        self.form = form
        offset = self.parentWidget().mapFromGlobal(self.canvas.mapToGlobal(QPoint()))
        self.setGeometry(
            offset.x(), offset.y(), self.canvas.width(), self.canvas.height()
        )
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, event):
        if self.form is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        path = painter_path(self.form)
        painter.setPen(QPen(self.palette().color(QPalette.Base), 3, Qt.SolidLine))
        painter.drawPath(path)
        painter.setPen(QPen(self.palette().color(QPalette.Highlight), 1.5, Qt.DashLine))
        painter.drawPath(path)


class Grip(QWidget):
    def __init__(self, canvas, key, point, drag, release):
        super().__init__(canvas.window())
        self.canvas = canvas
        self.key = key
        self.drag = drag
        self.release = release
        self.down = False
        self.resize(18, 18)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.SizeAllCursor)
        self.setToolTip("移动形状" if key == "center" else "调整形状")
        self.move_to(point)
        self.raise_()

    def move_to(self, point):
        pos = self.parentWidget().mapFromGlobal(
            self.canvas.mapToGlobal(QPoint(round(point[0]), round(point[1])))
        )
        self.move(pos.x() - 9, pos.y() - 9)
        self.setVisible(
            self.canvas.rect()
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

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.down = True
            event.accept()

    def mouseMoveEvent(self, event):
        if self.down:
            self.drag(self.key, self._point(event))
            event.accept()

    def mouseReleaseEvent(self, event):
        if self.down and event.button() == Qt.LeftButton:
            self.down = False
            self.release(self.key, self._point(event))
            event.accept()

    def tabletEvent(self, event):
        if event.type() == QEvent.TabletPress:
            self.down = True
        elif event.type() == QEvent.TabletMove and self.down:
            self.drag(self.key, self._point(event))
        elif event.type() == QEvent.TabletRelease and self.down:
            self.down = False
            self.release(self.key, self._point(event))
        event.accept()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(self.palette().color(QPalette.Text), 1))
        painter.setBrush(
            self.palette().brush(
                QPalette.Highlight if self.key != "center" else QPalette.Base
            )
        )
        painter.drawRoundedRect(QRectF(3, 3, 12, 12), 3, 3)
        if self.key == "center":
            painter.setPen(QPen(self.palette().color(QPalette.Highlight), 2))
            painter.drawLine(7, 9, 11, 9)
            painter.drawLine(9, 7, 9, 11)


class EditSession:
    def __init__(self, owner, canvas, form, candidates):
        self.owner = owner
        self.canvas = canvas
        self.form = form
        self.candidates = candidates
        self.closed = False
        self.busy = False
        self.grips = []
        self.preview = Preview(canvas)
        self.bar = CandidateBar(canvas, candidates, 0, self.choose, owner.finish_edit)
        self._grips()

    def _grips(self):
        for grip in self.grips:
            grip.hide()
            grip.deleteLater()
        self.grips = [
            Grip(self.canvas, k, p, self.drag, self.release)
            for k, p in handles(self.form)
        ]

    def choose(self, index):
        if self.busy or self.closed:
            return
        QTimer.singleShot(0, lambda: self.apply(self.candidates[index], index))

    def drag(self, key, point):
        if not self.busy and not self.closed:
            self.preview.display(adjust(self.form, key, point))

    def release(self, key, point):
        self.preview.hide()
        if not self.busy and not self.closed:
            form = adjust(self.form, key, point)
            QTimer.singleShot(0, lambda: self.apply(form, None))

    def apply(self, form, index):
        if self.closed or self.busy:
            return
        self.busy = True
        try:
            if self.owner.revise(form, self.canvas):
                self.form = form
                self.bar.select(index)
                self._grips()
            else:
                self.owner.finish_edit()
        finally:
            self.busy = False

    def reposition(self):
        if not self.closed:
            self.bar.position()
            for grip, (_, point) in zip(self.grips, handles(self.form)):
                grip.move_to(point)

    def close(self):
        if self.closed:
            return
        self.closed = True
        for widget in [self.bar, self.preview] + self.grips:
            try:
                widget.hide()
                widget.deleteLater()
            except RuntimeError:
                pass
        self.grips = []
