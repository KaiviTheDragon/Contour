"""Laying the head over a drawing: the user marks the eyes, the nose and other places."""

import math

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPen

from contour.core import fitting
from contour.core.figures import handles
from contour.ui.style import ACC, INK

STEPS = {
    "eyeL": "Глаз слева: середина",
    "eyeR": "Глаз справа: середина",
    "nose": "Кончик носа",
    "chin": "Подбородок: самый низ нижней челюсти спереди",
    "lipL": "Уголок рта слева",
    "lipR": "Уголок рта справа",
    "bridge": "Переносица: где морда переходит в лоб",
    "earL": "Ухо слева: кончик",
    "earRimRootL": "Ухо слева: основание у макушки",
    "earEdgeRootL": "Ухо слева: основание у щеки",
    "earEdgeL": "Ухо слева: середина внешнего края",
    "earR": "Ухо справа: кончик",
    "earRimRootR": "Ухо справа: основание у макушки",
    "earEdgeRootR": "Ухо справа: основание у щеки",
    "earEdgeR": "Ухо справа: середина внешнего края",
}
PLACED = ("x", "y", "size", "yaw", "pitch", "roll", "muzzle", "custom")
MARK, DARK = "#ffd166", "#0c2521"


class Marking(QObject):
    """Marks on the drawing. The head follows them as soon as there are enough."""

    REACH = 16
    SAMPLE = 230

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.shop = editor.shop
        self.before = {k: self.shop.f[k] for k in PLACED}
        self.history = list(self.shop.history)
        plain = fitting.plain(self.shop.f)
        self.sample = {**plain, "detail": True, "yaw": 25, "pitch": 0, "roll": 0}
        self.spots = handles(self.sample)
        self.steps = [name for name in STEPS if name in self.spots]
        self.step = 0
        self.marks = {}
        self.held = None
        self.fitted = False
        self.right = False  # The side of the sample picture.
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.timeout.connect(self.fit)

    def current(self):
        """Return the part to mark now, None at the end."""
        return self.steps[self.step] if self.step < len(self.steps) else None

    def press(self, pos, scale=1.0):
        """Take a mark under the pen, or put the next one."""
        self.later.stop()
        near = [(math.hypot(pos.x() - x, pos.y() - y), n) for n, (x, y) in self.marks.items()]
        if near and min(near)[0] * scale < self.REACH:
            self.held = min(near)[1]
        elif self.current():
            self.held = self.current()
            self.step += 1
            self.move(pos)

    def move(self, pos):
        if self.held:
            self.marks[self.held] = pos.x(), pos.y()
            self.editor.update()

    def release(self):
        if self.held:
            self.held = None
            self.later.start(120)  # The next quick touch comes first.
        self.editor.refresh()

    def skip(self):
        """This part cannot be seen on the drawing."""
        self.step = min(self.step + 1, len(self.steps))
        self.editor.refresh()

    def back(self):
        """Return to the previous part and forget its mark."""
        if self.step:
            self.step -= 1
            self.marks.pop(self.current(), None)
            self.fit()
            self.editor.refresh()

    def cancel(self):
        self.later.stop()
        self.marks = {}
        self.fit()

    def finish(self):
        if self.later.isActive():
            self.later.stop()
            self.fit()

    def fit(self):
        """Lay the head over the marks. All of it is one step of undo."""
        shop, w, h = self.shop, self.editor.width(), self.editor.height()
        found = fitting.fit({**shop.f, **self.before}, self.marks)
        self.fitted = found is not None
        shop.f.update(self.before)
        shop.history = list(self.history)
        if not found:
            shop.changed.emit()
            return
        values, (x, y), size = found
        shop.last = 0.0
        shop.change(
            {
                **values,
                "x": max(0.0, min(1.0, x / w)),
                "y": max(0.0, min(1.0, y / h)),
                "size": max(0.03, min(0.8, size / h)),
            }
        )
        shop.last = 0.0

    def text(self):
        if self.current() is None:
            return "Всё отмечено. Метки можно подвинуть, потом нажмите «Готово»"
        return f"{self.step + 1} из {len(self.steps)} · {STEPS[self.current()]}"

    def hint(self):
        if len(self.marks) < fitting.ENOUGH:
            return "Коснитесь этого места на рисунке. Модель появится после трёх меток"
        return "Чем больше меток, тем точнее. Закончить можно в любой момент"

    def plate(self):
        """Return the place of the sample, away from the pen."""
        size, editor = self.SAMPLE, self.editor
        return QRectF(editor.width() - size - 24 if self.right else 24, 24, size, size)

    def hover(self, pos):
        if self.plate().adjusted(-20, -20, 20, 20).contains(pos):
            self.right = not self.right
            self.editor.update()

    def paint(self, p, shift):
        from contour.ui.figures import bounds, figure_of, paint, placed

        for name, (x, y) in self.marks.items():
            p.setPen(QPen(QColor(DARK), 2))
            p.setBrush(QColor("white" if name == self.held else MARK))
            p.drawEllipse(shift.map(QPointF(x, y)), 6, 6)
        plate = self.plate()
        p.setPen(QPen(QColor("#343e4f"), 1))
        p.setBrush(QColor(16, 22, 32, 235))
        p.drawRoundedRect(plate, 12, 12)
        box = bounds(figure_of(self.sample))
        k = min((plate.width() - 40) / box.width(), (plate.height() - 40) / box.height())
        matrix = placed(plate.center() - box.center() * k, k)
        paint(p, self.sample, matrix, plate.toRect())
        if self.current():
            spot = matrix.map(QPointF(*self.spots[self.current()]))
            p.setPen(QPen(QColor(MARK), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(spot, 11, 11)
            p.setBrush(QColor(MARK))
            p.drawEllipse(spot, 4, 4)
        middle = self.editor.width() / 2
        for text, size, y, color in ((self.text(), 16, 78, INK), (self.hint(), 11, 122, ACC)):
            p.setFont(QFont("Segoe UI", size))
            area = QRectF(p.fontMetrics().boundingRect(text)).adjusted(-14, -7, 14, 7)
            area.moveTopLeft(QPointF(middle - area.width() / 2, y))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(16, 22, 32, 235))
            p.drawRoundedRect(area, 8, 8)
            p.setPen(QColor(color))
            p.drawText(area, Qt.AlignCenter, text)
