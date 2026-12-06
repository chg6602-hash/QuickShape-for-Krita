"""Capture a pen gesture independently of Qt's changing tablet-event receiver."""

import time
from PyQt5.QtCore import QObject,QEvent,QPoint,Qt,QCoreApplication
from PyQt5.QtGui import QTabletEvent
from PyQt5.QtWidgets import QApplication

TABLET={QEvent.TabletPress,QEvent.TabletMove,QEvent.TabletRelease}
MOUSE={QEvent.MouseButtonPress,QEvent.MouseMove,QEvent.MouseButtonRelease,QEvent.MouseButtonDblClick}
_router=None


class PenRouter(QObject):
    def __init__(self):
        super().__init__(QApplication.instance())
        self.editor=None
        self.grip=None
        self.button=None
        self.contact=False
        self.forwarding=False
        self.ignore_until=0.0
        self.last_point=None
        self.pending=[]
        QApplication.instance().installEventFilter(self)

    def detach(self,editor):
        if self.editor is editor:
            self.editor=None
            self.grip=None
            if self.button is not None:
                try:self.button.setDown(False)
                except RuntimeError:pass
            self.button=None

    def attach(self,editor):
        if self.editor is not editor and not self.contact:
            self.ignore_until=0
            self.last_point=None
        self.editor=editor

    def hit(self,event):
        if self.editor is None or self.editor.closed:return None
        point=event.globalPosF()
        found=[]
        for grip in self.editor.grips:
            try:
                if not grip.isVisible():continue
                center=grip.mapToGlobal(QPoint(9,9))
                d=(point.x()-center.x())**2+(point.y()-center.y())**2
                if d<=14**2:found.append((d,grip))
            except RuntimeError:continue
        return min(found,key=lambda item:item[0])[1] if found else None

    def hit_button(self,event):
        if self.editor is None or self.editor.closed:return None
        bar=getattr(self.editor,'bar',None)
        return bar.tablet_button(event.globalPosF()) if bar is not None else None

    def button_inside(self,event):
        button=self.button
        if button is None:return False
        try:
            return (button.isVisible() and button.isEnabled() and
                    button.rect().contains(button.mapFromGlobal(event.globalPos())))
        except RuntimeError:return False

    def eventFilter(self,watched,event):
        kind=event.type()
        if kind not in TABLET|MOUSE:return False
        if self.forwarding and self.contact:
            if kind in TABLET:
                copied=QTabletEvent(kind,event.posF(),event.globalPosF(),event.device(),event.pointerType(),
                    event.pressure(),event.xTilt(),event.yTilt(),event.tangentialPressure(),event.rotation(),
                    event.z(),event.modifiers(),event.uniqueId(),event.button(),event.buttons())
                copied.setTimestamp(event.timestamp())
                if len(self.pending)<64 or kind==QEvent.TabletRelease:self.pending.append(copied)
            return True
        if kind in MOUSE:
            if self.contact:return True
            if time.monotonic()<self.ignore_until and self.last_point is not None:
                point=event.globalPos()
                if (point.x()-self.last_point.x())**2+(point.y()-self.last_point.y())**2<=24**2:
                    return True
            return False
        if kind==QEvent.TabletPress and not self.contact:
            if event.button() not in (Qt.LeftButton,Qt.NoButton):return False
            # Candidate buttons need the same global hit testing as grips:
            # Krita may deliver their pen events to its canvas or main window.
            self.button=self.hit_button(event)
            self.grip=None if self.button is not None else self.hit(event)
            if self.grip is None and self.button is None:return False
            self.contact=True
        if not self.contact:return False
        self.forwarding=True
        try:
            clicked=None
            if self.button is not None:
                inside=self.button_inside(event)
                self.button.setDown(inside and kind!=QEvent.TabletRelease)
                if kind==QEvent.TabletRelease and inside:clicked=self.button
            if self.grip is not None:
                self.grip.tabletEvent(event)
            event.accept()
            if kind==QEvent.TabletRelease:
                self.last_point=event.globalPosF()
                self.ignore_until=time.monotonic()+.12
                self.contact=False
                self.grip=None
                self.button=None
            # Reset capture before callbacks can close/rebuild the editor.
            if clicked is not None:clicked.click()
            return True
        finally:
            self.forwarding=False
            pending,self.pending=self.pending,[]
            for copied in pending:QCoreApplication.postEvent(QApplication.instance(),copied)


def router():
    global _router
    if _router is None:_router=PenRouter()
    return _router
