"""Virtual Windows Ink pen (experimental, not used by the application yet).

Windows 10 1809 and later can inject pen input for any program that supports
Windows Ink. The tablet driver keeps sending its own pen at the same time, so
scripts/try_virtual_pen.py has to show that both do not collide first.
"""

import ctypes as c
from ctypes import wintypes as w

PT_PEN = 3
FEEDBACK_NONE = 3
INRANGE, INCONTACT, FIRSTBUTTON = 0x2, 0x4, 0x10
DOWN, UPDATE, UP = 0x10000, 0x20000, 0x40000
PEN_MASK_PRESSURE = 1
MAX_PRESSURE = 1024


class PointerInfo(c.Structure):
    _fields_ = [
        ("pointerType", c.c_uint32),
        ("pointerId", c.c_uint32),
        ("frameId", c.c_uint32),
        ("pointerFlags", c.c_uint32),
        ("sourceDevice", w.HANDLE),
        ("hwndTarget", w.HWND),
        ("ptPixelLocation", w.POINT),
        ("ptHimetricLocation", w.POINT),
        ("ptPixelLocationRaw", w.POINT),
        ("ptHimetricLocationRaw", w.POINT),
        ("dwTime", w.DWORD),
        ("historyCount", c.c_uint32),
        ("InputData", c.c_int32),
        ("dwKeyStates", w.DWORD),
        ("PerformanceCount", c.c_uint64),
        ("ButtonChangeType", c.c_int32),
    ]


class PenInfo(c.Structure):
    _fields_ = [
        ("pointerInfo", PointerInfo),
        ("penFlags", c.c_uint32),
        ("penMask", c.c_uint32),
        ("pressure", c.c_uint32),
        ("rotation", c.c_uint32),
        ("tiltX", c.c_int32),
        ("tiltY", c.c_int32),
    ]


class TouchInfo(c.Structure):  # Only here to give the union its real size.
    _fields_ = [
        ("pointerInfo", PointerInfo),
        ("touchFlags", c.c_uint32),
        ("touchMask", c.c_uint32),
        ("rcContact", w.RECT),
        ("rcContactRaw", w.RECT),
        ("orientation", c.c_uint32),
        ("pressure", c.c_uint32),
    ]


class InfoUnion(c.Union):
    _fields_ = [("touchInfo", TouchInfo), ("penInfo", PenInfo)]


class TypeInfo(c.Structure):
    _fields_ = [("type", c.c_uint32), ("info", InfoUnion)]


class VirtualPen:
    """A pen that takes physical screen pixels and a pressure of 0..1."""

    def __init__(self):
        self.user = c.WinDLL("user32", use_last_error=True)
        create = self.user.CreateSyntheticPointerDevice
        create.argtypes = [c.c_uint32, c.c_ulong, c.c_uint32]
        create.restype = w.HANDLE
        self.user.InjectSyntheticPointerInput.argtypes = [w.HANDLE, c.POINTER(TypeInfo), c.c_uint32]
        self.user.DestroySyntheticPointerDevice.argtypes = [w.HANDLE]
        self.user.DestroySyntheticPointerDevice.restype = None
        self.handle = create(PT_PEN, 1, FEEDBACK_NONE)
        if not self.handle:
            raise c.WinError(c.get_last_error())
        self.contact = False
        self.pos = (0, 0)

    def move(self, x, y, pressure, down):
        if down:
            flags = INRANGE | INCONTACT | FIRSTBUTTON | (UPDATE if self.contact else DOWN)
        else:
            flags = INRANGE | (UP if self.contact else UPDATE)
        self._send(x, y, pressure if down else 0, flags)
        self.contact = down

    def leave(self):
        """Lift the pen and take it out of range."""
        if self.contact:
            self.move(*self.pos, 0, False)
        self._send(*self.pos, 0, UPDATE)

    def close(self):
        if self.handle:
            self.user.DestroySyntheticPointerDevice(self.handle)
            self.handle = None

    def _send(self, x, y, pressure, flags):
        packet = TypeInfo(type=PT_PEN)
        pen = packet.info.penInfo
        pen.pointerInfo.pointerType = PT_PEN
        pen.pointerInfo.pointerFlags = flags
        pen.pointerInfo.ptPixelLocation = w.POINT(x, y)
        pen.penMask = PEN_MASK_PRESSURE
        pen.pressure = round(max(0, min(1, pressure)) * MAX_PRESSURE)
        if not self.user.InjectSyntheticPointerInput(self.handle, c.byref(packet), 1):
            raise c.WinError(c.get_last_error())
        self.pos = (x, y)
