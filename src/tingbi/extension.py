"""Register Tingbi with Krita. Python source is loaded by Krita's plugin manager."""

from krita import DockWidgetFactory, DockWidgetFactoryBase, Extension, Krita
from PyQt5.QtCore import QTimer
from . import runtime
from .i18n import tr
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
        label = tr("停笔成型：识别设置")
        action = window.createAction("tingbi_show_panel", label, "tools/scripts")
        # createActions receives a temporary LibKis Window wrapper. Keeping it
        # in a callback can outlive its C++ object after startup.
        action.triggered.connect(self.show_panel)
        action.setText(label)
        action.setToolTip(label)
        action.setStatusTip(label)
        # Krita may create actions for an existing window before setup().
        # In that case setup() schedules the initial attach itself.
        owner = runtime.owner
        if owner is not None:
            QTimer.singleShot(0, owner.attach_window)

    def show_panel(self, checked=False):
        window = Krita.instance().activeWindow()
        if window is None:
            return
        # The stable registered id also works when SIP exposes a native docker
        # wrapper rather than its Python ShapePanel subclass.
        for panel in window.dockers():
            if panel.objectName() == "tingbi_panel":
                panel.show()
                panel.raise_()
                return


def register():
    app = Krita.instance()
    app.addExtension(TingbiExtension(app))
    app.addDockWidgetFactory(
        DockWidgetFactory("tingbi_panel", DockWidgetFactoryBase.DockRight, ShapePanel)
    )
