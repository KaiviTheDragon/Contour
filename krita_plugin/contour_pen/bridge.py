import ctypes
import json
import os
import time
from pathlib import Path

from PyQt5 import sip
from PyQt5.QtCore import QEvent, QObject, Qt, QTimer
from PyQt5.QtGui import QKeyEvent, QTabletEvent, QTouchEvent
from PyQt5.QtWidgets import QApplication, QWidget

from .assist import StraightLine, held
from .canvas import CanvasWatcher, is_canvas
from .pen_response import blend, neutral, pressure, resolve
from .pen_usb import Pressure

ROOT = Path(os.environ["APPDATA"]) / "Contour"
CONFIG = ROOT / "contour.json"
STATUS = ROOT / "krita-status.json"
VERSION = "0.18"  # The same as in contour/outputs/krita.py.
PRESS, MOVE, UP = QEvent.TabletPress, QEvent.TabletMove, QEvent.TabletRelease
MOUSE = frozenset(
    (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.MouseButtonRelease, QEvent.MouseMove)
)
TOUCH = frozenset((QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, QEvent.TouchCancel))
LEFT_ALONE = frozenset((QEvent.WindowDeactivate, QEvent.ApplicationDeactivate, QEvent.Hide))
SCROLL = frozenset((QEvent.Wheel, QEvent.NativeGesture, QEvent.Gesture))
KEYS = frozenset((QEvent.KeyPress, QEvent.KeyRelease))
WATCHED = MOUSE | TOUCH | LEFT_ALONE | SCROLL | KEYS | {PRESS, MOVE, UP}
space_down = ctypes.windll.user32.GetAsyncKeyState


def is_widget_canvas(obj):
    return isinstance(obj, QWidget) and is_canvas(obj)


class Bridge(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.busy = False
        self.hid = Pressure()
        self.mouseCanvas = None  # Holds a stroke made of mouse events.
        self.place = None  # Its last position and modifiers.
        self.when = 0
        self.plain = False  # The left button is down without the pen: a real mouse.
        self.over = False  # The stroke ended before the button was released.
        self.swallowed = set()  # Other buttons that Krita must not see released.
        self.stopped = 0
        self.finger = None  # The touch that draws in place of the mouse.
        self.touching = False  # Krita has a touch that began without the pen.
        self.muted = False  # Touches are hidden from Krita until all are lifted.
        self.touchSeen = 0
        self.space = False  # Krita thinks that the space bar is down.
        self.tabletSeen = 0
        self.mouseSeen = 0
        self.source = ""
        self.classes = set()
        self.poller = QTimer(self)
        self.poller.setInterval(30)  # Every pen event reads the tablet as well.
        self.poller.timeout.connect(self.check)
        if __package__ == "contour_pen":
            self.poller.start()
        self.s = None
        self.profile = ""
        self.stroke = None
        self.count = 0
        self.raw = self.output = 0
        self.error = ""
        self.stamp = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.watcher = None
        if __package__ == "contour_pen":
            from krita import Krita

            self.watcher = CanvasWatcher(self, Krita.instance())
            self.tick()
            self.timer.start(500)
        app.installEventFilter(self)
        app.aboutToQuit.connect(self.stop)

    def stop(self):
        """Let go of the program before its windows are destroyed."""
        QApplication.instance().removeEventFilter(self)
        self.timer.stop()
        self.poller.stop()
        self.mouseCanvas = self.stroke = None
        if self.watcher:
            self.watcher.timer.stop()
            self.watcher.forget()

    def tick(self):
        try:
            stamp = CONFIG.stat().st_mtime_ns
            if self.stamp != stamp:
                cfg = json.loads(CONFIG.read_text("utf-8-sig"))
                self.profile, params = resolve(cfg, "krita.exe")
                self.s = params if cfg.get("kritaPen", True) else None
                figure = cfg.get("figure")
                if self.watcher:
                    self.watcher.light = isinstance(figure, dict) and figure.get("light") is True
                self.stamp = stamp
                self.error = ""
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            self.s = None
            self.stamp = None
            self.error = "config"
        now = time.time()
        if now - getattr(self, "last_write", 0) < 1 and self.count == getattr(self, "last_count", 0):
            return
        status = dict(
            pid=os.getpid(),
            version=VERSION,
            time=now,
            enabled=self.s is not None,
            profile=self.profile,
            count=self.count,
            hid=self.hid.available,
            source=self.source,
            tablet=self.tabletSeen,
            mouse=self.mouseSeen,
            stopped=self.stopped,
            touch=self.touchSeen,
            cost=round(self.watcher.cost, 2) if self.watcher else 0,
            targets=sorted(self.classes),
            raw=self.raw,
            output=self.output,
            follow=self.watcher is not None,
            error=self.error or (self.watcher.error if self.watcher else ""),
        )
        try:
            tmp = STATUS.with_suffix("." + str(os.getpid()) + ".tmp")
            tmp.write_text(json.dumps(status, ensure_ascii=False), encoding="utf8")
            tmp.replace(STATUS)
            self.last_write = now
            self.last_count = self.count
        except OSError:
            pass

    def eventFilter(self, obj, event):
        if self.busy:
            return False
        kind = event.type()
        if kind not in WATCHED:
            return False
        try:
            if kind in KEYS:
                if event.key() == Qt.Key_Space and not event.isAutoRepeat():
                    self.space = kind == QEvent.KeyPress
                return False
            if kind in SCROLL:
                # Windows can turn a dragging pen into scrolling.
                return bool(self.mouseCanvas or self.hid.recent()) and is_widget_canvas(obj)
            if kind in LEFT_ALONE:
                self.interrupted(obj, kind)
                return False
            mouse = kind in MOUSE
            if mouse and kind == QEvent.MouseMove and not (self.mouseCanvas or self.over):
                return False
            if mouse and self.mouseCanvas and self.mouseCanvas is not obj:
                self.elsewhere(obj, event)
            if not isinstance(obj, QWidget):
                return False
            name = obj.metaObject().className()
            if len(self.classes) < 24 and ("Canvas" in name or not mouse):
                self.classes.add(name)
            if not is_canvas(obj):
                return False
            if kind in TOUCH:
                return self.touch(obj, event)
            if mouse:
                return self.mouse(obj, event)
            if not isinstance(event, QTabletEvent):
                return False
            self.tabletSeen += 1
            if self.mouseCanvas is obj:
                event.accept()
                return True
            if kind == PRESS:
                self.source = "Qt"
            return self.process(obj, event)
        except Exception as exc:
            self.error = type(exc).__name__
            self.finish()
            return False

    def interrupted(self, obj, kind):
        """The canvas is gone or another window is in front: the release may never come."""
        if self.mouseCanvas and (kind != QEvent.Hide or obj is self.mouseCanvas):
            self.finish()
            self.over = True

    def elsewhere(self, obj, e):
        """Another object gets the mouse although the canvas holds a stroke."""
        if self.finger is not None:
            return
        lost = e.type() == QEvent.MouseMove and not e.buttons() & Qt.LeftButton
        released = e.type() == QEvent.MouseButtonRelease and e.button() == Qt.LeftButton
        # A window gets every event just before its widget does.
        if lost or released and isinstance(obj, QWidget):
            self.finish()

    def check(self):
        """End a stroke when the tablet says that the pen has long been lifted."""
        self.hid.poll()
        if self.mouseCanvas and self.hid.lifted() > 0.3:
            self.finish()
            self.over = True

    def finish(self):
        """End the stroke in Krita too, or it would think that the pen is still pressed."""
        canvas, self.mouseCanvas = self.mouseCanvas, None
        self.finger = None
        try:
            if canvas is not None and not sip.isdeleted(canvas):
                self.send(canvas, UP, *self.place, 0.0, self.when)
        except Exception as exc:
            self.error = type(exc).__name__
        self.stroke = None

    def mouse(self, obj, e):
        kind = e.type()
        if kind != QEvent.MouseMove and e.button() != Qt.LeftButton:
            return self.other_button(e)
        if self.finger is not None:  # The same stroke already comes as a touch.
            e.accept()
            return True
        if kind == QEvent.MouseButtonDblClick:
            # Qt adds it to the press of a second quick stroke.
            if self.mouseCanvas:
                e.accept()
                return True
            if self.plain:
                return False
        if kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            if self.mouseCanvas:
                self.finish()
            self.over = False
            self.mouseSeen += 1
            self.plain = True
            if self.s is None or self.stroke or e.modifiers() & Qt.AltModifier:
                return False
            self.hid.poll()
            self.free_space(obj)
            if not self.hid.recent():
                return False
            self.plain = False
            self.source = "USB"
            self.mouseCanvas = obj
            mapped = PRESS
        elif self.mouseCanvas is not obj:
            if kind == QEvent.MouseButtonRelease:
                self.plain = False
            if self.over:  # The rest of a stroke that has already ended.
                self.over = kind == QEvent.MouseMove and bool(e.buttons() & Qt.LeftButton)
                e.accept()
                return True
            return False
        elif kind == QEvent.MouseButtonRelease:
            self.mouseCanvas = None
            mapped = UP
        elif not e.buttons() & Qt.LeftButton:
            self.finish()
            return False
        else:
            self.hid.poll()
            mapped = MOVE
        self.place = e.localPos(), e.screenPos(), e.modifiers()
        self.when = e.timestamp()
        self.send(obj, mapped, *self.place, self.hid.v if mapped != UP else 0.0, self.when)
        e.accept()
        return True

    def free_space(self, obj):
        """Release a space bar that Krita has never seen released: with it the pen drags."""
        if self.space and not space_down(0x20) & 0x8000:
            self.space = False
            self.pass_on(obj, QKeyEvent(QEvent.KeyRelease, Qt.Key_Space, Qt.NoModifier, " "))

    def touch(self, obj, e):
        """Keep one finger from moving the canvas, and draw if the pen itself comes as a finger.

        In most input profiles of Krita one finger drags the canvas and a tap opens the palette.
        Two fingers still move, turn and zoom it.
        """
        kind = e.type()
        if self.s is None and not self.muted:
            return False
        over = kind in (QEvent.TouchEnd, QEvent.TouchCancel)
        self.hid.poll()
        if kind == QEvent.TouchBegin:
            self.muted = self.touching = False
            self.touchSeen += 1
        fingers = sum(p.state() != Qt.TouchPointReleased for p in e.touchPoints())
        if not self.muted:
            if not (self.mouseCanvas or self.hid.close()) and (fingers > 1 or over and self.touching):
                if not self.touching and kind == QEvent.TouchUpdate:
                    self.begin(obj, e)  # Krita has not seen the first finger.
                self.touching = not over
                return False
            if fingers < 2 and not (self.mouseCanvas or self.hid.close() or self.touching):
                e.accept()
                return True  # Wait for the second finger.
            self.muted = True
            if self.touching:  # The palm came before the pen, or one finger is left.
                self.touching = False
                self.cancel(obj, e)
        e.accept()
        points = e.touchPoints()
        if self.finger is None and not self.mouseCanvas and not over and self.hid.recent():
            mine = next((p for p in points if self.under_pen(p.screenPos())), None)
            if mine is not None and mine.state() != Qt.TouchPointReleased:
                self.finger = mine.id()
                self.mouseCanvas = obj
                self.source = "touch"
                self.stroke = None
                self.draw(obj, PRESS, mine, e)
        elif self.finger is not None:
            mine = next((p for p in points if p.id() == self.finger), None)
            if over or mine is None or mine.state() == Qt.TouchPointReleased:
                self.finish()
            elif mine.state() == Qt.TouchPointMoved:
                self.draw(obj, MOVE, mine, e)
        if over:
            self.muted = False
        return True

    def draw(self, obj, kind, point, e):
        self.place = point.pos(), point.screenPos(), e.modifiers()
        self.when = e.timestamp()
        self.send(obj, kind, *self.place, self.hid.v, self.when)

    def under_pen(self, pos):
        """Is a touch where the tablet sees the pen, and not under the palm?"""
        screen = QApplication.screenAt(pos.toPoint())
        if screen is None:
            return False
        full = screen.geometry()
        x, y = (pos.x() - full.x()) / full.width(), (pos.y() - full.y()) / full.height()
        return abs(x - self.hid.at[0]) < 0.05 and abs(y - self.hid.at[1]) < 0.05

    def begin(self, obj, e):
        self.pass_on(
            obj,
            QTouchEvent(QEvent.TouchBegin, e.device(), e.modifiers(), e.touchPointStates(), e.touchPoints()),
        )

    def cancel(self, obj, e):
        """Make Krita forget a touch that it has already seen."""
        self.pass_on(obj, QTouchEvent(QEvent.TouchCancel, e.device(), e.modifiers()))

    def pass_on(self, obj, event):
        self.busy = True
        try:
            QApplication.sendEvent(obj, event)
        finally:
            self.busy = False

    def other_button(self, e):
        """Keep the palette and panning from starting under a drawing pen."""
        button = int(e.button())
        if e.type() == QEvent.MouseButtonRelease:
            stop = button in self.swallowed
            self.swallowed.discard(button)
        else:
            self.hid.poll()
            stop = (
                bool(self.mouseCanvas)
                or button in (Qt.RightButton, Qt.MiddleButton)
                and self.hid.false_click()
            )
            if stop:
                self.swallowed.add(button)
                self.stopped += 1
        if stop:
            e.accept()
        return stop

    def send(self, obj, kind, pos, screen, modifiers, value, stamp):
        """Give the canvas a pen event in place of a mouse event."""
        replacement = QTabletEvent(
            kind,
            pos,
            screen,
            QTabletEvent.Stylus,
            QTabletEvent.Pen,
            value,
            0,
            0,
            0.0,
            0.0,
            0,
            modifiers,
            0x0ED17821,
            Qt.NoButton if kind == MOVE else Qt.LeftButton,
            Qt.NoButton if kind == UP else Qt.LeftButton,
        )
        replacement.setTimestamp(stamp)
        if not self.process(obj, replacement):
            self.busy = True
            try:
                QApplication.sendEvent(obj, replacement)
            finally:
                self.busy = False

    def process(self, obj, e):
        kind = e.type()
        if kind == PRESS:
            if e.button() not in (Qt.LeftButton, Qt.NoButton):
                return False
            self.stroke = None
            if self.s is None:
                return False
            self.stroke = {
                "id": e.uniqueId(),
                "canvas": obj,
                "settings": self.s,
                "prev": None,
                "active": False,
                "line": None,
            }
        st = self.stroke
        if not st or obj is not st["canvas"] or e.uniqueId() != st["id"]:
            return False
        if kind == UP and e.button() not in (Qt.LeftButton, Qt.NoButton):
            return False
        if kind == MOVE and not e.buttons() & Qt.LeftButton and not e.pressure():
            return False
        s = st["settings"]
        raw = e.pressure()
        value = pressure(raw, s)
        if kind == UP:
            self.stroke = None
        if kind != UP:
            self.count += 1
            self.raw = raw
            self.output = value
        if neutral(s) and st["line"] is None and not held(self.hid.buttons, s):
            # Krita gets the original event; remember it in case a line starts later.
            st["active"] = True
            st["prev"] = (e.posF(), value)
            return False
        # Suppress an entire light tap, or delay the press until it crosses the threshold.
        if not st["active"] and (kind == UP or (s["dead"] and value <= 0)):
            e.accept()
            return True
        pos = e.posF()
        if kind != UP:
            pos, value = blend(pos, value, st["prev"], s)
            if st["line"] is None and held(self.hid.buttons, s):
                st["line"] = StraightLine(st["prev"][0] if st["prev"] else pos, s["lineStep"])
            st["prev"] = (pos, value)
            self.output = value
        else:
            value = 0.0
            if st["prev"] and s["smooth"]:
                pos = st["prev"][0]
        if st["line"]:
            on_line = st["line"].apply(pos)
            if on_line is None and st["active"] and kind == MOVE:
                e.accept()
                return True
            pos = st["line"].anchor if on_line is None else on_line
        button = e.button()
        if not st["active"]:
            kind = PRESS
            button = Qt.LeftButton
            st["active"] = True
        adjusted = QTabletEvent(
            kind,
            pos,
            e.globalPosF() + (pos - e.posF()),
            e.deviceType(),
            e.pointerType(),
            value,
            e.xTilt(),
            e.yTilt(),
            e.tangentialPressure(),
            e.rotation(),
            e.z(),
            e.modifiers(),
            e.uniqueId(),
            button,
            e.buttons(),
        )
        adjusted.setTimestamp(e.timestamp())
        self.busy = True
        try:
            QApplication.sendEvent(obj, adjusted)
        finally:
            self.busy = False
        e.accept()
        return True


def install():
    return Bridge(QApplication.instance())
