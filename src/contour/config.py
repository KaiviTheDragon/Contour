"""File locations, default profile and settings storage."""

import json
import os
import shutil
from pathlib import Path

from contour.core.assist import DEFAULTS as ASSIST

PACKAGE = Path(__file__).resolve().parent
DEVICES = PACKAGE / "devices"
DATA = Path(os.environ["APPDATA"]) / "Contour"
CONFIG = DATA / "contour.json"
CALIBRATION = DATA / "calibration.json"
KRITA_STATUS = DATA / "krita-status.json"
DRAWING = DATA / "drawing-day.json"
JOURNAL = DATA / "logs"
LOCK = DATA / "contour.lock"

DEFAULT = dict(
    power=100,
    sens=50,
    dead=0,
    smooth=0,
    brush=16,
    filter=0,
    flip=False,
    rotate=0,
    touch=True,
    multi=True,
    palm=True,
    color=0,
    area=100,
    keys=["[", "]", "=", "Ctrl+-", "H", "Ctrl+S", "Ctrl+Shift+Z", "Ctrl+Z", "E", "Space", "E"],
    actions=[
        "Меньше",
        "Больше",
        "Больше",
        "Меньше",
        "Кисть",
        "Сохранить",
        "Повторить",
        "Отменить",
        "Ластик",
        "Меню",
        "Ластик",
    ],
    quick=["Кисть", "Ластик", "Отменить", "Повторить"],
    **ASSIST,
)
ACTIONS = [
    "Кисть",
    "Ластик",
    "Меньше",
    "Больше",
    "Отменить",
    "Повторить",
    "Сохранить",
    "Очистить",
    "Меню",
    "Нет действия",
]


def read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def write(path, data):
    """Replace the file in one step, so a crash never leaves half of it."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def prepare(legacy=PACKAGE.parent.parent, data=DATA):
    """Create the data folder and copy settings that 0.7 kept beside the program."""
    data.mkdir(parents=True, exist_ok=True)
    for name in ("contour.json", "calibration.json"):
        old, new = legacy / name, data / name
        if old.is_file() and not new.exists():
            shutil.copy2(old, new)
