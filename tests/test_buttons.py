"""Tablet buttons and pen buttons on the test canvas."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from contour.ui.main_window import PEN, MainWindow

if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MainWindow(testing=True)
    win.timer.stop()
    win.auto.stop()
    win.isActiveWindow = lambda: True
    assert win.index == PEN
    assert win.brush.parentWidget() and win.pages.widget(0).isAncestorOf(win.brush)
    assert win.s["keys"] is not win.localKeys()
    win.assign("keys", 7, "Ctrl+F")
    assert win.localKeys()[7] == "Ctrl+Z"
    win.assign("keys", 7, "Ctrl+Z")
    win.go(0)

    def press(mask):
        win.report(bytes.fromhex("ee 01 08 04 00 00 00") + bytes([mask]) + bytes(9))

    for i in range(3):
        win.pad.point(QPointF(50, 50), 1, True)
        win.pad.finish()
    press(128)
    press(128)
    press(0)
    assert len(win.pad.lines) == 2
    QTest.keyClick(win.brush, Qt.Key_Z, Qt.ControlModifier)
    assert len(win.pad.lines) == 2
    press(128)
    press(0)
    assert len(win.pad.lines) == 1
    press(64)
    press(0)
    assert len(win.pad.lines) == 2
    win.lastInput.clear()
    QTest.keyClick(win.brush, Qt.Key_Z, Qt.ControlModifier)
    assert len(win.pad.lines) == 1
    win.report(bytes.fromhex("ee 01 0a 01 30 43 30 a1 13 00 00 00 00 00 00 00 00"))
    assert win.pad.erase and win.s["keys"][8] == "E"
    # The same button switches back to the brush, as E does in Krita.
    for flags, erase in (
        (0x10, True),
        (0x30, False),
        (0x30, False),
        (0x10, False),
        (0x30, True),
        (0x10, True),
    ):
        win.report(bytes.fromhex("ee 01 0a 01") + bytes([flags]) + bytes(12))
        assert win.pad.erase == erase and win.tool.text() == ("Кисть" if erase else "Ластик")
    win.act("Кисть")
    assert not win.pad.erase
    menus = []
    win.quickMenu = lambda: menus.append(True)
    for flags in (0x10, 0x12, 0x13, 0x12, 0x10):
        win.report(bytes.fromhex("ee 01 0a 01") + bytes([flags]) + bytes(12))
    assert menus == [True] and win.s["keys"][9] == "Space"

    # Brush contact, accidental barrel event at full pressure, then tip up.
    def point(flags, value):
        win.report(
            bytes.fromhex("ee 01 0a 01") + bytes([flags]) + bytes(4) + value.to_bytes(2, "little") + bytes(6)
        )

    from unittest.mock import patch

    with patch.object(win, "trigger") as trigger:
        point(0x11, 1024)
        point(0x13, 8191)
        point(0x12, 0)
        point(0x10, 0)
        trigger.assert_not_called()
        point(0x12, 0)
        point(0x13, 8191)
        point(0x10, 0)
        trigger.assert_called_once_with(9, "tablet")
    print("PASS: no pan during contact, deliberate upper button retained")
    win.go(1)
    for i in range(8):
        press(1 << i)
        press(0)
        assert str(i + 1) in win.buttonInfo.text()
    assert len(win.pad.lines) == 1
    print("PASS: 8 HID keys, undo, redo, held button, keyboard and duplicate suppression")
    # Straight line: the button locks the stroke and does nothing else.
    win.go(0)
    win.put("lineButton", 8)
    win.act("Очистить")
    press(128)
    for x, y in ((50, 50), (60, 51), (100, 54), (150, 70), (200, 40)):
        win.pad.point(QPointF(x, y), 1, True)
    press(0)
    win.pad.point(QPointF(220, 80), 1, True)
    win.pad.finish()
    assert len(win.pad.lines) == 1 and [round(p[0].y()) for p in win.pad.lines[0][1]] == [50] * 5
    win.pad.point(QPointF(50, 50), 1, True)
    win.pad.point(QPointF(100, 90), 1, True)
    win.pad.finish()
    assert win.pad.lines[1][1][-1][0].y() == 90
    # Guides: any tablet button, on every page.
    win.guide["button"] = 1
    win.go(1)
    press(1)
    press(0)
    assert win.guides.isVisible() and win.guideCheck.isChecked()
    press(1)
    press(0)
    assert not win.guides.isVisible()
    # One setting, two sliders.
    for slider in win.sliders["smooth"]:
        slider.setValue(slider.value() + 7)
    assert len({s.value() for s in win.sliders["smooth"]}) == 1
    print("PASS: eraser toggle, straight line, guides button, linked sliders")
    # Model: show it, then turn, move, resize and tilt it over the canvas.
    from PySide6.QtCore import QPoint

    from contour.core.figures import handles

    win.workshop.change({"button": 2, "edit": 3})
    press(2)
    press(0)
    assert win.figures.isVisible() and win.figureCheck.isChecked()
    press(4)
    press(0)
    editor = win.figureEditor
    QTest.qWait(200)
    assert editor and not win.figures.isVisible()

    def drag(start, dx, dy):
        a = start.toPoint()
        QTest.mousePress(editor, Qt.LeftButton, Qt.NoModifier, a)
        for i in range(1, 11):
            QTest.mouseMove(editor, a + QPoint(dx * i // 10, dy * i // 10))
        QTest.mouseRelease(editor, Qt.LeftButton, Qt.NoModifier, a + QPoint(dx, dy))

    old = dict(win.figure)
    drag(editor.center(), 60, -60)
    assert win.figure["yaw"] > old["yaw"] and win.figure["pitch"] > old["pitch"], win.figure
    assert (win.figure["x"], win.figure["size"]) == (old["x"], old["size"])
    drag(editor.center() - QPointF(editor.radius() * 1.2, 0), 100, 0)
    assert win.figure["x"] > old["x"] and win.figure["size"] == old["size"]
    # The wheel button only moves the model, wherever it was pressed.
    win.workshop.choose(None)
    old = dict(win.figure)
    a = editor.center().toPoint()
    QTest.mousePress(editor, Qt.MiddleButton, Qt.NoModifier, a)
    QTest.mouseMove(editor, a + QPoint(30, 10))
    QTest.mouseMove(editor, a + QPoint(-60, 20))
    QTest.mouseRelease(editor, Qt.MiddleButton, Qt.NoModifier, a + QPoint(-60, 20))
    assert win.figure["x"] < old["x"] and win.workshop.part is None
    assert all(win.figure[k] == old[k] for k in ("yaw", "pitch", "custom"))
    drag(editor.handles()[0], 40, 40)
    assert win.figure["size"] > old["size"] and win.figure["roll"] == 0
    drag(editor.handles()[1], 90, 0)
    assert win.figure["roll"] > 0
    press(4)
    press(0)
    assert win.figureEditor is None and win.figures.isVisible()
    press(2)
    press(0)
    assert not win.figures.isVisible()
    # Bodies: pull a hand, turn the gaze; the figure itself stays put.
    from contour.ui.figures import choose_body, from_side

    shop = win.workshop

    def spot(name):
        x, y = handles(win.figure)[name]
        return editor.center() + QPointF(x, y) * editor.radius()

    for body in range(5):
        shop.change({"kind": 1, **choose_body(body, win.figure["head"])})
        win.editFigure()
        editor = win.figureEditor
        QTest.qWait(100)
        old = dict(win.figure)
        for name in ("handR", "gaze"):
            before = win.figure["custom"]
            shop.choose(name)
            drag(spot(name), 25, -20)
            assert win.figure["custom"] != before and shop.part == name, (body, name)
        assert all(win.figure[k] == old[k] for k in ("x", "y", "size", "yaw", "pitch", "roll"))
        editor.close()
        app.processEvents()
        shop.preset("Сидит")
        shop.preset("Стоит")
        assert str(body) not in win.figure["custom"]
    print("PASS: model over the canvas, poses and gaze")
    # Laying a head over a drawing by marks. The wheel and the old model stay out of it.
    shop.change({"kind": 0, "head": 5, "yaw": -30, "custom": {}, "roll": 0, "pitch": 0, "size": 0.2})
    before = {k: win.figure[k] for k in ("x", "y", "size", "yaw", "pitch", "roll", "custom")}
    drawn = dict(win.figure, yaw=35, pitch=-10, roll=12, detail=True)
    win.matchButton.click()
    editor = win.figureEditor
    QTest.qWait(100)
    marking = editor.marking
    assert marking and editor.markBar.isVisible() and not editor.bar.isVisible()
    center = QPointF(editor.width() * 0.6, editor.height() * 0.5)

    def tap(name):
        x, y = handles(drawn)[name]
        QTest.mouseClick(editor, Qt.LeftButton, Qt.NoModifier, (center + QPointF(x, y) * 220).toPoint())

    for name in list(marking.steps):
        if name == "lipL":
            marking.skip()
        else:
            tap(name)
        if len(marking.marks) == 2:
            QTest.qWait(200)
            assert not marking.fitted and win.figure["yaw"] == -30
    editor.grab()
    assert marking.current() is None and "lipL" not in marking.marks
    # A mark can be moved, another touch near it does not add a new one.
    count = len(marking.marks)
    tap("nose")
    assert len(marking.marks) == count
    editor.markBar.findChildren(type(editor.match))[-1].click()
    assert editor.marking is None and editor.bar.isVisible()
    assert abs(win.figure["yaw"] - 35) < 8 and abs(win.figure["pitch"] + 10) < 8, win.figure
    assert abs(win.figure["roll"] - 12) < 6 and abs(editor.radius() / 220 - 1) < 0.1
    assert math.dist(editor.center().toTuple(), center.toTuple()) < 25
    shop.undo()
    assert {k: win.figure[k] for k in before} == before
    editor.mark()
    for name in ("eyeL", "eyeR", "nose"):
        tap(name)
    QTest.qWait(300)
    assert editor.marking.fitted and win.figure["yaw"] > 0
    QTest.keyClick(editor, Qt.Key_Escape)
    assert editor.marking is None and {k: win.figure[k] for k in before} == before
    editor.close()
    app.processEvents()
    for kind in (5, 6):  # Simple ball and circle with a cross.
        shop.change({"kind": kind})
        assert win.matchButton.parent() is None
        win.editFigure()
        win.figureEditor.close()
        app.processEvents()
    print("PASS: head by marks on a drawing, ball with a cross")
    # All points: they appear on request and can be pulled.
    shop.change({"kind": 0, "head": 5, "yaw": 90})
    assert "chin" not in handles(win.figure)
    win.detailButton.click()
    win.editFigure()
    editor = win.figureEditor
    QTest.qWait(100)
    assert editor.detail.isChecked() and "chin" in handles(win.figure)
    x, y = handles(win.figure)["chin"]
    shop.choose("chin")
    drag(spot("chin"), 0, 30)
    assert handles(win.figure)["chin"][1] > y and editor.panel.isVisible()
    editor.panel.buttons["add"].click()
    assert shop.part[0] == "x"
    editor.panel.buttons["remove"].click()
    assert shop.part == "chin"
    editor.panel.buttons["reset"].click()
    assert "shift" not in str(win.figure["custom"])
    editor.detail.click()
    assert shop.part is None and not win.detailButton.isChecked()
    editor.close()
    app.processEvents()
    shop.change({"kind": 1, **choose_body(4, 0)})
    # Groups of points: choosing one shows its small points, and only them.
    shop.change({"kind": 0, "head": 1, "yaw": 20})
    win.zoneChoice.setCurrentIndex(1)
    assert win.figure["detail"] and win.detailButton.isChecked()
    win.figureView.resize(600, 600)
    shown = win.figureView.points.shown(win.figureView.matrix())
    assert {"lidInL", "lidTopL", "eyeL"} <= set(shown) and "chin" not in shown, shown
    win.detailButton.click()
    assert win.figure["zone"] == 0 and win.zoneChoice.currentIndex() == 0
    # Undo and redo.
    shop.last = 0
    shop.change({"head": 2})
    shop.undo()
    assert win.figure["head"] == 1 and win.redoButton.isEnabled()
    shop.redo()
    assert win.figure["head"] == 2 and not win.redoButton.isEnabled()
    shop.undo()
    shop.change({"head": 3})
    assert not shop.undone
    shop.change({"kind": 1, **choose_body(4, 0)})
    # Mouth and place of the eyes, from the card and from the panel of the muzzle.
    from contour.ui.parts import MouthPanel

    short = win.characterBox.findChild(MouthPanel)
    short.sliders["open"][0].setValue(60)
    short.sliders["thick"][0].setValue(150)
    short.combos["place"].setCurrentIndex(1)
    short.combos["shape"].setCurrentIndex(2)
    found = win.figure["custom"]["h5"]
    assert found["mouth"] == {"open": 60, "shape": 2} and found["size"]["muzzle"] == [100, 150]
    shop.choose("muzzle")
    full = win.partPanel.mouth
    assert not full.isHidden() and full.sliders["open"][0].value() == 60
    full.combos["teeth"].setCurrentIndex(2)
    win.partPanel.buttons["reset"].click()
    assert "mouth" not in win.figure["custom"]["h5"]
    shop.choose("eyeR")
    assert full.isHidden()
    shop.choose(None)
    print("PASS: all points, mouth")
    # One part: tap a point, change its size, grow a new horn, take it all back.
    shop.plain()
    assert not win.figure["custom"]
    win.editFigure()
    editor = win.figureEditor
    QTest.qWait(100)
    QTest.mouseClick(editor, Qt.LeftButton, Qt.NoModifier, spot("tail5").toPoint())
    assert shop.part == "tail5" and editor.panel.isVisible() and not win.partPanel.isHidden()
    editor.panel.sliders["thickness"].setValue(250)
    assert win.figure["custom"]["4"]["size"] == {"tail5": [100, 250]}
    assert win.partPanel.sliders["thickness"].value() == 250
    shop.choose("hornBR")
    editor.panel.buttons["add"].click()
    assert shop.part == "x0R" and {"x0R", "x0L"} <= set(handles(win.figure))
    before = handles(win.figure)["x0R"]
    # Hovering names the part that a press takes, and Esc takes the drag back.
    for name in ("handR", "tail3"):
        a = spot(name).toPoint()
        # QTest would move the real pointer of Windows, which the editor may not notice.
        place = QPointF(a), QPointF(editor.mapToGlobal(a))
        app.sendEvent(editor, QMouseEvent(QEvent.MouseMove, *place, Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        hover = editor.points.hover
        editor.grab()
        kept, steps = win.figure["custom"], len(shop.history)
        QTest.mousePress(editor, Qt.LeftButton, Qt.NoModifier, a)
        assert hover and shop.part == hover, (name, hover, shop.part)
        QTest.mouseMove(editor, a + QPoint(20, 20))
        QTest.mouseMove(editor, a + QPoint(30, 30))
        assert win.figure["custom"] != kept
        editor.grab()
        QTest.keyClick(editor, Qt.Key_Escape)
        QTest.mouseMove(editor, a + QPoint(60, 40))
        QTest.mouseRelease(editor, Qt.LeftButton, Qt.NoModifier, a + QPoint(60, 40))
        assert win.figure["custom"] == kept and len(shop.history) == steps and editor.isVisible()
    shade = win.figure["shade"]
    QTest.keyClick(editor, Qt.Key_Z)
    assert win.figure["shade"] == (shade + 1) % 4 == editor.shade.currentIndex()
    QTest.keyClick(editor, Qt.Key_Right)
    assert win.figure["custom"] != kept
    shop.undo()
    shop.choose("x0R")
    drag(spot("x0R"), 40, -30)
    assert handles(win.figure)["x0R"] != before
    editor.panel.depth.setValue(70)
    assert abs(shop.depth() - 70) < 15 and editor.sideView.isVisible()
    # The side view moves the same part.
    side = editor.sideView
    QTest.qWait(200)  # It follows the main view a little later.
    x, y = handles(from_side(win.figure))["x0R"]
    at = side.matrix().map(QPointF(x, y)).toPoint()
    before = win.figure["custom"]
    QTest.mousePress(side, Qt.LeftButton, Qt.NoModifier, at)
    QTest.mouseMove(side, at + QPoint(-20, 0))
    QTest.mouseMove(side, at + QPoint(-30, 0))
    QTest.mouseRelease(side, Qt.LeftButton, Qt.NoModifier, at + QPoint(-30, 0))
    assert win.figure["custom"] != before
    shop.choose("x0R")
    editor.panel.buttons["remove"].click()
    assert "h5" not in win.figure["custom"] and shop.part == "hornBR"
    while shop.history:
        QTest.keyClick(editor, Qt.Key_Z, Qt.ControlModifier)
    assert "tail5" not in str(win.figure["custom"])
    # A tap on overlapping points takes the next one, a tap beside them lets go.
    shop.choose(None)
    shop.change({"kind": 1, **choose_body(4, 0)})
    seen = set()
    for _ in range(4):
        QTest.mouseClick(editor, Qt.LeftButton, Qt.NoModifier, spot("root").toPoint())
        seen.add(shop.part)
    assert len(seen) > 1, seen
    QTest.mouseClick(editor, Qt.LeftButton, Qt.NoModifier, QPoint(30, editor.height() - 30))
    assert shop.part is None and not editor.panel.isVisible()
    editor.close()
    app.processEvents()
    # Eyes and styles.
    shop.style("Кемоно")
    shop.choose("eyeR")
    win.partPanel.eyeCombos["shape"].setCurrentIndex(3)
    win.partPanel.eyeSliders["tilt"][0].setValue(-10)
    look = win.figure["custom"]["h5"]["eye"]
    assert (look["shape"], look["tilt"], look["iris"]) == (3, -10, 90), look
    shop.style("Обычный")
    assert "h5" not in win.figure["custom"]
    # Characters.
    shop.choose("chest")
    shop.resize(thickness=150)
    win.saveCharacter("Искра")
    shop.change({"kind": 0, "head": 2})
    shop.recall(win.characters["Искра"])
    assert win.figure["custom"]["4"]["size"]["chest"] == [100, 150] and win.figure["kind"] == 1
    print("PASS: size of one part, new circles, undo, overlapping points, characters")
    # The model stays on the Krita canvas while it is moved, turned, zoomed and mirrored.
    import math

    from PySide6.QtGui import QTransform

    left, top, width, height, _ = win.screenData()

    def canvas(turn=0, zoom=1, dx=0, flip=1):
        m = QTransform.fromTranslate(-500, -400) * QTransform.fromScale(zoom * flip, zoom)
        m *= QTransform().rotate(turn)
        m *= QTransform.fromTranslate(left + width / 2 + dx, top + height / 2)
        parts = m.m11(), m.m12(), m.m21(), m.m22(), m.dx(), m.dy()
        win.follower.link.send(7, parts, (1000, 800), (left, top, width, height))
        win.follower.poll()
        win.figures.repaint()
        return m

    def seen_at(name):
        """Return the place of a point in pixels of the picture."""
        w, h = width, height
        x, y = handles(win.figure)[name]
        f = win.figure
        at = QPointF(f["x"] * w + x * f["size"] * h, f["y"] * h + y * f["size"] * h)
        return (win.follower.shift() * win.follower.image().inverted()[0]).map(at)

    shop.change({"on": True, "follow": True, "x": 0.5, "y": 0.5, "roll": 0, "size": 0.2})
    canvas()
    start = {name: seen_at(name) for name in ("gaze", "handR", "tail5")}
    # The window is as large as the model, and a plain shift only moves it.
    layer = win.figures
    assert layer.width() < width * 0.8 and layer.width() == layer.height()
    QTest.qWait(200)
    drawn = []
    layer.paintModel, plain = lambda *args: drawn.append(plain(*args)), layer.paintModel
    before = layer.pos()
    layer.repaint, usual = lambda: drawn.append("repaint"), layer.repaint
    canvas_moved = QTransform.fromTranslate(40, 0)
    m = win.follower.matrix * canvas_moved
    parts = m.m11(), m.m12(), m.m21(), m.m22(), m.dx(), m.dy()
    win.follower.link.send(7, parts, (1000, 800), (left, top, width, height))
    win.follower.poll()
    assert layer.x() - before.x() == 40 and not drawn, (layer.pos(), before, drawn)
    del layer.repaint, layer.paintModel
    for move in (dict(dx=150), dict(turn=30, zoom=1.4, dx=80), dict(turn=-15, flip=-1)):
        canvas(**move)
        # The editor takes the shift over without moving the model.
        win.editFigure()
        QTest.qWait(50)
        win.figureEditor.close()
        app.processEvents()
        for name, place in start.items():
            now = seen_at(name)
            assert math.hypot(now.x() - place.x(), now.y() - place.y()) < 6, (move, name, now, place)
    # A pinned model stays the same picture after a turn.
    shop.change({"light": True})
    canvas()
    QTest.qWait(200)
    picture = layer.picture
    canvas(turn=25)
    QTest.qWait(250)
    assert layer.picture is picture and layer.isVisible()
    shop.change({"light": False})
    canvas(turn=20)
    QTest.qWait(250)
    assert layer.picture is not picture
    # The model goes away from the page and from the editor.
    assert layer.isVisible()
    win.goneButton.click()
    assert not layer.isVisible() and not win.figure["on"] and not win.goneButton.isEnabled()
    win.editFigure()
    win.figureEditor.remove()
    app.processEvents()
    assert not layer.isVisible() and not win.figureCheck.isChecked() and win.figureEditor is None
    shop.change({"on": True})
    assert layer.isVisible() and win.figureCheck.isChecked()
    win.setGuide("on", True)
    canvas(turn=10)
    assert win.guides.width() == width and win.follower.timer.isActive()
    win.setGuide("on", False)
    shop.change({"on": False})
    assert not win.follower.timer.isActive()
    print("PASS: model and guides follow the canvas")
