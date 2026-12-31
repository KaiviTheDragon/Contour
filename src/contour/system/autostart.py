"""Start with Windows, through the current user's Run key."""

import subprocess
import sys
import winreg
from pathlib import Path

from contour.config import PACKAGE

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "ContourBosto"


def command():
    if "__compiled__" in globals():  # Built with Nuitka.
        return [str(Path(sys.argv[0]).resolve()), "--tray"]
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    launcher = PACKAGE.parent.parent / "Contour.pyw"
    if launcher.is_file():
        return [str(pythonw), str(launcher), "--tray"]
    return [str(pythonw), "-m", "contour", "--tray"]


def startup(enabled=None):
    """Return whether autostart is on, after changing it if a value is given."""
    access = winreg.KEY_READ | (winreg.KEY_SET_VALUE if enabled is not None else 0)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, access) as reg:
        if enabled is True:
            winreg.SetValueEx(reg, NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(command()))
        if enabled is False:
            try:
                winreg.DeleteValue(reg, NAME)
            except FileNotFoundError:
                pass
        try:
            return bool(winreg.QueryValueEx(reg, NAME))
        except FileNotFoundError:
            return False
