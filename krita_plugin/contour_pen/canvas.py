"""Tells Contour where the drawing is on the screen, so that its models follow the canvas."""

import ctypes
import time
from ctypes import wintypes

from PyQt5 import sip
from PyQt5.QtCore import QObject, QPoint, Qt, QTimer
from PyQt5.QtGui import QTransform
from PyQt5.QtWidgets import QApplication, QMdiArea, QWidget

from .canvas_link import CanvasLink

CANVASES = ("KisOpenGLCanvas2", "KisQPainterCanvas", "KisCanvasWidget", "KisOpenGLCanvas")
# The canvas moves, stands still, the same for a pinned model, is not needed.
FAST, CALM, REST, SLOW = 12, 50, 200, 300

to_screen = ctypes.windll.user32.ClientToScreen
to_screen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]


def is_canvas(widget):
    return widget.metaObject().className() in CANVASES or any(widget.inherits(n) for n in CANVASES[:2])


class CanvasWatcher(QObject):
    def __init__(self, parent, krita, link=None):
        super().__init__(parent)
        self.krita = krita
        self.link = link or CanvasLink()
        self.forget()
        self.last = None
        self.moved = self.retry = self.again = 0
        self.light = False  # The model is pinned: do as little as possible.
        self.cost = 0  # Milliseconds of the last tick.
        self.error = ""
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.timer.start(SLOW)

    def tick(self):
        wanted = self.link.asked()
        if wanted and self.light and getattr(self.parent(), "stroke", None):
            return  # The pen draws.
        start = time.perf_counter()
        if wanted:
            try:
                self.publish(start)
                self.error = ""
            except Exception as exc:
                self.error = type(exc).__name__
                self.forget()
        # This runs in the thread that draws: hurry only while the canvas moves and
        # never take more than a tenth of its time.
        self.cost = (time.perf_counter() - start) * 1000
        pace = SLOW if not wanted else FAST if start - self.moved < 0.4 else REST if self.light else CALM
        pace = max(pace, min(1000, int(self.cost * 10)))
        if self.timer.interval() != pace:
            self.timer.setInterval(pace)

    def forget(self):
        self.window = self.main = self.area = self.page = self.canvas = None
        self.view = self.document = None

    def find(self, now):
        """Find the window, the page and the canvas of the current document.

        Every call to Krita for a window, a view or a document makes a new object tied to
        its signals, and a search goes through all widgets. Both take tens of milliseconds,
        so everything found is kept until it changes.
        """
        front = QApplication.activeWindow()
        other = front is not None and front is not self.main and front.inherits("KisMainWindow")
        if self.main is None or sip.isdeleted(self.main) or other:
            if now < self.retry:
                return False
            self.retry = now + 1
            self.forget()
            # Krita has no active window while another program is in front.
            self.window = self.krita.activeWindow() or next(iter(self.krita.windows()), None)
            self.main = self.window.qwindow() if self.window else None
            if self.main is None:
                return False
            center = self.main.centralWidget()
            if isinstance(center, QMdiArea):
                self.area = center
            else:
                self.area = center.findChild(QMdiArea) if center else None
                self.area = self.area or self.main.findChild(QMdiArea)
        if self.main.isMinimized() or self.area is None or sip.isdeleted(self.area):
            return False
        page = self.area.currentSubWindow()
        if page is None:
            self.page = self.canvas = self.view = self.document = None
            return False
        lost = self.canvas is None or sip.isdeleted(self.canvas) or not self.canvas.isVisible()
        # Krita switches its view a moment after the page: ask once more.
        if page is not self.page or lost and now > self.retry or self.again and now > self.again:
            self.again = 0 if page is self.page else now + 0.3
            self.retry = now + 1
            self.page = page
            self.canvas = next(
                (w for w in page.findChildren(QWidget) if is_canvas(w) and w.isVisible()), None
            )
            self.view = self.window.activeView()
            self.document = self.view.document() if self.view else None
        elif lost:
            return False
        return self.canvas is not None and self.document is not None

    def publish(self, now):
        if not self.find(now):
            return
        main, canvas, view, document = self.main, self.canvas, self.view, self.document
        # "Flake" is the unrotated page; this matrix has zoom, rotation, mirror and shift.
        image, ok = view.flakeToImageTransform().inverted()
        if not ok:
            return
        corner = wintypes.POINT(0, 0)
        if not to_screen(int(main.winId()), ctypes.byref(corner)):
            return
        ratio = canvas.devicePixelRatioF()
        shift = canvas.mapTo(main, QPoint(0, 0))
        x, y = corner.x + shift.x() * ratio, corner.y + shift.y() * ratio
        m = image * view.flakeToCanvasTransform() * QTransform(ratio, 0, 0, ratio, x, y)
        seen = canvas.visibleRegion().boundingRect()
        found = (
            sip.unwrapinstance(canvas),
            (m.m11(), m.m12(), m.m21(), m.m22(), m.dx(), m.dy()),
            (document.width(), document.height()),
            (x + seen.x() * ratio, y + seen.y() * ratio, seen.width() * ratio, seen.height() * ratio),
        )
        if found != self.last:
            self.last = found
            self.moved = now
        self.link.send(*found)
