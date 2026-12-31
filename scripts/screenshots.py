"""Save a picture of every page with default settings into docs/screenshots."""

import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "src"))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from contour.ui.figures import choose_body  # noqa: E402
from contour.ui.main_window import MainWindow  # noqa: E402
from contour.ui.style import STYLE  # noqa: E402

NAMES = [
    "canvas",
    "buttons",
    "touch",
    "calibration",
    "profiles",
    "options",
    "canvas-buttons",
    "pen",
    "journal",
    "assist",
]

if __name__ == "__main__":
    folder = BASE / "docs" / "screenshots"
    folder.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = MainWindow(testing=True)
    window.show()
    for index, name in enumerate(NAMES):
        window.go(index)
        app.processEvents()
        picture = window.grab().scaledToWidth(1130, Qt.SmoothTransformation)
        picture.save(str(folder / f"{name}.png"))
    window.assistTab = 1
    window.workshop.change({**choose_body(4, 0), "kind": 1})
    window.workshop.history.clear()
    app.processEvents()
    window.grab().scaledToWidth(1130, Qt.SmoothTransformation).save(str(folder / "models.png"))
    window.workshop.choose("hornBR")
    window.workshop.add()
    window.workshop.add()
    window.zoomButton.click()
    app.processEvents()
    window.grab().scaledToWidth(1130, Qt.SmoothTransformation).save(str(folder / "part.png"))
    window.zoomButton.click()
    window.workshop.change({"kind": 1, **choose_body(1, 2), "yaw": 25, "pitch": 0})
    window.workshop.style("Кемоно")
    window.workshop.choose("handR")
    app.processEvents()
    window.grab().scaledToWidth(1130, Qt.SmoothTransformation).save(str(folder / "pose.png"))
    window.workshop.change({"kind": 0, "yaw": 15})
    window.workshop.choose("eyeL")
    app.processEvents()
    window.grab().scaledToWidth(1130, Qt.SmoothTransformation).save(str(folder / "eyes.png"))
    window.workshop.choose(None)
    window.workshop.change({"head": 5, "yaw": 40, "detail": True, "muzzle": 100, "custom": {}})
    window.workshop.choose("chin")
    window.workshop.resize(thickness=130)
    app.processEvents()
    window.grab().scaledToWidth(1130, Qt.SmoothTransformation).save(str(folder / "details.png"))
    window.workshop.change({"custom": {}, "detail": False})
    window.workshop.eye(place=1)
    window.workshop.mouth(shape=2, open=60, teeth=2)
    window.workshop.choose("muzzle")
    app.processEvents()
    window.grab().scaledToWidth(1130, Qt.SmoothTransformation).save(str(folder / "mouth.png"))
    window.workshop.choose(None)
    window.workshop.change({"kind": 1, "body": 2, "yaw": 20, "custom": {}})
    app.processEvents()
    window.tray.hide()
    print("Сохранено:", folder)
