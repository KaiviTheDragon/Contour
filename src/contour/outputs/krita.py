"""Connection to the Contour Pen plugin inside Krita.

The plugin reads the saved settings by itself and reports back through a
status file.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import win32api
import win32con
import win32event
import win32gui
import win32process
from PySide6.QtCore import QObject, QTimer, Signal

from contour.config import KRITA_STATUS, read
from contour.system.shortcuts import program

PLUGIN = "0.18"  # The same as VERSION in krita_plugin/contour_pen/bridge.py.
INSTALLER = Path(__file__).resolve().parents[3] / "scripts" / "install_krita.py"


def status():
    """Return the plugin's latest report, or None if Krita is not connected."""
    state = read(KRITA_STATUS)
    if (
        isinstance(state, dict)
        and isinstance(state.get("time"), (int, float))
        and 0 <= time.time() - state["time"] < 4
    ):
        return state
    return None


def current(state):
    """Is the running plugin of the same version? Older ones slow Krita down when followed."""
    return state.get("version") == PLUGIN


def windows():
    """Return visible main windows of Krita with their programs."""
    found = []

    def look(hwnd, _):
        if win32gui.IsWindowVisible(hwnd) and not win32gui.GetWindow(hwnd, win32con.GW_OWNER):
            path = program(hwnd)
            if path and Path(path).name.lower() == "krita.exe":
                found.append((hwnd, path))
        return True

    win32gui.EnumWindows(look, None)
    return found


class Restart(QObject):
    """Closes Krita like its own cross does, updates the plugin and opens Krita again.

    Krita itself asks about unsaved pictures, and nothing happens if the user cancels.
    """

    said = Signal(str)
    WAIT = 180  # Seconds for saving.

    def __init__(self, parent=None):
        super().__init__(parent)
        self.handle = self.path = self.job = None
        self.until = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)

    def start(self):
        if self.timer.isActive():
            return
        found = windows()
        if not found:
            self.said.emit("Окно Krita не найдено.")
            return
        self.path = found[0][1]
        pid = win32process.GetWindowThreadProcessId(found[0][0])[1]
        self.handle = win32api.OpenProcess(win32con.SYNCHRONIZE, False, pid)
        for hwnd, _ in found:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        self.until = time.monotonic() + self.WAIT
        self.timer.start(300)
        self.said.emit("Krita закрывается. Если она спросит, сохраните рисунок.")

    def closed(self):
        return win32event.WaitForSingleObject(self.handle, 0) == win32event.WAIT_OBJECT_0

    def check(self):
        if self.job is None:
            if self.closed():
                self.job = subprocess.Popen(
                    [sys.executable, str(INSTALLER)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            elif time.monotonic() > self.until:
                self.timer.stop()
                self.said.emit("Krita не закрылась. Закройте её сами и нажмите кнопку ещё раз.")
            return
        code = self.job.poll()
        if code is None:
            return
        self.timer.stop()
        self.job = None
        os.startfile(self.path)
        self.said.emit("Krita обновлена и открывается." if code == 0 else "Не удалось обновить расширение.")
