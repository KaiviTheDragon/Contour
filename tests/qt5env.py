"""Load PyQt5 from the installed Krita. Import this before any other Qt module."""

import os
import sys
from pathlib import Path

k = Path(r"C:\Program Files\Krita (x64)")
dll = os.add_dll_directory(str(k / "bin"))
os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(k / "bin/platforms")
sys.path.insert(0, str(k / "lib/site-packages"))
from PyQt5.QtGui import QTabletEvent  # noqa: E402, F401
