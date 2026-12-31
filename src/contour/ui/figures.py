"""Models over the canvas: drawing, preview and turning them with the pen."""

import json
import math
import re

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import QMenu, QWidget

from contour.core import editing, hidden, skeleton
from contour.core.figures import BODY, HEAD, build, points, view
from contour.core.skeleton import PERSON, SCALED, WOLF
from contour.ui.marking import Marking
from contour.ui.overlay import Overlay
from contour.ui.parts import PartPanel, title
from contour.ui.style import ACC, INK
from contour.ui.widgets import btn, row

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
        for key in ("on", "follow", "light", "detail"):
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


SHAPE = (
    "kind",
    "head",
    "body",
    "muzzle",
    "ears",
    "horns",
    "neck",
    "tail",
    "wings",
    "custom",
    "yaw",
    "pitch",
    "roll",
)
built = {}


def polygon(points):
    return QPolygonF([QPointF(x, y) for x, y in points])


def outline(masks):
    """Join shapes into one path, a thousand times larger: Qt drops tiny details."""
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    for mask in masks:
        area = sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(mask, mask[1:] + mask[:1]))
        mx, my = (sum(v) / len(mask) for v in zip(*mask))
        shape = []
        for x, y in mask if area > 0 else mask[::-1]:
            # A hair larger: shapes that only touch leave cracks between them.
            k = 1000 + 3 / max(math.hypot(x - mx, y - my), 0.003)
            shape.append((mx * 1000 + (x - mx) * k, my * 1000 + (y - my) * k))
        path.addPolygon(polygon(shape))
        path.closeSubpath()
    return path.simplified()


class Drawing:
    """A built model ready for Qt: only the visible lines, in the model's own units."""

    def __init__(self, f):
        figure = build(f)
        self.solid = bool(figure.solids)
        self.shadow = polygon(figure.shadow)
        if self.solid:
            contours = []
            for i, part in enumerate(figure.parts):
                for shape in outline(part.masks).toSubpathPolygons() if part.masks else []:
                    shape = [(p.x() / 1000, p.y() / 1000) for p in shape]
                    area = sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(shape, shape[1:]))
                    around = sum(math.dist(a, b) for a, b in zip(shape, shape[1:]))
                    if abs(area) > around * 0.016:  # Joints of shapes may leave thin cracks.
                        contours.append((i, shape))
            lines = [
                (i, points, strong)
                for i, part in enumerate(figure.parts)
                for points, front, strong in part.lines
                if front
            ]
            found = hidden.visible(figure.solids, contours, lines)
            self.lines = [(polygon(points), True, strong) for points, strong in found]
        else:
            self.lines = [
                (polygon([p[:2] for p in points]), front, strong) for points, front, strong in figure.lines
            ]
        boxes = [line.boundingRect() for line, *_ in self.lines]
        self.box = QRectF(
            QPointF(min(b.left() for b in boxes), min(b.top() for b in boxes)),
            QPointF(max(b.right() for b in boxes), max(b.bottom() for b in boxes)),
        )


def figure_of(f):
    """Build the model once for all windows that show it."""
    key = json.dumps([f[k] for k in SHAPE])
    if key not in built:
        while len(built) > 3:  # The main view, the side view and their previous states.
            built.pop(next(iter(built)))
        built[key] = Drawing(f)
    return built[key]


def bounds(figure):
    """Return the rectangle around the model in its own units."""
    return QRectF(figure.box)


def paint(p, f, matrix, clip):
    """Draw the model. Near parts hide far ones, the canvas stays visible through all."""
    figure = figure_of(f)
    area = matrix.mapRect(bounds(figure)).adjusted(-6, -6, 6, 6).intersected(QRectF(clip)).toAlignedRect()
    if not area.isEmpty():
        p.drawImage(area.topLeft(), render(figure, matrix, area, p.device().devicePixelRatioF()))


def render(figure, matrix, area, ratio):
    """Return a picture of the given area of the window."""
    image = QImage(area.size() * ratio, QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.transparent)

    q = QPainter(image)
    q.setRenderHint(QPainter.Antialiasing)
    q.translate(-area.topLeft())
    if not figure.shadow.isEmpty():
        path = QPainterPath()
        path.addPolygon(matrix.map(figure.shadow))
        q.fillPath(path, QColor(40, 60, 90, 120))
    dark = QColor(0, 0, 0, 120)
    lines = [(matrix.map(points), front, strong) for points, front, strong in figure.lines]
    for edge in (True, False):
        for line, front, strong in lines:
            width = (2.1 if figure.solid else 1.7) if strong and front else 1.0
            color = dark if edge else QColor(ACC)
            if edge:
                width += 1.5
            elif not front:
                color.setAlpha(185)
            elif not strong and figure.solid:
                color.setAlpha(190)
            style = Qt.SolidLine if front else Qt.DashLine
            q.setPen(QPen(color, width, style, Qt.RoundCap, Qt.RoundJoin))
            q.drawPolyline(line)
    q.end()
    return image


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
        self.name = None  # The part under the pressed pen.
        self.hover = None
        self.near = []
        self.start = self.last = QPointF()
        self.grip = (0, 0)
        self.moved = False
        self.again = False

    @property
    def f(self):
        return from_side(self.shop.f) if self.side else self.shop.f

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
            if name.startswith("ear") and re.search("(Root|Low|High)[LR]", name) and size < 85:
                return False  # Too close to each other on a small ear.
            if form and form.key[0] == "h":
                return (
                    reach > 60
                    and turned(tuple(a - c for a, c in zip(s.joints[name], s.joints["head"])))[2]
                    > -0.3 * s.scale
                )
            return reach > 38 or not skeleton.is_eye(name)

        return {n: p for n, p in found.items() if clear(n)}

    def find(self, pos, matrix):
        """Return parts under the pen, the nearest first."""
        found = []
        for name, (x, y, z) in self.shown(matrix).items():
            way = matrix.map(QPointF(x, y)) - pos
            distance = math.hypot(way.x(), way.y())
            if distance < self.REACH:
                # Points often overlap: prefer the gaze, the ends of limbs and the near side.
                first = name == "gaze" or name.startswith(("hand", "foot", "wrist", "x"))
                found.append((round(distance / 6), not first, -z, name))
        return [name for *_, name in sorted(found)]

    def press(self, pos, matrix):
        """Take a part. Returns whether there is one."""
        self.near = self.find(pos, matrix)
        self.again = self.shop.part in self.near
        self.name = self.shop.part if self.again else self.near[0] if self.near else None
        self.start = self.last = pos
        self.moved = False
        if self.name:
            self.shop.choose(self.name)
            # The part keeps its distance to the pen while it is held.
            inside = matrix.inverted()[0].map(pos)
            x, y, _ = view(self.f)(skeleton.solve(self.f).joints[self.name])
            self.grip = x - inside.x(), -y - inside.y()
        return bool(self.name)

    def fixed(self):
        """Hips and a separate head have nothing to turn around: they turn the model."""
        return self.name == "root" or self.name == "head" and self.shop.f["kind"] == HEAD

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
        self.name = None

    def paint(self, p, matrix, area, size):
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
            p.setBrush(QColor("white") if name == part else color)
            p.drawEllipse(places[name], radius, radius)
        if part in places:
            p.setPen(QPen(QColor("white"), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(places[part], size + 7, size + 7)
        name = self.hover or part
        if name in places and not self.side:
            tag(p, area, places[name] + QPointF(16, -34), title(self.shop.f, name))


def from_side(f):
    """The same model turned so that the viewer is on the right."""
    return {**f, "yaw": wrap(f["yaw"] + 90), "roll": 0}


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
        if self.points.name:
            self.refresh()
        elif not self.later.isActive():
            self.later.start(90)

    def refresh(self):
        self.setVisible(bool({"depth", "remove", "form"} & self.shop.abilities()))
        self.update()

    def matrix(self):
        """Show the model around the selected part, still while the pen is down."""
        if self.box is None or self.points.name is None:
            f = from_side(self.shop.f)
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
        paint(p, from_side(self.shop.f), matrix, self.rect())
        self.points.paint(p, matrix, self.rect(), 4)
        p.setPen(QColor(INK))
        p.setFont(QFont("Segoe UI", 8))
        p.drawText(self.rect().adjusted(8, 5, -8, -5), Qt.AlignTop | Qt.AlignLeft, "Сбоку")
        p.drawText(self.rect().adjusted(8, 5, -8, -5), Qt.AlignBottom | Qt.AlignRight, "к вам →")

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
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

    def apply(self, f, screen, editing=False):
        self.f = f
        self.active = f["on"] and not editing
        if not self.active:
            self.sharpen.stop()
            self.hide()
            return
        self.setScreen(screen)
        self.full = screen.geometry()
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
            self.picture = figure, matrix, area, render(figure, matrix, area, self.devicePixelRatioF())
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
        self.setMinimumSize(260, 260)
        self.setCursor(Qt.OpenHandCursor)
        self.setMouseTracking(True)
        shop.changed.connect(self.update)
        shop.chosen.connect(self.update)
        self.sideView = SideView(shop, self)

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
        radius = min(
            (self.width() - room) / max(self.box.width(), 0.1),
            (self.height() - room) / max(self.box.height(), 0.1),
        )
        middle = QPointF(self.width() / 2, self.height() / 2) - self.box.center() * radius
        return placed(middle, radius)

    def resizeEvent(self, e):
        size = max(110, min(170, self.width() // 3))
        self.sideView.setGeometry(self.width() - size - 8, self.height() - size - 8, size, size)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#101620"))
        p.drawRoundedRect(self.rect(), 12, 12)
        p.setClipRect(self.rect())
        matrix = self.matrix()
        paint(p, self.shop.f, matrix, self.rect())
        self.points.paint(p, matrix, self.rect(), 3.5)

    def mousePressEvent(self, e):
        matrix = self.matrix()
        if self.last is not None:
            return  # Another button during a drag.
        self.last = e.position()
        self.travel = False
        if e.button() == Qt.LeftButton:  # Other buttons only turn the model.
            self.points.press(self.last, matrix)

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self.last is None:
            near = self.points.find(pos, self.matrix())
            hover = near[0] if near else None
            if hover != self.points.hover:
                self.points.hover = hover
                self.update()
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
        self.update()

    def leaveEvent(self, e):
        self.points.hover = None
        self.update()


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
        self.travel = False
        self.last = QPointF()
        self.points = Points(shop)
        self.bar = QWidget(self)
        views = btn("Ракурс", lambda: self.menu(views, VIEWS, self.look))
        self.poses = btn("Поза", lambda: self.menu(self.poses, poses(), shop.preset))
        self.styles = btn("Стиль", lambda: self.menu(self.styles, editing.STYLES, shop.style))
        self.detail = btn("Все точки", lambda: shop.change({"detail": self.detail.isChecked()}))
        self.detail.setCheckable(True)
        self.back = btn("Отменить", shop.undo)
        self.match = btn("По рисунку", self.mark)
        self.match.setToolTip("Отметьте на рисунке глаза, нос и уши: голова повернётся и подстроится сама")
        self.bar.setLayout(row(views, self.poses, self.styles, self.detail, self.match, self.back))
        gone = btn("Убрать", self.remove)
        gone.setToolTip("Убрать модель с холста. Вернуть её можно кнопкой «На холст»")
        self.bar.layout().addWidget(gone)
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
        self.shop.change({"yaw": yaw, "pitch": pitch, "roll": 0})

    def refresh(self):
        self.poses.setVisible(self.f["kind"] == BODY)
        self.styles.setVisible(self.f["kind"] in (HEAD, BODY))
        self.detail.setVisible(self.f["kind"] in (HEAD, BODY))
        self.detail.setChecked(self.f["detail"])
        self.match.setVisible(self.f["kind"] == HEAD)
        self.back.setEnabled(bool(self.shop.history))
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
        self.update()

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
        return c + QPointF(r * 0.75, r * 0.75), c + QPointF(math.sin(a) * r, -math.cos(a) * r)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # Windows sends clicks on fully transparent pixels to the program below.
        p.fillRect(self.rect(), QColor(16, 22, 32, 20 if self.marking else 70))
        shift = self.shift()
        matrix = placed(self.center(), self.radius()) * shift
        if self.marking:  # Until there are enough marks the old model would only be in the way.
            if self.marking.fitted:
                paint(p, self.f, matrix, self.rect())
            self.marking.paint(p, shift)
            return
        paint(p, self.f, matrix, self.rect())
        size, tilt = (shift.map(point) for point in self.handles())
        center = shift.map(self.center())
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(ACC), 1, Qt.DotLine))
        p.drawEllipse(center, self.radius(), self.radius())
        p.drawLine(center, tilt)
        p.setFont(QFont("Segoe UI", 11))
        self.points.paint(p, matrix, self.rect(), 5)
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
        pos = self.inside(e.position())
        if self.marking:
            if e.button() == Qt.LeftButton:
                self.mode = "mark"
                self.marking.press(pos, math.sqrt(abs(self.shift().determinant())))
            return
        self.last = pos
        self.travel = False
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
            near = self.points.find(pos, self.matrix())
            hover = near[0] if near else None
            if hover != self.points.hover:
                self.points.hover = hover
                self.update()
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
            self.shop.undo()
        elif e.key() == Qt.Key_Delete and "remove" in self.shop.abilities():
            self.shop.remove()
        elif e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            self.close()

    def closeEvent(self, e):
        self.marked(True)
        self.closed()
