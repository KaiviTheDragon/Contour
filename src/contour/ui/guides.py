"""Transparent guides above all windows. Pen and mouse pass straight through."""

import math

from PySide6.QtCore import QLineF, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from contour.ui.overlay import Overlay
from contour.ui.style import ACC, INK

KINDS = ["Сетка", "Трети", "Центр и диагонали", "Перспектива: 1 точка", "Перспектива: 2 точки"]
# area is a part of the screen: left, top, width and height from 0 to 1.
DEFAULTS = {
    "on": False,
    "follow": True,
    "kind": 0,
    "opacity": 40,
    "count": 8,
    "x": 50,
    "y": 40,
    "button": 0,
    "area": [0.0, 0.0, 1.0, 1.0],
}
RANGES = {
    "kind": (0, 4),
    "opacity": (5, 100),
    "count": (2, 24),
    "x": (0, 100),
    "y": (0, 100),
    "button": (0, 8),
}


MIN_AREA = 0.15  # A smaller frame is an accidental touch, not a canvas.


def load(values):
    """Take known valid settings from the file, defaults for everything else."""
    result = dict(DEFAULTS, area=list(DEFAULTS["area"]))
    if not isinstance(values, dict):
        return result
    for key in ("on", "follow"):
        if isinstance(values.get(key), bool):
            result[key] = values[key]
    for key, (low, high) in RANGES.items():
        if type(values.get(key)) is int and low <= values[key] <= high:
            result[key] = values[key]
    area = values.get("area")
    if isinstance(area, list) and len(area) == 4 and all(type(v) in (int, float) for v in area):
        x, y, w, h = area
        if 0 <= x < 1 and 0 <= y < 1 and MIN_AREA <= w <= 1 and MIN_AREA <= h <= 1:
            result["area"] = area
    return result


def rays(center, count, reach):
    """Lines through a vanishing point, evenly spread around it."""
    for i in range(count * 2):
        angle = math.pi * i / (count * 2)
        offset = QPointF(math.cos(angle), math.sin(angle)) * reach
        yield QLineF(center - offset, center + offset)


def lines(g, w, h):
    """Return the guide lines for an area of the given size."""
    kind, count = g["kind"], g["count"]
    if kind == 0:
        cell = w / count
        result = [QLineF(i * cell, 0, i * cell, h) for i in range(1, count)]
        return result + [QLineF(0, i * cell, w, i * cell) for i in range(1, math.ceil(h / cell))]
    if kind == 1:
        return [QLineF(w * i / 3, 0, w * i / 3, h) for i in (1, 2)] + [
            QLineF(0, h * i / 3, w, h * i / 3) for i in (1, 2)
        ]
    if kind == 2:
        return [
            QLineF(w / 2, 0, w / 2, h),
            QLineF(0, h / 2, w, h / 2),
            QLineF(0, 0, w, h),
            QLineF(w, 0, 0, h),
        ]
    x, y = w * g["x"] / 100, h * g["y"] / 100
    horizon = [QLineF(0, y, w, y)]
    if kind == 3:
        return horizon + list(rays(QPointF(x, y), count, w + h))
    # The two points lie outside the area, which keeps the perspective calm.
    return horizon + [
        line for px in (x - w * 0.75, x + w * 0.75) for line in rays(QPointF(px, y), count, 3 * (w + h))
    ]


class Guides(Overlay):
    def __init__(self, follower):
        super().__init__()
        self.follower = follower
        self.g = load(None)

    def apply(self, g, screen):
        """Show or hide the guides on a QScreen according to the settings."""
        self.g = g
        if not g["on"]:
            self.hide()
            return
        full = screen.geometry()
        # The Krita canvas itself is the area, wherever it moves.
        x, y, w, h = (0, 0, 1, 1) if self.image() else g["area"]
        rect = QRect(
            full.x() + round(x * full.width()),
            full.y() + round(y * full.height()),
            round(w * full.width()),
            round(h * full.height()),
        )
        self.setScreen(screen)
        self.setGeometry(rect.intersected(full))
        self.show()
        self.update()

    def image(self):
        """Return the matrix from the Krita image to the screen, if it is followed."""
        return self.follower.image() if self.g["follow"] else None

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self.g["opacity"] / 100)
        matrix = self.image()
        if matrix:
            w, h = self.follower.view.size
            page = QPainterPath()
            page.addPolygon(matrix.map(QPolygonF(QRectF(0, 0, w, h))))
            p.setClipPath(page)
            canvas = self.follower.rect()
            if canvas is not None:
                p.setClipRect(canvas, Qt.IntersectClip)
            found = [matrix.map(line) for line in lines(self.g, w, h)]
        else:
            found = lines(self.g, self.width(), self.height())
        # A dark edge keeps the lines visible on both white and dark canvases.
        for color, width in ((QColor(0, 0, 0, 110), 3), (QColor(ACC), 1.2)):
            p.setPen(QPen(color, width))
            p.drawLines(found)


class AreaPicker(QWidget):
    """Dims the screen and lets the user drag a frame around the canvas."""

    def __init__(self, parent, screen, done):
        super().__init__(parent, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setCursor(Qt.CrossCursor)
        self.done = done
        self.start = self.end = None
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.showFullScreen()
        self.activateWindow()

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(16, 22, 32, 150))
        p.setPen(QColor(INK))
        p.setFont(QFont("Segoe UI", 16))
        p.drawText(self.rect(), Qt.AlignCenter, "Обведите холст рамкой\n\nEsc для отмены")
        if self.start is not None:
            p.setPen(QPen(QColor(ACC), 2))
            p.setBrush(QColor(105, 230, 202, 40))
            p.drawRect(QRectF(self.start, self.end).normalized())

    def mousePressEvent(self, e):
        self.start = self.end = e.position()
        self.update()

    def mouseMoveEvent(self, e):
        if self.start is not None:
            self.end = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        if self.start is None:
            return
        r = QRectF(self.start, e.position()).normalized().intersected(QRectF(self.rect()))
        self.start = None
        w, h = self.width(), self.height()
        if r.width() < w * MIN_AREA or r.height() < h * MIN_AREA:
            self.update()
            return
        self.close()
        self.done([r.x() / w, r.y() / h, r.width() / w, r.height() / h])

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
