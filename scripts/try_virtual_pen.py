"""Check whether Windows accepts the virtual pen, inside this window only.

Without arguments a line is drawn by itself, no tablet needed. With --tablet
the real tablet is passed through the virtual pen while its tip is over the
window; the counters then show whether the driver's own pen arrives as well.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import hid  # noqa: E402
import win32con  # noqa: E402
import win32gui  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPen  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

import contour.system.displays as displays  # noqa: E402
from contour.config import DEVICES, JOURNAL  # noqa: E402
from contour.core.device import RANGE, TIP, load_devices, open_first  # noqa: E402
from contour.core.geometry import project  # noqa: E402
from contour.core.pen_response import RAW_MAX  # noqa: E402
from contour.outputs.windows_ink import VirtualPen  # noqa: E402


class Window(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Contour: проверка виртуального пера")
        self.resize(760, 460)
        self.points = []
        self.devices = {}
        self.mouse = 0

    def tabletEvent(self, e):
        key = f"{e.pointingDevice().name() or 'перо'} #{e.pointingDevice().systemId()}"
        self.devices[key] = self.devices.get(key, 0) + 1
        if e.type() == QEvent.TabletPress:
            self.points.append([])
        if e.pressure() and self.points:
            self.points[-1].append((e.position(), e.pressure()))
        e.accept()
        self.update()

    def mousePressEvent(self, e):
        self.mouse += 1
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#101620"))
        for line in self.points:
            for (a, _), (b, force) in zip(line, line[1:]):
                p.setPen(QPen(QColor("#69e6ca"), 1 + force * 16, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(a, b)
        p.setPen(QColor("#e9eef6"))
        text = "\n".join(f"{name}: {count} событий" for name, count in self.devices.items())
        p.drawText(16, 16, 720, 120, 0, f"{text or 'Событий пера пока нет'}\nНажатий мыши: {self.mouse}")

    def physical(self, pos):
        """Window position to physical screen pixels."""
        ratio = self.screen().devicePixelRatio()
        origin = self.screen().geometry().topLeft()
        offset = QPointF(self.mapToGlobal(pos)) - QPointF(origin)
        return round(origin.x() + offset.x() * ratio), round(origin.y() + offset.y() * ratio)

    def covers(self, x, y):
        """Whether this window, and nothing above it, is under the pixel."""
        window = win32gui.WindowFromPoint((x, y))
        return win32gui.GetAncestor(window, win32con.GA_ROOT) == int(self.winId())


def draw_line(window, pen, done):
    step = 0
    timer = QTimer(window)

    def tick():
        nonlocal step
        x, y = window.physical(QPointF(80 + step * 6, 260))
        if step == 100 or not window.covers(x, y):
            timer.stop()
            pen.leave()
            QTimer.singleShot(200, done)
            return
        pen.move(x, y, step / 100, step > 0)
        step += 1

    timer.timeout.connect(tick)
    timer.start(10)


def follow_tablet(window, pen):
    device, handle = open_first(hid, load_devices(DEVICES))
    screens = displays.screens()
    screen = next(
        (s for s in screens.values() if device.monitor_hint and device.monitor_hint in s[4]),
        next(iter(screens.values())),
    )
    timer = QTimer(window)
    active = False

    def tick():
        nonlocal active
        for _ in range(48):
            data = handle.read(device.report_length)
            if not data:
                break
            point = device.decode_pen(data)
            if not point:
                continue
            flags, x, y, p = point
            x, y = project(x, y, screen, (0, 0), device)
            if flags & RANGE and window.covers(x, y):
                pen.move(x, y, p / RAW_MAX, bool(flags & TIP and p))
                active = True
            elif active:
                pen.leave()
                active = False

    timer.timeout.connect(tick)
    timer.start(4)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = Window()
    win.show()
    virtual = VirtualPen()
    if "--tablet" in sys.argv:
        try:
            follow_tablet(win, virtual)
        except OSError:
            sys.exit("Планшет не найден. Подключите его по USB.")
    else:

        def finish():
            forces = [round(f, 2) for line in win.points for _, f in line]
            print("События:", win.devices, "мышь:", win.mouse)
            print("Нажим:", (forces[0], forces[-1], len(forces)) if forces else "нет")
            if "--auto" in sys.argv:
                app.quit()

        if "--auto" in sys.argv:
            QTimer.singleShot(8000, app.quit)
        QTimer.singleShot(700, lambda: draw_line(win, virtual, finish))
    code = app.exec()
    virtual.close()
    forces = [f for line in win.points for _, f in line]
    JOURNAL.mkdir(parents=True, exist_ok=True)
    (JOURNAL / "virtual-pen.txt").write_text(
        f"режим: {sys.argv[1:]}\nисточники: {win.devices}\nмышь: {win.mouse}\n"
        f"штрихов: {len(win.points)}, точек: {len(forces)}, нажим: {min(forces, default=0):.2f}..{max(forces, default=0):.2f}\n",
        encoding="utf-8",
    )
    sys.exit(code)
