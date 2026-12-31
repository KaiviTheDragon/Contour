"""Keeps models and guides in place on the Krita canvas while it moves."""

import math

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QTransform

from contour.core.canvas_link import NAME, CanvasLink


def local(left, top, ratio):
    """Physical screen pixels to the coordinates of a window that fills the screen."""
    return QTransform.fromTranslate(-left, -top) * QTransform.fromScale(1 / ratio, 1 / ratio)


class Follower(QObject):
    moved = Signal()

    def __init__(self, name=NAME):
        super().__init__()
        self.link = CanvasLink(name)
        self.view = None
        self.matrix = QTransform()
        self.anchors = {}
        self.screen = QTransform()  # From local().
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.poll)

    def run(self, on):
        if on and not self.timer.isActive():
            self.timer.start(12)
            self.poll()
        elif not on:
            self.timer.stop()

    def poll(self):
        """Read the canvas. Without fresh data everything stays where it is."""
        self.link.ask()
        view = self.link.read()
        if view is None or not view.fresh:
            return
        old, self.view = self.view, view
        if old is None or old[1:] != view[1:]:
            self.matrix = QTransform(*view.matrix)
            self.moved.emit()

    def setScreen(self, screen):
        if screen != self.screen:
            self.screen = screen
            self.anchors.clear()

    def image(self):
        """Return the matrix from image pixels to the screen window, or None."""
        return self.matrix * self.screen if self.view else None

    def rect(self):
        """Return the visible part of the canvas in the screen window, or None."""
        if self.view and self.view.fresh:
            return self.screen.mapRect(QRectF(*self.view.rect))
        return None

    def shift(self):
        """Return how the canvas has moved since the model was placed on it."""
        if self.view is None:
            return QTransform()
        start = self.anchors.setdefault(self.view.document, self.matrix)
        back, ok = start.inverted()
        inside, _ = self.screen.inverted()
        return inside * back * self.matrix * self.screen if ok else QTransform()

    def anchor(self, shift=None):
        """Start again from the current canvas, with a given remaining shift."""
        self.anchors.clear()
        if self.view:
            inside, _ = self.screen.inverted()
            back, _ = (self.screen * (shift or QTransform()) * inside).inverted()
            self.anchors[self.view.document] = self.matrix * back


def settle(shift, x, y, size, roll):
    """Turn a shift into a new place, size and tilt of the model.

    A mirrored canvas leaves a mirror shift around the new place.
    """
    a, b, c, d = shift.m11(), shift.m12(), shift.m21(), shift.m22()
    area = a * d - b * c
    center = shift.map(QPointF(x, y))
    size *= math.sqrt(abs(area))
    if area >= 0:
        return center, size, roll + math.degrees(math.atan2(b, a)), False
    return center, size, roll - math.degrees(math.atan2(-b, -a)), True


def mirror(center):
    """Return the shift of a mirrored canvas around a point."""
    x, y = center.x(), center.y()
    return QTransform.fromTranslate(-x, -y) * QTransform.fromScale(-1, 1) * QTransform.fromTranslate(x, y)
