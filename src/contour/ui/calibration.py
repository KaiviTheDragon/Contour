"""Full-screen four-point calibration."""

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QMessageBox, QWidget

from contour.core.geometry import fit
from contour.ui.style import ACC, INK


class Calibration(QWidget):
    def __init__(self, app):
        super().__init__(app, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.app = app
        self.samples = []
        self.down = True
        self.setScreen(app.qscreen())
        self.setGeometry(app.qscreen().geometry())
        self.showFullScreen()
        self.activateWindow()
        QTimer.singleShot(400, self.arm)

    def arm(self):
        self.down = False

    def target(self):
        n = len(self.samples)
        return (0.9 if n in (1, 2) else 0.1, 0.9 if n >= 2 else 0.1)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#101620"))
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor(INK))
        p.setFont(QFont("Segoe UI", 16))
        p.drawText(
            self.rect(),
            Qt.AlignCenter,
            f"Коснитесь центра мишени и поднимите перо\n\n{len(self.samples) + 1} из 4     •     Esc для отмены",
        )
        x, y = self.target()
        p.translate(round(x * self.width()), round(y * self.height()))
        p.setPen(QPen(QColor(ACC), 2))
        p.drawEllipse(QPoint(), 22, 22)
        p.drawLine(-32, 0, 32, 0)
        p.drawLine(0, -32, 0, 32)

    def point(self, raw, down):
        first = down and not self.down
        self.down = down
        if not first:
            return
        x, y = self.target()
        w, h = self.app.screenData()[2:4]
        self.samples.append((raw, (round(x * w), round(y * h))))
        if len(self.samples) < 4:
            self.update()
            return
        self.close()
        try:
            self.app.cal[self.app.calKey()] = fit(self.samples)
            self.app.journal.write("Калибровка выполнена")
        except ValueError:
            self.app.journal.write(f"Калибровка не удалась: {self.samples}")
            QMessageBox.warning(self.app, "Калибровка", "Точки не совпали. Повторите, касаясь центра мишени.")
        self.app.changed()
        self.app.calStatus()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()

    def closeEvent(self, e):
        self.app.overlay = None
