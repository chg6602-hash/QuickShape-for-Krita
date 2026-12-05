"""Register Tingbi with Krita. Python source is loaded by Krita's plugin manager."""

from krita import DockWidgetFactory, DockWidgetFactoryBase, Extension, Krita
from PyQt5.QtCore import QTimer
from . import runtime
from .controller import Controller
from .preferences import Preferences
from .ui import ShapePanel


class TingbiExtension(Extension):
    def setup(self):
        runtime.owner = Controller(Preferences())
        events = Krita.instance().notifier()
        events.setActive(True)
        events.windowCreated.connect(runtime.owner.attach_window)
        events.viewClosed.connect(runtime.owner.invalidate)
        events.imageClosed.connect(runtime.owner.invalidate)
        events.applicationClosing.connect(runtime.owner.shutdown)
        QTimer.singleShot(0, runtime.owner.attach_window)

    def createActions(self, window):
        action = window.createAction(
            "tingbi_show_panel", "停笔成形：识别设置", "tools/scripts"
        )
        action.triggered.connect(lambda checked=False: self.show_panel(window))
        QTimer.singleShot(0, runtime.owner.attach_window)

    def show_panel(self, window):
        for panel in window.qwindow().findChildren(ShapePanel):
            panel.show()
            panel.raise_()


def register():
    app = Krita.instance()
    app.addExtension(TingbiExtension(app))
    app.addDockWidgetFactory(
        DockWidgetFactory("tingbi_panel", DockWidgetFactoryBase.DockRight, ShapePanel)
    )
