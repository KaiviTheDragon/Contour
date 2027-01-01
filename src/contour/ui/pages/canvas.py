"""Test canvas page and its tools."""

from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QFileDialog, QMenu, QMessageBox, QProgressBar

from contour.ui.canvas import Curve, Pad
from contour.ui.style import ACC, COLORS, SUB
from contour.ui.widgets import add, box, btn, card, head, label, note, row, tool


class CanvasPage:
    def canvasPage(self):
        self.curve = Curve(self)
        self.pad = Pad(self)
        self.meter = QProgressBar()
        self.meter.setTextVisible(False)
        self.meter.setFixedHeight(7)
        self.meter.setRange(0, 8192)
        self.readout = label("0 / 8192", 13, ACC, 600)
        self.tool = btn("Ластик", lambda: self.act("Ластик"))
        tools = row(
            self.tool,
            tool(0xE7A7, "Отменить", lambda: self.act("Отменить")),
            tool(0xE7A6, "Повторить", lambda: self.act("Повторить")),
            1,
            btn("Очистить", lambda: self.act("Очистить")),
        )
        self.swatches = []
        for n, color in enumerate(COLORS):
            b = btn("", lambda j=n: self.color(j))
            b.setFixedSize(24, 24)
            self.swatches.append(b)
        self.color(self.s["color"], False)
        self.xy = label("X   —      Y   —", 12, SUB)
        test = card(
            row(head("Пробный штрих"), 1, btn("Инструменты", self.quickMenu)),
            row(*self.swatches, 1, self.xy),
            self.slider("brush", "Размер кисти", 1, 60, " px"),
            self.pad,
            tools,
            row(label("Нажим"), 1, self.readout),
            self.meter,
        )
        test.layout().setStretch(3, 1)
        layout = test
        return add(
            box(),
            note(
                "Проверка использует отклик из «Перо». Размер кисти, цвет и инструменты остаются на этом холсте."
            ),
            layout,
        )

    def color(self, n, save=True):
        if save:
            self.put("color", n)
            self.act("Кисть")
        for i, b in enumerate(self.swatches):
            border = "2px solid white" if n == i else "3px solid #1a202b"
            b.setStyleSheet(f"background:{COLORS[i]};border:{border};border-radius:12px;padding:0;")

    def act(self, a):
        p = self.pad
        p.cache = None
        if a in ["Кисть", "Ластик"]:
            # Like E in Krita: the eraser button also switches back to the brush.
            p.erase = a == "Ластик" and not p.erase
            self.tool.setText("Кисть" if p.erase else "Ластик")
        if a == "Отменить" and p.lines:
            p.redo.append(p.lines.pop())
        if a == "Повторить" and p.redo:
            p.lines.append(p.redo.pop())
        if a == "Очистить":
            p.redo = list(reversed(p.lines))
            p.lines = []
        if a in ["Меньше", "Больше"]:
            self.brush.setValue(self.brush.value() + (2 if a == "Больше" else -2))
        if a == "Сохранить":
            path, _ = QFileDialog.getSaveFileName(self, "Сохранить штрихи", "Contour.png", "PNG (*.png)")
            if path and not p.renderInk().save(path):
                QMessageBox.warning(self, "PNG", "Не удалось сохранить файл")
        if a == "Меню":
            self.quickMenu()
        p.finish()

    def quickMenu(self):
        menu = QMenu(self)
        for a in self.s["quick"]:
            menu.addAction(a, lambda checked=False, t=a: self.act(t))
        menu.addSeparator()
        menu.addAction("Сохранить PNG", lambda: self.act("Сохранить"))
        menu.exec(QCursor.pos())
