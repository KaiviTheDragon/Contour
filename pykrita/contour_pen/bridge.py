import json, os, time
from pathlib import Path
from PyQt5.QtCore import QObject, QEvent, Qt, QTimer
from PyQt5.QtGui import QTabletEvent
from PyQt5.QtWidgets import QApplication, QWidget
from .bosto import Pressure
from .response import resolve, pressure, blend, NEUTRAL

ROOT=Path(r'C:\Zeraviel\projects\Contour') if __package__=='contour_pen' else Path(__file__).parent
CONFIG=ROOT/'contour.json'
STATUS=ROOT/'krita-status.json'
PRESS,MOVE,UP=QEvent.TabletPress,QEvent.TabletMove,QEvent.TabletRelease

class Bridge(QObject):
    def __init__(self,app):
        super().__init__(app)
        self.busy=False
        self.hid=Pressure()
        self.mouseCanvas=None
        self.tabletSeen=0
        self.mouseSeen=0
        self.source=''
        self.classes=set()
        self.poller=QTimer(self)
        self.poller.setInterval(7)
        self.poller.setTimerType(Qt.PreciseTimer)
        self.poller.timeout.connect(self.hid.poll)
        if __package__=='contour_pen':self.poller.start()
        self.s=None
        self.profile=''
        self.stroke=None
        self.count=0
        self.raw=self.output=0
        self.error=''
        self.stamp=None
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.tick)
        if __package__=='contour_pen':
            self.tick()
            self.timer.start(500)
        app.installEventFilter(self)

    def tick(self):
        try:
            stamp=CONFIG.stat().st_mtime_ns
            if self.stamp!=stamp:
                cfg=json.loads(CONFIG.read_text('utf-8-sig'))
                self.profile,params=resolve(cfg)
                self.s=params if cfg.get('kritaPen',True) else None
                self.stamp=stamp
                self.error=''
        except (OSError,KeyError,ValueError,TypeError,AttributeError):
            self.s=None
            self.stamp=None
            self.error='config'
        now=time.time()
        if now-getattr(self,'last_write',0)<1 and self.count==getattr(self,'last_count',0):return
        status=dict(pid=os.getpid(),time=now,enabled=self.s is not None,profile=self.profile,
                    count=self.count,hid=self.hid.available,source=self.source,
                    tablet=self.tabletSeen,mouse=self.mouseSeen,targets=sorted(self.classes),raw=self.raw,output=self.output,error=self.error)
        try:
            tmp=STATUS.with_suffix('.'+str(os.getpid())+'.tmp')
            tmp.write_text(json.dumps(status,ensure_ascii=False),encoding='utf8')
            tmp.replace(STATUS)
            self.last_write=now
            self.last_count=self.count
        except OSError:pass

    def eventFilter(self,obj,event):
        if self.busy:return False
        kind=event.type()
        mouse=kind in (QEvent.MouseButtonPress,QEvent.MouseButtonRelease,QEvent.MouseMove)
        if not mouse and kind not in (PRESS,MOVE,UP):return False
        try:
            if mouse and kind==QEvent.MouseMove and not self.mouseCanvas:return False
            name=obj.metaObject().className()
            if len(self.classes)<24 and ('Canvas' in name or not mouse):self.classes.add(name)
            if not isinstance(obj,QWidget):return False
            if not (name in ('KisOpenGLCanvas2','KisQPainterCanvas','KisCanvasWidget','KisOpenGLCanvas')
                    or obj.inherits('KisOpenGLCanvas2') or obj.inherits('KisQPainterCanvas')):return False
            if mouse:return self.mouse(obj,event)
            if not isinstance(event,QTabletEvent):return False
            self.tabletSeen+=1
            if self.mouseCanvas is obj:
                event.accept()
                return True
            if kind==PRESS:self.source='Qt'
            return self.process(obj,event)
        except Exception as exc:
            self.error=type(exc).__name__
            self.mouseCanvas=None
            self.stroke=None
            return False

    def mouse(self,obj,e):
        kind=e.type()
        if kind==QEvent.MouseButtonPress:
            if e.button()!=Qt.LeftButton:return False
            self.mouseSeen+=1
            if self.s is None or self.stroke or e.modifiers() & Qt.AltModifier:return False
            self.hid.poll()
            if not self.hid.recent():return False
            self.source='Bosto'
            self.mouseCanvas=obj
            mapped=PRESS
        elif self.mouseCanvas is not obj:return False
        elif kind==QEvent.MouseButtonRelease:
            if e.button()!=Qt.LeftButton:return False
            self.mouseCanvas=None
            mapped=UP
        else:
            if not e.buttons() & Qt.LeftButton:
                self.mouseCanvas=None
                self.stroke=None
                return False
            self.hid.poll()
            mapped=MOVE
        value=self.hid.v if mapped!=UP else 0.
        replacement=QTabletEvent(mapped,e.localPos(),e.screenPos(),QTabletEvent.Stylus,
            QTabletEvent.Pen,value,0,0,0.,0.,0,e.modifiers(),0x0ed17821,e.button(),e.buttons())
        replacement.setTimestamp(e.timestamp())
        if not self.process(obj,replacement):
            self.busy=True
            try:QApplication.sendEvent(obj,replacement)
            finally:self.busy=False
        e.accept()
        return True

    def process(self,obj,e):
        kind=e.type()
        if kind==PRESS:
            if e.button() not in (Qt.LeftButton,Qt.NoButton):return False
            self.stroke=None
            if self.s is None:return False
            self.stroke={'id':e.uniqueId(),'canvas':obj,'settings':self.s,'prev':None,'active':False}
        st=self.stroke
        if not st or obj is not st['canvas'] or e.uniqueId()!=st['id']:return False
        if kind==UP and e.button() not in (Qt.LeftButton,Qt.NoButton):return False
        if kind==MOVE and not e.buttons() & Qt.LeftButton and not e.pressure():return False
        s=st['settings']
        raw=e.pressure()
        value=pressure(raw,s)
        if kind==UP:self.stroke=None
        if kind!=UP:
            self.count+=1
            self.raw=raw
            self.output=value
        if s==NEUTRAL:return False
        # Suppress an entire light tap, or delay the press until it crosses the threshold.
        if not st['active'] and (kind==UP or (s['dead'] and value<=0)):
            e.accept()
            return True
        pos=e.posF()
        if kind!=UP:
            pos,value=blend(pos,value,st['prev'],s)
            st['prev']=(pos,value)
            self.output=value
        else:
            value=0.
            if st['prev'] and s['smooth']:pos=st['prev'][0]
        button=e.button()
        if not st['active']:
            kind=PRESS
            button=Qt.LeftButton
            st['active']=True
        adjusted=QTabletEvent(kind,pos,e.globalPosF()+(pos-e.posF()),e.deviceType(),
            e.pointerType(),value,e.xTilt(),e.yTilt(),e.tangentialPressure(),e.rotation(),
            e.z(),e.modifiers(),e.uniqueId(),button,e.buttons())
        adjusted.setTimestamp(e.timestamp())
        self.busy=True
        try:
            QApplication.sendEvent(obj,adjusted)
        finally:self.busy=False
        e.accept()
        return True

def install():
    return Bridge(QApplication.instance())


