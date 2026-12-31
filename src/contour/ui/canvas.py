"""Pressure curve preview and the test canvas."""

import time

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from contour.core.assist import StraightLine
from contour.core.pen_response import blend, raw_pressure
from contour.ui.style import ACC, COLORS, INK
from contour.ui.widgets import icon


class Curve(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setFixedHeight(112)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(4, 5, -5, -5)
        w, h = r.width(), r.height()
        p.translate(4, 5)
        p.setPen(QColor("#323b4b"))
        for i in range(5):
            p.drawLine(i * w // 4, 0, i * w // 4, h)
            p.drawLine(0, i * h // 4, w, i * h // 4)
        p.setPen(QPen(QColor("#647287"), 1, Qt.DashLine))
        p.drawLine(0, h, w, 0)
        path = QPainterPath(QPointF(0, h))
        for i in range(101):
            path.lineTo(i * w / 100, h * (1 - raw_pressure(i * 81.92, self.app.s)))
        p.setPen(QPen(QColor(ACC), 2.5))
        p.drawPath(path)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, QColor("#5069e6ca"))
        g.setColorAt(1, QColor("#0569e6ca"))
        path.lineTo(w, h)
        p.fillPath(path, g)
        p.setBrush(QColor(ACC))
        p.drawEllipse(
            QPointF(w * min(1, self.app.raw / 8192), h * (1 - raw_pressure(self.app.raw, self.app.s))), 3, 3
        )


class Pad(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setMinimumSize(305, 260)
        self.setAttribute(Qt.WA_AcceptTouchEvents)
        self.setMouseTracking(True)
        self.cache = None
        self.lines = []
        self.redo = []
        self.current = None
        self.hover = None
        self.erase = False
        self.line = None
        self.prev = None
        self.last = 0

    def finish(self):
        self.current = None
        self.hover = None
        self.update()

    def point(self, pos, force, down):
        if not self.rect().contains(pos.toPoint()):
            self.finish()
            return
        self.hover = pos
        now = time.monotonic()
        if not down or not force:
            self.current = None
        else:
            s = self.app.s
            if self.current is None or now - self.last > 0.15:
                self.current = [None if self.erase else COLORS[s["color"]], []]
                self.lines.append(self.current)
                self.redo.clear()
                self.line = self.prev = None
            pts = self.current[1]
            pos, force = blend(pos, force, self.prev, s)
            if self.line is None and self.app.lineHeld():
                self.line = StraightLine(self.prev[0] if self.prev else pos, s["lineStep"])
            self.prev = (pos, force)
            self.last = now
            if self.line and pts:
                pos = self.line.apply(pos)
                if pos is None:
                    self.update()
                    return
            pts.append((pos, 1 + force * s["brush"] * (2 if self.erase else 1), force))
            if self.cache is not None:
                painter = QPainter(self.cache)
                painter.setRenderHint(QPainter.Antialiasing)
                self.stroke(painter, self.current[0], pts, len(pts) - 1)
                painter.end()
        self.update()

    def stroke(self, p, color, pts, start=0):
        p.setCompositionMode(QPainter.CompositionMode_SourceOver if color else QPainter.CompositionMode_Clear)
        for i in range(start, len(pts)):
            pt, width, _ = pts[i]
            p.setPen(QPen(QColor(color or "black"), width, Qt.SolidLine, Qt.RoundCap))
            if i:
                p.drawLine(pts[i - 1][0], pt)
            else:
                p.drawPoint(pt)

    def renderInk(self):
        if self.cache is not None and self.cache.size() == self.size():
            return self.cache
        img = QImage(self.size(), QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        for color, pts in self.lines:
            self.stroke(p, color, pts)
        p.end()
        self.cache = img
        return img

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#101620"))
        p.drawRoundedRect(self.rect(), 12, 12)
        p.setPen(QColor("#303b4c"))
        for x in range(14, self.width(), 22):
            for y in range(14, self.height(), 22):
                p.drawPoint(x, y)
        if not self.lines:
            p.setPen(QColor("#8394ac"))
            p.drawText(self.rect().adjusted(0, 62, 0, 0), Qt.AlignCenter, "Сделайте пробный штрих")
            p.drawPixmap(
                self.width() // 2 - 20, self.height() // 2 - 34, icon(0xE76D, "#526779").pixmap(40, 40)
            )
        else:
            p.drawImage(0, 0, self.renderInk())
        if self.hover is not None:
            p.setPen(QPen(QColor(INK), 1))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(self.hover, 5, 5)

    def mouseMoveEvent(self, e):
        if time.monotonic() - self.app.near > 0.35 and e.source() == Qt.MouseEventNotSynthesized:
            self.point(e.position(), raw_pressure(4096, self.app.s), bool(e.buttons() & Qt.LeftButton))

    mousePressEvent = mouseMoveEvent

    def mouseReleaseEvent(self, e):
        if time.monotonic() - self.app.near > 0.35:
            self.finish()

    def leaveEvent(self, e):
        self.finish()

    def event(self, e):
        if e.type() in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, QEvent.TouchCancel):
            s = self.app.s
            if (
                not s["touch"]
                or s["palm"]
                and time.monotonic() - self.app.near < 0.5
                or s["multi"]
                and len(e.points()) < 2
            ):
                return True
            if e.type() in (QEvent.TouchEnd, QEvent.TouchCancel):
                self.finish()
            else:
                self.point(e.points()[0].position(), 0.5, True)
            return True
        return super().event(e)
