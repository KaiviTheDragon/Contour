"""Drawing models with Qt: lines, filling, the glow of moving parts and the assembly."""

import json
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPolygonF, QTransform

from contour.core import hidden, shading
from contour.core.figures import build, view
from contour.ui.style import ACC

SHADES = ["Линии", "Объём", "Рентген", "Свет и тень"]
LINES, SOLID, XRAY, TONES = range(4)
GLOW, INKED = "#ffb938", "#14232b"
ROUGH, SHARP = 16000, 200000  # Pixels of a filling: while the model moves and after it stops.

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
    counts = [len(mask) for mask in masks]
    starts = np.cumsum([0, *counts[:-1]])
    points = np.concatenate(masks)
    after = np.arange(1, len(points) + 1)
    after[starts + np.array(counts) - 1] = starts  # Every shape is closed.
    x, y = points.T
    areas = np.add.reduceat(x * y[after] - x[after] * y, starts)
    middles = np.add.reduceat(points, starts) / np.array(counts)[:, None]
    away = points - np.repeat(middles, counts, 0)
    # A hair larger: shapes that only touch leave cracks between them.
    away *= 1 + 0.003 / np.maximum(np.hypot(*away.T), 0.003)[:, None]
    large = ((np.repeat(middles, counts, 0) + away) * 1000).tolist()
    for start, count, area in zip(starts.tolist(), counts, areas.tolist()):
        shape = large[start : start + count]
        path.addPolygon(polygon(shape if area > 0 else shape[::-1]))
        path.closeSubpath()
    return path.simplified()


class Drawing:
    """A built model ready for Qt: only the visible lines, in the model's own units."""

    def __init__(self, f, quick=False):
        figure = build(f, quick)
        self.solids = figure.solids
        self.fills = {}
        self.behind = []  # All lines of a solid model before the far ones are hidden.
        self.strokes = None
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
            self.behind = [(points, False) for _, points in contours] + [(p, True) for _, p, _ in lines]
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

    def every(self):
        """Return all lines, hidden ones too, for a model that is seen through."""
        if self.behind and not isinstance(self.behind[0], QPolygonF):
            self.behind = [polygon([p[:2] for p in points]) for points, _ in self.behind]
        return self.behind

    def filled(self, look, area, scale, rough):
        """Return the filling of an area of the model and the place of the picture."""
        area = self.box.adjusted(-0.02, -0.02, 0.02, 0.02) & area
        if area.isEmpty() or not self.solids:
            return None
        place = tuple(round(v, 3) for v in area.getRect())
        if rough and (look, place, False) in self.fills:
            rough = False
        key = look, place, rough
        if key not in self.fills:
            step = max(math.sqrt(area.width() * area.height() / (ROUGH if rough else SHARP)), 1 / scale)
            wide, high = math.ceil(area.width() / step) + 1, math.ceil(area.height() / step) + 1
            pixels = shading.fill(self.solids, area.left(), area.top(), step, wide, high, look)
            image = QImage(pixels.tobytes(), wide, high, wide * 4, QImage.Format_ARGB32_Premultiplied).copy()
            # A pixel shows its middle.
            box = QRectF(area.left() - step / 2, area.top() - step / 2, wide * step, high * step)
            while len(self.fills) > 2:
                self.fills.pop(next(iter(self.fills)))
            self.fills[key] = image, box
        return self.fills[key]

    def paths(self):
        """Return lines with the distance walked at every point, to draw them little by little."""
        if self.strokes is None:
            self.strokes = []
            for line, front, strong in self.lines:
                points = np.array([(p.x(), p.y()) for p in line])
                walked = np.append(0, np.cumsum(np.hypot(*np.diff(points, axis=0).T)))
                self.strokes.append((points, walked, points.mean(0), front, strong))
        return self.strokes


def figure_of(f, quick=False):
    """Build the model once for all windows that show it."""
    key = json.dumps([f[k] for k in SHAPE])
    if quick and key not in built:  # A finished model is better and costs nothing.
        key += "quick"
    if key not in built:
        while len(built) > 3:  # The main view, the side view and their previous states.
            built.pop(next(iter(built)))
        built[key] = Drawing(f, quick)
    return built[key]


def bounds(figure):
    """Return the rectangle around the model in its own units."""
    return QRectF(figure.box)


def paint(p, f, matrix, clip, quick=False, shade=LINES, rough=True, grown=1.0):
    """Draw the model. Near parts hide far ones, the canvas stays visible through all.

    rough takes a coarse filling, grown below 1 is a model that is still being assembled.
    """
    figure = figure_of(f, quick)
    if matrix.mapRect(bounds(figure)).adjusted(-6, -6, 6, 6).intersects(QRectF(clip)):
        p.save()
        p.setBrush(Qt.NoBrush)
        draw(p, figure, matrix, shade, rough, grown, QRectF(clip))
        p.restore()


def render(figure, matrix, area, ratio, shade=LINES, rough=False):
    """Return a picture of the given area of the window."""
    image = QImage(area.size() * ratio, QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.transparent)
    q = QPainter(image)
    q.translate(-area.topLeft())
    draw(q, figure, matrix, shade, rough, clip=QRectF(area))
    q.end()
    return image


def ease(t):
    """Fast at first, slow at the end."""
    return 1 - (1 - max(0.0, min(1.0, t))) ** 3


def rgb(color):
    return QColor(color).getRgb()[:3]


def draw(q, figure, matrix, shade=LINES, rough=True, grown=1.0, clip=None):
    """Draw the filling, then all lines: first their dark edges, then the lines themselves."""
    q.setRenderHint(QPainter.Antialiasing)
    if not figure.solid:
        shade = LINES
    if not figure.shadow.isEmpty():
        path = QPainterPath()
        path.addPolygon(matrix.map(figure.shadow))
        q.fillPath(path, QColor(40, 60, 90, round(120 * ease(grown))))
    if shade:
        fill(q, figure, matrix, shade, rough, ease((grown - 0.4) / 0.6), clip)
    if shade == XRAY and grown >= 1:
        q.setPen(QPen(QColor(150, 190, 210, 80), 1))
        for line in figure.every():
            q.drawPolyline(matrix.map(line))
    tips = []
    if grown < 1:
        lines, tips = assemble(figure, matrix, grown)
    else:
        lines = [(matrix.map(points), front, strong) for points, front, strong in figure.lines]
    # Dark lines on a light body need no edges. Before the body is there they are light.
    ink = ease((grown - 0.75) / 0.25) if shade in (SOLID, TONES) else 0
    line_color = QColor(*(round(a + (b - a) * ink) for a, b in zip(rgb(ACC), rgb(INKED))))
    for edge in (False,) if ink == 1 else (True, False):
        pens = {}
        for line, front, strong in lines:
            look = front, strong
            if look not in pens:
                width = (2.1 if figure.solid else 1.7) if strong and front else 1.0
                color = QColor(0, 0, 0, round(120 * (1 - ink))) if edge else QColor(line_color)
                if edge:
                    width += 1.5
                elif not front:
                    color.setAlpha(185)
                elif not strong and figure.solid:
                    color.setAlpha(150 if ink else 190)
                style = Qt.SolidLine if front else Qt.DashLine
                # Round corners cannot be seen on thin lines and take a third of the time.
                pens[look] = QPen(color, width, style, Qt.RoundCap, Qt.BevelJoin)
            q.setPen(pens[look])
            q.drawPolyline(line)
    if tips:  # Sparks at the ends of growing lines.
        q.setPen(QPen(QColor(235, 255, 250, 230), 3.5, Qt.SolidLine, Qt.RoundCap))
        q.drawPoints(tips)


def fill(q, figure, matrix, shade, rough, grown, clip):
    """Draw the filling up to a level that rises from the ground."""
    scale = math.sqrt(abs(matrix.determinant()))
    seen = matrix.inverted()[0].mapRect(clip) if clip is not None else QRectF(figure.box)
    look = shading.TONES if shade == TONES else shading.SOFT
    found = figure.filled(look, seen, scale * q.device().devicePixelRatioF(), rough) if grown > 0 else None
    if not found:
        return
    image, box = found
    q.save()
    q.setTransform(matrix, True)
    q.setRenderHint(QPainter.SmoothPixmapTransform)
    q.setOpacity(q.opacity() * (0.42 if shade == XRAY else 1))
    if grown < 1:
        level = box.bottom() - box.height() * grown
        q.setClipRect(QRectF(box.left(), level, box.width(), box.bottom() - level), Qt.IntersectClip)
    q.drawImage(box, image)
    if grown < 1:
        q.fillRect(QRectF(box.left(), level, box.width(), 2.5 / scale), QColor(79, 224, 190, 150))
    q.restore()


def assemble(figure, matrix, grown):
    """Return lines on their way to their places, and the ends of those not finished yet.

    They start at the ground, fly in from around the model and draw themselves as they go.
    """
    lines, tips = [], []
    box = figure.box
    center = np.array((box.center().x(), box.center().y()))
    for points, walked, middle, front, strong in figure.paths():
        late = (box.bottom() - middle[1]) / max(box.height(), 1e-6) * 0.45
        part = ease((grown - late) / 0.5)
        if part <= 0:
            continue
        shift = (middle - center) * 0.45 * (1 - part)
        reach = walked[-1] * part
        stop = int(np.searchsorted(walked, reach))
        run = points[: max(stop, 1)]
        if part < 1 and 0 < stop < len(points):
            k = (reach - walked[stop - 1]) / max(walked[stop] - walked[stop - 1], 1e-9)
            run = np.vstack([run, points[stop - 1] + (points[stop] - points[stop - 1]) * k])
        elif stop < len(points):
            run = points[: stop + 1]
        line = matrix.map(polygon((run + shift).tolist()))
        lines.append((line, front, strong))
        if part < 0.97 and strong:
            tips.append(line[line.size() - 1])
    return lines, tips


class Glow:
    """The shapes and lines of a few parts, ready to shine over the model."""

    def __init__(self, scene, f):
        figure = scene.project(view(f), True)
        masks = [mask for part in figure.parts for mask in part.masks]
        self.path = outline(masks) if masks else QPainterPath()
        # Lines alone are for parts without a body of their own: eyes, lips, eyelids.
        self.lines = [
            polygon([p[:2] for p in points])
            for part in figure.parts
            if not part.masks
            for points, front, _ in part.lines
            if front
        ]
        small = QTransform.fromScale(0.001, 0.001)
        self.box = small.mapRect(self.path.boundingRect())
        for line in self.lines:
            self.box |= line.boundingRect()

    def covers(self, place, matrix):
        back, ok = (QTransform.fromScale(0.001, 0.001) * matrix).inverted()
        if not ok:
            return False
        area = QPainterPath()
        area.addRect(place)
        return self.path.intersects(back.map(area))

    def paint(self, p, matrix, color, width, body=0, style=Qt.SolidLine):
        """body is how much of the color fills the inside, from 0 to 255."""
        path = (QTransform.fromScale(0.001, 0.001) * matrix).map(self.path)
        p.save()
        if body:
            inside = QColor(color)
            inside.setAlpha(body)
            p.fillPath(path, inside)
        p.setBrush(Qt.NoBrush)
        for pen in (QPen(QColor(0, 0, 0, 110), width + 2), QPen(color, width, style)):
            if pen.style() != style:
                continue
            p.setPen(pen)
            p.drawPath(path)
            for line in self.lines:
                p.drawPolyline(matrix.map(line))
        p.restore()
