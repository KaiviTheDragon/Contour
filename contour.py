from pen_response import pressure as normalized_pressure, blend
from editor_keys import EditorKeys, EDITORS, executable
import sys, os, json, struct, time, math, subprocess, copy, winreg
from pathlib import Path
from mapping import screens, project, adjust, fit
import hid, win32gui, win32process, win32api
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

BASE=Path(__file__).resolve().parent
CFG=BASE/'contour.json'
BOSTO=Path(r'C:\Program Files\BostoTabletDriver\BostoCfgTool.exe')
RUN=r'Software\Microsoft\Windows\CurrentVersion\Run'
ACC='#69e6ca'
INK='#e9eef6'
SUB='#9ba8ba'
DEFAULT=dict(power=100,sens=50,dead=0,smooth=0,brush=16,filter=0,flip=False,rotate=0,
             touch=True,multi=True,palm=True,color=0,area=100,keys=['[',']','=','Ctrl+-','H','Ctrl+S','Ctrl+Shift+Z','Ctrl+Z','E','Space','E'],
             actions=['Меньше','Больше','Больше','Меньше','Кисть','Сохранить','Повторить','Отменить','Ластик','Меню','Ластик'],
             quick=['Кисть','Ластик','Отменить','Повторить'])
ACTIONS=['Кисть','Ластик','Меньше','Больше','Отменить','Повторить','Сохранить','Очистить','Меню','Нет действия']
COLORS=[ACC,'#b3a2ff','#ff957d','#f3f6fa']
def read(path):
    try:return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError,ValueError):return {}
def pressure(p,s):
    return normalized_pressure(p/8192,s)
def decode(data):
    if len(data)==17 and bytes(data[:4])==b'\xee\x01\x0a\x01':
        return struct.unpack_from('<BHHH',bytes(data),4)
def startup(enabled=None):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN,0,winreg.KEY_READ|(winreg.KEY_SET_VALUE if enabled is not None else 0)) as reg:
        if enabled is True:
            cmd=subprocess.list2cmdline([str(Path(sys.executable).with_name('pythonw.exe')),str(BASE/'contour.py'),'--tray'])
            winreg.SetValueEx(reg,'ContourBosto',0,winreg.REG_SZ,cmd)
        if enabled is False:
            try:winreg.DeleteValue(reg,'ContourBosto')
            except FileNotFoundError:pass
        try:return bool(winreg.QueryValueEx(reg,'ContourBosto'))
        except FileNotFoundError:return False

STYLE="""
QWidget {color:#e6ebf2; font: 14px 'Segoe UI';}
QWidget#main,QDialog,QMessageBox,QMenu {background:#10141b;}
QFrame#side {background:#151a23;border-right:1px solid #252c37;}
QFrame#card {background:#1a202b;border:1px solid #292f3c;border-radius:17px;}
QPushButton,QComboBox,QKeySequenceEdit,QLineEdit {background:#252e3c;border:1px solid #343e4f;border-radius:9px;padding:8px 12px;}
QPushButton:hover,QComboBox:hover,QMenu::item:selected {background:#334254;}
QPushButton:pressed {background:#425468;}
QPushButton#primary {background:#69e6ca;color:#0c2521;font-weight:650;border:0;padding:10px 17px;}
QPushButton#primary:hover {background:#93f4dc;}
QPushButton#nav {border:0;background:transparent;text-align:left;color:#aeb9cb;padding:13px 16px;font-size:15px;}
QPushButton#nav:hover {background:#202735;}
QPushButton#nav:checked {background:#203b3c;color:#79ecd3;font-weight:600;}
QComboBox::drop-down {border:none;width:24px;}
QAbstractItemView {background:#242d3b;selection-background-color:#23534e;outline:none;}
QSlider::groove:horizontal {height:5px;border-radius:2px;background:#343f50;}
QSlider::sub-page:horizontal {background:#66dbc1;border-radius:2px;}
QSlider::handle:horizontal {background:#a2f8e3;border:3px solid #61d7bc;width:10px;margin:-6px 0;border-radius:8px;}
QSlider {min-height:21px;}
QCheckBox {spacing:10px;padding:6px 0;}
QCheckBox::indicator {width:18px;height:18px;border:1px solid #516074;border-radius:6px;background:#202937;}
QCheckBox::indicator:checked {border:4px solid #2f6059;background:#75efd3;width:12px;height:12px;}
QProgressBar {background:#343f50;border:0;border-radius:3px;}
QProgressBar::chunk {background:#69e6ca;border-radius:3px;}
QToolTip {color:white;background:#273444;padding:5px;}
QMenu::item {padding:9px 24px;}
QScrollArea {background:transparent;border:none;}
QScrollBar:vertical {background:transparent;width:7px;}
QScrollBar::handle:vertical {background:#374253;border-radius:3px;min-height:35px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
"""
def box(horizontal=False,gap=12,margin=0):
    b=QHBoxLayout() if horizontal else QVBoxLayout()
    b.setContentsMargins(*([margin]*4));b.setSpacing(gap)
    return b
def add(b,*items):
    for i in items:
        if isinstance(i,int):b.addStretch(i)
        elif isinstance(i,QLayout):b.addLayout(i)
        else:b.addWidget(i)
    return b
def row(*items):return add(box(True),*items)
def label(t,size=14,color=INK,weight=400,wrap=False):
    q=QLabel(t);q.setStyleSheet(f'color:{color};font-size:{size}px;font-weight:{weight};background:transparent')
    q.setWordWrap(wrap);return q
def note(t):return label(t,13,SUB,400,True)
def btn(t,fn,primary=False):
    b=QPushButton(t);b.clicked.connect(lambda:fn());b.setCursor(Qt.PointingHandCursor)
    if primary:b.setObjectName('primary')
    return b
def card(*items):
    f=QFrame();f.setObjectName('card');f.setLayout(add(box(False,12,20),*items));return f
def head(t):return label(t,17,INK,600)
class Dropdown(QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(SUB),1.6));p.translate(self.width()-17,self.height()//2)
        p.drawPolyline([QPoint(-4,-2),QPoint(0,2),QPoint(4,-2)])
def combo(values,index,fn):
    b=Dropdown();b.addItems(values);b.setCurrentIndex(index);b.currentIndexChanged.connect(fn);return b
def check(t,on,fn):
    b=QCheckBox(t);b.setChecked(on);b.toggled.connect(fn);return b
def icon(code,color=INK,size=22):
    pix=QPixmap(40,40);pix.fill(Qt.transparent)
    p=QPainter(pix);f=QFont('Segoe MDL2 Assets');f.setPixelSize(int(size*1.55));p.setFont(f)
    p.setPen(QColor(color));p.drawText(pix.rect(),Qt.AlignCenter,chr(code));p.end()
    return QIcon(pix)

class Curve(QWidget):
    def __init__(self,app):
        super().__init__();self.app=app;self.setFixedHeight(112)
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        r=self.rect().adjusted(4,5,-5,-5);w,h=r.width(),r.height()
        p.translate(4,5);p.setPen(QColor('#323b4b'))
        for i in range(5):
            p.drawLine(i*w//4,0,i*w//4,h);p.drawLine(0,i*h//4,w,i*h//4)
        p.setPen(QPen(QColor('#647287'),1,Qt.DashLine));p.drawLine(0,h,w,0)
        path=QPainterPath(QPointF(0,h))
        for i in range(101):path.lineTo(i*w/100,h*(1-pressure(i*81.92,self.app.s)))
        p.setPen(QPen(QColor(ACC),2.5));p.drawPath(path)
        g=QLinearGradient(0,0,0,h);g.setColorAt(0,QColor('#5069e6ca'));g.setColorAt(1,QColor('#0569e6ca'))
        path.lineTo(w,h);p.fillPath(path,g)
        p.setBrush(QColor(ACC));p.drawEllipse(QPointF(w*min(1,self.app.raw/8192),h*(1-pressure(self.app.raw,self.app.s))),3,3)

class Pad(QWidget):
    def __init__(self,app):
        super().__init__();self.app=app;self.setMinimumSize(305,260)
        self.setAttribute(Qt.WA_AcceptTouchEvents);self.setMouseTracking(True)
        self.cache=None;self.lines=[];self.redo=[];self.current=None;self.hover=None;self.erase=False;self.last=0
    def finish(self):
        self.current=None;self.hover=None;self.update()
    def point(self,pos,force,down):
        if not self.rect().contains(pos.toPoint()):self.finish();return
        self.hover=pos
        now=time.monotonic()
        if not down or not force:self.current=None
        else:
            s=self.app.s
            if self.current is None or now-self.last>.15:
                self.current=[None if self.erase else COLORS[s['color']],[]]
                self.lines.append(self.current);self.redo.clear()
            pts=self.current[1]
            if pts:pos,force=blend(pos,force,(pts[-1][0],pts[-1][2]),s)
            pts.append((pos,1+force*s['brush']*(2 if self.erase else 1),force))
            if self.cache is not None:
                painter=QPainter(self.cache);painter.setRenderHint(QPainter.Antialiasing)
                self.stroke(painter,self.current[0],pts,len(pts)-1)
                painter.end()
            self.last=now
        self.update()
    def stroke(self,p,color,pts,start=0):
        p.setCompositionMode(QPainter.CompositionMode_SourceOver if color else QPainter.CompositionMode_Clear)
        for i in range(start,len(pts)):
            pt,width,_=pts[i]
            p.setPen(QPen(QColor(color or 'black'),width,Qt.SolidLine,Qt.RoundCap))
            if i:p.drawLine(pts[i-1][0],pt)
            else:p.drawPoint(pt)
    def renderInk(self):
        if self.cache is not None and self.cache.size()==self.size():return self.cache
        img=QImage(self.size(),QImage.Format_ARGB32_Premultiplied);img.fill(Qt.transparent)
        p=QPainter(img);p.setRenderHint(QPainter.Antialiasing)
        for color,pts in self.lines:self.stroke(p,color,pts)
        p.end();self.cache=img;return img
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen);p.setBrush(QColor('#101620'));p.drawRoundedRect(self.rect(),12,12)
        p.setPen(QColor('#303b4c'))
        for x in range(14,self.width(),22):
            for y in range(14,self.height(),22):p.drawPoint(x,y)
        if not self.lines:
            p.setPen(QColor('#8394ac'));p.drawText(self.rect().adjusted(0,62,0,0),Qt.AlignCenter,'Сделайте пробный штрих')
            p.drawPixmap(self.width()//2-20,self.height()//2-34,icon(0xe76d,'#526779').pixmap(40,40))
        else:p.drawImage(0,0,self.renderInk())
        if self.hover is not None:
            p.setPen(QPen(QColor(INK),1));p.setBrush(Qt.NoBrush);p.drawEllipse(self.hover,5,5)
    def mouseMoveEvent(self,e):
        if time.monotonic()-self.app.near>.35 and e.source()==Qt.MouseEventNotSynthesized:
            self.point(e.position(),pressure(4096,self.app.s),bool(e.buttons()&Qt.LeftButton))
    mousePressEvent=mouseMoveEvent
    def mouseReleaseEvent(self,e):
        if time.monotonic()-self.app.near>.35:self.finish()
    def leaveEvent(self,e):self.finish()
    def event(self,e):
        if e.type() in (QEvent.TouchBegin,QEvent.TouchUpdate,QEvent.TouchEnd,QEvent.TouchCancel):
            s=self.app.s
            if (not s['touch'] or s['palm'] and time.monotonic()-self.app.near<.5
                or s['multi'] and len(e.points())<2):return True
            if e.type() in (QEvent.TouchEnd,QEvent.TouchCancel):self.finish()
            else:self.point(e.points()[0].position(),.5,True)
            return True
        return super().event(e)



class Calibration(QWidget):
    def __init__(self,app):
        super().__init__(app,Qt.Window|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.app=app;self.samples=[];self.down=True
        self.setScreen(app.qscreen());self.setGeometry(app.qscreen().geometry())
        self.showFullScreen();self.activateWindow()
        QTimer.singleShot(400,self.arm)
    def arm(self):self.down=False
    def target(self):
        n=len(self.samples)
        return (.9 if n in (1,2) else .1,.9 if n>=2 else .1)
    def paintEvent(self,e):
        p=QPainter(self);p.fillRect(self.rect(),QColor('#101620'));p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor(INK));p.setFont(QFont('Segoe UI',16))
        p.drawText(self.rect(),Qt.AlignCenter,f'Коснитесь центра мишени и поднимите перо\n\n{len(self.samples)+1} из 4     •     Esc для отмены')
        x,y=self.target();p.translate(round(x*self.width()),round(y*self.height()))
        p.setPen(QPen(QColor(ACC),2));p.drawEllipse(QPoint(),22,22);p.drawLine(-32,0,32,0);p.drawLine(0,-32,0,32)
    def point(self,raw,down):
        first=down and not self.down;self.down=down
        if not first:return
        x,y=self.target();w,h=self.app.screenData()[2:4]
        self.samples.append((raw,(round(x*w),round(y*h))))
        if len(self.samples)<4:self.update();return
        self.close()
        try:self.app.cal[self.app.calKey()]=fit(self.samples)
        except ValueError:QMessageBox.warning(self.app,'Калибровка','Точки не совпали. Повторите, касаясь центра мишени.')
        self.app.changed();self.app.calStatus()
    def keyPressEvent(self,e):
        if e.key()==Qt.Key_Escape:self.close()
    def closeEvent(self,e):self.app.overlay=None

class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('main');self.setWindowTitle('Contour 0.7  •  Bosto');self.setWindowIcon(icon(0xe76d,ACC))
        self.cfg={} if '--test' in sys.argv else read(CFG);self.cal=self.cfg.setdefault('calibration',read(BASE/'calibration.json'))
        # A running 0.4 instance may write the old mapping back on exit.
        if not self.cfg.get('penMapVersion'):
            profile=self.cfg.get('profiles',{}).get('Общий')
            if profile and (profile['keys'][8],profile['actions'][8])==('Space','Меню'):
                profile['keys'][8]='E'
                profile['actions'][8]='Ластик'
            self.cfg['penMapVersion']=1
        self.initial=copy.deepcopy(self.cfg)
        self.profiles=self.cfg.setdefault('profiles',{'Общий':copy.deepcopy(DEFAULT)})
        self.name=self.cfg.get('current','Общий')
        self.mon=screens()
        self.display=self.cfg.get('screen')
        if self.display not in self.mon:self.display=next((k for k,v in self.mon.items() if 'ROW0123' in v[4]),next(iter(self.mon)))
        self.dev=self.overlay=None;self.raw=0;self.near=0;self.index=7;self.nextTry=0
        self.saveTimer=QTimer(self);self.saveTimer.setSingleShot(True);self.saveTimer.timeout.connect(self.save)
        self.shell=box(True,0);self.setLayout(self.shell)
        self.resize(1130,790)
        self.build()
        self.tray=QSystemTrayIcon(self.windowIcon(),self);self.tray.setToolTip('Contour')
        menu=QMenu(self);menu.addAction('Открыть Contour',self.reveal);menu.addAction('Выход',self.quitApp)
        self.tray.setContextMenu(menu);self.tray.activated.connect(lambda why:self.reveal() if why==QSystemTrayIcon.Trigger else None)
        if QSystemTrayIcon.isSystemTrayAvailable():self.tray.show()
        self.buttonMask=0
        self.penMask=0
        self.penTime=0
        self.tipDown=False
        self.editor=EditorKeys()
        QApplication.instance().aboutToQuit.connect(self.editor.release)
        self.lastInput={}
        QApplication.instance().installEventFilter(self)
        self.timer=QTimer(self);self.timer.setTimerType(Qt.PreciseTimer);self.timer.timeout.connect(self.poll);self.timer.start(5)
        self.auto=QTimer(self);self.auto.timeout.connect(self.foreground);self.auto.start(900)
        self.kritaTimer=QTimer(self)
        self.kritaTimer.timeout.connect(self.syncKrita)
        self.kritaTimer.start(900)
        self.syncKrita()
    @property
    def s(self):return self.profiles[self.name]
    def qscreen(self):
        origin=QPoint(*self.screenData()[:2])
        return next((q for q in QApplication.screens() if q.geometry().topLeft()==origin),QApplication.primaryScreen())
    def screenData(self):return self.mon[self.display]
    def calKey(self):
        _,_,w,h,ident=self.screenData()
        return f'{ident}_{w}_{h}'
    def changed(self):
        self.saveTimer.start(350)
        self.curve.update()
    def put(self,k,v):
        self.s[k]=v;self.changed()
    def save(self):
        if '--test' in sys.argv:return
        self.cfg.update(current=self.name,screen=self.display)
        try:
            tmp=CFG.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.cfg,ensure_ascii=False,indent=2),encoding='utf8');tmp.replace(CFG)
        except OSError as err:self.status.setText('Ошибка записи');self.status.setToolTip(str(err))
    def reveal(self):self.showNormal();self.raise_();self.activateWindow()
    def quitApp(self):
        if self.cfg.get('restore'):
            self.saveTimer.stop()
            self.cfg['profiles']=self.initial.get('profiles',{'Общий':DEFAULT})
            self.cfg['calibration']=self.initial.get('calibration',{})
            self.name=self.initial.get('current','Общий')
            self.display=self.initial.get('screen',self.display)
        self.save()
        if self.dev:self.dev.close()
        self.tray.hide();QApplication.quit()
    def closeEvent(self,e):
        if self.cfg.get('tray') and self.tray.isVisible():self.hide();e.ignore()
        else:self.quitApp()
    def build(self):
        previous=(self.pad.lines,self.pad.redo) if hasattr(self,'pad') else None
        while self.shell.count():
            old=self.shell.takeAt(0).widget();old.hide();old.deleteLater()
        side=QFrame();side.setObjectName('side');side.setFixedWidth(224)
        left=box(False,5,15);side.setLayout(left)
        logo=QLabel();logo.setPixmap(icon(0xe76d,ACC).pixmap(33,33))
        left.addSpacing(8);add(left,row(logo,label('Contour',25,INK,700),1))
        self.nav=[]
        titles=['Холст','Кнопки','Касания','Калибровка','Профили','Настройки','Действия кнопок','Перо в Krita']
        glyphs=[0xe76d,0xe765,0xe815,0xe7f4,0xe77b,0xe713,0xe8ee,0xedc6]
        for i,title in enumerate(titles):
            b=btn('  '+title,lambda n=i:self.go(n));b.setObjectName('nav');b.setCheckable(True)
            b.setIcon(icon(glyphs[i],SUB));b.setIconSize(QSize(21,21));self.nav.append(b)
        for group,indices in [('В РЕДАКТОРАХ',(7,1,4)),('ПРОВЕРКА РИСОВАНИЯ',(0,6,2,3))]:
            left.addSpacing(20)
            add(left,row(label('   '+group,11,SUB,650),1),*[self.nav[i] for i in indices])
        left.addSpacing(16)
        left.addWidget(self.nav[5])
        self.status=label('Поиск пера…',13,ACC)
        add(left,1,card(label('BOSTO',15,INK,650),self.status,label('0ED1  /  7821',12,SUB)))
        main=QWidget();v=box(False,17,26);main.setLayout(v)
        self.title=label('',26,INK,650)
        self.profile=combo(list(self.profiles),list(self.profiles).index(self.name),lambda n:self.select(list(self.profiles)[n]))
        self.profile.setMinimumWidth(145);self.profile.setMaximumWidth(220)
        self.scope=label('  Только в Contour  ',12,ACC,600)
        self.scope.setStyleSheet('background:#203b3c;color:#79ecd3;font:600 12px "Segoe UI";padding:5px;border-radius:8px')
        add(v,row(self.title,self.scope,1,label('Профиль',13,SUB),self.profile))
        self.pages=QStackedWidget();v.addWidget(self.pages,1)
        for fn in [self.penPage,self.keysPage,self.touchPage,self.screenPage,self.profilesPage,self.optionsPage,self.localPage,self.kritaPage]:
            q=QWidget();q.setLayout(fn());self.pages.addWidget(q)
        add(self.shell,side,main);self.shell.setStretch(1,1)
        if previous:self.pad.lines,self.pad.redo=previous
        self.go(self.index)
    def go(self,n):
        self.scope.setVisible(n in (0,2,3,6))
        self.index=n;self.pages.setCurrentIndex(n);self.title.setText(self.nav[n].text().strip())
        for j,b in enumerate(self.nav):b.setChecked(j==n)
        self.pad.finish()
    def slider(self,key,title,lo,hi,suffix='%'):
        value=label(str(self.s[key])+suffix,13,ACC,600)
        b=QSlider(Qt.Horizontal);b.setRange(lo,hi);b.setValue(self.s[key])
        def update(v):
            value.setText(str(v)+suffix);self.put(key,v)
        b.valueChanged.connect(update)
        if key=='brush':self.brush=b
        return add(box(False,3),row(label(title),1,value),b)
    def penPage(self):
        self.curve=Curve(self)
        self.pad=Pad(self);self.meter=QProgressBar();self.meter.setTextVisible(False);self.meter.setFixedHeight(7);self.meter.setRange(0,8192)
        self.readout=label('0 / 8192',13,ACC,600)
        self.tool=btn('Ластик',lambda:self.act('Кисть' if self.pad.erase else 'Ластик'))
        tools=row(self.tool,btn('↶',lambda:self.act('Отменить')),btn('↷',lambda:self.act('Повторить')),1,btn('Очистить',lambda:self.act('Очистить')))
        self.swatches=[]
        for n,color in enumerate(COLORS):
            b=btn('',lambda j=n:self.color(j));b.setFixedSize(24,24);self.swatches.append(b)
        self.color(self.s['color'],False)
        self.xy=label('X   —      Y   —',12,SUB)
        test=card(row(head('Пробный штрих'),1,btn('Инструменты',self.quickMenu)),
                  row(*self.swatches,1,self.xy),self.slider('brush','Размер кисти',1,60,' px'),
                  self.pad,tools,row(label('Нажим'),1,self.readout),self.meter)
        test.layout().setStretch(3,1)
        layout=test
        return add(box(),note('Проверка использует отклик из «Перо в Krita». Размер кисти, цвет и инструменты остаются на этом холсте.'),layout)
    def kritaPage(self):
        reset=btn('Сбросить',self.resetPen)
        control=card(row(head('Отклик пера'),1,reset),self.curve,
            self.slider('power','Жёсткость',35,240),self.slider('sens','Чувствительность',0,100),
            self.slider('dead','Мёртвая зона',0,30),self.slider('smooth','Стабилизация линии',0,95),
            self.slider('filter','Сглаживание нажима',0,95),1)
        self.linkStatus=label('Проверка подключения',15,ACC,600,True)
        self.linkProfile=note('')
        self.linkValue=label('—',17,INK,600)
        self.linkMeter=QProgressBar()
        self.linkMeter.setTextVisible(False)
        self.linkMeter.setFixedHeight(7)
        self.linkMeter.setRange(0,1000)
        self.linkHelp=note('')
        link=card(row(head('Contour Pen'),1,self.linkStatus),
            check('Обрабатывать штрихи в Krita',self.cfg.get('kritaPen',True),lambda v:self.option('kritaPen',v)),
            self.linkProfile,self.linkHelp)
        monitor=card(head('Нажим в Krita'),self.linkValue,self.linkMeter,
            note('Вход и выход последней точки до применения собственной кривой Krita.'))
        helpbox=card(head('Пробный холст'),note('Проверьте отклик в Contour. Размер и цвет кисти в редакторе задаются отдельно.'),
            row(btn('Проверить штрих',lambda:self.go(0),True),1))
        right=add(box(),link,monitor,helpbox,1)
        layout=row(control,right)
        layout.setStretch(0,45);layout.setStretch(1,55)
        self.syncKrita()
        return add(box(),note('Настройки слева действуют на пробном холсте и в Krita с расширением Contour Pen. Изменения применяются со следующего штриха.'),layout)
    def syncKrita(self):
        state=read(BASE/'krita-status.json')
        live=isinstance(state,dict) and isinstance(state.get('time'),(int,float)) and 0<=time.time()-state['time']<4
        if not live:
            self.linkStatus.setText('Нет связи')
            self.linkProfile.setText('Откройте Krita и проверьте, что Contour Pen включён в диспетчере модулей Python.')
            self.linkHelp.setText('Если расширение только что установлено, перезапустите Krita.')
            self.linkMeter.setValue(0);self.linkValue.setText('—')
            return
        self.linkStatus.setText('Ошибка' if state.get('error') else 'Подключено' if state.get('enabled') else 'Выключено')
        profile=state.get('profile','')
        self.linkProfile.setText('Профиль Krita · '+profile)
        helptext='Проведите линию пером в Krita. Здесь появится источник сигнала.'
        if 'source' not in state:helptext='Перезапустите Krita, чтобы загрузить обновлённое расширение.'
        elif state.get('count'):
            helptext='Нажим поступает напрямую от Bosto.' if state.get('source')=='Bosto' else 'Нажим поступает от планшетного ввода Krita.'
        elif state.get('mouse') and not state.get('tablet'):
            helptext='Krita видит мышь. Проверьте подключение пера Bosto.'
        if not state.get('enabled'):helptext='Используется стандартный ввод Krita.'
        if profile!=self.name:helptext='Чтобы изменить отклик в Krita, выберите профиль «'+profile+'».'
        if state.get('error'):helptext='Ошибка расширения · '+str(state['error'])
        self.linkHelp.setText(helptext)
        if state.get('count') and state.get('enabled'):
            self.linkValue.setText(f"{state['raw']:.1%}   →   {state['output']:.1%}")
            self.linkMeter.setValue(round(state['output']*1000))
        else:self.linkMeter.setValue(0);self.linkValue.setText('Нет штрихов')
    def resetPen(self):
        for k in ['power','sens','dead','smooth','filter']:self.s[k]=DEFAULT[k]
        self.build();self.changed()
    def color(self,n,save=True):
        if save:self.put('color',n);self.act('Кисть')
        for i,b in enumerate(self.swatches):
            border='2px solid white' if n==i else '3px solid #1a202b'
            b.setStyleSheet(f'background:{COLORS[i]};border:{border};border-radius:12px;padding:0;')
    def act(self,a):
        p=self.pad
        p.cache=None
        if a in ['Кисть','Ластик']:
            p.erase=a=='Ластик';self.tool.setText('Кисть' if p.erase else 'Ластик')
        if a=='Отменить' and p.lines:p.redo.append(p.lines.pop())
        if a=='Повторить' and p.redo:p.lines.append(p.redo.pop())
        if a=='Очистить':p.redo=list(reversed(p.lines));p.lines=[]
        if a in ['Меньше','Больше']:self.brush.setValue(self.brush.value()+(2 if a=='Больше' else -2))
        if a=='Сохранить':
            path,_=QFileDialog.getSaveFileName(self,'Сохранить штрихи','Contour.png','PNG (*.png)')
            if path and not p.renderInk().save(path):QMessageBox.warning(self,'PNG','Не удалось сохранить файл')
        if a=='Меню':self.quickMenu()
        p.finish()
    def quickMenu(self):
        menu=QMenu(self)
        for a in self.s['quick']:menu.addAction(a,lambda checked=False,t=a:self.act(t))
        menu.addSeparator();menu.addAction('Сохранить PNG',lambda:self.act('Сохранить'))
        menu.exec(QCursor.pos())
    def trigger(self,index,source):
        now=time.monotonic()
        action=self.s['actions'][index]
        if source=='tablet':
            name=f'Кнопка {index+1}' if index<8 else ['Ближняя','Дальняя','Торец'][index-8]
            shortcut=self.s['keys'][index] or 'Не назначено'
            self.buttonInfo.setText(f'{name} · {shortcut}')
            self.localInfo.setText(f'{name} · {action}')
            if not self.isActiveWindow() and not self.overlay and self.cfg.get('external',True):
                hwnd=win32gui.GetForegroundWindow()
                exe=executable(hwnd)
                if exe in EDITORS or exe in self.profiles and exe.endswith('.exe'):
                    profile=self.profiles.get(exe,self.profiles['Общий']) if self.cfg.get('auto') else self.s
                    result=self.editor.press(index,hwnd,profile['keys'][index])
                    self.buttonInfo.setText(f'{name} · {result}')
                    self.forwardStatus.setText(f'{exe}   ·   {name}   →   {result}')
                else:self.forwardStatus.setText('Активное окно не входит в список редакторов')
                return
        if self.index!=0 or self.overlay or not self.isActiveWindow() or self.isMinimized():
            return
        if QApplication.activeModalWidget() or QApplication.activePopupWidget():return
        # Bosto can report a physical press and its keyboard shortcut together.
        previous,stamp=self.lastInput.get(action,(None,0))
        if previous!=source and now-stamp<.095:
            self.lastInput.pop(action,None)
            return
        self.lastInput[action]=(source,now)
        self.act(action)

    def eventFilter(self,obj,event):
        if (event.type()==QEvent.KeyPress and self.index==0 and isinstance(obj,QWidget)
                and obj.window() is self and not QApplication.activePopupWidget()):
            key=QKeySequence(event.keyCombination()).toString()
            if key in self.localKeys() and key:
                if not event.isAutoRepeat():self.trigger(self.localKeys().index(key),'keyboard')
                return True
        return super().eventFilter(obj,event)

    def report(self,data):
        if len(data)==17 and bytes(data[:4])==bytes.fromhex('ee 01 08 04'):
            mask=data[7]
            pressed=mask & ~self.buttonMask
            self.buttonMask=mask
            for i in range(8):
                if not mask & (1<<i):self.editor.release(i)
                if pressed & (1<<i):self.trigger(i,'tablet')
            return
        point=decode(data)
        if point:
            flags,x,y,p=point
            self.penTime=time.monotonic()
            # Some Bosto buttons simulate a full-pressure tip click.
            if flags & 0x22 and p==8191:flags &= ~1;p=0
            # A deliberate pan starts with the barrel button before the tip touches.
            # Ignore a new upper-button signal mid-stroke until its physical release.
            contact=bool(flags&17==17 and p)
            self.penButtons(flags & 0x22 if flags & 16 else 0, self.tipDown or contact)
            self.tipDown=contact
            self.onPoint(flags,x,y,p)

    def penButtons(self,mask,drawing=False):
        previous=self.penMask
        self.penMask=mask
        for index,bit in [(8,32),(9,2)]:
            if previous&bit and not mask&bit:self.editor.release(index)
            if index==9 and drawing:continue
            if mask&bit and not previous&bit:self.trigger(index,'tablet')


    def localKeys(self):
        # Snapshot old profiles once so editor shortcuts and canvas controls stay independent.
        return self.s.setdefault('canvasKeys',list(self.s['keys']))
    def bindKey(self,group,i):
        edit=QKeySequenceEdit(QKeySequence(self.s[group][i]))
        edit.setMaximumSequenceLength(1)
        edit.setClearButtonEnabled(True)
        edit.setStyleSheet('QLineEdit{padding:0;border:0;}')
        edit.keySequenceChanged.connect(lambda k:self.assign(group,i,k.toString()))
        return edit
    def assign(self,group,i,value):
        self.s[group][i]=value
        self.changed()
    def keysPage(self):
        self.localKeys()
        self.buttonInfo=label('Нажмите кнопку',12,ACC)
        self.forwardStatus=note('Откройте редактор и нажмите кнопку планшета. Здесь появится отправленное сочетание.')
        def keyrow(i):
            title=f'Кнопка {i+1}' if i<8 else ['Ближняя','Дальняя'][i-8]
            name=label(title,14,INK,500)
            name.setFixedWidth(100)
            edit=self.bindKey('keys',i)
            edit.setFixedHeight(38)
            return row(name,edit)
        tablet=card(row(head('Планшет'),1,self.buttonInfo),*[keyrow(i) for i in range(8)],1)
        tablet.layout().setSpacing(15)
        pen=card(head('Перо'),keyrow(8),keyrow(9),note('Ближняя кнопка расположена у наконечника. Удерживайте кнопку с пробелом, чтобы двигать холст в Krita.'))
        output=card(head('Передача сочетаний'),
                    check('Включить в редакторах',self.cfg.get('external',True),lambda v:self.option('external',v)),
                    self.forwardStatus,1,row(btn('Профили',lambda:self.go(4)),btn('Панель Bosto',self.native),1))
        columns=row(tablet,add(box(),pen,output))
        columns.setStretch(0,1);columns.setStretch(1,1)
        return add(box(),note('Выберите поле и нажмите сочетание клавиш. Contour передаст его в активный редактор, например Krita или Photoshop.'),columns)
    def localPage(self):
        self.localInfo=label('Нажмите кнопку',12,ACC)
        def keyrow(i):
            name=label(str(i+1) if i<8 else ['Ближняя','Дальняя','Торец'][i-8],13,ACC,600)
            name.setFixedWidth(30 if i<8 else 68)
            edit=self.bindKey('canvasKeys',i);edit.setFixedWidth(122)
            action=combo(ACTIONS,ACTIONS.index(self.s['actions'][i]),lambda j:self.assign('actions',i,ACTIONS[j]))
            return row(name,edit,action)
        tablet=card(row(head('Планшет'),1,self.localInfo),*[keyrow(i) for i in range(8)],1)
        pen=card(head('Перо'),*[keyrow(i) for i in range(8,11)],note('Торец доступен только через клавиатуру.'))
        def quick(i):
            return row(label('Слот '+str(i+1)),1,combo(ACTIONS[:8],ACTIONS.index(self.s['quick'][i]),lambda j:self.assign('quick',i,ACTIONS[j])))
        tools=card(head('Меню холста'),*[quick(i) for i in range(4)],1)
        for f in (tablet,pen,tools):f.layout().setSpacing(8)
        return add(box(),note('Слева указана клавиша для пробного холста, справа — действие кнопки. Настройки редакторов остаются прежними.'),
                   row(tablet,add(box(),pen,tools)),row(btn('Перейти на холст',lambda:self.go(0),True),1))
    def toggle(self,key,t):return check(t,self.s[key],lambda val:self.put(key,val))
    def touchPage(self):
        return add(box(),card(head('Касания на пробном холсте'),self.toggle('touch','Разрешить сенсорный ввод на холсте'),
            self.toggle('multi','Игнорировать одиночное касание'),note('При касании двумя пальцами рисует первый палец.'),
            self.toggle('palm','Игнорировать ладонь рядом с пером'),note('Касания блокируются на время наведения пера и ещё на полсекунды.')),
            card(head('Сенсорный экран Windows'),note('Contour обрабатывает только касания, которые передаёт Windows. Если они отключены в драйвере Bosto, включите их в его панели.'),row(btn('Параметры Bosto',self.native),1)),1)
    def screenPage(self):
        names=[('Bosto' if 'ROW0123' in d[4] else 'Монитор')+'   ·   '+k.split('\\')[-1]+f'    {d[2]} × {d[3]}' for k,d in self.mon.items()]
        def choose(i):
            self.display=list(self.mon)[i];self.calStatus();self.changed();self.center()
        self.info=note('');self.calStatus()
        return add(box(),card(head('Экран пробного холста'),combo(names,list(self.mon).index(self.display),choose),
            row(label('Поворот координат'),1,combo(['0°','90°','180°','270°'],self.s['rotate'],lambda i:self.put('rotate',i))),
            self.toggle('flip','Отразить по горизонтали'),self.slider('area','Активная область по центру',30,100),
            note('Область растягивается до размера выбранного экрана. Поворот и отражение действуют только в Contour.')),
            card(head('Калибровка холста по четырём точкам'),self.info,
                 row(btn('Калибровать',self.calibrate,True),btn('Сбросить',self.resetCal),1)),
            card(head('Системные настройки вне Contour'),row(btn('Панель Bosto',self.native),btn('Параметры экрана Windows',lambda:os.startfile('ms-settings:display')),1)),1)
    def calStatus(self):
        self.info.setText('Калибровка сохранена для этого экрана.' if self.calKey() in self.cal else 'Используются стандартные координаты.')
    def calibrate(self):
        if not self.dev:QMessageBox.information(self,'Contour','Сначала подключите планшет по USB.');return
        self.overlay=Calibration(self)
    def resetCal(self):
        self.cal.pop(self.calKey(),None);self.calStatus();self.changed()
    def center(self):
        g=self.qscreen().availableGeometry()
        self.move(g.center()-self.rect().center())
    def profilesPage(self):
        return add(box(),card(head(self.name),note('Профиль хранит сочетания клавиш и отклик пера для Krita. Инструменты пробного холста остаются в Contour.'),
            row(btn('Новый профиль',self.newProfile,True),btn('Для приложения…',self.appProfile),btn('Удалить',self.deleteProfile),1)),
            card(head('Автоматический выбор'),check('Выбирать профиль по активному приложению',self.cfg.get('auto',False),lambda v:self.option('auto',v)),
            note('Для редактора с профилем .exe используются его сочетания клавиш. Для остальных редакторов действует общий профиль.')),
            card(head('Перенос настроек'),row(btn('Экспорт JSON',self.export),btn('Импорт JSON',self.importProfile),1)),1)
    def option(self,k,v):self.cfg[k]=v;self.changed()
    def select(self,name):
        if name==self.name:return
        self.name=name;self.build();self.changed()
    def newProfile(self):
        name,ok=QInputDialog.getText(self,'Профиль','Название копии текущего профиля')
        if ok:self.create(name.strip())
    def create(self,name,values=None):
        if not name or name in self.profiles:QMessageBox.information(self,'Профиль','Выберите новое непустое имя.');return
        self.profiles[name]=copy.deepcopy(values or self.s);self.select(name)
    def appProfile(self):
        path,_=QFileDialog.getOpenFileName(self,'Выберите программу','','Программы (*.exe)')
        if path:self.create(Path(path).name.lower())
    def deleteProfile(self):
        if self.name=='Общий':QMessageBox.information(self,'Профиль','Общий профиль используется по умолчанию.');return
        if QMessageBox.question(self,'Удаление','Удалить выбранный профиль?')==QMessageBox.Yes:
            del self.profiles[self.name];self.select('Общий')
    def export(self):
        path,_=QFileDialog.getSaveFileName(self,'Экспорт','Contour-profile.json','JSON (*.json)')
        if path:
            try:Path(path).write_text(json.dumps(self.s,ensure_ascii=False,indent=2),encoding='utf8')
            except OSError as err:QMessageBox.warning(self,'Экспорт',str(err))
    def importProfile(self):
        path,_=QFileDialog.getOpenFileName(self,'Импорт','','JSON (*.json)')
        if not path:return
        s=read(Path(path))
        ranges=dict(power=(35,240),sens=(0,100),dead=(0,30),smooth=(0,95),filter=(0,95),brush=(1,60),color=(0,3),rotate=(0,3),area=(30,100))
        if (isinstance(s,dict) and all(type(s.get(k)) is type(v) for k,v in DEFAULT.items())
            and all(lo<=s[k]<=hi for k,(lo,hi) in ranges.items())
            and isinstance(s.get('canvasKeys',[]),list) and len(s.get('canvasKeys',s['keys']))==11 and all(isinstance(k,str) for k in s.get('canvasKeys',[]))
            and len(s['keys'])==len(s['actions'])==11 and len(s['quick'])==4
            and all(isinstance(k,str) for k in s['keys']) and all(a in ACTIONS for a in s['actions'])
            and all(a in ACTIONS[:8] for a in s['quick'])):self.create(Path(path).stem,s)
        else:QMessageBox.warning(self,'Импорт','Неверный формат профиля.')
    def foreground(self):
        if not self.cfg.get('auto') or self.overlay or QApplication.activeModalWidget():return
        try:
            pid=win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())[1]
            if pid==os.getpid():return
            name=executable(win32gui.GetForegroundWindow())
            self.select(name if name in self.profiles else 'Общий')
        except Exception:return
    def optionsPage(self):
        try:enabled=startup()
        except OSError:enabled=False
        def start(v):
            try:startup(v)
            except OSError as err:QMessageBox.warning(self,'Автозапуск',str(err))
        return add(box(),card(head('Запуск и фон'),check('Запускать Contour в трее при входе в Windows',enabled,start),
            check('Сворачивать в трей при закрытии окна',self.cfg.get('tray',False),lambda v:self.option('tray',v)),
            check('При выходе вернуть профили и калибровку к состоянию при запуске',self.cfg.get('restore',False),lambda v:self.option('restore',v)),
            note('Настройки сохраняются автоматически. Для завершения работы используйте меню значка в трее.')),
            card(head('Устройство и драйвер'),note('Bosto  •  USB HID  •  17 байт  •  COL06\nContour читает координаты и нажим через установленный драйвер. Кнопки работают в поддерживаемых редакторах и программах с профилем .exe. Windows Ink, WinTab и системные касания настраиваются в Bosto.'),
                row(btn('Открыть Bosto',self.native),btn('Папка Contour',lambda:os.startfile(str(BASE))),1)),
            card(head('Contour   /   0.7'),note('Язык интерфейса — русский. Параметры Contour не изменяют конфигурацию штатного драйвера.')),1)
    def native(self):
        try:subprocess.Popen([str(BOSTO)],cwd=BOSTO.parent)
        except OSError as err:QMessageBox.warning(self,'Bosto',str(err))


    def poll(self):
        now=time.monotonic()
        self.editor.check()
        if self.penMask and now-self.penTime>1.2:self.penButtons(0)
        if self.dev is None and now<self.nextTry:return
        try:
            if self.dev is None:
                path=next(i['path'] for i in hid.enumerate(0xed1,0x7821) if i['usage_page']==0xff02)
                self.dev=hid.device();self.dev.open_path(path);self.dev.set_nonblocking(True)
                self.status.setText('●  Подключён')
            for _ in range(48):
                data=self.dev.read(17)
                if not data:break
                if '--test' not in sys.argv:self.report(data)
        except (StopIteration,OSError):
            if self.dev:self.dev.close()
            self.editor.release();self.tipDown=False;self.penMask=0;self.buttonMask=0;self.dev=None;self.nextTry=now+1.5;self.status.setText('Нет подключения')
            self.pad.finish()
            if self.overlay:self.overlay.close()
        if self.near and now-self.near>.3:
            self.near=0;self.pad.finish();self.raw=0;self.curve.update();self.meter.setValue(0);self.readout.setText('0 / 8192')
    def onPoint(self,flags,x,y,p):
        left,top,w,h,_=self.screenData()
        raw=project(x,y,self.screenData(),(left,top))
        down=bool(flags&1 and p)
        if self.overlay:self.overlay.point(raw,down);return
        if not self.isVisible() or self.isMinimized():return
        if self.index==7:
            self.raw=p if flags&16 else 0
            self.near=time.monotonic()
            self.curve.update()
            return
        if self.index!=0:return
        if not flags&16:self.pad.finish();return
        self.raw=p;self.near=time.monotonic()
        strength=pressure(p,self.s);self.meter.setValue(round(8192*strength));self.readout.setText(f'{p} / 8192   ·   {strength:.0%}')
        self.xy.setText(f'X  {x}    Y  {y}');self.curve.update()
        a,b=adjust(raw,self.cal.get(self.calKey()))
        u,v=(a/w-.5)*100/self.s['area'],(b/h-.5)*100/self.s['area']
        if self.s['flip']:u=-u
        for _ in range(self.s['rotate']):u,v=-v,u
        rect=self.qscreen().geometry()
        screenPos=rect.topLeft()+QPoint(round((u+.5)*rect.width()),round((v+.5)*rect.height()))
        if QApplication.activeModalWidget() or QApplication.activePopupWidget() or QApplication.widgetAt(screenPos)!=self.pad:
            self.pad.finish();return
        self.pad.point(QPointF(self.pad.mapFromGlobal(screenPos)),strength,down)

if __name__=='__main__':
    app=QApplication(sys.argv);app.setStyle('Fusion');app.setStyleSheet(STYLE)
    if '--test' not in sys.argv:
        lock=QLockFile(str(BASE/'contour.lock'))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            QMessageBox.information(None,'Contour','Contour уже запущен или файл блокировки недоступен. Проверьте значок в трее.')
            sys.exit(1)
    win=Main();win.center()
    if '--tray' not in sys.argv or not win.tray.isVisible():win.show()
    if '--test' in sys.argv:
        def test():
            print(win.size(),win.minimumSizeHint(),win.display,win.status.text(),flush=True)
            for n in range(win.pages.count()):
                win.go(n);app.processEvents();win.grab().scaledToWidth(820,Qt.SmoothTransformation).save(str(BASE/f'ui{n}.png'))
            win.go(0);app.processEvents()
            assert decode(bytes.fromhex('ee 01 0a 01 11 c3 12 1b 11 5a 02 00 00 00 00 00 00'))==(17,4803,4379,602)
            assert win.qscreen().geometry().topLeft()==QPoint(*win.screenData()[:2])
            saved=win.cal;win.cal={}
            pos=win.pad.mapToGlobal(QPoint(100,100))-win.qscreen().geometry().topLeft()
            rect=win.qscreen().geometry()
            # A covered window cannot be hit-tested through the desktop.
            from unittest.mock import patch
            from contextlib import nullcontext
            hit=QApplication.widgetAt(win.pad.mapToGlobal(QPoint(100,100)))
            if hit is not win.pad:
                print('Canvas covered: testing coordinate transform independently',flush=True)
            with (nullcontext() if hit is win.pad else patch.object(QApplication,'widgetAt',return_value=win.pad)):
                win.onPoint(17,round(pos.x()*17920/(rect.width()-1)),round(pos.y()*10240/(rect.height()-1)),4096)
            assert win.pad.lines and (win.pad.lines[-1][1][-1][0]-QPointF(100,100)).manhattanLength()<3
            win.cal=saved
            win.act('Отменить');assert not win.pad.lines
            win.act('Повторить');assert win.pad.lines
            win.pad.renderInk();win.saveTimer.stop()
            assert win.calKey() in win.cal or not win.cal
            print('display',win.qscreen().name(),win.qscreen().geometry(),flush=True)
            win.create('Test');assert win.name=='Test' and win.pad.lines
            win.select('Общий');win.saveTimer.stop()
            print('PASS',flush=True)
        QTimer.singleShot(500,test);QTimer.singleShot(1800,app.quit)
    sys.exit(app.exec())




