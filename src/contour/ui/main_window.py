"""Main window: navigation, tablet input and shortcuts forwarding."""

import copy
import os
import subprocess
import time
from pathlib import Path

import hid
import win32api
import win32gui
import win32process
from PySide6.QtCore import QEvent, QPoint, QPointF, QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QMenu,
    QMessageBox,
    QStackedWidget,
    QSystemTrayIcon,
    QWidget,
)

from contour import __version__
from contour.config import CALIBRATION, CONFIG, DEFAULT, DEVICES, DRAWING, JOURNAL, read, write
from contour.core.assist import DEFAULTS as ASSIST
from contour.core.assist import held
from contour.core.device import LOWER, RANGE, TIP, UPPER, load_devices, open_first
from contour.core.geometry import adjust, project
from contour.core.pen_response import RAW_MAX, raw_pressure
from contour.core.presence import CANVAS, NAMES, Presence
from contour.outputs import krita
from contour.system import discord
from contour.system.displays import screens
from contour.system.journal import Journal
from contour.system.shortcuts import EDITORS, EditorKeys, executable
from contour.ui.figures import BODIES, BODY, HEAD, HEADS, KINDS, FigureLayer
from contour.ui.figures import load as load_figure
from contour.ui.follow import Follower, local
from contour.ui.guides import KINDS as GUIDES
from contour.ui.guides import Guides
from contour.ui.guides import load as load_guides
from contour.ui.motion import Motion
from contour.ui.pages.assist import AssistPage
from contour.ui.pages.buttons import ButtonsPage
from contour.ui.pages.canvas import CanvasPage
from contour.ui.pages.figures import FiguresPage, load_characters
from contour.ui.pages.journal import JournalPage
from contour.ui.pages.options import OptionsPage
from contour.ui.pages.pen import PenPage
from contour.ui.pages.profiles import ProfilesPage
from contour.ui.pages.screen import ScreenPage
from contour.ui.pages.touch import TouchPage
from contour.ui.style import ACC, INK, SUB
from contour.ui.widgets import Bar, add, box, btn, card, check, combo, icon, label, row
from contour.ui.workshop import Workshop

PEN, LOG, ASSISTANTS, MODELS = 7, 8, 9, 10  # Page numbers.
# The side menu: what is used while drawing, then the test canvas, settings at the bottom.
MENU = {
    "В РЕДАКТОРАХ": (PEN, MODELS, ASSISTANTS, 1, 4),
    "ПРОБНЫЙ ХОЛСТ": (0, 6, 2, 3),
    "": (LOG, 5),
}
NO_PROFILE = (5, LOG, MODELS)  # Nothing here belongs to a profile.
DISCORD = {
    0: CANVAS,
    3: "calibration",
    PEN: "pen",
    ASSISTANTS: "assist",
    MODELS: "assist",
}  # Scenes of the pages.
BUTTONS = [f"Кнопка {i}" for i in range(1, 9)] + ["Ближняя", "Дальняя", "Торец"]


class MainWindow(
    CanvasPage,
    PenPage,
    ButtonsPage,
    TouchPage,
    ScreenPage,
    ProfilesPage,
    OptionsPage,
    JournalPage,
    AssistPage,
    FiguresPage,
    QWidget,
):
    def __init__(self, testing=False):
        super().__init__()
        self.testing = testing
        self.quitting = False
        self.devices = load_devices(DEVICES)
        self.device = self.devices[0]
        self.setObjectName("main")
        self.setWindowTitle(f"Contour {__version__}")
        self.setWindowIcon(icon(0xE76D, ACC))
        self.cfg = {} if testing else read(CONFIG)
        self.cal = self.cfg.setdefault("calibration", {} if testing else read(CALIBRATION))
        self.journal = Journal(
            JOURNAL,
            not testing and self.cfg.get("journal", True),
            self.cfg.get("journalPoints", False),
        )
        # A running 0.4 instance may write the old mapping back on exit.
        if not self.cfg.get("penMapVersion"):
            profile = self.cfg.get("profiles", {}).get("Общий")
            if profile and (profile["keys"][8], profile["actions"][8]) == ("Space", "Меню"):
                profile["keys"][8] = "E"
                profile["actions"][8] = "Ластик"
            self.cfg["penMapVersion"] = 1
        for profile in self.cfg.get("profiles", {}).values():
            for key, value in ASSIST.items():
                profile.setdefault(key, value)
        self.guide = self.cfg["guides"] = load_guides(self.cfg.get("guides"))
        # Tests never listen to a real Krita.
        self.follower = Follower(f"Local\\ContourTest{os.getpid()}") if testing else Follower()
        self.guides = Guides(self.follower)
        self.pluginReady = testing  # The plugin in Krita is known to be of this version.
        self.kritaRestart = krita.Restart(self)
        self.kritaRestart.said.connect(lambda text: self.canvasState.setText(text))
        self.figure = self.cfg["figure"] = load_figure(self.cfg.get("figure"))
        self.workshop = Workshop(self.figure)
        self.characters = self.cfg["characters"] = load_characters(self.cfg.get("characters"))
        if testing:  # Tests and screenshots need the final picture at once.
            Motion.allowed = False
        self.figures = FigureLayer(self.follower)
        self.figureEditor = None
        self.figureTab = 0
        self.initial = copy.deepcopy(self.cfg)
        self.profiles = self.cfg.setdefault("profiles", {"Общий": copy.deepcopy(DEFAULT)})
        self.name = self.cfg.get("current", "Общий")
        self.mon = screens()
        self.display = self.cfg.get("screen")
        if self.display not in self.mon:
            self.display = next(
                (k for k, v in self.mon.items() if self.isTabletScreen(v)), next(iter(self.mon))
            )
        self.dev = self.overlay = None
        self.raw = 0
        self.near = 0
        self.index = PEN
        self.nextTry = 0
        self.saveTimer = QTimer(self)
        self.saveTimer.setSingleShot(True)
        self.saveTimer.timeout.connect(self.save)
        self.presence = Presence(None if testing else read(DRAWING))
        self.dayTime = 0
        self.discord = None
        self.shell = box(True, 0)
        self.setLayout(self.shell)
        self.resize(1200, 800)
        self.keys = {}
        for i, n in enumerate([n for group in MENU.values() for n in group][:9]):
            self.keys[n] = QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, lambda page=n: self.go(page))
        self.figureKeys = [
            QShortcut(QKeySequence(key), self, act)
            for key, act in (
                ("Ctrl+Z", self.workshop.undo),
                ("Ctrl+Shift+Z", self.workshop.redo),
                ("Ctrl+Y", self.workshop.redo),
            )
        ]
        self.build()
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("Contour")
        menu = QMenu(self)
        menu.addAction("Открыть Contour", self.reveal)
        menu.addAction("Показать или убрать модель", self.toggleFigure)
        menu.addAction("Выход", self.quitApp)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda why: self.reveal() if why == QSystemTrayIcon.Trigger else None)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.buttonMask = 0
        self.penMask = 0
        self.penTime = 0
        self.tipDown = False
        self.editor = EditorKeys()
        QApplication.instance().aboutToQuit.connect(self.editor.release)
        self.lastInput = {}
        QApplication.instance().installEventFilter(self)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.poll)
        self.timer.start(5)
        self.auto = QTimer(self)
        self.auto.timeout.connect(self.foreground)
        self.auto.start(900)
        self.kritaTimer = QTimer(self)
        self.kritaTimer.timeout.connect(self.syncKrita)
        self.kritaTimer.timeout.connect(self.syncCanvas)
        self.kritaTimer.timeout.connect(self.syncDiscord)
        self.kritaTimer.timeout.connect(lambda: self.syncJournal() if self.index == LOG else None)
        self.kritaTimer.start(900)
        self.syncKrita()
        self.workshop.changed.connect(self.figureChanged)
        self.workshop.chosen.connect(self.showPart)
        self.follower.moved.connect(self.canvasMoved)
        self.follow()
        self.guides.apply(self.guide, self.qscreen())
        self.figures.apply(self.figure, self.qscreen())

    @property
    def s(self):
        return self.profiles[self.name]

    def qscreen(self):
        origin = QPoint(*self.screenData()[:2])
        return next(
            (q for q in QApplication.screens() if q.geometry().topLeft() == origin),
            QApplication.primaryScreen(),
        )

    def screenData(self):
        return self.mon[self.display]

    def localMatrix(self):
        """Physical pixels to the coordinates of a window over the whole tablet screen."""
        left, top, width, *_ = self.screenData()
        return local(left, top, width / self.qscreen().geometry().width())

    def isTabletScreen(self, data):
        return any(d.monitor_hint and d.monitor_hint in data[4] for d in self.devices)

    def calKey(self):
        _, _, w, h, ident = self.screenData()
        return f"{ident}_{w}_{h}"

    def changed(self):
        self.saveTimer.start(350)
        self.curve.update()

    def put(self, k, v):
        self.s[k] = v
        self.changed()

    def save(self):
        if self.testing:
            return
        self.cfg.update(current=self.name, screen=self.display)
        try:
            write(CONFIG, self.cfg)
            self.journal.write(f"Настройки сохранены, профиль «{self.name}»")
        except OSError as err:
            self.journal.write(f"Ошибка сохранения настроек: {err}")
            self.status.setText("Ошибка записи")
            self.status.setToolTip(str(err))

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def center(self):
        g = self.qscreen().availableGeometry()
        self.move(g.center() - self.rect().center())

    def quitApp(self):
        # Quitting closes the window, which would lead here once more.
        if self.quitting:
            return
        self.quitting = True
        if self.cfg.get("restore"):
            self.saveTimer.stop()
            self.cfg["profiles"] = self.initial.get("profiles", {"Общий": DEFAULT})
            self.cfg["calibration"] = self.initial.get("calibration", {})
            self.name = self.initial.get("current", "Общий")
            self.display = self.initial.get("screen", self.display)
        self.save()
        if self.discord:
            self.saveDay()
        if self.dev:
            self.dev.close()
        self.journal.pen_up()
        self.journal.write("Contour закрыт")
        self.guides.hide()
        self.figures.hide()
        self.tray.hide()
        QApplication.quit()

    def closeEvent(self, e):
        if self.cfg.get("tray") and self.tray.isVisible():
            self.hide()
            e.ignore()
        else:
            self.quitApp()

    def build(self):
        size = self.size()
        previous = (self.pad.lines, self.pad.redo) if hasattr(self, "pad") else None
        while self.shell.count():
            old = self.shell.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(224)
        left = box(False, 5, 15)
        side.setLayout(left)
        logo = QLabel()
        logo.setPixmap(icon(0xE76D, ACC).pixmap(33, 33))
        left.addSpacing(8)
        add(left, row(logo, label("Contour", 25, INK, 700), 1))
        self.sliders = {}  # The same setting may have a slider on several pages.
        self.nav = []
        titles = [
            "Холст",
            "Кнопки",
            "Касания",
            "Калибровка",
            "Профили",
            "Настройки",
            "Кнопки холста",
            "Перо",
            "Журнал",
            "Линии и сетка",
            "Модели",
        ]
        glyphs = [0xE76D, 0xE765, 0xE815, 0xE7F4, 0xE8F1, 0xE713, 0xE8EE, 0xEDC6, 0xE81C, 0xE80A, 0xE77B]
        for i, title in enumerate(titles):
            b = btn("  " + title, lambda n=i: self.go(n))
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setIcon(icon(glyphs[i], SUB))
            b.setIconSize(QSize(21, 21))
            if i in self.keys:
                b.setToolTip(f"{title} · {self.keys[i].key().toString()}")
            self.nav.append(b)
        for group, indices in MENU.items():
            left.addSpacing(16)
            if group:
                add(left, row(label("   " + group, 11, SUB, 650), 1))
            else:  # Settings stay at the bottom, where Windows programs keep them.
                left.addStretch(1)
            add(left, *[self.nav[i] for i in indices])
        self.status = label("●  Подключён" if self.dev else "Поиск пера…", 13, ACC)
        self.deviceName = label("", 15, INK, 650)
        self.deviceId = label("", 12, SUB)
        self.showDevice()
        device = card(self.deviceName, self.status, self.deviceId)
        device.layout().setContentsMargins(16, 12, 16, 12)
        device.layout().setSpacing(4)
        left.addSpacing(8)
        add(left, device)
        main = QWidget()
        v = box(False, 17, 26)
        main.setLayout(v)
        self.title = label("", 26, INK, 650)
        self.profile = combo(
            list(self.profiles),
            list(self.profiles).index(self.name),
            lambda n: self.select(list(self.profiles)[n]),
        )
        self.profile.setMinimumWidth(145)
        self.profile.setMaximumWidth(220)
        self.scope = label("  Только в Contour  ", 12, ACC, 600)
        self.scope.setStyleSheet(
            'background:#203b3c;color:#79ecd3;font:600 12px "Segoe UI";padding:5px;border-radius:8px'
        )
        self.profileName = label("Профиль", 13, SUB)
        self.profile.setToolTip(
            "Перо, кнопки и прямая линия хранятся в профиле отдельно для каждой программы"
        )
        add(v, row(self.title, self.scope, 1, self.profileName, self.profile))
        self.pages = QStackedWidget()
        v.addWidget(self.pages, 1)
        for fn in [
            self.canvasPage,
            self.keysPage,
            self.touchPage,
            self.screenPage,
            self.profilesPage,
            self.optionsPage,
            self.localPage,
            self.penPage,
            self.journalPage,
            self.assistPage,
            self.figuresPage,
        ]:
            q = QWidget()
            q.setLayout(fn())
            self.pages.addWidget(q)
        add(self.shell, side, main)
        self.shell.setStretch(1, 1)
        if previous:
            self.pad.lines, self.pad.redo = previous
        self.go(self.index)
        # New texts wrap at zero width first, which makes a visible window too tall.
        if self.isVisible() and not self.isMaximized():
            QTimer.singleShot(0, self, lambda: self.resize(size))

    def showDevice(self):
        self.deviceName.setText(self.device.name.upper())
        self.deviceId.setText(self.device.usb_id)

    def go(self, n):
        self.scope.setVisible(n in (0, 2, 3, 6))
        self.index = n
        for widget in (self.profileName, self.profile):
            widget.setVisible(n not in NO_PROFILE)
        # On the test canvas its own keys come first.
        for key in self.keys.values():
            key.setEnabled(n != 0 or key.key().toString() not in self.localKeys())
        for key in self.figureKeys:
            key.setEnabled(n == MODELS)
        self.pages.setCurrentIndex(n)
        self.title.setText(self.nav[n].text().strip())
        for j, b in enumerate(self.nav):
            b.setChecked(j == n)
            if b.hasFocus():
                self.nav[n].setFocus()
        self.pad.finish()
        if n == LOG:
            self.syncJournal()

    def slider(self, key, title, lo, hi, suffix="%"):
        value = label(str(self.s[key]) + suffix, 13, ACC, 600)
        b = Bar()
        b.setRange(lo, hi)
        b.setValue(self.s[key])

        def update(v):
            value.setText(str(v) + suffix)
            self.put(key, v)
            for other in self.sliders[key]:
                other.setValue(v)

        self.sliders.setdefault(key, []).append(b)
        b.valueChanged.connect(update)
        if key == "brush":
            self.brush = b
        return add(box(False, 3), row(label(title), 1, value), b)

    def toggle(self, key, t):
        return check(t, self.s[key], lambda val: self.put(key, val))

    def option(self, k, v):
        self.cfg[k] = v
        self.changed()

    def select(self, name):
        if name == self.name:
            return
        self.name = name
        self.build()
        self.changed()

    def foreground(self):
        if not self.cfg.get("auto") or self.overlay or QApplication.activeModalWidget():
            return
        try:
            pid = win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())[1]
            if pid == os.getpid():
                return
            name = executable(win32gui.GetForegroundWindow())
            self.select(name if name in self.profiles else "Общий")
        except Exception:
            return

    def inFront(self):
        """Return the known editor or the part of Contour that is in front."""
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None
        if win32process.GetWindowThreadProcessId(hwnd)[1] != os.getpid():
            name = executable(hwnd)
            return name if name in NAMES else None
        if self.overlay:
            return "calibration"
        if self.figureEditor and self.figureEditor.isActiveWindow():
            return "pose"
        return DISCORD.get(self.index, "setup")

    def syncDiscord(self):
        """Start or stop the Discord status and tell it what is going on."""
        if self.testing:
            return
        if not self.cfg.get("discord", False):
            if self.discord:
                self.discord.stop()
                self.discord = None
                self.saveDay()
                self.presence = Presence(self.presence.day)
            self.discordState.setText(discord.OFF)
            return
        if not self.discord:
            self.discord = discord.Link()
            self.discord.start()
        try:
            front = self.inFront()
        except win32gui.error:  # The window closed in the meantime.
            front = None
        idle = ((win32api.GetTickCount() - win32api.GetLastInputInfo()) & 0xFFFFFFFF) / 1000
        f, model = self.figure, ""
        if f["on"]:
            model = KINDS[f["kind"]].lower()
            if f["kind"] in (HEAD, BODY):
                model += " · " + (HEADS[f["head"]] if f["kind"] == HEAD else BODIES[f["body"]]).lower()
        guide = GUIDES[self.guide["kind"]].lower() if self.guide["on"] else ""
        tablet = self.device.name if self.dev else ""
        self.discord.show(
            self.presence.update(time.monotonic(), time.time(), front, idle, model, guide, tablet)
        )
        self.discordState.setText(self.discord.state)
        if time.monotonic() - self.dayTime > 60:
            self.saveDay()

    def saveDay(self):
        """Keep the counters of today for the next start."""
        self.dayTime = time.monotonic()
        if self.testing or not self.presence.day["date"]:
            return
        try:
            write(DRAWING, self.presence.day)
        except OSError as err:
            self.journal.write(f"Ошибка сохранения счётчиков: {err}")

    def native(self):
        try:
            panel = Path(self.device.control_panel)
            subprocess.Popen([str(panel)], cwd=panel.parent)
        except OSError as err:
            QMessageBox.warning(self, self.device.name, str(err))

    def eventFilter(self, obj, event):
        if (
            event.type() == QEvent.KeyPress
            and self.index == 0
            and isinstance(obj, QWidget)
            and obj.window() is self
            and not QApplication.activePopupWidget()
        ):
            key = QKeySequence(event.keyCombination()).toString()
            if key in self.localKeys() and key:
                if not event.isAutoRepeat():
                    self.trigger(self.localKeys().index(key), "keyboard")
                return True
        return super().eventFilter(obj, event)

    def trigger(self, index, source):
        now = time.monotonic()
        action = self.s["actions"][index]
        if source == "tablet" and index + 1 == self.guide["button"]:
            self.toggleGuides()
            return
        if source == "tablet" and index + 1 == self.figure["edit"]:
            self.editFigure()
            return
        if source == "tablet" and index + 1 == self.figure["button"]:
            self.toggleFigure()
            return
        if source == "tablet" and self.figureEditor and self.figureEditor.isActiveWindow():
            if self.s["keys"][index] == "Ctrl+Z":
                self.workshop.undo()
            return
        if source == "tablet":
            name = BUTTONS[index]
            shortcut = self.s["keys"][index] or "Не назначено"
            self.buttonInfo.setText(f"{name} · {shortcut}")
            self.localInfo.setText(f"{name} · {action}")
            if not self.isActiveWindow() and not self.overlay and self.cfg.get("external", True):
                hwnd = win32gui.GetForegroundWindow()
                exe = executable(hwnd)
                if exe in EDITORS or exe in self.profiles and exe.endswith(".exe"):
                    profile = (
                        self.profiles.get(exe, self.profiles["Общий"]) if self.cfg.get("auto") else self.s
                    )
                    if (
                        exe == "krita.exe"
                        and self.cfg.get("kritaPen", True)
                        and index + 1 == profile["lineButton"]
                    ):
                        self.journal.write(f"{name} нажата: {exe} → прямая линия")
                        self.forwardStatus.setText(f"{exe}   ·   {name}   →   прямая линия")
                        return
                    result = self.editor.press(index, hwnd, profile["keys"][index])
                    if result == "Ctrl+Z":
                        self.presence.undo()
                    self.buttonInfo.setText(f"{name} · {result}")
                    self.journal.write(f"{name} нажата: {exe} → {result}")
                    self.forwardStatus.setText(f"{exe}   ·   {name}   →   {result}")
                else:
                    self.journal.write(f"{name} нажата: {exe or '?'} не входит в список редакторов")
                    self.forwardStatus.setText("Активное окно не входит в список редакторов")
                return
            self.journal.write(f"{name} нажата в Contour")
            if index + 1 == self.s["lineButton"]:
                return
        if self.index != 0 or self.overlay or not self.isActiveWindow() or self.isMinimized():
            return
        if QApplication.activeModalWidget() or QApplication.activePopupWidget():
            return
        # The tablet can report a physical press and its keyboard shortcut together.
        previous, stamp = self.lastInput.get(action, (None, 0))
        if previous != source and now - stamp < 0.095:
            self.lastInput.pop(action, None)
            return
        self.lastInput[action] = (source, now)
        self.journal.write(f"Пробный холст: {action} ({'клавиатура' if source == 'keyboard' else 'планшет'})")
        self.act(action)

    def lineHeld(self):
        return held(self.buttonMask, self.s)

    def report(self, data):
        mask = self.device.decode_buttons(data)
        if mask is not None:
            pressed = mask & ~self.buttonMask
            released = self.buttonMask & ~mask
            self.buttonMask = mask
            for i in range(8):
                if not mask & (1 << i):
                    self.editor.release(i)
                if released & (1 << i):
                    self.journal.write(f"{BUTTONS[i]} отпущена")
                if pressed & (1 << i):
                    self.trigger(i, "tablet")
            return
        point = self.device.decode_pen(data)
        if point:
            flags, x, y, p = point
            self.penTime = time.monotonic()
            self.journal.pen(flags, x, y, p, lambda: executable(win32gui.GetForegroundWindow()))
            # A deliberate pan starts with the barrel button before the tip touches.
            # Ignore a new upper-button signal mid-stroke until its physical release.
            contact = bool(flags & (TIP | RANGE) == TIP | RANGE and p)
            self.penButtons(flags & (LOWER | UPPER) if flags & RANGE else 0, self.tipDown or contact)
            self.tipDown = contact
            if self.discord:
                size = self.qscreen().physicalSize()
                self.presence.pen(
                    self.penTime,
                    contact,
                    x / self.device.max_x * size.width(),
                    y / self.device.max_y * size.height(),
                    p / RAW_MAX,
                )
            self.onPoint(flags, x, y, p)

    def penButtons(self, mask, drawing=False):
        previous = self.penMask
        self.penMask = mask
        for index, bit in [(8, LOWER), (9, UPPER)]:
            if previous & bit and not mask & bit:
                self.editor.release(index)
                self.journal.write(f"{BUTTONS[index]} отпущена")
            if index == 9 and drawing:
                if mask & bit and not previous & bit:
                    self.journal.write(f"{BUTTONS[index]} пропущена: идёт штрих")
                continue
            if mask & bit and not previous & bit:
                self.trigger(index, "tablet")

    def poll(self):
        now = time.monotonic()
        self.editor.check()
        self.journal.pen_up(0.3)
        if self.penMask and now - self.penTime > 1.2:
            self.penButtons(0)
        if self.dev is None and now < self.nextTry:
            return
        try:
            if self.dev is None:
                self.device, self.dev = open_first(hid, self.devices)
                self.showDevice()
                self.journal.state("Планшет", f"подключён {self.device.name} {self.device.usb_id}")
                self.status.setText("●  Подключён")
            for _ in range(48):
                data = self.dev.read(self.device.report_length)
                if not data:
                    break
                if not self.testing:
                    self.report(data)
        except OSError as err:
            self.journal.pen_up()
            self.journal.state("Планшет", f"нет подключения ({err})")
            if self.dev:
                self.dev.close()
            self.editor.release()
            self.tipDown = False
            self.penMask = 0
            self.buttonMask = 0
            self.dev = None
            self.nextTry = now + 1.5
            self.status.setText("Нет подключения")
            self.pad.finish()
            if self.overlay:
                self.overlay.close()
        if self.near and now - self.near > 0.3:
            self.near = 0
            self.pad.finish()
            self.raw = 0
            self.curve.update()
            self.meter.setValue(0)
            self.readout.setText("0 / 8192")

    def onPoint(self, flags, x, y, p):
        left, top, w, h, _ = self.screenData()
        raw = project(x, y, self.screenData(), (left, top), self.device)
        down = bool(flags & TIP and p)
        if self.overlay:
            self.overlay.point(raw, down)
            return
        if not self.isVisible() or self.isMinimized():
            return
        # While another program is in front, the pen draws there: do not slow it down.
        if not self.testing and not self.isActiveWindow():
            return
        if self.index == PEN:
            self.raw = p if flags & RANGE else 0
            self.near = time.monotonic()
            self.curve.update()
            return
        if self.index != 0:
            return
        if not flags & RANGE:
            self.pad.finish()
            return
        self.raw = p
        self.near = time.monotonic()
        strength = raw_pressure(p, self.s)
        self.meter.setValue(round(8192 * strength))
        self.readout.setText(f"{p} / 8192   ·   {strength:.0%}")
        self.xy.setText(f"X  {x}    Y  {y}")
        self.curve.update()
        a, b = adjust(raw, self.cal.get(self.calKey()))
        u, v = (a / w - 0.5) * 100 / self.s["area"], (b / h - 0.5) * 100 / self.s["area"]
        if self.s["flip"]:
            u = -u
        for _ in range(self.s["rotate"]):
            u, v = -v, u
        rect = self.qscreen().geometry()
        screenPos = rect.topLeft() + QPoint(round((u + 0.5) * rect.width()), round((v + 0.5) * rect.height()))
        if (
            QApplication.activeModalWidget()
            or QApplication.activePopupWidget()
            or QApplication.widgetAt(screenPos) != self.pad
        ):
            self.pad.finish()
            return
        self.pad.point(QPointF(self.pad.mapFromGlobal(screenPos)), strength, down)
