"""Build a standalone Contour folder with Nuitka into build/."""

import os
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    command = [
        sys.executable,
        "-m",
        "nuitka",
        "--mode=standalone",
        "--enable-plugin=pyside6",
        "--include-package=contour",
        "--include-package-data=contour",
        "--windows-console-mode=disable",
        "--output-dir=build",
        "--output-filename=Contour.exe",
        *sys.argv[1:],
        str(BASE / "Contour.pyw"),
    ]
    env = dict(os.environ, PYTHONPATH=str(BASE / "src"))
    sys.exit(subprocess.run(command, cwd=BASE, env=env).returncode)
