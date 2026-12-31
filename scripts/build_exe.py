"""Build a standalone Contour folder with Nuitka into build/."""

import os
import re
import struct
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, Qt
from PySide6.QtGui import QImage

BASE = Path(__file__).resolve().parent.parent
SIZES = (16, 24, 32, 48, 64, 128, 256)


def make_icon(source, target):
    """Pack a square picture into an .ico file with every size Windows asks for."""
    image, pictures = QImage(str(source)), []
    for size in SIZES:
        buffer = QBuffer()
        buffer.open(QBuffer.WriteOnly)
        image.scaled(size, size, mode=Qt.SmoothTransformation).save(buffer, "PNG")
        pictures.append(bytes(buffer.data()))
    entries, at = b"", 6 + 16 * len(SIZES)
    for size, data in zip(SIZES, pictures):
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), at)
        at += len(data)
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(struct.pack("<HHH", 0, 1, len(SIZES)) + entries + b"".join(pictures))

if __name__ == "__main__":
    icon = BASE / "build" / "contour.ico"
    make_icon(BASE / "docs" / "icon.png", icon)
    package = (BASE / "src" / "contour" / "__init__.py").read_text(encoding="utf-8")
    version = re.search(r'__version__ = "([\d.]+)"', package)[1]
    command = [
        sys.executable,
        "-m",
        "nuitka",
        "--mode=standalone",
        "--enable-plugin=pyside6",
        "--include-package=contour",
        "--include-package-data=contour",
        "--windows-console-mode=disable",
        f"--windows-icon-from-ico={icon}",
        "--product-name=Contour",
        "--file-description=Contour",
        f"--product-version={version}",
        f"--file-version={version}",
        "--output-dir=build",
        "--output-filename=Contour.exe",
        *sys.argv[1:],
        str(BASE / "Contour.pyw"),
    ]
    env = dict(os.environ, PYTHONPATH=str(BASE / "src"))
    sys.exit(subprocess.run(command, cwd=BASE, env=env).returncode)
