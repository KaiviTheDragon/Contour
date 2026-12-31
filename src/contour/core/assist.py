"""Drawing helpers: straight lines and speed-dependent smoothing.

Qt-independent, shared with the Krita plugin like pen_response.py. Points are
any objects with x() and y() whose class can be created from two numbers.
"""

import math

# Button numbers start at 1, 0 switches the helper off. Step 0 means any angle.
DEFAULTS = {"adaptive": False, "lineButton": 0, "lineStep": 15}
STEPS = (15, 30, 45, 0)
START = 24  # Pixels to travel before the direction is chosen.
SPEED = 12  # Pixels between two points at which smoothing drops by half.


def options(values):
    """Return valid helper settings; profiles made before 0.9 do not have them."""
    found = {k: values.get(k, v) for k, v in DEFAULTS.items()}
    if (
        type(found["adaptive"]) is not bool
        or type(found["lineButton"]) is not int
        or not 0 <= found["lineButton"] <= 8
        or found["lineStep"] not in STEPS
    ):
        raise ValueError("assist")
    return found


def held(mask, s):
    """Whether the straight line button is down in the tablet's button mask."""
    return bool(s["lineButton"] and mask & 1 << (s["lineButton"] - 1))


def smoothing(pos, prev, s):
    """Return how much of the previous position to keep, 0..1."""
    if not s.get("adaptive"):
        return s["smooth"] / 110
    # Stronger than the plain slider for slow careful lines, weaker for fast ones.
    strength = min(0.94, s["smooth"] * 1.6 / 110)
    distance = math.hypot(pos.x() - prev.x(), pos.y() - prev.y())
    return strength * SPEED / (SPEED + distance)


class StraightLine:
    """Keeps a stroke on one line through its anchor until the pen is lifted."""

    def __init__(self, anchor, step):
        self.anchor = anchor
        self.step = step
        self.direction = None

    def apply(self, pos):
        """Return the point on the line, or None while the direction is unknown."""
        x, y = pos.x() - self.anchor.x(), pos.y() - self.anchor.y()
        if self.direction is None:
            if math.hypot(x, y) < START:
                return None
            angle = math.atan2(y, x)
            if self.step:
                step = math.radians(self.step)
                angle = round(angle / step) * step
            self.direction = math.cos(angle), math.sin(angle)
        u, v = self.direction
        along = x * u + y * v
        return type(pos)(self.anchor.x() + along * u, self.anchor.y() + along * v)
