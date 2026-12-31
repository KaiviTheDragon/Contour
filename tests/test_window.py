"""Every page, coordinate mapping, undo and profile switching in the real window."""

import sys
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PySide6.QtCore import QPoint, QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from contour.core.device import RANGE, TIP
from contour.ui.main_window import MainWindow
from contour.ui.style import STYLE

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win = MainWindow(testing=True)
    win.center()
    win.show()
    QTest.qWait(500)
    for n in range(win.pages.count()):
        win.go(n)
        app.processEvents()
    win.go(0)
    app.processEvents()
    area = win.qscreen().geometry()
    assert area.topLeft() == QPoint(*win.screenData()[:2])
    pos = win.pad.mapToGlobal(QPoint(100, 100))
    # A covered window cannot be hit-tested through the desktop.
    covered = QApplication.widgetAt(pos) is not win.pad
    pos -= area.topLeft()
    x = round(pos.x() * win.device.max_x / (area.width() - 1))
    y = round(pos.y() * win.device.max_y / (area.height() - 1))
    with patch.object(QApplication, "widgetAt", return_value=win.pad) if covered else nullcontext():
        win.onPoint(TIP | RANGE, x, y, 4096)
    assert win.pad.lines and (win.pad.lines[-1][1][-1][0] - QPointF(100, 100)).manhattanLength() < 3
    # Guides must stay out of the way of the pen and the mouse.
    import win32gui

    spot = QPoint(area.x() + area.width() // 2, area.y() + area.height() // 2)
    ratio = win.qscreen().devicePixelRatio()
    pixel = (area.x() + int(area.width() * ratio / 2), area.y() + int(area.height() * ratio / 2))
    for kind in range(5):
        win.guide["kind"] = kind
        win.setGuide("on", True)
        app.processEvents()
        assert win.guides.isVisible() and win.guides.geometry() == area
        assert not win.guides.grab().isNull()
    QTest.qWait(150)
    win.workshop.change({"on": True, "kind": 1})
    app.processEvents()
    assert win.figures.isVisible()
    for overlay in (win.guides, win.figures):
        assert win32gui.WindowFromPoint(pixel) != int(overlay.winId())
        assert QApplication.widgetAt(spot) is not overlay
    win.workshop.change({"on": False})
    win.setGuide("on", False)
    win.act("Отменить")
    assert not win.pad.lines
    win.act("Повторить")
    assert win.pad.lines
    win.pad.renderInk()
    win.createProfile("Test")
    assert win.name == "Test" and win.pad.lines
    win.select("Общий")
    win.saveTimer.stop()
    win.tray.hide()
    print("PASS: pages, coordinates, undo, profiles")
