"""Draw the pictures of the Discord status into docs/discord."""

import math
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "src"))

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

from contour.ui.style import ACC, COLORS, INK  # noqa: E402

SIZE = 1024
VIOLET, CORAL = COLORS[1], COLORS[2]


def P(x, y):
    return QPointF(x, y)


def tint(color, alpha):
    c = QColor(color)
    c.setAlphaF(alpha)
    return c


def line(p, path, color=ACC, width=26, glow=True):
    """A round line with a soft light around it."""
    p.setBrush(Qt.NoBrush)
    if glow:
        for i in range(12, 0, -1):
            p.setPen(QPen(tint(color, 0.022), width + i * 11, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
    p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)


def poly(*points, closed=False):
    path = QPainterPath(P(*points[0]))
    for q in points[1:]:
        path.lineTo(*q)
    if closed:
        path.closeSubpath()
    return path


def oval(x, y, rx, ry):
    path = QPainterPath()
    path.addEllipse(P(x, y), rx, ry)
    return path


def dot(p, x, y, r, color=INK):
    glow = QRadialGradient(P(x, y), r * 3)
    glow.setColorAt(0, tint(color, 0.45))
    glow.setColorAt(1, tint(color, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(glow)
    p.drawEllipse(P(x, y), r * 3, r * 3)
    p.setBrush(QColor(color))
    p.drawEllipse(P(x, y), r, r)


def pen(p, x, y, angle, scale=1.0):
    """A stylus with its tip at x, y."""
    p.save()
    p.translate(x, y)
    p.rotate(angle)
    p.scale(scale, scale)
    body = QPainterPath(P(-52, -150))
    body.lineTo(-52, -500)
    body.quadTo(-52, -556, 0, -556)
    body.quadTo(52, -556, 52, -500)
    body.lineTo(52, -150)
    body.closeSubpath()
    cone = QPainterPath(P(-52, -150))
    cone.lineTo(-15, -28)
    cone.quadTo(0, 6, 15, -28)
    cone.lineTo(52, -150)
    cone.closeSubpath()
    p.setPen(Qt.NoPen)
    for i in range(10, 0, -1):
        p.strokePath(body.united(cone), QPen(tint("#05080c", 0.05), i * 9))
    fill = QLinearGradient(-52, 0, 52, 0)
    fill.setColorAt(0, QColor("#f7fbff"))
    fill.setColorAt(0.5, QColor("#cfd9e6"))
    fill.setColorAt(1, QColor("#8796ab"))
    p.fillPath(body, fill)
    fill = QLinearGradient(-52, 0, 52, 0)
    fill.setColorAt(0, QColor("#a9f7e4"))
    fill.setColorAt(1, QColor("#37a990"))
    p.fillPath(cone, fill)
    p.setBrush(QColor("#2b3648"))
    p.drawRoundedRect(QRectF(-17, -390, 34, 150), 17, 17)
    p.restore()


def curve(*q):
    path = QPainterPath(P(*q[0]))
    for i in range(1, len(q), 3):
        path.cubicTo(P(*q[i]), P(*q[i + 1]), P(*q[i + 2]))
    return path


def draw(p):
    line(p, curve((150, 720), (250, 400), (400, 420), (380, 640), (365, 830), (520, 850), (590, 640)), ACC, 34)
    pen(p, 590, 640, 38, 0.95)


def think(p):
    line(p, curve((150, 800), (260, 700), (350, 880), (470, 780)), ACC, 30)
    for i, color in enumerate((ACC, VIOLET, CORAL)):
        dot(p, 215 + i * 105, 370 - i * 38, 30, color)
    pen(p, 565, 660, 32, 0.9)


def rest(p):
    moon = oval(480, 480, 245, 245).subtracted(oval(590, 400, 215, 215))
    p.fillPath(moon, tint(VIOLET, 0.22))
    line(p, moon, VIOLET, 24)
    for x, y, r in ((690, 300, 16), (800, 450, 11), (620, 460, 9), (265, 230, 10)):
        dot(p, x, y, r)
    line(p, curve((220, 830), (400, 790), (600, 870), (800, 830)), ACC, 22)


def model(p):
    line(p, oval(512, 420, 250, 260), ACC, 24)
    jaw = curve((285, 530), (320, 740), (440, 850), (512, 850), (584, 850), (704, 740), (739, 530))
    line(p, jaw, ACC, 24)
    line(p, curve((512, 160), (620, 330), (620, 640), (512, 850)), VIOLET, 14)
    line(p, curve((264, 450), (400, 530), (624, 530), (760, 450)), VIOLET, 14)
    line(p, curve((302, 625), (420, 690), (604, 690), (722, 625)), tint(VIOLET, 0.6), 10, False)
    for x, y in ((512, 160), (264, 450), (760, 450), (512, 850)):
        dot(p, x, y, 23, CORAL)


def guides(p):
    p.save()
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(150, 190, 724, 644), 44, 44)
    p.setClipPath(clip)
    for i in range(20):
        a = math.tau * i / 20 + 0.08
        ray = poly((512, 430), (512 + 900 * math.cos(a), 430 + 900 * math.sin(a)))
        line(p, ray, tint(VIOLET, 0.55), 6, False)
    line(p, poly((150, 430), (874, 430)), ACC, 14)
    for k in (0.3, 0.58, 1.0):
        w, h = 270 * k, 220 * k
        frame = QPainterPath()
        frame.addRect(QRectF(512 - w, 430 - h * 0.75, 2 * w, 2 * h))
        line(p, frame, ACC, 6 + 12 * k, k == 1)
    p.restore()
    line(p, clip, INK, 12, False)
    dot(p, 512, 430, 22, CORAL)


def pressure(p):
    for i in range(5):
        at = 220 + i * 146
        line(p, poly((at, 220), (at, 804)), tint(INK, 0.10), 5, False)
        line(p, poly((220, at), (804, at)), tint(INK, 0.10), 5, False)
    path = curve((220, 804), (420, 790), (430, 330), (804, 220))
    area = QPainterPath(path)
    area.lineTo(804, 804)
    area.closeSubpath()
    fill = QLinearGradient(0, 220, 0, 804)
    fill.setColorAt(0, tint(ACC, 0.35))
    fill.setColorAt(1, tint(ACC, 0))
    p.fillPath(area, fill)
    line(p, path, ACC, 30)
    dot(p, 220, 804, 28)
    dot(p, 804, 220, 28)
    q = path.pointAtPercent(0.52)
    dot(p, q.x(), q.y(), 36, CORAL)


def target(p):
    line(p, oval(512, 512, 290, 290), ACC, 24)
    line(p, oval(512, 512, 165, 165), VIOLET, 18)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        line(p, poly((512 + dx * 235, 512 + dy * 235), (512 + dx * 365, 512 + dy * 365)), INK, 18, False)
    dot(p, 512, 512, 40, CORAL)


def logo(p):
    line(p, curve((130, 800), (220, 650), (290, 940), (410, 800)), ACC, 66)
    pen(p, 410, 800, 36, 1.3)


SCENES = dict(
    draw=draw, think=think, rest=rest, model=model, guides=guides, curve=pressure, target=target, logo=logo
)


def picture(paint):
    image = QImage(SIZE, SIZE, QImage.Format_ARGB32_Premultiplied)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    back = QLinearGradient(0, 0, SIZE, SIZE)
    back.setColorAt(0, QColor("#1d2836"))
    back.setColorAt(1, QColor("#0c1016"))
    p.fillRect(image.rect(), back)
    for x, y, r, color, alpha in ((230, 200, 760, ACC, 0.20), (900, 900, 700, VIOLET, 0.20)):
        light = QRadialGradient(P(x, y), r)
        light.setColorAt(0, tint(color, alpha))
        light.setColorAt(1, tint(color, 0))
        p.fillRect(image.rect(), light)
    paint(p)
    p.end()
    return image


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    folder = BASE / "docs" / "discord"
    folder.mkdir(parents=True, exist_ok=True)
    sheet = QImage(4 * 400, 2 * 400, QImage.Format_RGB32)
    p = QPainter(sheet)
    for i, (name, paint) in enumerate(SCENES.items()):
        image = picture(paint)
        image.save(str(folder / f"{name}.png"))
        small = image.scaled(400, 400, mode=Qt.SmoothTransformation)
        p.drawImage(i % 4 * 400, i // 4 * 400, small)
    p.end()
    if len(sys.argv) > 1:  # An overview of all pictures for a quick look.
        sheet.save(sys.argv[1])
