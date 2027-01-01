"""Short animations: a model that assembles itself and smooth changes of pose and view."""

import copy
import ctypes
import math
import sys
import time

from PySide6.QtCore import QObject, QRectF, QTimer

from contour.core import editing, skeleton
from contour.core.figures import BODY, HEAD
from contour.ui.drawing import ease

APPEAR, MORPH = 1000, 260  # Milliseconds.
WHO = ("kind", "head", "body")


def wanted():
    """Does Windows show animations? Some people turn them off because they feel sick."""
    if sys.platform != "win32":
        return True
    on = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)
    return bool(on.value)


def who(f):
    return tuple(f[k] for k in WHO)


def blend(a, c, t):
    """Return a model between two states of one character."""
    g = dict(c)
    for key in ("yaw", "roll"):
        g[key] = a[key] + ((c[key] - a[key] + 180) % 360 - 180) * t
    g["pitch"] = a["pitch"] + (c["pitch"] - a["pitch"]) * t
    for key in ("muzzle", "ears", "horns", "neck", "tail", "wings"):
        if a[key] and c[key]:  # Zero means that the part does not exist.
            g[key] = a[key] + (c[key] - a[key]) * t
    if c["kind"] in (HEAD, BODY):
        old, new = skeleton.solve(a), skeleton.solve(c)
        g["custom"] = copy.deepcopy(c["custom"])
        for name, bone in new.bones.items():
            if name not in old.local or editing.is_extra(c, name):
                continue
            x, y = old.local[name], new.local[name]
            if math.dist(x, y) < 0.002:
                continue
            way = tuple(p + (q - p) * t for p, q in zip(x, y))
            if math.hypot(*way) > 0.05:
                editing.entry(g["custom"], bone.key, "pose")[name] = skeleton.unit(way)
    return g


class Motion(QObject):
    """One animation of one view. Any touch of the model ends it."""

    allowed = True  # Tests and screenshots need the final picture at once.

    def __init__(self, parent, show):
        super().__init__(parent)
        self.show = show
        self.length, self.begin = 0, 0.0
        self.source = self.box = None
        self.timer = QTimer(self)
        self.timer.setInterval(15)
        self.timer.timeout.connect(self.tick)

    def start(self, f, source=None, box=None):
        """Assemble the model f, or turn the source into it."""
        if not (self.allowed and f["motion"] and wanted()):
            return
        self.source, self.box = source, box
        self.length, self.begin = MORPH if source else APPEAR, time.perf_counter()
        self.timer.start()

    def jump(self, before, f, box=None):
        """The model has changed at once: show the way if it is the same character."""
        self.start(f, before if who(before) == who(f) else None, box)

    def tick(self):
        if self.passed() >= 1:
            self.timer.stop()
        self.show()

    def stop(self):
        if self.timer.isActive():
            self.timer.stop()
            self.show()

    @property
    def active(self):
        return self.timer.isActive()

    def passed(self):
        return (time.perf_counter() - self.begin) * 1000 / self.length if self.length else 1

    @property
    def grown(self):
        """Return how much of a new model is there."""
        return min(1.0, self.passed()) if self.active and not self.source else 1.0

    def frame(self, f):
        """Return the model to draw now."""
        if not self.active or not self.source or who(self.source) != who(f):
            return f
        return blend(self.source, f, ease(self.passed()))

    def fit(self, box):
        """Return the part of the model to show now."""
        if not self.active or not self.source or self.box is None:
            return box
        t = ease(self.passed())
        pairs = zip(self.box.getRect(), box.getRect())
        return QRectF(*(a + (c - a) * t for a, c in pairs))
