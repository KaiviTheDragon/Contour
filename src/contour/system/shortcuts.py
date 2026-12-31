"""Foreground editor shortcuts for Bosto."""

import ctypes as c
from pathlib import Path

import win32api
import win32gui
import win32process
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence

EDITORS = {
    "krita.exe",
    "photoshop.exe",
    "clipstudiopaint.exe",
    "sai.exe",
    "sai2.exe",
    "paintdotnet.exe",
    "gimp-3.0.exe",
    "gimp-2.10.exe",
    "firealpaca.exe",
    "medibangpaintpro.exe",
}
user = c.windll.user32


def executable(hwnd):
    return Path(program(hwnd)).name.lower()


def program(hwnd):
    """Return the path of the program that owns a window, or an empty string."""
    if not hwnd:
        return ""
    try:
        pid = win32process.GetWindowThreadProcessId(hwnd)[1]
        handle = win32api.OpenProcess(0x1000, False, pid)
        try:
            name = c.create_unicode_buffer(32768)
            length = c.c_ulong(len(name))
            if c.windll.kernel32.QueryFullProcessImageNameW(
                c.c_void_p(int(handle)), 0, name, c.byref(length)
            ):
                return name.value
        finally:
            handle.Close()
    except win32api.error:
        pass
    return ""


SPECIAL = {
    "[": 0xDB,
    "]": 0xDD,
    "=": 0xBB,
    "-": 0xBD,
    ",": 0xBC,
    ".": 0xBE,
    ";": 0xBA,
    "/": 0xBF,
    "\\": 0xDC,
    "'": 0xDE,
    " ": 32,
}
KEYS = {
    Qt.Key_Left: 37,
    Qt.Key_Right: 39,
    Qt.Key_Up: 38,
    Qt.Key_Down: 40,
    Qt.Key_Delete: 46,
    Qt.Key_Return: 13,
    Qt.Key_Backspace: 8,
    Qt.Key_Tab: 9,
    Qt.Key_Escape: 27,
}


def translate(text):
    seq = QKeySequence(text)
    if seq.count() != 1:
        return []
    item = seq[0]
    key = item.key()
    mods = item.keyboardModifiers()
    if mods & (Qt.MetaModifier | Qt.GroupSwitchModifier):
        return []
    vk = KEYS.get(key)
    if Qt.Key_A <= key <= Qt.Key_Z or Qt.Key_0 <= key <= Qt.Key_9:
        vk = int(key)
    elif Qt.Key_F1 <= key <= Qt.Key_F24:
        vk = 112 + int(key) - int(Qt.Key_F1)
    elif 0 <= key < 0x110000:
        vk = SPECIAL.get(chr(key))
        if vk is None:
            code = user.VkKeyScanW(int(key))
            if code & 0xFFFF != 0xFFFF:
                vk = code & 255
    if not vk:
        return []
    return [
        v for mod, v in [(Qt.ControlModifier, 17), (Qt.AltModifier, 18), (Qt.ShiftModifier, 16)] if mods & mod
    ] + [vk]


class Key(c.Structure):
    _fields_ = [
        ("vk", c.c_ushort),
        ("scan", c.c_ushort),
        ("flags", c.c_uint),
        ("time", c.c_uint),
        ("extra", c.c_size_t),
    ]


class Payload(c.Union):
    _fields_ = [("key", Key), ("mouse", c.c_byte * (32 if c.sizeof(c.c_void_p) == 8 else 24))]


class Input(c.Structure):
    _fields_ = [("type", c.c_uint), ("data", Payload)]


def send(events):
    packet = (Input * len(events))()
    for e, (vk, up) in zip(packet, events):
        e.type = 1
        e.data.key = Key(
            vk, user.MapVirtualKeyW(vk, 0), (2 if up else 0) | (1 if vk in (37, 38, 39, 40, 46) else 0), 0, 0
        )
    return user.SendInput(len(events), packet, c.sizeof(Input)) == len(events)


class EditorKeys:
    def __init__(self):
        self.space = None

    def release(self, index=None):
        if self.space and (index is None or self.space[0] == index):
            send([(32, True)])
            self.space = None

    def check(self):
        if self.space and win32gui.GetForegroundWindow() != self.space[1]:
            self.release()

    def press(self, index, hwnd, text):
        keys = translate(text)
        if not keys:
            return "Нет сочетания" if not text else "Клавиша не поддерживается"
        if any(win32api.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92, keys[-1])):
            return "Клавиша уже нажата"
        if win32gui.GetForegroundWindow() != hwnd:
            return "Окно сменилось"
        hold = keys == [32]
        events = [(k, False) for k in keys]
        if not hold:
            events.extend((k, True) for k in reversed(keys))
        if not send(events):
            return "Windows отклонила ввод"
        if hold:
            self.space = (index, hwnd)
        return text
