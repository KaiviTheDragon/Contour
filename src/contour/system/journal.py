"""Event journal for finding problems: buttons, strokes, connections and errors.

It records tablet input and the name of the active program. Keyboard typing in
other programs is never seen by Contour and never gets here.
"""

import logging
import time
from logging.handlers import RotatingFileHandler

from contour.core.device import RANGE, TIP

FILE_SIZE = 2 * 1024 * 1024
OLD_FILES = 4


class Journal:
    def __init__(self, folder, enabled=True, points=False):
        self.file = folder / "contour.log"
        self.points = points
        self.stroke = None
        self.states = {}
        self.handler = None
        self.enable(enabled)

    @property
    def enabled(self):
        return self.handler is not None

    def enable(self, on):
        if on == self.enabled:
            return
        if on:
            try:
                self.file.parent.mkdir(parents=True, exist_ok=True)
                self.handler = RotatingFileHandler(
                    self.file, maxBytes=FILE_SIZE, backupCount=OLD_FILES, encoding="utf-8"
                )
            except OSError:
                return
            self.handler.setFormatter(
                logging.Formatter("%(asctime)s.%(msecs)03d  %(message)s", "%Y-%m-%d %H:%M:%S")
            )
        else:
            self.handler.close()
            self.handler = None
            self.stroke = None

    def write(self, text):
        if self.handler:
            self.handler.handle(logging.LogRecord("contour", logging.INFO, "", 0, text, None, None))

    def state(self, name, text):
        """Write a repeated status only when it changes."""
        if self.enabled and self.states.get(name) != text:
            self.states[name] = text
            self.write(f"{name}: {text}")

    def pen(self, flags, x, y, p, program):
        """Follow the pen. program is a function, called once at the start of a stroke."""
        if not self.enabled:
            return
        if flags & TIP and flags & RANGE and p:
            now = time.monotonic()
            if self.stroke is None:
                self.stroke = dict(begin=now, start=(x, y), count=0, low=p, high=p)
                self.write(f"Штрих начат: x={x} y={y} нажим={p} программа={program() or '?'}")
            s = self.stroke
            s.update(end=now, last=(x, y), count=s["count"] + 1)
            s["low"], s["high"] = min(s["low"], p), max(s["high"], p)
            if self.points:
                self.write(f"  точка x={x} y={y} нажим={p}")
        else:
            self.pen_up()

    def pen_up(self, idle=0):
        """Finish the stroke, if the pen has been silent for idle seconds."""
        s = self.stroke
        if s is None or time.monotonic() - s["end"] < idle:
            return
        self.stroke = None
        self.write(
            f"Штрих закончен: x={s['last'][0]} y={s['last'][1]} точек={s['count']} "
            f"время={s['end'] - s['begin']:.2f} с нажим={s['low']}..{s['high']}"
        )

    def files(self):
        names = [self.file.name] + [f"{self.file.name}.{i}" for i in range(1, OLD_FILES + 1)]
        return [path for name in names if (path := self.file.with_name(name)).is_file()]

    def size(self):
        return sum(path.stat().st_size for path in self.files())

    def clear(self):
        """Delete the journal files only. Settings and calibration stay."""
        on = self.enabled
        self.enable(False)
        try:
            for path in self.files():
                path.unlink()
        finally:
            self.enable(on)

    def tail(self, lines=200):
        try:
            with self.file.open("rb") as f:
                f.seek(max(0, self.file.stat().st_size - lines * 160))
                text = f.read().decode("utf-8", "ignore")
        except OSError:
            return ""
        return "\n".join(text.splitlines()[-lines:])
