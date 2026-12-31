"""Connected monitors and their pixel geometry."""

import ctypes as c
from ctypes import wintypes as w

user = c.windll.user32
user.SetProcessDpiAwarenessContext(c.c_void_p(-4))


class Display(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("name", w.WCHAR * 32),
        ("label", w.WCHAR * 128),
        ("flags", w.DWORD),
        ("id", w.WCHAR * 128),
        ("key", w.WCHAR * 128),
    ]


class Monitor(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("rect", w.RECT),
        ("work", w.RECT),
        ("flags", w.DWORD),
        ("name", w.WCHAR * 32),
    ]


def screens():
    result = {}

    @c.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, c.POINTER(w.RECT), w.LPARAM)
    def visit(handle, *args):
        m = Monitor(c.sizeof(Monitor))
        if user.GetMonitorInfoW(w.HANDLE(handle), c.byref(m)):
            d = Display(c.sizeof(Display))
            user.EnumDisplayDevicesW(m.name, 0, c.byref(d), 0)
            r = m.rect
            result[m.name] = (r.left, r.top, r.right - r.left, r.bottom - r.top, d.id)
        return True

    user.EnumDisplayMonitors(None, None, visit, 0)
    return result
