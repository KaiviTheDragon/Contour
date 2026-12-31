"""Exercise Krita's bundled Qt 5 with genuine QTabletEvent instances, without opening a drawing."""
from qt5env import QTabletEvent
from PyQt5.QtWidgets import QApplication, QWidget
from PyQt5.QtCore import QEvent, QPointF, Qt
from pathlib import Path
import json,tempfile
app=QApplication([])
from pykrita.contour_pen import instance as bridge
import importlib
lib=importlib.import_module("pykrita.contour_pen.bridge")
bridge.timer.stop()
class KisOpenGLCanvas2(QWidget):
    def __init__(self):
        super().__init__()
        self.samples=[]
    def tabletEvent(self,e):
        self.samples.append((e.type(),e.pressure(),e.posF().x(),e.timestamp()))
        e.accept()
class Other(QWidget):
    def __init__(self):
        super().__init__()
        self.samples=[]
    tabletEvent=KisOpenGLCanvas2.tabletEvent
canvas=KisOpenGLCanvas2()
def event(kind,p,x=0,target=canvas):
    e=QTabletEvent(kind,QPointF(x,5),QPointF(x+200,100),QTabletEvent.Stylus,QTabletEvent.Pen,p,2,3,0.,0.,0,Qt.NoModifier,100,
        Qt.NoButton if kind==QEvent.TabletMove else Qt.LeftButton,Qt.NoButton if kind==QEvent.TabletRelease else Qt.LeftButton)
    e.setTimestamp(125)
    QApplication.sendEvent(target,e)
P,M,R=QEvent.TabletPress,QEvent.TabletMove,QEvent.TabletRelease
with tempfile.TemporaryDirectory() as folder:
    lib.CONFIG=Path(folder)/'settings.json'
    lib.STATUS=Path(folder)/'status.json'
    config=dict(profiles={'krita.exe':dict(power=200,sens=50,filter=55,dead=0,smooth=55)},auto=True)
    def reload():
        lib.CONFIG.write_text(json.dumps(config))
        bridge.stamp=None
        bridge.tick()
        assert not bridge.error,bridge.error
    reload()
    event(P,.5)
    event(M,1,20)
    event(R,0,20)
    print(canvas.samples,bridge.error)
    assert canvas.samples==[(P,.25,0,125),(M,.625,10,125),(R,0,10,125)]
    canvas.samples.clear()
    config['profiles']['krita.exe'].update(dead=20,power=100,smooth=0,filter=0)
    reload()
    event(P,.05);event(M,.1);event(R,0)
    assert not canvas.samples
    event(P,.1);event(M,.6);event(M,.7);event(R,0)
    assert [x[0] for x in canvas.samples]==[P,M,R] and abs(canvas.samples[0][1]-.5)<1e-6
    other=Other()
    event(P,.1,target=other);event(R,0,target=other)
    assert other.samples[0][1]==.1
    from PyQt5.QtGui import QMouseEvent
    from unittest.mock import patch
    def mouse():
        for kind in (QEvent.MouseButtonPress,QEvent.MouseMove,QEvent.MouseButtonRelease):
            e=QMouseEvent(kind,QPointF(4,4),QPointF(9,9),Qt.NoButton if kind==QEvent.MouseMove else Qt.LeftButton,
                    Qt.NoButton if kind==QEvent.MouseButtonRelease else Qt.LeftButton,Qt.NoModifier)
            QApplication.sendEvent(canvas,e)
    canvas.samples.clear()
    with patch.object(bridge.hid,'poll'):
        mouse()
        assert not canvas.samples
        import time
        bridge.hid.last=time.monotonic()
        bridge.hid.v=.6
        mouse()
        assert [e[0] for e in canvas.samples]==[P,M,R],(canvas.samples,bridge.error)
        assert abs(canvas.samples[0][1]-.5)<1e-6
        print('PASS: mouse passthrough, Bosto pressure fallback')
    config['kritaPen']=False
    reload()
    event(P,.1);event(R,0)
    assert canvas.samples[-2][1]==.1
    print('PASS: dead zone, delayed press, pressure, filtering, position, release, widget isolation and bypass')

