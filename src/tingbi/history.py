"""Logical stroke groups over Krita's real history model, never guessed counts.

KisUndoModel's native slot is Krita's own stack.setIndex API path.
Thumbnail cache keys identify commands even if an undo limit shifts row numbers.
Only explicit Undo/Redo actions complete groups; ordinary painting is untouched.
"""

from dataclasses import dataclass
from krita import Krita
from PyQt5.QtCore import Q_ARG, QModelIndex, QMetaObject, Qt, QTimer
from PyQt5.QtWidgets import QAbstractItemView


class History:
    def __init__(self, document):
        self.document = document
        window = Krita.instance().activeWindow()
        self.view = next(
            (
                v
                for v in window.qwindow().findChildren(QAbstractItemView)
                if v.model() is not None
                and v.model().metaObject().className() == "KisUndoModel"
            ),
            None,
        )
        if self.view is None or self.view.model().rowCount() < 1:
            raise RuntimeError("无法读取 Krita 原生撤销历史")

    def cursor(self):
        return self.view.selectionModel().currentIndex().row()

    def token(self, row):
        if row == 0:
            return 0
        model = self.view.model()
        value = model.data(model.index(row, 0), Qt.DecorationRole)
        return value.cacheKey() if hasattr(value, "cacheKey") else None

    def find(self, token):
        if token == 0:
            return 0
        return next(
            (
                row
                for row in range(self.view.model().rowCount() - 1, 0, -1)
                if self.token(row) == token
            ),
            None,
        )

    def goto(self, row):
        from .render import settle

        if Krita.instance().activeDocument() != self.document:
            raise RuntimeError("撤销目标画布已切换")
        self.document.waitForDone()
        settle(10)
        if row < 0 or row >= self.view.model().rowCount():
            raise RuntimeError("撤销历史已变化")
        # Invoke the model's native slot directly. Changing its selection model
        # from Python re-enters currentChanged while setIndex resets the model;
        # Qt 5 can then dereference an invalid QModelIndex in QListView.
        model = self.view.model()
        QMetaObject.invokeMethod(
            model,
            "setStackCurrentIndex",
            Qt.DirectConnection,
            Q_ARG(QModelIndex, model.index(row, 0)),
        )
        self.document.waitForDone()
        settle(30)
        if self.cursor() != row:
            raise RuntimeError("Krita 未能切换到指定撤销位置")


@dataclass
class Group:
    document: object
    length: int
    start_token: int
    end_token: int

    def locate(self, history):
        model = history.view.model()
        for end in range(model.rowCount() - 1, self.length - 1, -1):
            if history.token(end) == self.end_token:
                start = end - self.length
                if history.token(start) == self.start_token:
                    return start, end
        return None


class StrokeGroups:
    def __init__(self):
        self.busy = False
        self.groups = []
        self.actions = []

    def attach(self):
        for name, direction in [("edit_undo", -1), ("edit_redo", 1)]:
            action = Krita.instance().action(name)
            if action is not None and action not in self.actions:
                action.triggered.connect(
                    lambda checked=False, d=direction: self._requested(d)
                )
                self.actions.append(action)

    def register(self, history, start, end):
        if end <= start:
            raise RuntimeError("原生绘图没有产生可撤销笔画")
        group = Group(
            history.document, end - start, history.token(start), history.token(end)
        )
        if group.end_token is None or group.start_token is None:
            raise RuntimeError("原生撤销历史缺少命令标识")
        # Old groups on a discarded redo branch are removed by token validation.
        self.groups = [
            g
            for g in self.groups
            if g.document != history.document or g.locate(history)
        ]
        if group.length > 1:
            self.groups.append(group)
        self.groups[:] = self.groups[-1024:]
        return group

    def _requested(self, direction):
        if self.busy:
            return
        document = Krita.instance().activeDocument()
        QTimer.singleShot(0, lambda: self._complete(direction, document))
        # Some builds finish native undo through a postponed image-lock job.
        # A second, idempotent completion observes the actual finished cursor.
        QTimer.singleShot(60, lambda: self._complete(direction, document))

    def _complete(self, direction, document):
        if (
            self.busy
            or document is None
            or Krita.instance().activeDocument() != document
        ):
            return
        try:
            history = History(document)
            document.waitForDone()
            current = history.cursor()
            for group in reversed(self.groups):
                if group.document != document:
                    continue
                span = group.locate(history)
                if span and span[0] < current < span[1]:
                    self.busy = True
                    try:
                        history.goto(span[0] if direction < 0 else span[1])
                    finally:
                        self.busy = False
                    break
        except (RuntimeError, AttributeError):
            # Changed/closed history is never traversed using stale row numbers.
            return


groups = StrokeGroups()
