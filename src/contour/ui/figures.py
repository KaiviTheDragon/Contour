"""Models over the canvas: drawing, preview and turning them with the pen."""

import math
import re

from PySide6.QtCore import QPointF, QRect, QRectF, QSizeF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QTransform
from PySide6.QtWidgets import QMenu, QWidget

from contour.core import editing, posing, skeleton
from contour.core.figures import BODY, HEAD, points, scene, view
from contour.core.skeleton import PERSON, SCALED, WOLF
from contour.ui.drawing import GLOW, LINES, SHADES, SHAPE, Glow, bounds, figure_of, paint, render
from contour.ui.marking import Marking
from contour.ui.motion import Motion, who
from contour.ui.overlay import Overlay
from contour.ui.parts import ZONES, PartPanel, in_zone, title
from contour.ui.style import ACC, INK
from contour.ui.widgets import btn, combo, row, tool

KINDS = ["Голова", "Фигура", "Куб", "Цилиндр", "Шар и свет", "Шар с крестом", "Круг с крестом"]
HEADS = ["Человек", "Волк", "Лиса", "Кошка", "Кролик", "Дракон"]
BODIES = ["Человек", "Фурри", "Фурри-дракон", "Зверь", "Дракон"]
VIEWS = {
    "Анфас": (0, 0),
    "Три четверти": (40, 0),
    "Профиль": (90, 0),
    "Сзади": (180, 0),
    "Сверху": (30, -35),
    "Снизу": (30, 35),
}
# x, y and size are parts of the screen, size is a radius measured by its height.
DEFAULTS = {
    "on": False,
    "follow": True,
    "light": False,
    "detail": False,
    "zone": 0,  # Which points are shown, see ZONES.
    "shade": 1,  # How the model looks while it is edited, see SHADES.
    "solid": False,  # The same look over the canvas, otherwise only lines.
    "motion": True,
    "kind": 0,
    "opacity": 60,
    "x": 0.5,
    "y": 0.45,
    "size": 0.2,
    "yaw": 30,
    "pitch": 0,
    "roll": 0,
    "head": 0,
    "body": 0,
    "muzzle": 100,
    "ears": 100,
    "horns": 100,
    "neck": 100,
    "tail": 100,
    "wings": 100,
    "custom": {},
    "button": 0,
    "edit": 0,
}
RANGES = {
    "kind": (0, len(KINDS) - 1),
    "opacity": (5, 100),
    "x": (0, 1),
    "y": (0, 1),
    "size": (0.03, 0.8),
    "yaw": (-180, 180),
    "pitch": (-90, 90),
    "roll": (-180, 180),
    "head": (0, len(HEADS) - 1),
    "body": (0, len(BODIES) - 1),
    "muzzle": (20, 180),
    "ears": (0, 180),
    "horns": (0, 180),
    "neck": (60, 180),
    "tail": (0, 180),
    "wings": (0, 160),
    "zone": (0, len(ZONES) - 1),
    "shade": (0, len(SHADES) - 1),
    "button": (0, 8),
    "edit": (0, 8),
}
VIOLET, YELLOW, CORAL, DARK = "#b3a2ff", "#ffd166", "#ff9b85", "#0c2521"


def load(values):
    """Take known valid settings from the file, defaults for everything else."""
    result = dict(DEFAULTS, custom={})
    if isinstance(values, dict):
        custom = values.get("custom")
        if custom is None and isinstance(values.get("poses"), dict):  # Written by 0.11.
            custom = {key: {"pose": pose} for key, pose in values["poses"].items()}
        result["custom"] = skeleton.load_custom(custom)
        for key in ("on", "follow", "light", "detail", "solid", "motion"):
            if isinstance(values.get(key), bool):
                result[key] = values[key]
        for key, (low, high) in RANGES.items():
            v = values.get(key)
            smooth = isinstance(DEFAULTS[key], float) or key in ("yaw", "pitch", "roll")
            kinds = (int, float) if smooth else (int,)
            if type(v) in kinds and low <= v <= high:
                result[key] = v
        if "horns" not in values and result["head"] == SCALED:  # Before 0.19 a dragon had no ears.
            result["horns"], result["ears"] = result["ears"], 100
    return result


def choose_body(body, head):
    """Return changes for a new body, with a head that belongs to it."""
    if body == skeleton.HUMAN:
        head = PERSON
    elif body in skeleton.WINGED:
        head = SCALED
    elif head in (PERSON, SCALED):
        head = WOLF
    changes = {"body": body, "head": head}
    if body in skeleton.FERALS:
        changes.update(yaw=60, pitch=-10, roll=0)  # Animals read best from the side.
    return changes


def choose_zone(zone):
    """Return changes that show the points of one part of the body, with its small ones."""
    return {"zone": zone, "detail": True} if zone else {"zone": 0}


def choose_detail(on):
    """Return changes that show all small points, or only the main ones of the whole body."""
    return {"detail": True} if on else {"detail": False, "zone": 0}


def wrap(angle):
    return round((angle + 180) % 360 - 180, 1)


def turned(f, dx, dy, radius):
    """Return yaw and pitch after dragging the near side of the model."""
    yaw = wrap(f["yaw"] + math.degrees(dx / radius))
    pitch = max(-90, min(90, round(f["pitch"] - math.degrees(dy / radius), 1)))
    return {"yaw": yaw, "pitch": pitch}


def placed(center, radius):
    """Return the matrix from the model to the window."""
    return QTransform(radius, 0, 0, radius, center.x(), center.y())


def same(a, b):
    """Do two matrices put the model in the same place, to about a pixel?"""
    parts = zip((a.m11(), a.m12(), a.m21(), a.m22()), (b.m11(), b.m12(), b.m21(), b.m22()))
    return all(abs(x - y) < 0.2 for x, y in parts) and math.hypot(a.dx() - b.dx(), a.dy() - b.dy()) < 1


def tag(p, area, pos, text):
    """Write a short text on a dark plate, inside the area."""
    box = QRectF(p.fontMetrics().boundingRect(text)).adjusted(-8, -5, 8, 5)
    box.moveTopLeft(pos)
    box.moveLeft(max(4, min(box.left(), area.width() - box.width() - 4)))
    box.moveTop(max(4, min(box.top(), area.height() - box.height() - 4)))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(16, 22, 32, 225))
    p.drawRoundedRect(box, 6, 6)
    p.setPen(QColor(INK))
    p.drawText(box, Qt.AlignCenter, text)


class Points:
    """Choosing and dragging parts of the body. Shared by all views of the model."""

    REACH = 20

    def __init__(self, shop, side=False):
        self.shop = shop
        self.side = side  # Seen from the side, where depth becomes visible.
        self.ready = from_side(shop.f)  # What the small view shows: it follows a little later.
        self.name = None  # The part under the pressed pen.
        self.hover = None
        self.near = []
        self.away = {}  # Distances from the pen to the points near it.
        self.tapped = None  # Where the last tap was: there the chosen point stays first.
        self.start = self.last = QPointF()
        self.grip = (0, 0)
        self.moved = False
        self.again = False
        self.stopped = False  # A drag was taken back, the pen is still down.
        self.known = {}  # What moves with a point, for the current model.
        self.known_both = False

    @property
    def f(self):
        return self.ready if self.side else self.shop.f

    def shown(self, matrix):
        """Return the points of the model. A small head hides the points of its eyes."""
        f = self.f
        found = points(f)
        if self.side:  # The small picture is only for the chosen part.
            return {n: p for n, p in found.items() if n == self.shop.part}
        if f["kind"] not in (HEAD, BODY):
            return found
        s, reach = skeleton.solve(f), 1000
        size = s.scale * math.sqrt(abs(matrix.determinant()))
        if f["kind"] == BODY:
            reach = size
        turned = view(f)

        def clear(name):
            """Leave out points of a small head and those on its far side."""
            form = s.forms.get(name)
            if name == self.shop.part:
                return True
            if not in_zone(name, f["zone"]):
                return False
            if name[:-1] in skeleton.EYE_FORMS and size < (60 if f["zone"] else 110):
                return False
            if name.startswith("ear") and re.search("(Root|Low|High)[LR]", name) and size < 85:
                return False  # Too close to each other on a small ear.
            if form and form.key[0] == "h":
                return (
                    reach > 60
                    and turned(tuple(a - c for a, c in zip(s.joints[name], s.joints["head"])))[2]
                    > -0.3 * s.scale
                )
            if form and name[-1] in "LR":  # The far side of the body.
                return turned(form.world(form.out))[2] > -0.35
            return reach > 38 or not skeleton.is_eye(name)

        return {n: p for n, p in found.items() if clear(n)}

    def find(self, pos, matrix):
        """Return parts under the pen, the nearest first."""
        found, self.away = [], {}
        for name, (x, y, z) in self.shown(matrix).items():
            way = matrix.map(QPointF(x, y)) - pos
            distance = math.hypot(way.x(), way.y())
            if distance < self.REACH:
                # Points often overlap: prefer the gaze, the ends of limbs and the near side.
                first = name == "gaze" or name.startswith(("hand", "foot", "wrist", "x"))
                self.away[name] = distance
                found.append((round(distance / 6), not first, -z, name))
        return [name for *_, name in sorted(found)]

    def pick(self, pos, matrix):
        """Return the part that a press would take here. Hovering and pressing always agree."""
        self.near = near = self.find(pos, matrix)
        if not near:
            return None
        part, first = self.shop.part, self.away[near[0]]
        if part in near:
            tap = self.tapped and math.hypot(*(pos - self.tapped).toTuple()) < 6
            if tap or self.away[part] < first + 6:
                return part
        # Between two points the choice does not tremble.
        if self.hover in near and self.away[self.hover] < first + 4:
            return self.hover
        return near[0]

    def point(self, pos, matrix):
        """The pen hovers here. Returns whether another part is under it now."""
        before, self.hover = self.hover, self.pick(pos, matrix)
        return before != self.hover

    def press(self, pos, matrix):
        """Take a part. Returns whether there is one."""
        self.name = self.pick(pos, matrix)
        self.again = self.name is not None and self.name == self.shop.part
        self.start = self.last = pos
        self.moved = self.stopped = False
        self.shop.hold()
        if self.name:
            self.shop.choose(self.name)
            # The part keeps its distance to the pen while it is held.
            inside = matrix.inverted()[0].map(pos)
            x, y, _ = view(self.f)(skeleton.solve(self.f).joints[self.name])
            self.grip = x - inside.x(), -y - inside.y()
        return bool(self.name)

    def fixed(self):
        return self.shop.fixed(self.name)

    def move(self, pos, matrix):
        d = pos - self.start
        if self.fixed() or not self.moved and math.hypot(d.x(), d.y()) < 4:
            return
        self.moved = True
        inside, ok = matrix.inverted()
        if ok:
            now, before = inside.map(pos), inside.map(self.last)
            to = now.x() + self.grip[0], now.y() + self.grip[1]
            step = now.x() - before.x(), now.y() - before.y()
            self.last = pos
            self.shop.drag(self.name, to, step, self.f)

    def release(self):
        """A second tap on overlapping points takes the next one."""
        if self.name and not self.moved and self.again:
            self.shop.choose(self.near[(self.near.index(self.name) + 1) % len(self.near)])
        if self.name and not self.moved:
            self.tapped, self.hover = self.start, self.shop.part
        elif self.moved:
            self.tapped, self.hover = None, self.name
        self.name = None
        self.moved = self.stopped = False
        self.shop.drop()

    def cancel(self):
        """Take back the drag that goes on now. Returns whether there was one."""
        if not self.name or not self.moved:
            return False
        self.name, self.moved, self.stopped = None, False, True
        self.shop.drop(False)
        return True

    def nudge(self, key, fast, matrix):
        """Move the chosen part with the arrow keys, a pixel or ten at a time."""
        way = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(key)
        name = self.shop.part
        if not way or not name or self.name or self.shop.fixed(name):
            return False
        size = (10 if fast else 1) / math.sqrt(abs(matrix.determinant()))
        x, y, _ = view(self.f)(skeleton.solve(self.f).joints[name])
        step = way[0] * size, way[1] * size
        self.shop.drag(name, (x + step[0], -y + step[1]), step, self.f)
        return True

    def cursor(self, usual):
        """Return the usual sign for things that can be moved, over a point."""
        return usual if not self.hover or self.shop.fixed(self.hover) else Qt.SizeAllCursor

    def reaction(self, name):
        """Return the glow of everything that moves with a part, and whether both sides do."""
        shop = self.shop
        key = repr([name, shop.stretch, shop.mirror, shop.whole, *(self.f[k] for k in SHAPE)])
        if key not in self.known:
            found, both = shop.reaction(name, self.f)
            while len(self.known) > 30:
                self.known.pop(next(iter(self.known)))
            self.known[key] = Glow(found, self.f) if found else None, both
        return self.known[key]

    def change(self):
        """Return the glow of what this drag has moved, and of the places it came from."""
        now = scene(self.shop.f)
        before = scene({**self.shop.f, **self.shop.held[0]})
        new, old = now.without(before), before.without(now)
        if self.name:
            new = self.shop.trim(new, self.name, skeleton.solve(self.shop.f))
        return [Glow(part, self.f) if part else None for part in (new, old)]

    def words(self, name, both):
        """Say what will move, not only what is under the pen."""
        text = title(self.shop.f, name)
        if self.shop.fixed(name):
            return text + " · поворот модели"
        if both:
            text = text.replace("левая сторона", "обе стороны").replace("правая сторона", "обе стороны")
        if not self.shop.stretch and posing.limb_of(self.shop.f, name, self.shop.whole):
            if self.shop.f["body"] in skeleton.FERALS:
                text += " · тянет всю лапу"
            else:
                text += " · тянет всю руку" if name[:-1] in ("hand", "wrist") else " · тянет всю ногу"
        return text

    def beside(self, p, area, matrix, spot, text, lit):
        """Return a place for the name near the point, where it does not cover what is lit up."""
        box = QRectF(p.fontMetrics().boundingRect(text)).adjusted(-8, -5, 8, 5)
        w, h = box.width(), box.height()
        ways = [(16, -34), (16, 14), (-16 - w, -34), (-16 - w, 14), (-w / 2, -h - 22), (-w / 2, 22)]
        if lit:
            glow = matrix.mapRect(lit.box)
            ways += [(-w / 2, glow.top() - h - 10 - spot.y()), (-w / 2, glow.bottom() + 10 - spot.y())]
            ways += [(glow.right() + 10 - spot.x(), -h / 2), (glow.left() - 10 - w - spot.x(), -h / 2)]
            room = QRectF(area).adjusted(4, 4, -4, -4)
            for x, y in ways:
                place = QRectF(spot.x() + x, spot.y() + y, w, h)
                if room.contains(place) and not lit.covers(place, matrix):
                    return place.topLeft()
        return spot + QPointF(*ways[0])

    def shine(self, p, matrix, busy):
        """Light up what moves now, or what would move. Returns the glow and whether both sides do."""
        color = QColor(GLOW)
        name = self.name or self.hover or self.shop.part
        if busy or self.shop.f["kind"] not in (HEAD, BODY):
            return None, False
        both, lit = False, None
        if self.shop.held and self.shop.held[0]["custom"] != self.shop.f["custom"]:
            new, old = self.change()
            if old:
                old.paint(p, matrix, QColor(225, 232, 240, 130), 1.2, style=Qt.DashLine)
            if new:
                new.paint(p, matrix, color, 2.4, 95)
                lit = new
            other = editing.twin(self.name or "")
            if self.name and other in skeleton.solve(self.shop.f).joints:
                both = self.known_both
        elif name and name in skeleton.solve(self.shop.f).joints:
            glow, both = self.reaction(name)
            self.known_both = both
            if glow and not self.shop.fixed(name):
                lit = glow
                if name == self.name or name == self.hover:
                    glow.paint(p, matrix, color, 2, 62)
                else:  # Only chosen: a thin outline does not cover the drawing.
                    color.setAlpha(150)
                    glow.paint(p, matrix, color, 1.2)
        return lit, both

    def paint(self, p, matrix, area, size, busy=False):
        """busy is a model that turns or is not finished: then nothing is lit up."""
        lit, both = self.shine(p, matrix, busy)
        found = self.shown(matrix)
        places = {name: matrix.map(QPointF(x, y)) for name, (x, y, _) in found.items()}
        part = self.shop.part
        depths = [z for *_, z in found.values()] or [0]
        low, room = min(depths), max(0.2, max(depths) - min(depths))
        for name in sorted(found, key=lambda n: found[n][2]):
            color = QColor(
                YELLOW
                if name == "gaze"
                else VIOLET
                if name[0] == "x"
                else CORAL
                if skeleton.is_form(name)
                else ACC
            )
            near = (found[name][2] - low) / room  # Far points are smaller and darker.
            color = color.darker(round(190 - 90 * near))
            grow = 2.5 if name == part else 1.5 if name == self.hover else 0
            radius = size * (0.7 + 0.4 * near) * (0.85 if skeleton.is_form(name) else 1) + grow
            p.setPen(QPen(QColor(DARK), 1.5))
            p.setBrush(QColor("white") if name == part else QColor(GLOW) if name == self.hover else color)
            p.setOpacity(0.3 if self.moved and name != self.name else 1)  # The rest steps back.
            p.drawEllipse(places[name], radius, radius)
        p.setOpacity(1)
        if part in places:
            p.setPen(QPen(QColor("white"), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(places[part], size + 7, size + 7)
        name = self.name or self.hover or part
        if name in places and not self.side:
            text = self.words(name, both)
            tag(p, area, self.beside(p, area, matrix, places[name], text, lit), text)


def from_side(f):
    """The same model turned so that the viewer is on the right."""
    return {**f, "yaw": wrap(f["yaw"] + 90), "roll": 0}


class Sharp(QTimer):
    """Waits until the model rests: a fine filling takes longer than a frame."""

    def __init__(self, widget):
        super().__init__(widget)
        self.setSingleShot(True)
        self.ready = False
        self.widget = widget
        self.timeout.connect(self.finish)
        widget.shop.changed.connect(self.wait)
        self.start(150)

    def wait(self):
        self.ready = False
        self.start(150)

    def finish(self):
        self.ready = True
        self.widget.update()


class SideView(QWidget):
    """Small view from the side: here the pen moves parts to the viewer and away."""

    def __init__(self, shop, parent):
        super().__init__(parent)
        self.shop = shop
        self.points = Points(shop, side=True)
        self.box = None
        self.setToolTip("Вид сбоку: вправо — к вам, влево — от вас")
        # The main view comes first: this one follows a little later.
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.timeout.connect(self.refresh)
        shop.changed.connect(self.wait)
        shop.chosen.connect(self.refresh)
        self.refresh()

    def wait(self):
        if self.points.name or self.points.stopped:
            self.refresh()
        else:  # Starts again with every change: a second drawing would slow down the first.
            self.later.start(140)

    def refresh(self):
        self.later.stop()
        self.ready = self.points.ready = from_side(self.shop.f)
        self.setVisible(bool({"depth", "remove", "form"} & self.shop.abilities()))
        self.update()

    def matrix(self):
        """Show the model around the selected part, still while the pen is down."""
        if self.box is None or self.points.name is None:
            f = self.ready
            self.box = bounds(figure_of(f))
            spot = points(f).get(self.shop.part)
            if spot and f["kind"] == BODY:
                self.box = QRectF(spot[0] - 0.5, spot[1] - 0.5, 1, 1)
        room = 8
        radius = min(
            (self.width() - room) / max(self.box.width(), 0.1),
            (self.height() - room) / max(self.box.height(), 0.1),
        )
        middle = QPointF(self.width() / 2, self.height() / 2) - self.box.center() * radius
        return placed(middle, radius)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#343e4f"), 1))
        p.setBrush(QColor(16, 22, 32, 235))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 10, 10)
        p.setClipRect(self.rect().adjusted(3, 3, -3, -3))
        matrix = self.matrix()
        paint(p, self.ready, matrix, self.rect(), self.points.moved, self.shop.f["shade"])
        self.points.paint(p, matrix, self.rect(), 4, self.later.isActive())
        p.setPen(QColor(INK))
        p.setFont(QFont("Segoe UI", 8))
        p.drawText(self.rect().adjusted(8, 5, -8, -5), Qt.AlignTop | Qt.AlignLeft, "Сбоку")
        p.drawText(self.rect().adjusted(8, 5, -8, -5), Qt.AlignBottom | Qt.AlignRight, "к вам →")

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.later.isActive():
            self.refresh()
        matrix = self.matrix()
        # The selected part first: other points are close on a small picture.
        name = self.shop.part
        self.points.press(e.position(), matrix)
        if self.points.name is None and name:
            self.shop.choose(name)

    def mouseMoveEvent(self, e):
        if self.points.name:
            self.points.move(e.position(), self.matrix())

    def mouseReleaseEvent(self, e):
        self.points.release()
        self.update()


class FigureLayer(Overlay):
    """The finished model over the canvas.

    The window is only as large as the model: a transparent window over the whole
    screen would make Windows mix it with every frame of the drawing program.
    """

    STEP = 64  # The window grows in steps, or zooming would resize it all the time.

    def __init__(self, follower):
        super().__init__()
        self.follower = follower
        self.f = load(None)
        self.active = False
        self.full = QRect()  # The screen.
        self.matrix = QTransform()  # From the model to this window.
        self.clip = QRectF()
        self.picture = None  # Figure, matrix, area and image of the last sharp drawing.
        self.moving = False
        self.sharpen = QTimer(self)
        self.sharpen.setSingleShot(True)
        self.sharpen.timeout.connect(self.rest)
        self.motion = Motion(self, self.update)
        self.edited = False
        self.crisp = True  # Is the filling drawn finely?
        self.refine = QTimer(self)
        self.refine.setSingleShot(True)
        self.refine.timeout.connect(self.finish)

    def shade(self):
        return self.f["shade"] if self.f["solid"] else LINES

    def finish(self):
        self.crisp, self.picture = True, None
        self.update()

    def apply(self, f, screen, editing=False):
        self.f = f
        new = f["on"] and not editing and not self.active and not self.edited
        self.edited = editing
        self.active = f["on"] and not editing
        if not self.active:
            self.sharpen.stop()
            self.hide()
            return
        self.setScreen(screen)
        self.full = screen.geometry()
        if new:
            self.motion.start(dict(f))
        if self.shade():  # A fine filling waits until the sliders stop.
            self.crisp, self.picture = False, None
            self.refine.start(200)
        elif self.refine.isActive() or self.picture:
            self.refine.stop()
            self.picture = None
        self.settle()
        self.show()

    def rest(self):
        """The canvas has stopped. A pinned model stays a picture unless it is much larger now."""
        if self.f["light"] and self.picture:
            way = self.picture[1].inverted()[0] * self.matrix
            if 0.6 < math.sqrt(abs(way.determinant())) < 1.6:
                return
        self.settle()

    def settle(self):
        """Draw sharp lines in the exact place."""
        self.moving = False
        self.arrange()
        self.update()

    def follow(self):
        """The canvas has moved."""
        self.moving = True
        self.sharpen.start(120)
        if self.arrange():
            self.repaint()  # Together with the new place of the window.

    def arrange(self):
        """Put the window around the model. Returns whether the picture in it has changed."""
        w, h = self.full.width(), self.full.height()
        matrix = placed(QPointF(self.f["x"] * w, self.f["y"] * h), self.f["size"] * h)
        screen = QRectF(0, 0, w, h)
        clip = screen
        if self.f["follow"]:
            matrix *= self.follower.shift()
            canvas = self.follower.rect()
            if canvas is not None:
                clip = clip.intersected(canvas)
        # A circle around the model keeps the size of the window while the canvas turns.
        box = bounds(figure_of(self.f))
        center = matrix.map(box.center())
        across = math.hypot(box.width(), box.height()) * math.sqrt(abs(matrix.determinant())) + 16
        side = math.ceil(across / self.STEP) * self.STEP
        place = QRect(round(center.x() - side / 2), round(center.y() - side / 2), side, side)
        place = place.intersected(screen.toRect())
        if place.isEmpty() or not clip.intersects(QRectF(place)):
            place, clip = QRect(0, 0, 1, 1), QRectF()  # Out of sight.
        corner = QPointF(place.topLeft())
        matrix *= QTransform.fromTranslate(-corner.x(), -corner.y())
        clip = clip.translated(-corner).intersected(QRectF(0, 0, place.width(), place.height()))
        changed = not same(self.matrix, matrix) or clip != self.clip or place.size() != self.size()
        self.clip = clip
        if changed or not self.moving:
            self.matrix = matrix
        self.setGeometry(place.translated(self.full.topLeft()))
        return changed

    def paintEvent(self, e):
        if self.clip.isEmpty():
            return
        p = QPainter(self)
        p.setOpacity(self.f["opacity"] / 100)
        p.setClipRect(self.clip)
        self.paintModel(p, self.matrix)

    def paintModel(self, p, matrix):
        """Draw the model. While the canvas moves, the last drawing moves with it.

        A drawing takes a few frames, so lines become sharp again after a stop.
        """
        figure = figure_of(self.f)
        if self.motion.grown < 1:
            paint(p, self.f, matrix, self.rect(), False, self.shade(), True, self.motion.grown)
            return
        if self.picture and self.picture[0] is figure and self.picture[1] != matrix and self.moving:
            _, old, area, image = self.picture
            back, ok = old.inverted()
            way = back * matrix
            if ok and 0.4 < math.sqrt(abs(way.determinant())) < 2.5:
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                p.setTransform(way)
                p.drawImage(area.topLeft(), image)
                return
        if not self.picture or self.picture[0] is not figure or self.picture[1] != matrix:
            # Room around the screen, so that parts can move in from the side.
            w, h = self.full.width(), self.full.height()
            screen = QRectF(self.full).translated(-QPointF(self.pos()))
            area = matrix.mapRect(bounds(figure)).adjusted(-6, -6, 6, 6)
            if not self.f["light"] or max(area.width(), area.height()) > 3000:
                area = area.intersected(screen.adjusted(-w / 2, -h / 2, w / 2, h / 2))
            area = area.toAlignedRect()
            if area.isEmpty():
                return
            image = render(figure, matrix, area, self.devicePixelRatioF(), self.shade(), not self.crisp)
            self.picture = figure, matrix, area, image
        p.drawImage(self.picture[2].topLeft(), self.picture[3])


class FigurePreview(QWidget):
    """Model on the settings page. Dragging turns it, points change the pose."""

    MARGIN = 26

    def __init__(self, shop):
        super().__init__()
        self.shop = shop
        self.last = None
        self.travel = False
        self.points = Points(shop)
        self.box = None
        self.near = False  # Shows only the head of a whole figure.
        self.motion = Motion(self, self.update)
        self.sharp = Sharp(self)
        self.setFocusPolicy(Qt.ClickFocus)
        shop.jumped.connect(self.jump)
        self.fitted = None
        self.setMinimumSize(260, 260)
        self.setCursor(Qt.OpenHandCursor)
        self.setMouseTracking(True)
        shop.changed.connect(self.update)
        shop.chosen.connect(self.update)
        self.sideView = SideView(shop, self)
        shop.chosen.connect(self.placeSide)

    def placeSide(self):
        """Keep the small view away from the chosen point."""
        side, left = self.sideView, False
        found = self.points.shown(self.matrix()).get(self.shop.part)
        if found:
            spot = self.matrix().map(QPointF(*found[:2]))
            left = (
                spot.x() > self.width() - side.width() - 40 and spot.y() > self.height() - side.height() - 60
            )
        side.move(8 if left else self.width() - side.width() - 8, self.height() - side.height() - 8)

    def matrix(self):
        """Fit the model to the widget. It keeps still while the pen is down."""
        if self.box is None or self.last is None:
            self.box = bounds(figure_of(self.shop.f))
            if self.near and self.shop.f["kind"] == BODY:
                s = skeleton.solve(self.shop.f)
                x, y, _ = view(self.shop.f)(s.joints["head"])
                reach = s.scale * 2.6
                self.box = QRectF(x - reach, -y - reach, reach * 2, reach * 2)
        room = self.MARGIN * 2
        box = self.fitted = self.motion.fit(self.box)
        radius = min(
            (self.width() - room) / max(box.width(), 0.1),
            (self.height() - room) / max(box.height(), 0.1),
        )
        middle = QPointF(self.width() / 2, self.height() / 2) - box.center() * radius
        return placed(middle, radius)

    def jump(self, before):
        self.shop.seen = who(self.shop.f)
        self.motion.jump(before, self.shop.f, self.fitted)

    def showEvent(self, e):
        if self.shop.seen != who(self.shop.f):  # Once for every new character.
            self.motion.start(self.shop.f)
        self.shop.seen = who(self.shop.f)

    def resizeEvent(self, e):
        size = max(110, min(170, self.width() // 3))
        self.sideView.resize(size, size)
        self.placeSide()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#101620"))
        p.drawRoundedRect(self.rect(), 12, 12)
        p.setClipRect(self.rect())
        matrix = self.matrix()
        f, busy = self.shop.f, self.motion.active
        quick = self.travel or self.points.moved or bool(busy and self.motion.source)
        rough = quick or not self.sharp.ready
        paint(p, self.motion.frame(f), matrix, self.rect(), quick, f["shade"], rough, self.motion.grown)
        if not busy:
            self.points.paint(p, matrix, self.rect(), 3.5, self.travel)

    def mousePressEvent(self, e):
        if self.last is not None:
            return  # Another button during a drag.
        self.motion.stop()
        self.last = e.position()
        matrix = self.matrix()
        self.travel = False
        if e.button() == Qt.LeftButton:  # Other buttons only turn the model.
            self.points.press(self.last, matrix)

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self.last is None:
            if self.points.point(pos, self.matrix()):
                self.setCursor(self.points.cursor(Qt.OpenHandCursor))
                self.update()
            return
        if self.points.stopped:
            return
        if self.points.name and not self.points.fixed():
            self.points.move(pos, self.matrix())
            return
        d = pos - self.last
        if not self.travel and abs(d.x()) + abs(d.y()) < 3:
            return
        self.last = pos
        self.travel = True
        self.points.name = None
        self.shop.change(turned(self.shop.f, d.x(), d.y(), min(self.width(), self.height()) * 0.33))

    def mouseReleaseEvent(self, e):
        if e.buttons():
            return
        if self.last is not None and not self.points.name and not self.travel:
            self.shop.choose(None)
        self.points.release()
        self.last = None
        self.travel = False
        self.update()

    def leaveEvent(self, e):
        self.points.hover = None
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and (self.points.cancel() or self.sideView.points.cancel()):
            return
        if e.key() == Qt.Key_Z and not e.modifiers():
            self.shop.change({"shade": (self.shop.f["shade"] + 1) % len(SHADES)})
        elif not self.points.nudge(e.key(), bool(e.modifiers() & Qt.ShiftModifier), self.matrix()):
            super().keyPressEvent(e)


class FigureEditor(QWidget):
    """Places the model over the canvas with the pen or the mouse."""

    HANDLE = 15

    def __init__(self, parent, shop, screen, follower, poses, closed):
        super().__init__(parent, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.shop = shop
        self.follower = follower
        self.closed = closed
        self.mode = None
        self.before = None  # The place of the model when a drag began.
        self.drawn = None  # Where the model was drawn last while it moved.
        self.travel = False
        self.last = QPointF()
        self.points = Points(shop)
        self.motion = Motion(self, self.redraw)
        self.sharp = Sharp(self)
        shop.jumped.connect(self.jump)
        if not shop.f["on"]:
            self.motion.start(shop.f)
        self.bar = QWidget(self)
        views = btn("Ракурс", lambda: self.menu(views, VIEWS, self.look))
        self.poses = btn("Поза", lambda: self.menu(self.poses, poses(), shop.preset))
        self.styles = btn("Стиль", lambda: self.menu(self.styles, editing.STYLES, shop.style))
        self.detail = btn("Все точки", lambda: shop.change(choose_detail(self.detail.isChecked())))
        self.detail.setObjectName("tab")
        self.detail.setCheckable(True)
        self.zone = combo(ZONES, self.f["zone"], lambda i: shop.change(choose_zone(i)))
        self.zone.setToolTip("Какие точки показывать")
        self.shade = combo(SHADES, self.f["shade"], lambda i: shop.change({"shade": i}))
        self.shade.setToolTip("Как показать модель (Z)")
        self.back = tool(0xE7A7, "Отменить (Ctrl+Z)", shop.undo)
        self.again = tool(0xE7A6, "Вернуть (Ctrl+Shift+Z)", shop.redo)
        self.match = btn("По рисунку", self.mark)
        self.match.setToolTip("Отметьте на рисунке глаза, нос и уши: голова повернётся и подстроится сама")
        self.bar.setLayout(
            row(views, self.poses, self.styles, self.shade, self.zone, self.detail, self.match)
        )
        gone = btn("Убрать", self.remove)
        gone.setToolTip("Убрать модель с холста. Вернуть её можно кнопкой «На холст»")
        for button in (self.back, self.again, gone):
            self.bar.layout().addWidget(button)
        self.bar.layout().addWidget(btn("Готово", self.close, True))
        self.marking = None  # Marks on the drawing, while the head is being laid over it.
        self.markBar = QWidget(self)
        self.markBack = btn("Назад", lambda: self.marking.back())
        self.markSkip = btn("Не видно", lambda: self.marking.skip())
        finish = btn("Готово", lambda: self.marked(True), True)
        cancel = btn("Отмена", lambda: self.marked(False))
        self.markBar.setLayout(row(self.markBack, self.markSkip, cancel, finish))
        self.markBar.hide()
        self.panel = PartPanel(shop, self)
        self.panel.setFixedWidth(330)
        self.sideView = SideView(shop, self)
        self.sideView.setFixedSize(330, 260)
        shop.changed.connect(self.refresh)
        shop.chosen.connect(self.refresh)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.refresh()
        self.showFullScreen()
        self.activateWindow()

    @property
    def f(self):
        return self.shop.f

    def menu(self, button, names, choose):
        menu = QMenu(self)
        for name in names:
            menu.addAction(name, lambda n=name: choose(n))
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def remove(self):
        self.shop.change({"on": False})
        self.close()

    def mark(self):
        """Ask for places on the drawing and lay the head over them."""
        if self.f["kind"] == HEAD and not self.marking:
            self.shop.choose(None)
            self.points.hover = None
            self.marking = Marking(self)
            self.refresh()

    def marked(self, keep):
        if self.marking:
            self.marking.finish() if keep else self.marking.cancel()
            self.marking.deleteLater()
            self.marking = None
            self.refresh()

    def look(self, name):
        yaw, pitch = VIEWS[name]
        self.shop.leap({"yaw": yaw, "pitch": pitch, "roll": 0})

    def jump(self, before):
        self.motion.jump(before, self.f)

    def refresh(self):
        self.poses.setVisible(self.f["kind"] == BODY)
        self.styles.setVisible(self.f["kind"] in (HEAD, BODY))
        self.detail.setVisible(self.f["kind"] in (HEAD, BODY))
        self.detail.setChecked(self.f["detail"])
        self.zone.setVisible(self.f["kind"] in (HEAD, BODY))
        self.zone.blockSignals(True)
        self.zone.setCurrentIndex(self.f["zone"])
        self.zone.blockSignals(False)
        self.shade.setVisible(self.f["kind"] in (HEAD, BODY))
        self.shade.blockSignals(True)
        self.shade.setCurrentIndex(self.f["shade"])
        self.shade.blockSignals(False)
        self.match.setVisible(self.f["kind"] == HEAD)
        self.back.setEnabled(bool(self.shop.history))
        self.again.setEnabled(bool(self.shop.undone))
        self.bar.setVisible(not self.marking)
        self.markBar.setVisible(bool(self.marking))
        if self.marking:
            self.markBack.setEnabled(self.marking.step > 0)
            self.markSkip.setEnabled(self.marking.current() is not None)
            self.markBar.adjustSize()
            self.markBar.move((self.width() - self.markBar.width()) // 2, 24)
        self.bar.adjustSize()
        self.bar.move((self.width() - self.bar.width()) // 2, 24)
        self.panel.setVisible(self.shop.part is not None)
        if self.shop.part and self.mode is None:
            # The panel stays on the side opposite to the figure.
            self.panel.adjustSize()
            left = self.shift().map(self.center()).x() > self.width() / 2
            x = 24 if left else self.width() - self.panel.width() - 24
            y = max(24, (self.height() - self.panel.height() - self.sideView.height() - 12) // 2)
            self.panel.move(x, y)
            self.sideView.move(x, y + self.panel.height() + 12)
        self.redraw()

    def redraw(self):
        """Repaint only the model while it moves: the window is as large as the screen."""
        if not (self.mode or self.motion.active) or self.marking:
            self.drawn = None
            self.update()
            return
        shift = self.shift()
        matrix = placed(self.center(), self.radius()) * shift
        size, tilt = self.handles()
        r = self.radius()
        area = matrix.mapRect(bounds(figure_of(self.f, True)))
        if self.before is not None:  # The dashed outline of the old place.
            area |= matrix.mapRect(self.before)
        area |= shift.mapRect(QRectF(self.center() - QPointF(r, r), self.center() + QPointF(r, r)))
        for x, y, _ in self.points.shown(matrix).values():
            area |= QRectF(matrix.map(QPointF(x, y)), QSizeF(1, 1))
        for point in (size, tilt):
            area |= QRectF(shift.map(point), QSizeF(1, 1))
        # Room for handles and names of the points beside them.
        now = area.adjusted(-340, -50, 340, 50).toAlignedRect()
        if self.drawn is None:
            self.update()
        else:
            self.update(now | self.drawn)
        self.drawn = now

    def shift(self):
        return self.follower.shift() if self.f["follow"] else QTransform()

    def center(self):
        return QPointF(self.f["x"] * self.width(), self.f["y"] * self.height())

    def radius(self):
        return self.f["size"] * self.height()

    def handles(self):
        """Return the positions of the size and tilt handles."""
        c, r = self.center(), self.radius() * 1.5
        a = math.radians(self.f["roll"])
        way = QPointF(math.sin(a) * r, -math.cos(a) * r)
        room = QRectF(self.rect()).adjusted(20, 90, -20, -20)  # Not under the buttons at the top.
        k = next((k for k in (1, 0.9, 0.8) if room.contains(self.shift().map(c + way * k))), 0.7)
        return c + QPointF(r * 0.75, r * 0.75), c + way * k

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # Windows sends clicks on fully transparent pixels to the program below.
        p.fillRect(e.rect(), QColor(16, 22, 32, 20 if self.marking else 70))
        shift = self.shift()
        matrix = placed(self.center(), self.radius()) * shift
        if self.marking:  # Until there are enough marks the old model would only be in the way.
            if self.marking.fitted:
                paint(p, self.f, matrix, self.rect())
            self.marking.paint(p, shift)
            return
        busy = self.motion.active
        quick = bool(self.mode and (self.travel or self.points.moved)) or bool(busy and self.motion.source)
        p.setOpacity(1 if self.f["shade"] == LINES else 0.85)  # The drawing below stays visible.
        rough = quick or not self.sharp.ready
        look = self.f["shade"], rough, self.motion.grown
        paint(p, self.motion.frame(self.f), matrix, self.rect(), quick, *look)
        p.setOpacity(1)
        size, tilt = (shift.map(point) for point in self.handles())
        center = shift.map(self.center())
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(ACC), 1, Qt.DotLine))
        p.drawEllipse(center, self.radius(), self.radius())
        p.drawLine(center, tilt)
        p.setFont(QFont("Segoe UI", 11))
        if not busy:
            self.points.paint(p, matrix, self.rect(), 5, self.travel)
        for point, text in ((size, "Размер"), (tilt, "Наклон")):
            p.setPen(QPen(QColor(DARK), 2))
            p.setBrush(QColor(ACC))
            p.drawEllipse(point, self.HANDLE, self.HANDLE)
            tag(p, self.rect(), point + QPointF(self.HANDLE + 8, -14), text)
        text = "Внутри круга — поворот, снаружи или колёсиком — перенос."
        if self.f["kind"] in (HEAD, BODY):
            text = "Коснитесь точки, чтобы изменить часть тела, или тяните её. " + text
        p.setFont(QFont("Segoe UI", 12))
        width = p.fontMetrics().horizontalAdvance(text) + 16
        tag(p, self.rect(), QPointF((self.width() - width) / 2, self.height() - 60), text)

    def inside(self, pos):
        """Return the position as it was before the canvas moved."""
        return self.shift().inverted()[0].map(pos)

    def matrix(self):
        return placed(self.center(), self.radius())

    def mousePressEvent(self, e):
        if self.mode:
            return  # Another button during a drag.
        self.motion.stop()
        pos = self.inside(e.position())
        if self.marking:
            if e.button() == Qt.LeftButton:
                self.mode = "mark"
                self.marking.press(pos, math.sqrt(abs(self.shift().determinant())))
            return
        self.last = pos
        self.travel = False
        self.before = QRectF(bounds(figure_of(self.f, True)))
        if e.button() != Qt.LeftButton:
            # The wheel button moves the picture in drawing programs, here it moves the model.
            self.mode = "move"
            return

        def far(point):
            return math.hypot(pos.x() - point.x(), pos.y() - point.y())

        size, tilt = self.handles()
        # Points come first: a long tail or a wing may lie under a round handle.
        reach = min((far(size), "size"), (far(tilt), "tilt"))
        if reach[0] < self.HANDLE:
            self.mode = reach[1]
        elif self.points.press(pos, self.matrix()):
            self.mode = "pose"
        elif reach[0] < self.HANDLE * 2:
            self.mode = reach[1]
        else:
            self.mode = "turn" if far(self.center()) < self.radius() else "move"

    def mouseMoveEvent(self, e):
        pos, c = self.inside(e.position()), self.center()
        if self.marking:
            if self.mode:
                self.marking.move(pos)
            else:
                self.marking.hover(e.position())
            return
        if self.mode is None:
            if self.points.point(pos, self.matrix()):
                self.setCursor(self.points.cursor(Qt.ArrowCursor))
                self.update()
            return
        if self.points.stopped:
            return
        d = pos - self.last
        if self.mode == "pose" and not self.points.fixed():
            self.points.move(pos, self.matrix())
            return
        if not self.travel and abs(d.x()) + abs(d.y()) < 3:
            return
        self.travel = True
        if self.mode == "pose":
            self.mode = "turn"
            self.points.name = None
        if self.mode == "turn":
            self.shop.change(turned(self.f, d.x(), d.y(), self.radius()))
        elif self.mode == "move":
            x = self.f["x"] + d.x() / self.width()
            y = self.f["y"] + d.y() / self.height()
            self.shop.change({"x": max(0.0, min(1.0, x)), "y": max(0.0, min(1.0, y))})
        elif self.mode == "size":
            self.resizeTo(math.hypot(pos.x() - c.x(), pos.y() - c.y()) / (1.5 * 0.75 * math.sqrt(2)))
        else:
            self.shop.change({"roll": wrap(math.degrees(math.atan2(pos.x() - c.x(), c.y() - pos.y())))})
        self.last = pos

    def mouseReleaseEvent(self, e):
        if e.buttons():
            return
        if self.marking:
            self.mode = None
            self.marking.release()
            return
        if self.mode in ("turn", "move") and not self.travel:
            self.shop.choose(None)
        self.mode = None
        self.points.release()
        self.refresh()

    def wheelEvent(self, e):
        if self.mode or self.marking:
            return  # The wheel often slips while it is held down.
        self.resizeTo(self.radius() * 1.0008 ** e.angleDelta().y())

    def resizeTo(self, radius):
        low, high = RANGES["size"]
        self.shop.change({"size": max(low, min(high, radius / self.height()))})

    def keyPressEvent(self, e):
        if self.marking:
            if e.key() in (Qt.Key_Backspace, Qt.Key_Z):
                self.marking.back()
            elif e.key() == Qt.Key_Space:
                self.marking.skip()
            elif e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
                self.marked(e.key() != Qt.Key_Escape)
        elif e.key() == Qt.Key_Z and e.modifiers() & Qt.ControlModifier:
            self.shop.redo() if e.modifiers() & Qt.ShiftModifier else self.shop.undo()
        elif e.key() == Qt.Key_Y and e.modifiers() & Qt.ControlModifier:
            self.shop.redo()
        elif e.key() == Qt.Key_Z:
            self.shop.change({"shade": (self.f["shade"] + 1) % len(SHADES)})
        elif self.points.nudge(e.key(), bool(e.modifiers() & Qt.ShiftModifier), self.matrix()):
            pass
        elif e.key() == Qt.Key_Escape and (self.points.cancel() or self.sideView.points.cancel()):
            pass  # The first press takes the drag back, the next one closes the editor.
        elif e.key() == Qt.Key_Delete and "remove" in self.shop.abilities():
            self.shop.remove()
        elif e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            self.close()

    def closeEvent(self, e):
        self.marked(True)
        self.closed()
