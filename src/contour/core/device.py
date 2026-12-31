"""Tablet descriptions and report decoding.

This module has no Qt or Contour dependencies: scripts/install_krita.py copies
it next to the Krita plugin. A tablet with the same report layout as the Bosto
only needs a new JSON file in the devices folder.
"""

import json
import struct
from dataclasses import dataclass
from pathlib import Path

from .pen_response import RAW_MAX

# Normalized flags, the same for every tablet.
TIP, UPPER, RANGE, LOWER = 1, 2, 16, 32


@dataclass(frozen=True)
class Device:
    name: str
    vid: int
    pid: int
    usage_page: int
    report_length: int
    max_x: int
    max_y: int
    max_pressure: int
    pen_header: bytes
    pen_offset: int
    masks: tuple
    ghost_pressure: int | None
    button_header: bytes
    button_offset: int
    monitor_hint: str = ""
    control_panel: str = ""

    @classmethod
    def load(cls, path):
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        pen, buttons = d["pen"], d["buttons"]
        return cls(
            name=d["name"],
            vid=int(d["vid"], 16),
            pid=int(d["pid"], 16),
            usage_page=int(d["usage_page"], 16),
            report_length=d["report_length"],
            max_x=d["max_x"],
            max_y=d["max_y"],
            max_pressure=d["max_pressure"],
            pen_header=bytes.fromhex(pen["header"]),
            pen_offset=pen["offset"],
            masks=(
                (pen["tip"], TIP),
                (pen["upper_button"], UPPER),
                (pen["in_range"], RANGE),
                (pen["lower_button"], LOWER),
            ),
            ghost_pressure=pen.get("ghost_pressure"),
            button_header=bytes.fromhex(buttons["header"]),
            button_offset=buttons["offset"],
            monitor_hint=d.get("monitor_hint", ""),
            control_panel=d.get("control_panel", ""),
        )

    @property
    def usb_id(self):
        return f"{self.vid:04X}  /  {self.pid:04X}"

    def decode_pen(self, data):
        """Return (flags, x, y, pressure 0..RAW_MAX), or None for other reports."""
        data = bytes(data)
        if len(data) != self.report_length or not data.startswith(self.pen_header):
            return None
        raw_flags, x, y, p = struct.unpack_from("<BHHH", data, self.pen_offset)
        flags = sum(flag for mask, flag in self.masks if raw_flags & mask)
        # Some pen buttons simulate a full-pressure tip click.
        if flags & (LOWER | UPPER) and p == self.ghost_pressure:
            flags &= ~TIP
            p = 0
        if self.max_pressure != RAW_MAX:
            p = min(RAW_MAX, round(p * RAW_MAX / self.max_pressure))
        return flags, x, y, p

    def decode_buttons(self, data):
        """Return the bit mask of held tablet buttons, or None for other reports."""
        data = bytes(data)
        if len(data) != self.report_length or not data.startswith(self.button_header):
            return None
        return data[self.button_offset]


def load_devices(folder):
    return [Device.load(path) for path in sorted(Path(folder).glob("*.json"))]


def open_first(hid, devices):
    """Open the first connected tablet. Raises OSError if there is none."""
    for device in devices:
        for info in hid.enumerate(device.vid, device.pid):
            if info["usage_page"] == device.usage_page:
                handle = hid.device()
                handle.open_path(info["path"])
                handle.set_nonblocking(True)
                return device, handle
    raise OSError("No supported tablet")
