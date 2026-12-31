"""Exercise Krita's bundled Qt 5 with genuine QTabletEvent instances, without opening a drawing."""

from qt5env import QTabletEvent
from PyQt5.QtWidgets import QApplication, QWidget
from PyQt5.QtCore import QEvent, QPointF, Qt
from pathlib import Path
import atexit
import json
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from install_krita import copy_plugin

app = QApplication([])
# Assemble the plugin as the installer does. Any package name other than
# contour_pen keeps it from polling the tablet and the user's settings.
stage = tempfile.mkdtemp(prefix="contour-test-")
atexit.register(shutil.rmtree, stage, True)
copy_plugin(Path(stage) / "stage")
sys.path.insert(0, stage)
import importlib
import re

bridge = importlib.import_module("stage.contour_pen").instance
lib = importlib.import_module("stage.contour_pen.bridge")
bridge.timer.stop()
main_version = (Path(__file__).parent.parent / "src/contour/outputs/krita.py").read_text("utf-8")
assert re.search(r'PLUGIN = "(.+)"', main_version)[1] == lib.VERSION


reached = []  # Mouse events that the canvas itself got.


class KisOpenGLCanvas2(QWidget):
    def __init__(self):
        super().__init__()
        self.samples = []

    def tabletEvent(self, e):
        self.samples.append((e.type(), e.pressure(), e.posF().x(), e.timestamp()))
        e.accept()

    def mousePressEvent(self, e):
        reached.append(e.type())

    def event(self, e):
        if e.type() in lib.TOUCH:
            reached.append(e.type())
            e.accept()
            return True
        return super().event(e)

    mouseDoubleClickEvent = mouseMoveEvent = mouseReleaseEvent = mousePressEvent


class Other(QWidget):
    def __init__(self):
        super().__init__()
        self.samples = []

    tabletEvent = KisOpenGLCanvas2.tabletEvent


canvas = KisOpenGLCanvas2()


def event(kind, p, x=0, target=canvas):
    e = QTabletEvent(
        kind,
        QPointF(x, 5),
        QPointF(x + 200, 100),
        QTabletEvent.Stylus,
        QTabletEvent.Pen,
        p,
        2,
        3,
        0.0,
        0.0,
        0,
        Qt.NoModifier,
        100,
        Qt.NoButton if kind == QEvent.TabletMove else Qt.LeftButton,
        Qt.NoButton if kind == QEvent.TabletRelease else Qt.LeftButton,
    )
    e.setTimestamp(125)
    QApplication.sendEvent(target, e)


P, M, R = QEvent.TabletPress, QEvent.TabletMove, QEvent.TabletRelease
with tempfile.TemporaryDirectory() as folder:
    lib.CONFIG = Path(folder) / "settings.json"
    lib.STATUS = Path(folder) / "status.json"
    config = dict(profiles={"krita.exe": dict(power=200, sens=50, filter=55, dead=0, smooth=55)}, auto=True)

    def reload():
        lib.CONFIG.write_text(json.dumps(config))
        bridge.stamp = None
        bridge.tick()
        assert not bridge.error, bridge.error

    reload()
    event(P, 0.5)
    event(M, 1, 20)
    event(R, 0, 20)
    print(canvas.samples, bridge.error)
    assert canvas.samples == [(P, 0.25, 0, 125), (M, 0.625, 10, 125), (R, 0, 10, 125)]
    canvas.samples.clear()
    config["profiles"]["krita.exe"].update(dead=20, power=100, smooth=0, filter=0)
    reload()
    event(P, 0.05)
    event(M, 0.1)
    event(R, 0)
    assert not canvas.samples
    event(P, 0.1)
    event(M, 0.6)
    event(M, 0.7)
    event(R, 0)
    assert [x[0] for x in canvas.samples] == [P, M, R] and abs(canvas.samples[0][1] - 0.5) < 1e-6
    other = Other()
    event(P, 0.1, target=other)
    event(R, 0, target=other)
    assert other.samples[0][1] == 0.1
    from PyQt5.QtGui import QMouseEvent
    from unittest.mock import patch

    def mouse():
        for kind in (QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.MouseButtonRelease):
            e = QMouseEvent(
                kind,
                QPointF(4, 4),
                QPointF(9, 9),
                Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton,
                Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton,
                Qt.NoModifier,
            )
            QApplication.sendEvent(canvas, e)

    canvas.samples.clear()
    with patch.object(bridge.hid, "poll"):
        mouse()
        assert not canvas.samples
        import time

        bridge.hid.last = time.monotonic()
        bridge.hid.v = 0.6
        mouse()
        assert [e[0] for e in canvas.samples] == [P, M, R], (canvas.samples, bridge.error)
        assert abs(canvas.samples[0][1] - 0.5) < 1e-6
        print("PASS: mouse passthrough, Bosto pressure fallback")
    # The release must reach Krita whatever happens to the mouse events.
    down, double = QEvent.MouseButtonPress, QEvent.MouseButtonDblClick
    move, lift = QEvent.MouseMove, QEvent.MouseButtonRelease
    left, right = Qt.LeftButton, Qt.RightButton

    def send(kind, button=Qt.NoButton, held=Qt.NoButton, target=canvas):
        """Return whether the widget itself got the mouse event."""
        reached.clear()
        e = QMouseEvent(kind, QPointF(4, 4), QPointF(9, 9), button, held, Qt.NoModifier)
        QApplication.sendEvent(target, e)
        return bool(reached)

    def kinds():
        found = [e[0] for e in canvas.samples]
        canvas.samples.clear()
        assert not bridge.error and bridge.stroke is None and bridge.mouseCanvas is None, bridge.error
        return found

    def begin():
        now = time.monotonic()
        bridge.hid.last, bridge.hid.near, bridge.hid.barrel, bridge.hid.up = now, now, 0, 0
        assert not send(down, left, left)
        send(move, held=left)

    canvas.samples.clear()
    with patch.object(bridge.hid, "poll"):
        begin()
        send(move)  # The button is up, but the release was lost.
        assert kinds() == [P, M, R]
        begin()
        send(lift, left, target=other)
        assert kinds() == [P, M, R]
        for event_type in (QEvent.WindowDeactivate, QEvent.Hide):
            begin()
            QApplication.sendEvent(canvas, QEvent(event_type))
            assert not send(move, held=left) and not send(lift, left)
            assert kinds() == [P, M, R]
        begin()
        bridge.hid.up = time.monotonic() - 1
        bridge.check()
        assert kinds() == [P, M, R]
        begin()  # The second of two quick strokes.
        assert not send(double, left, left)
        assert not send(down, right, left | right) and not send(lift, right, left)
        assert not send(lift, left)
        assert kinds() == [P, M, R]
        # A quick stroke may also come as a double click alone.
        assert not send(double, left, left) and not send(lift, left)
        assert kinds() == [P, R]
        # The right button: false under a hovering pen, real on the pen and on a mouse.
        assert not send(down, right, right) and not send(lift, right)
        bridge.hid.barrel = time.monotonic()
        assert send(down, right, right) and send(lift, right)
        bridge.hid.barrel = bridge.hid.near = bridge.hid.last = 0
        assert send(down, right, right) and send(lift, right)
        assert send(down, left, left) and send(double, left, left) and send(lift, left)
        assert not kinds()
        with patch.object(bridge, "process", side_effect=ValueError):
            bridge.hid.last = time.monotonic()
            send(down, left, left)
        assert bridge.error == "ValueError" and bridge.mouseCanvas is None
        bridge.error = ""
        canvas.samples.clear()
    # Touches: a palm or the pen itself must not reach Krita as a finger while drawing.
    # Krita's Qt has no test module and touch points cannot be made here, so they are imitated.
    from types import SimpleNamespace

    from PyQt5.QtGui import QTouchDevice, QTouchEvent

    pad = QTouchDevice()
    pad.setType(QTouchDevice.TouchScreen)
    screen = app.primaryScreen().geometry()
    begin_touch, update, end = QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd
    under, away = (0.2, 0.5), (0.95, 0.95)
    states = {
        "press": (begin_touch, Qt.TouchPointPressed),
        "move": (update, Qt.TouchPointMoved),
        "release": (end, Qt.TouchPointReleased),
    }

    def touch(action, x=0, fingers=1):
        """Return the touches that Krita gets: this one, unless the bridge keeps it, and a cancel."""
        reached.clear()
        kind, state = states[action]
        place = QPointF(screen.x() + 0.2 * screen.width() + x, screen.y() + 0.5 * screen.height())
        point = SimpleNamespace(
            id=lambda: 3, state=lambda: state, pos=lambda: QPointF(x, 5), screenPos=lambda: place
        )
        fake = SimpleNamespace(
            type=lambda: kind,
            accept=lambda: None,
            touchPoints=lambda: [point] * fingers,
            modifiers=lambda: Qt.NoModifier,
            timestamp=lambda: 125,
            device=lambda: pad,
        )
        if not bridge.touch(canvas, fake):
            reached.append(kind)
        assert not bridge.error, bridge.error
        return [found for found in reached if found in lib.TOUCH]

    # A real event goes through the filter as well.
    bridge.hid.near = time.monotonic()
    with patch.object(bridge.hid, "poll"):
        for kind in (begin_touch, end):
            reached.clear()
            QApplication.sendEvent(canvas, QTouchEvent(kind, pad))
            assert not reached and not bridge.error, (reached, bridge.error)
    with patch.object(bridge.hid, "poll"):
        bridge.hid.near = bridge.hid.last = 0
        # One finger never reaches Krita, two do, with the beginning that it has missed.
        assert not touch("press") + touch("move", 210) + touch("release", 210)
        assert not touch("press")
        with patch.object(bridge, "begin", lambda *args: reached.append(begin_touch)):
            assert touch("move", fingers=2) == [begin_touch, update]
            assert touch("move", 20, fingers=2) == [update]
        assert touch("move", 30) == [QEvent.TouchCancel]  # One is left.
        assert not touch("move", 40) and not touch("release", 40)
        canvas.samples.clear()
        # A palm next to the pen, then a palm that lies there before the pen comes.
        bridge.hid.near = bridge.hid.last = time.monotonic()
        bridge.hid.at = away
        assert not touch("press") and not touch("release")
        assert not kinds()
        bridge.hid.near = bridge.hid.last = 0
        assert touch("press", fingers=2) == [begin_touch]
        bridge.hid.near = time.monotonic()
        assert touch("move", 210) == [QEvent.TouchCancel]
        assert not touch("move", 220) and not touch("release", 220)
        assert not kinds()
        # The pen itself as a finger draws.
        bridge.hid.at = under
        bridge.hid.last = bridge.hid.near = time.monotonic()
        assert not touch("press") and not touch("move", 210)
        assert not send(down, left, left) and not send(lift, left)
        assert not touch("release", 210)
        assert kinds() == [P, M, R]
    # Scrolling made by the pen, and a space bar whose release was lost.
    from PyQt5.QtGui import QKeyEvent

    gesture = QEvent(QEvent.NativeGesture)
    with patch.object(bridge.hid, "poll"), patch.object(lib, "space_down", lambda key: 0):
        bridge.hid.last = time.monotonic()
        assert bridge.eventFilter(canvas, gesture) and not bridge.eventFilter(other, gesture)
        freed = []
        with patch.object(bridge, "pass_on", lambda obj, e: freed.append((e.type(), e.key()))):
            bridge.eventFilter(canvas, QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier))
            begin()
            send(lift, left)
        assert freed == [(QEvent.KeyRelease, Qt.Key_Space)] and kinds() == [P, M, R]
        bridge.hid.last = 0
        assert not bridge.eventFilter(canvas, gesture)
    print("PASS: palm and pen as a finger")
    print("PASS: lost releases, quick strokes, false right clicks")
    # Straight line with neutral settings, held from the start and pressed mid-stroke.
    config["profiles"]["krita.exe"].update(dead=0, lineButton=2)
    reload()
    for late in (False, True):
        canvas.samples.clear()
        bridge.hid.buttons = 0 if late else 2
        event(P, 0.5)
        event(M, 0.5, 4)
        bridge.hid.buttons = 2
        event(M, 0.5, 60)
        bridge.hid.buttons = 0
        event(M, 0.5, 90)
        event(R, 0, 95)
        kinds = [e[0] for e in canvas.samples]
        assert kinds == ([P, M, M, M, R] if late else [P, M, M, R]), canvas.samples
        assert abs(canvas.samples[-1][2] - 95) < 1e-6 and not bridge.error
    print("PASS: straight line")
    config["kritaPen"] = False
    reload()
    event(P, 0.1)
    event(R, 0)
    assert canvas.samples[-2][1] == 0.1
    print(
        "PASS: dead zone, delayed press, pressure, filtering, position, release, widget isolation and bypass"
    )

# Place of the canvas: a window like in Krita with a rotated, zoomed and moved picture.
import os
from types import SimpleNamespace

from PyQt5.QtGui import QTransform
from PyQt5.QtWidgets import QMainWindow, QMdiArea

watch = importlib.import_module("stage.contour_pen.canvas")
link = watch.CanvasLink(f"Local\\ContourTest{os.getpid()}")
main = QMainWindow()
area = QMdiArea()
main.setCentralWidget(area)
pages = []
for _ in range(2):
    page, inner = QWidget(), KisOpenGLCanvas2()
    inner.setParent(page)
    inner.setGeometry(15, 25, 300, 200)
    area.addSubWindow(page)
    pages.append(inner)
main.setGeometry(100, 120, 700, 500)
main.show()
app.processEvents()
flake = QTransform.fromScale(0.5, 0.5)  # Image to flake.
turned = QTransform().rotate(30) * QTransform.fromTranslate(40, 60)
view = SimpleNamespace(
    flakeToImageTransform=lambda: flake.inverted()[0],
    flakeToCanvasTransform=lambda: turned,
    document=lambda: SimpleNamespace(width=lambda: 800, height=lambda: 600),
)
asked = []  # Every such call makes a new object inside Krita.
window = SimpleNamespace(activeView=lambda: asked.append("view") or view, qwindow=lambda: main)
api = SimpleNamespace(activeWindow=lambda: None, windows=lambda: asked.append("window") or [window])
watcher = watch.CanvasWatcher(app, api, link)
watcher.timer.stop()
watcher.tick()
assert link.read() is None  # Nobody has asked yet.
link.ask()
seen = []
for inner in pages:
    area.setActiveSubWindow(inner.window() if inner.isWindow() else inner.parentWidget().parentWidget())
    app.processEvents()
    watcher.tick()
    assert not watcher.error, watcher.error
    found = link.read()
    seen.append(found.document)
    ratio = inner.devicePixelRatioF()
    expected = inner.mapToGlobal(turned.map(flake.map(QPointF(200, 100))).toPoint())
    real = QTransform(*found.matrix).map(QPointF(200, 100))
    if ratio == 1:
        assert abs(real.x() - expected.x()) < 2 and abs(real.y() - expected.y()) < 2, (real, expected)
    assert found.size == (800, 600) and found.rect[2] <= 300 * ratio + 1
assert seen[0] != seen[1]
assert asked == ["window", "view", "view"]
watcher.again = 0
for _ in range(50):
    watcher.tick()
assert len(asked) == 3 and not watcher.error
watcher.moved = time.perf_counter()
watcher.tick()
# Hurries only while the canvas moves.
assert watcher.timer.interval() == watch.FAST
watcher.moved -= 1
watcher.tick()
assert watcher.timer.interval() == watch.CALM
turned = QTransform().rotate(31)
watcher.tick()
assert watcher.timer.interval() == watch.FAST and not watcher.error
# A pinned model: rarely, and never during a stroke.
watcher.light, watcher.moved = True, 0
turned = QTransform().rotate(31)
watcher.tick()
watcher.moved -= 1
watcher.tick()
assert watcher.timer.interval() == watch.REST
app.stroke, sent = {}, link.read().time
app.stroke["canvas"] = canvas
time.sleep(0.02)
watcher.tick()
assert link.read().time == sent
app.stroke = None
watcher.tick()
assert link.read().time > sent
watcher.timer.stop()
watcher.forget()
bridge.stop()
main.close()
print("PASS: place of the canvas for each document")
