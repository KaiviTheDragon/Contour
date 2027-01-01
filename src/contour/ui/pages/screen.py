"""Screen mapping and calibration page."""

import os

from PySide6.QtWidgets import QMessageBox

from contour.ui.calibration import Calibration
from contour.ui.widgets import add, box, btn, card, combo, head, label, note, row


class ScreenPage:
    def screenPage(self):
        names = [
            (self.device.name if self.isTabletScreen(d) else "Монитор")
            + "   ·   "
            + k.split("\\")[-1]
            + f"    {d[2]} × {d[3]}"
            for k, d in self.mon.items()
        ]

        def choose(i):
            self.display = list(self.mon)[i]
            self.calStatus()
            self.changed()
            self.center()

        self.info = note("")
        self.calStatus()
        return add(
            box(),
            card(
                head("Экран пробного холста"),
                combo(names, list(self.mon).index(self.display), choose),
                row(
                    label("Поворот координат"),
                    1,
                    combo(["0°", "90°", "180°", "270°"], self.s["rotate"], lambda i: self.put("rotate", i)),
                ),
                self.toggle("flip", "Отразить по горизонтали"),
                self.slider("area", "Активная область по центру", 30, 100),
                note(
                    "Область растягивается до размера выбранного экрана. Поворот и отражение действуют только в Contour."
                ),
            ),
            card(
                head("Калибровка холста по четырём точкам"),
                self.info,
                row(btn("Калибровать", self.calibrate, True), btn("Сбросить", self.resetCal), 1),
            ),
            card(
                head("Системные настройки вне Contour"),
                row(
                    btn("Панель драйвера", self.native),
                    btn("Параметры экрана Windows", lambda: os.startfile("ms-settings:display")),
                    1,
                ),
            ),
            1,
        )

    def calStatus(self):
        self.info.setText(
            "Калибровка сохранена для этого экрана."
            if self.calKey() in self.cal
            else "Используются стандартные координаты."
        )

    def calibrate(self):
        if not self.dev:
            QMessageBox.information(self, "Contour", "Сначала подключите планшет по USB.")
            return
        self.overlay = Calibration(self)

    def resetCal(self):
        if self.calKey() not in self.cal:
            return
        answer = QMessageBox.question(self, "Калибровка", "Удалить калибровку этого экрана?")
        if answer != QMessageBox.Yes:
            return
        self.cal.pop(self.calKey(), None)
        self.calStatus()
        self.changed()
