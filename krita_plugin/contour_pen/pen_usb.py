"""Read only the pen pressure over USB, for canvases receiving mouse input.

device.py, pen_response.py, assist.py and devices/ are copied here from src/contour by
scripts/install_krita.py.
"""

import time
from pathlib import Path

from .device import LOWER, RANGE, TIP, UPPER, load_devices, open_first
from .pen_response import RAW_MAX


class Pressure:
    def __init__(self):
        self.devices = load_devices(Path(__file__).parent / "devices")
        self.device = None
        self.dev = None
        self.retry = 0
        self.last = 0
        self.v = 0
        self.buttons = 0
        self.available = False
        self.near = 0  # When the pen was last above the tablet.
        self.at = (0, 0)  # Its place, from 0 to 1.
        self.barrel = 0  # When a button on the pen was last down.
        self.up = 0  # Since when the pen is lifted, 0 while it touches.

    def poll(self):
        now = time.monotonic()
        try:
            if self.dev is None:
                if now < self.retry:
                    return
                self.retry = now + 5
                from . import hid

                self.device, self.dev = open_first(hid, self.devices)
                self.available = True
            for _ in range(64):
                packet = self.dev.read(self.device.report_length)
                if not packet:
                    break
                mask = self.device.decode_buttons(packet)
                if mask is not None:
                    self.buttons = mask
                    continue
                point = self.device.decode_pen(packet)
                if not point:
                    continue
                flags, x, y, value = point
                if flags & RANGE:
                    self.near = now
                    self.at = x / self.device.max_x, y / self.device.max_y
                if flags & (LOWER | UPPER):
                    self.barrel = now
                if flags & (TIP | LOWER | UPPER):
                    self.up = 0
                elif not self.up:
                    self.up = now
                if flags & TIP and flags & RANGE and value:
                    self.v = min(value / RAW_MAX, 1)
                    self.last = now
        except (OSError, ImportError, AttributeError, RuntimeError):
            if self.dev:
                self.dev.close()
            self.dev = None
            self.available = False
            self.buttons = 0
            self.up = 0
            self.retry = now + 5

    def lifted(self):
        """Return for how many seconds the pen has surely been lifted."""
        return time.monotonic() - self.up if self.up else 0

    def close(self):
        """Is the pen above the tablet, or was it a moment ago?"""
        return time.monotonic() - self.near < 0.8

    def false_click(self):
        """Is the pen above the tablet with none of its own buttons pressed?"""
        now = time.monotonic()
        return now - self.near < 0.1 and now - self.barrel > 0.3

    def recent(self):
        return self.v if time.monotonic() - self.last < 0.085 else 0
