"""Device decoding, calibration, settings and installer logic, without a window."""

import json
import math
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from install_krita import enable
from PySide6.QtCore import QPointF
from PySide6.QtGui import QTransform

from contour import config
from contour.core import editing, fitting, posing, shading, skeleton
from contour.core.assist import DEFAULTS as ASSIST
from contour.core.assist import StraightLine, held, options
from contour.core.canvas_link import CanvasLink
from contour.core.device import LOWER, RANGE, TIP, UPPER, Device, load_devices
from contour.core.figures import Rotation, build, handles, view
from contour.core.geometry import adjust, fit, project
from contour.core.hidden import Ball, Cone, Hull, Slab, visible
from contour.core.pen_response import blend, resolve
from contour.system.journal import Journal
from contour.ui import drawing, figures, follow, guides, motion, workshop

BOSTO = config.DEVICES / "bosto_0ed1_7821.json"


def pen(flags, x=0, y=0, p=0):
    body = bytes([flags]) + b"".join(v.to_bytes(2, "little") for v in (x, y, p))
    return bytes.fromhex("ee010a01") + body + bytes(6)


class DeviceTest(unittest.TestCase):
    def setUp(self):
        self.device = Device.load(BOSTO)

    def test_captured_report(self):
        data = bytes.fromhex("ee 01 0a 01 11 c3 12 1b 11 5a 02 00 00 00 00 00 00")
        self.assertEqual(self.device.decode_pen(data), (TIP | RANGE, 4803, 4379, 602))
        self.assertIsNone(self.device.decode_buttons(data))

    def test_button_click_is_not_a_stroke(self):
        self.assertEqual(self.device.decode_pen(pen(0x13, p=8191)), (UPPER | RANGE, 0, 0, 0))

    def test_buttons(self):
        data = bytes.fromhex("ee 01 08 04 00 00 00 80") + bytes(9)
        self.assertEqual(self.device.decode_buttons(data), 128)
        self.assertIsNone(self.device.decode_pen(data))

    def test_other_tablet_from_json(self):
        data = json.loads(BOSTO.read_text("utf8"))
        data["max_pressure"] = 4096
        data["pen"].update(lower_button=4, ghost_pressure=None)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "other.json").write_text(json.dumps(data), "utf8")
            other = load_devices(folder)[0]
        self.assertEqual(other.decode_pen(pen(0x15, p=2048)), (TIP | RANGE | LOWER, 0, 0, 4096))


class GeometryTest(unittest.TestCase):
    def test_project(self):
        device = Device.load(BOSTO)
        self.assertEqual(project(17920, 10240, (100, 0, 1920, 1080), (100, 0), device), (1919, 1079))

    def test_calibration(self):
        goal = [(192, 108), (1728, 108), (1728, 972), (192, 972)]
        coeff = fit([((x + 7, y - 4), (x, y)) for x, y in goal])
        self.assertEqual(adjust((507, 496), coeff), (500, 500))


class ConfigTest(unittest.TestCase):
    def test_old_settings_are_copied_once(self):
        with tempfile.TemporaryDirectory() as folder:
            old, new = Path(folder) / "old", Path(folder) / "new"
            old.mkdir()
            (old / "contour.json").write_text("1")
            config.prepare(old, new)
            self.assertEqual((new / "contour.json").read_text(), "1")
            (new / "contour.json").write_text("2")
            config.prepare(old, new)
            self.assertEqual((new / "contour.json").read_text(), "2")

    def test_profile_for_program(self):
        cfg = {"auto": True, "profiles": {"Общий": config.DEFAULT, "sai2.exe": config.DEFAULT}}
        self.assertEqual(resolve(cfg, "sai2.exe")[0], "sai2.exe")
        self.assertEqual(resolve(cfg, "krita.exe")[0], "Общий")


class Point:
    def __init__(self, x, y):
        self.x, self.y = (lambda: x), (lambda: y)

    def __add__(self, other):
        return Point(self.x() + other.x(), self.y() + other.y())

    def __mul__(self, k):
        return Point(self.x() * k, self.y() * k)


class AssistTest(unittest.TestCase):
    def test_line_snaps_once(self):
        line = StraightLine(Point(100, 100), 15)
        self.assertIsNone(line.apply(Point(110, 101)))
        for x, y in ((150, 103), (300, 160), (90, 0)):
            point = line.apply(Point(x, y))
            self.assertAlmostEqual(point.x(), x)
            self.assertAlmostEqual(point.y(), 100)

    def test_line_at_any_angle(self):
        line = StraightLine(Point(0, 0), 0)
        point = line.apply(Point(40, 30))
        self.assertAlmostEqual(point.x(), 40)
        self.assertAlmostEqual(point.y(), 30)

    def test_adaptive_smoothing(self):
        plain = dict(config.DEFAULT, smooth=50)
        smart = dict(plain, adaptive=True)
        start = (Point(0, 0), 1)

        def moved(distance, s):
            return blend(Point(distance, 0), 1, start, s)[0].x() / distance

        self.assertLess(moved(1, smart), moved(1, plain))
        self.assertGreater(moved(80, smart), moved(80, plain))
        self.assertEqual(moved(5, dict(smart, smooth=0)), 1)

    def test_options(self):
        self.assertEqual(options({}), ASSIST)
        self.assertRaises(ValueError, options, {"lineButton": 9})
        self.assertTrue(held(0b100, {"lineButton": 3}))
        self.assertFalse(held(0xFF, {"lineButton": 0}))


class FiguresTest(unittest.TestCase):
    def test_directions(self):
        x, y, z = Rotation(30, 20, 0)((0, 0, 1))
        self.assertTrue(x > 0 and y > 0 and z > 0)  # right and up
        x, y, _ = Rotation(0, 0, 90)((0, 1, 0))
        self.assertAlmostEqual(x, 1)  # clockwise
        self.assertAlmostEqual(y, 0)

    def figure(self, **values):
        return dict(figures.load(None), **values)

    def test_every_model_from_every_side(self):
        models = [dict(kind=kind) for kind in range(2, 5)]
        models += [dict(kind=0, head=head) for head in range(6)]
        models += [dict(kind=1, body=body, head=head) for body in range(5) for head in (0, 1, 4, 5)]
        models.append(dict(kind=1, body=4, head=5, tail=0, wings=0, ears=0))
        for model in models:
            for yaw in (-135, -90, 0, 50, 180):
                for pitch in (-90, -30, 0):
                    figure = build(self.figure(yaw=yaw, pitch=pitch, roll=15, **model))
                    points = [p[:2] for line, _, _ in figure.lines for p in line] + figure.shadow
                    self.assertTrue(points)
                    self.assertTrue(all(x * x + y * y < 3**2 for x, y in points), model)

    def pull(self, f, name, dx, dy, **options):
        """Drag a joint by a screen distance."""
        x, y, _ = view(f)(skeleton.solve(f).joints[name])
        return posing.drag(f, view(f), name, (x + dx, -y + dy), (dx, dy), **options)

    def test_drag_keeps_lengths(self):
        for body in range(5):
            f = self.figure(kind=1, body=body, head=(0, 1, 5, 2, 5)[body], yaw=25, pitch=-10)
            old = skeleton.solve(f)
            for name in old.bones:
                if name in ("gaze", "muzzle") or name.startswith(("toe", "eye", "earBase", "hornBase")):
                    continue
                new = skeleton.solve(dict(f, custom=self.pull(f, name, 0.05, 0.03)))
                self.assertNotEqual(old.joints[name], new.joints[name], (body, name))
                for bone in new.bones.values():
                    way = math.dist(new.joints[bone.name], new.joints[bone.parent])
                    self.assertAlmostEqual(way, old.length(bone.name), places=2, msg=(body, name))

    def test_hand_goes_to_the_pen_and_keeps_its_depth(self):
        for body in range(5):
            f = self.figure(kind=1, body=body, head=(0, 1, 5, 2, 5)[body], yaw=20)
            for name in ("wristR", "ankleL"):
                x, y, z = view(f)(skeleton.solve(f).joints[name])
                g = dict(f, custom=self.pull(f, name, 0.06, -0.12))
                a, b, c = view(g)(skeleton.solve(g).joints[name])
                self.assertAlmostEqual(a, x + 0.06, places=2, msg=(body, name))
                self.assertAlmostEqual(b, y + 0.12, places=2, msg=(body, name))
                self.assertAlmostEqual(c, z, places=2, msg=(body, name))

    def test_parts_do_not_get_into_the_body(self):
        chance = random.Random(5)
        for body in range(5):
            for name in ("handR", "footL", "elbowR", "kneeR", "wristL"):
                f = self.figure(kind=1, body=body, head=(0, 1, 5, 2, 5)[body], yaw=chance.randint(-90, 90))
                for _ in range(12):
                    step = chance.uniform(-0.12, 0.12), chance.uniform(-0.12, 0.12)
                    f["custom"] = self.pull(f, name, *step)
                    s = skeleton.solve(f)
                    solids = [
                        solid._replace(radii=tuple(r - posing.GAP for r in solid.radii))
                        for solid in posing.solids(f, s, name)
                    ]
                    self.assertTrue(posing.outside(solids, s.joints[name]), (body, name, f["yaw"]))

    def test_added_part_stays_out_of_the_head(self):
        f = self.figure(kind=0, head=5, yaw=0)
        f["custom"], name = editing.add(f, "hornBR")
        for _ in range(12):
            f["custom"] = self.pull(f, name, -0.05, 0.05)
            s = skeleton.solve(f)
            self.assertGreater(sum((v / r) ** 2 for v, r in zip(s.in_head(name), s.ball)), 0.98)

    def test_depth(self):
        for name in ("handR", "elbowR", "tail2", "earR"):
            f = self.figure(kind=1, body=1, head=1, yaw=30)
            for value in (60, -40):
                f["custom"] = posing.set_depth(f, view(f), name, value)
                self.assertLess(abs(posing.depth(f, view(f), name) - value), 12, name)

    def test_stretch_puts_the_point_under_the_pen(self):
        f = self.figure(kind=1, yaw=0)
        x, y = handles(f)["wristR"]
        f["custom"] = self.pull(f, "wristR", 0.05, 0.1, stretch=True)
        self.assertAlmostEqual(handles(f)["wristR"][0], x + 0.05, places=2)
        self.assertAlmostEqual(handles(f)["wristR"][1], y + 0.1, places=2)

    def test_arm_follows_shoulder_but_not_the_other_side(self):
        f = self.figure(kind=1)
        old = skeleton.solve(f).joints
        new = skeleton.solve(dict(f, custom=self.pull(f, "elbowR", 0.2, -0.2, mirror=True))).joints
        self.assertNotEqual(old["handR"], new["handR"])
        self.assertEqual(old["handL"], new["handL"])
        self.assertEqual(old["gaze"], new["gaze"])

    def test_head_leans_to_a_shoulder(self):
        for body in range(5):
            f = self.figure(kind=1, body=body)
            before = skeleton.solve(f)
            g = dict(f, custom=editing.lean(f, 30))
            after = skeleton.solve(g)
            self.assertEqual(before.axes[2], after.axes[2])  # Looks at the same place.
            self.assertAlmostEqual(skeleton.dot(before.axes[1], after.axes[1]), math.cos(math.radians(30)))
            self.assertGreater(skeleton.dot(after.axes[1], before.axes[0]), 0)  # Clockwise.
            self.assertEqual(skeleton.load_custom(g["custom"]), g["custom"])
            self.assertEqual(editing.reset(g, "gaze"), f["custom"])
            self.assertEqual(editing.preset(g, "Стоит"), f["custom"])
        self.assertEqual(skeleton.load_custom({"1": {"lean": 90}, "h1": {"lean": 10}}), {})

    def test_gaze_turns_all_the_way_round(self):
        f = self.figure(kind=1, body=1)
        for _ in range(12):
            f["custom"] = self.pull(f, "gaze", 0.1, 0)
        self.assertLess(skeleton.solve(f).world["gaze"][2], -0.9)

    def test_eyes(self):
        for head in range(6):
            f = self.figure(kind=0, head=head, yaw=0)
            before = handles(f)
            f["custom"] = self.pull(f, "eyeR", 0.08, 0.05, mirror=True)
            after = handles(f)
            self.assertAlmostEqual(after["eyeR"][0] - before["eyeR"][0], 0.08, delta=0.03)
            self.assertAlmostEqual(after["eyeR"][0], -after["eyeL"][0], places=3)
            s = skeleton.solve(f)
            on = sum((v / r) ** 2 for v, r in zip(s.in_head("eyeR"), s.ball))
            self.assertAlmostEqual(on, 1, places=3)
            for shape in range(6):
                for pupil in range(3):
                    f["custom"] = editing.eye(f, shape=shape, pupil=pupil, tilt=-20, iris=100)
                    self.assertTrue(build(f).lines)
            self.assertEqual(figures.load(json.loads(json.dumps(f)))["custom"], f["custom"])
            self.assertEqual(editing.reset(f, "eyeR", mirror=True), {})
        bad = {"h1": {"eye": {"shape": 9, "tilt": 400, "iris": "x", "pupil": True}}}
        self.assertEqual(figures.load({"custom": bad})["custom"], {})

    def test_ears_and_horns(self):
        for head in range(6):
            for ears in range(8):
                for horns in range(5):
                    f = self.figure(kind=0, head=head, yaw=25, detail=True)
                    f["custom"] = editing.top(f, ears=ears, horns=horns)
                    found = handles(f)
                    self.assertEqual("earR" in found, bool(ears))
                    self.assertEqual("earEdgeL" in found, bool(ears))
                    self.assertEqual("hornAL" in found, bool(horns))
                    if ears == horns or horns == 0:
                        self.assertTrue(build(f).lines)
            self.assertEqual(figures.load(json.loads(json.dumps(f)))["custom"], f["custom"])
        # Usual ones are not written down; every ear has its own size and edges.
        f = self.figure(kind=0, head=5, yaw=0, detail=True)
        self.assertEqual(editing.top(f, ears=0, horns=1), {})
        f["custom"] = editing.top(f, ears=1)
        f["custom"] = editing.resize(f, "earR", length=180, thickness=60)
        for name in ("earEdgeR", "earRimR", "earBendR"):
            x, y = handles(f)[name]
            still = handles(f)[name[:-1] + "L"]
            f["custom"] = self.pull(f, name, 0.06, -0.05)
            self.assertAlmostEqual(handles(f)[name][0], x + 0.06, places=2)
            self.assertAlmostEqual(handles(f)[name][1], y - 0.05, places=2)
            self.assertEqual(handles(f)[name[:-1] + "L"], still)
        f["custom"] = self.pull(f, "earBendR", 0, 0, mirror=True)
        both = dict(f, custom=self.pull(f, "earEdgeR", 0.05, 0, mirror=True))
        (x, y), (a, c) = (
            handles(dict(both, custom=editing.resize(both, "earL", 180, 60)))["earEdge" + n] for n in "RL"
        )
        self.assertAlmostEqual(x, -a, places=3)
        self.assertAlmostEqual(y, c, places=3)
        self.assertNotIn("shift", editing.top(f, ears=5)["h5"])
        self.assertEqual(figures.load({"head": 5, "ears": 40})["horns"], 40)  # Before 0.19.
        self.assertEqual(figures.load({"custom": {"h5": {"top": {"ears": 99}}}})["custom"], {})

    def test_styles(self):
        for body, head in enumerate((0, 1, 5, 2, 5)):
            for kind in (0, 1):
                f = self.figure(kind=kind, body=body, head=head)
                f["custom"], horn = editing.add(f, "head")
                for name in editing.STYLES:
                    f.update(editing.style(f, name))
                    self.assertTrue(build(f).lines)
                    self.assertIn(horn, handles(f))
                    self.assertEqual(figures.load(json.loads(json.dumps(f)))["custom"], f["custom"])
                f.update(editing.style(f, "Обычный"))
                self.assertEqual(editing.remove(f, horn), {}, (body, kind))
        # Chibi is two to three heads high.
        f = self.figure(kind=1, body=0, yaw=0)
        f.update(editing.style(f, "Чиби"))
        s = skeleton.solve(f)
        top = s.joints["head"][1] + s.scale
        chin = s.joints["head"][1] - s.scale
        height = top - min(y for _, y, _ in s.joints.values())
        self.assertTrue(2 < height / (top - chin) < 3.05, height / (top - chin))

    def test_every_form_follows_the_pen(self):
        for body, head in enumerate((0, 1, 5, 2, 5)):
            for kind, yaw in ((0, 0), (0, 40), (0, 90), (1, 60)):
                f = self.figure(kind=kind, body=body, head=head, yaw=yaw, detail=True)
                s = skeleton.solve(f)
                self.assertTrue(s.forms and set(s.forms) <= set(handles(f)))
                self.assertFalse(set(s.forms) & set(handles(dict(f, detail=False))))
                for name, form in s.forms.items():
                    if editing.twin(name) and view(f)(form.world(form.out))[2] < 0.2:
                        continue  # On the far side: nobody drags it from here.
                    step = 0.06 * form.scale
                    x, y = handles(f)[name]
                    g = dict(f, custom=self.pull(f, name, 0, step, mirror=True))
                    self.assertTrue(g["custom"], name)
                    a, c = handles(g)[name]
                    slides = name[:-1] in ("cheek", "brow") or name in (
                        "crown",
                        "nape",
                        "chin",
                        "forehead",
                        "stop",
                    )
                    if not slides:
                        self.assertLess(math.hypot(a - x, c - y - step), step * 0.7, (body, kind, yaw, name))
                    other = editing.twin(name)
                    if other:
                        one, two = (skeleton.solve(g).forms[n].place for n in (name, other))
                        self.assertAlmostEqual(one[0], -two[0], places=3)
                    else:
                        self.assertAlmostEqual(skeleton.solve(g).forms[name].place[0], 0)
                    self.assertTrue(build(g).lines)
                    self.assertEqual(figures.load(json.loads(json.dumps(g)))["custom"], g["custom"])
                    self.assertEqual(editing.reset(g, name, mirror=True), {}, name)

    def test_mouth(self):
        for head in range(6):
            f = self.figure(kind=0, head=head, yaw=90, detail=True)
            low = handles(f)["chin"][1]
            for shape in range(7 if head else 1):
                f["custom"] = editing.mouth(f, shape=shape, teeth=shape % 3, height=60 + 20 * shape, jaw=250)
                places = []
                for value in (0, 50, 100):
                    f["custom"] = editing.mouth(f, open=value)
                    places.append(handles(f)["chin"][1])
                    self.assertTrue(drawing.Drawing(f).lines)
                    self.assertEqual(figures.load(json.loads(json.dumps(f)))["custom"], f["custom"])
                self.assertEqual(places, sorted(places))
                self.assertGreater(places[2] - places[0], 0.2)
            # The chin of an open mouth still follows the pen.
            x, y = handles(f)["chin"]
            f["custom"] = self.pull(f, "chin", 0.05, 0.08)
            self.assertLess(
                math.hypot(handles(f)["chin"][0] - x - 0.05, handles(f)["chin"][1] - y - 0.08), 0.03
            )
            f["custom"] = editing.reset(f, "chin")
            self.assertEqual(editing.mouth(f, **skeleton.MOUTH), {})
            self.assertAlmostEqual(handles(dict(f, custom={}))["chin"][1], low)
        bad = {"h5": {"mouth": {"open": 101, "shape": True, "teeth": "x"}}}
        self.assertEqual(figures.load({"custom": bad})["custom"], {})

    def test_eyes_in_front(self):
        for head in range(1, 6):
            f = self.figure(kind=0, head=head, yaw=0)
            f["custom"] = self.pull(f, "eyeR", 0.05, 0.05, mirror=True)
            side = skeleton.solve(self.figure(kind=0, head=head)).local["eyeR"][0]
            f["custom"] = editing.eye(f, place=1)
            s = skeleton.solve(f)
            self.assertLess(s.local["eyeR"][0], side)
            self.assertAlmostEqual(s.local["eyeR"][0], -s.local["eyeL"][0])
            f.update(editing.style(f, "Кемоно"))
            self.assertEqual(skeleton.eye_look(f)["place"], 1)

    def test_ball_and_circle_with_a_cross(self):
        for yaw, pitch in ((0, 0), (40, -20), (180, 0), (90, 30)):
            ball, disc = (build(self.figure(kind=kind, yaw=yaw, pitch=pitch)).lines for kind in (5, 6))
            self.assertTrue(any(not front for _, front, _ in ball))  # The lines go around.
            self.assertTrue(all(front for _, front, _ in disc))
            self.assertLess(len(disc), len(ball))
            for points, *_ in ball:
                self.assertTrue(all(math.hypot(x, y) < 1.001 for x, y, *_ in points))

    def test_head_by_marks(self):
        chance = random.Random(5)
        for head in range(6):
            for few in (False, True):
                f = self.figure(kind=0, head=head, detail=True, yaw=chance.uniform(-55, 55))
                f.update(pitch=chance.uniform(-20, 20), roll=chance.uniform(-30, 30), muzzle=115)
                f["custom"] = editing.top(f, ears=2)
                found = handles(f)
                names = ("eyeL", "eyeR", "nose", "lipL", "lipR", "chin") if few else fitting.MARKS
                marks = {n: (900 + 200 * found[n][0], 500 + 200 * found[n][1]) for n in names}
                plain = self.figure(kind=0, head=head, detail=True)
                plain["custom"] = editing.top(plain, ears=2)
                values, center, size = fitting.fit(plain, marks)
                g = dict(plain, **values)
                self.assertEqual(figures.load(json.loads(json.dumps(g)))["custom"], g["custom"])
                for key, most in (("yaw", 12), ("pitch", 15), ("roll", 8)):
                    self.assertLess(abs(g[key] - f[key]), most, (head, few, key))
                self.assertLess(abs(size / 200 - 1), 0.3)
                for name, (x, y) in marks.items():
                    a, c = handles(g)[name]
                    off = math.hypot(center[0] + a * size - x, center[1] + c * size - y)
                    self.assertLess(off, 200 * 0.12, (head, few, name))
        # In profile one eye is enough, whichever of the two it is.
        for yaw in (-85, 85):
            f = self.figure(kind=0, head=1, detail=True, yaw=yaw)
            side = "R" if yaw < 0 else "L"
            marks = {
                n[:-1] + "L" if n[-1] in "LR" else n: handles(f)[n]
                for n in ("eye" + side, "nose", "chin", "lip" + side, "bridge", "ear" + side)
            }
            values, *_ = fitting.fit(self.figure(kind=0, head=1), marks)
            self.assertLess(abs(values["yaw"] - yaw), 25)
        self.assertIsNone(fitting.fit(f, {"nose": (1, 2), "chin": (1, 3)}))
        self.assertIsNone(fitting.fit(f, dict.fromkeys(("nose", "chin", "eyeL"), (1, 2))))

    def test_points_cover_the_whole_head(self):
        from contour.ui.parts import title

        for head in range(1, 6):
            f = self.figure(kind=0, head=head, yaw=40, detail=True)
            f["custom"] = editing.top(f, ears=2)
            forms = skeleton.solve(f).forms
            new = ["forehead", "stop", "throat", "noseTop", "under"]
            new += [n + "R" for n in ("temple", "noseWing", "pad", "snout", "jowl", "lipMid")]
            new += [e + p + "R" for e in ("earRim", "earEdge") for p in skeleton.EDGES]
            self.assertLessEqual(set(new), set(forms))
            names = [title(f, n) for n in forms]
            self.assertEqual(len(set(names)), len(names))
            for name in new:  # Every point stays where it was put and changes the model.
                way = (0, 0.12, 0) if name == "lipMidR" else tuple(0.12 * v for v in forms[name].out)
                g = dict(f, custom=editing.shape(f, name, way))
                moved = skeleton.solve(g).forms[name]
                self.assertLess(math.dist(moved.base, forms[name].base), 0.03, f"{head} {name}")
                self.assertGreater(math.dist(moved.place, forms[name].place), 0.05, f"{head} {name}")
                shown = [str([p for line in drawing.Drawing(h).lines for p in line[0]]) for h in (f, g)]
                self.assertTrue(shown[0] != shown[1], f"{head} {name}")
        # Both sides of the muzzle always have the same width.
        g = dict(f, custom=editing.shape(f, "padR", (0.1, 0, 0)))
        forms = skeleton.solve(g).forms
        self.assertAlmostEqual(forms["padR"].place[0], -forms["padL"].place[0])

    def test_landmarks_of_the_body_change_the_model(self):
        """Muscles, joints, lids and fur: each point has a name, moves and can be taken back."""
        from contour.ui.parts import ZONES, in_zone, title

        for body, head in enumerate((0, 1, 5, 2, 5)):
            f = self.figure(kind=1, body=body, head=head, yaw=40, detail=True)
            forms = skeleton.solve(f).forms
            names = [title(f, n) for n in handles(f)]
            self.assertEqual(len(set(names)), len(names), sorted(names))
            self.assertFalse(any(n.split(" ·")[0].isascii() for n in names), names)
            new = ["loin", "groin", "neckFront", "neckBack", "ribR", "flankR", "haunchR", "lidInR", "lidTopR"]
            new += [n + "R" for n in (*skeleton.MUSCLES, *skeleton.JOINTS)]
            new += [] if body in skeleton.FERALS else ["pecR"]
            new += ["tuftR", "tuftLowR"] if head in skeleton.FUR else []
            self.assertLessEqual(set(new), set(forms))
            usual = str([p for line in build(f).lines for p in line[0]] + build(f).solids)
            for name in new:
                way = tuple(0.12 * v for v in forms[name].out)
                g = dict(f, custom=editing.shape(f, name, way, mirror=True))
                now = str([p for line in build(g).lines for p in line[0]] + build(g).solids)
                self.assertNotEqual(usual, now, (body, name))
                other = editing.twin(name)
                if other:
                    one, two = (skeleton.solve(g).forms[n].place for n in (name, other))
                    self.assertAlmostEqual(one[0], -two[0], places=3, msg=name)
                self.assertEqual(editing.reset(g, name, mirror=True), {})
            for name in handles(f):  # Every point can be found in some group.
                self.assertTrue(any(in_zone(name, zone) for zone in range(1, len(ZONES))), name)

    def test_landmarks_turn_with_the_limb(self):
        """A pulled calf stays behind the shin in every ready pose."""
        for body in range(5):
            f = self.figure(kind=1, body=body)
            f["custom"] = editing.shape(f, "calfR", (0, -0.05, 0))
            for name in skeleton.presets(body):
                s = skeleton.solve(dict(f, custom=editing.preset(f, name)))
                form = s.forms["calfR"]
                along = skeleton.unit(skeleton.plus(s.joints["ankleR"], s.joints["kneeR"], -1))
                self.assertAlmostEqual(abs(skeleton.dot(form.axes[2], along)), 1, places=5)
                knee = skeleton.plus(s.joints["kneeR"], s.joints["hipR"], -1)
                way = skeleton.plus(s.joints["ankleR"], s.joints["hipR"], -1)
                bend = skeleton.plus(knee, way, -skeleton.dot(knee, way) / skeleton.dot(way, way))
                if skeleton.dot(bend, bend) > 0.003:
                    self.assertLess(skeleton.dot(form.world(form.out), bend), 0, (body, name))

    def test_turning_keeps_the_geometry(self):
        """Lines of a turned scene are the same as of a scene turned point by point."""
        for model in (dict(kind=0, head=2), dict(kind=1, body=4, head=5)):
            f = self.figure(**model)
            a, b = (sum(len(line) for line, *_ in build(dict(f, yaw=yaw)).lines) for yaw in (0, 180))
            self.assertTrue(a and b)
            full, quick = (drawing.Drawing(dict(f, yaw=33), fast).box for fast in (False, True))
            self.assertLess((full.center() - quick.center()).manhattanLength(), 0.02)
            self.assertLess(abs(full.width() - quick.width()) + abs(full.height() - quick.height()), 0.04)

    def test_every_point_shows_what_it_moves(self):
        """The glow is what really changes: a hand takes the arm, not the head or a leg."""
        f = self.figure(kind=1, body=1, head=1, yaw=30, detail=True)
        shop = workshop.Workshop(f)
        for name in handles(f):
            self.assertTrue(shop.reaction(name, f)[0], name)
        s = skeleton.solve(f)

        def box(name):
            return drawing.Glow(shop.reaction(name, f)[0], f).box

        def spot(name):
            x, y = handles(f)[name]
            return QPointF(x, y)

        arm = box("handR")
        self.assertTrue(arm.contains(spot("elbowR")))
        self.assertFalse(arm.contains(spot("gaze")) or arm.contains(spot("kneeR")))
        self.assertLess(box("cheekR").height(), 0.5 * s.scale * 2)
        shop.whole = False
        self.assertLess(box("handR").height(), arm.height() / 2)
        # Forms of a pair move together only if asked.
        self.assertTrue(shop.reaction("cheekR", f)[1])
        shop.mirror = False
        self.assertFalse(shop.reaction("cheekR", f)[1])
        self.assertEqual(f["custom"], {})  # Trying does not change the model.

    def test_drag_is_one_step_and_can_be_taken_back(self):
        f = self.figure(kind=1, body=1, head=1)
        shop = workshop.Workshop(f)
        shop.preset("Сидит")
        sitting, steps = f["custom"], len(shop.history)
        for keep in (False, True):
            shop.hold()
            for i in range(3):
                shop.drag("handR", (0.3 + i / 10, 0.1), (0.1, 0))
                shop.last -= 5  # Slow hands.
            self.assertNotEqual(f["custom"], sitting)
            shop.drop(keep)
            self.assertEqual(len(shop.history), steps + keep)
            self.assertEqual(f["custom"] == sitting, not keep)
        shop.undo()
        self.assertEqual(f["custom"], sitting)

    def test_filling_agrees_with_the_outline(self):
        for model in (dict(kind=0, head=2), dict(kind=1, body=4, head=5)):
            f = self.figure(**model)
            picture = drawing.Drawing(f)
            for look in (shading.SOFT, shading.TONES):
                image, box = picture.filled(look, picture.box, 200, True)
                self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
                filled = sum(
                    image.pixelColor(x, y).alpha() == 255
                    for x in range(0, image.width(), 4)
                    for y in range(0, image.height(), 4)
                )
                self.assertGreater(filled, 50)
                self.assertLess(abs(box.center().x() - picture.box.center().x()), 0.03)
        # The nearest ball wins.
        balls = [(i, Ball((0, 0, z), ((1, 0, 0), (0, 1, 0), (0, 0, 1)))) for i, z in ((1, 0), (2, 3))]
        for shapes in (balls, balls[::-1]):
            depth, part = shading.surface(shapes, 0, 0, 1, 1, 1)
            self.assertEqual((round(float(depth[0, 0]), 6), int(part[0, 0])), (4, 2))

    def test_way_between_poses(self):
        a = self.figure(kind=1, body=1, head=1, yaw=170)
        c = dict(a, yaw=-170, custom=editing.preset(a, "Сидит"))
        for t, end in ((0, a), (1, c)):
            g, s = skeleton.solve(motion.blend(a, c, t)).joints, skeleton.solve(end).joints
            self.assertLess(max(math.dist(g[n], s[n]) for n in s), 0.01)
        self.assertEqual(motion.blend(a, c, 0.5)["yaw"] % 360, 180)  # The short way around.

    def test_assembly_ends_with_the_model(self):
        picture = drawing.Drawing(self.figure(kind=1, body=1, head=1))
        plain = QTransform()
        counts = [len(drawing.assemble(picture, plain, t)[0]) for t in (0, 0.3, 0.6, 0.999)]
        self.assertEqual(counts, sorted(counts))
        self.assertEqual((counts[0], counts[-1]), (0, len(picture.lines)))

    def test_extreme_forms(self):
        chance = random.Random(3)
        for body, head in enumerate((0, 1, 5, 2, 5)):
            for kind in (0, 1):
                f = self.figure(kind=kind, body=body, head=head, detail=True)
                names = list(skeleton.solve(f).forms)
                for _ in range(6):
                    f["muzzle"] = chance.choice((20, 100, 180))
                    for name in names:
                        way = [chance.uniform(-2, 2) for _ in range(3)]
                        f["custom"] = editing.shape(f, name, way, mirror=chance.random() < 0.5)
                        f["custom"] = editing.resize(f, name, thickness=chance.choice((20, 100, 300)))
                    f["yaw"] = chance.randint(-180, 180)
                    numbers = [
                        v for line in drawing.Drawing(f).lines for p in line[0] for v in (p.x(), p.y())
                    ]
                    self.assertTrue(numbers and all(abs(v) < 9 for v in numbers))
                    self.assertEqual(figures.load(json.loads(json.dumps(f)))["custom"], f["custom"])

    def test_nostrils_reach_the_front(self):
        f = self.figure(kind=0, head=5, yaw=0, detail=True)
        nose = handles(f)["nose"]
        x, y = handles(f)["nostrilR"]
        f["custom"] = self.pull(f, "nostrilR", nose[0] + 0.05 - x, nose[1] - y, mirror=True)
        s = skeleton.solve(f)
        self.assertGreater(s.forms["nostrilR"].place[2], s.in_head("muzzle")[2] - 0.05)
        self.assertAlmostEqual(handles(f)["nostrilR"][0], 0.05, places=2)

    def test_line_goes_behind_a_solid_little_by_little(self):
        def left(shape):
            return sum(
                math.dist(p, q)
                for run, _ in visible([(0, shape)], [], [(1, line, True)])
                for p, q in zip(run, run[1:])
            )

        ball = Ball((0, 0, 0), ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
        # The line crosses the ball at an angle: only its far end is hidden.
        line = [(-2, 0, 2), (2, 0, -2)]
        self.assertAlmostEqual(left(ball), 4 - 1 - math.sqrt(0.5), delta=0.05)
        line = [(-2, 0, -2), (2, 0, -2)]
        self.assertAlmostEqual(left(ball), 2, delta=0.05)
        self.assertAlmostEqual(left(Cone((-1, 0, 0), 0.3, (1, 0, 0), 0.3)), 2, delta=0.05)
        cube = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        self.assertAlmostEqual(left(Hull(cube)), 2, delta=0.05)
        rows = ((0, 0, 1), (0, -1, 0), (1, 0, 0))  # The axis of the slab points to the right.
        slab = Slab((0, 0, 0), rows, (-1, 0.5, 0.5, 0), (1, 0.5, 0.5, 0), cube)
        self.assertAlmostEqual(left(slab), 2, delta=0.05)

    def test_presets(self):
        for body in range(5):
            f = self.figure(kind=1, body=body, yaw=0)
            for name in skeleton.presets(body):
                f["custom"] = editing.preset(f, name)
                self.assertTrue(f["custom"][str(body)]["pose"])
                self.assertEqual(figures.load(json.loads(json.dumps(f)))["custom"], f["custom"])
            self.assertEqual(editing.preset(f, "Стоит"), {})

    def test_one_part_changes_size(self):
        f = self.figure(kind=1, body=4, head=5)
        old = skeleton.solve(f)
        f["custom"] = editing.resize(f, "wristR", length=200, thickness=50, mirror=True)
        new = skeleton.solve(f)
        for side in "LR":
            self.assertAlmostEqual(new.length("wrist" + side), 2 * old.length("wrist" + side))
            self.assertEqual(new.thick("wrist" + side), 0.5)
        self.assertEqual(new.length("elbowR"), old.length("elbowR"))
        self.assertEqual(editing.reset(f, "wristR", mirror=True), {})

    def test_added_parts(self):
        for body, head in enumerate((0, 1, 5, 2, 5)):
            for kind in (0, 1):
                f = self.figure(kind=kind, body=body, head=head, detail=True)
                for parent in handles(f):
                    custom, name = editing.add(f, parent, mirror=True)
                    if parent == "gaze":
                        self.assertIsNone(name)
                        continue
                    g = dict(f, custom=custom)
                    self.assertIn(name, handles(g), (body, parent))
                    self.assertTrue(build(g).lines)
                    g["custom"], second = editing.add(g, name, mirror=True)
                    self.assertEqual(skeleton.solve(g).bones[second].parent, name)
                    self.assertEqual(figures.load(json.loads(json.dumps(g)))["custom"], g["custom"])
                    self.assertEqual(editing.remove(g, name, mirror=True), {}, (body, parent))

    def test_head_parts_are_shared_by_bodies_and_the_head(self):
        f = self.figure(kind=1, body=4, head=5)
        f["custom"], name = editing.add(f, "hornBR")
        self.assertIn(name, handles(dict(f, kind=0)))
        self.assertIn(name, handles(dict(f, body=2)))

    def test_character(self):
        f = self.figure(kind=1, body=4, head=5, tail=150)
        f["custom"] = editing.resize(f, "chest", thickness=140)
        look = json.loads(json.dumps(editing.character(f)))
        other = self.figure(kind=0, head=2, opacity=33)
        other.update(editing.recall(other, look))
        self.assertEqual((other["tail"], other["opacity"]), (150, 33))
        self.assertEqual(skeleton.solve(other).joints, skeleton.solve(f).joints)

    def test_damaged_changes_are_ignored(self):
        nan = float("nan")
        good = {"kneeL": [0, -1, 0]}
        pose = {**good, "kneeR": [0, 5, 0], "gaze": "x", "head": [nan, 0, 1]}
        # Poses written by 0.11 are taken over.
        self.assertEqual(figures.load({"poses": {"0": pose, "9": {}}})["custom"], {"0": {"pose": good}})
        extra = [{"name": "x1", "parent": "head", "v": [0, 0, 0], "r": 1}, {"name": "head"}, 5]
        bad = {
            "0": {"size": {"chest": [100, 9999], "head": 5}, "extra": extra},
            "h1": {"shift": {"chin": [0, nan, 0], "tail": [0, 1, 0], "": 1}},
        }
        self.assertEqual(figures.load({"custom": bad})["custom"], {})
        f = self.figure(kind=1)
        f["custom"] = {"0": {"extra": [{"name": "x1", "parent": "nothing", "v": [0, 1, 0], "r": 1}]}}
        self.assertTrue(build(f).lines)


class FollowTest(unittest.TestCase):
    def test_link(self):
        name = f"Local\\ContourTest{os.getpid()}"
        app, plugin = CanvasLink(name), CanvasLink(name)
        self.assertIsNone(app.read())
        self.assertFalse(plugin.asked())
        app.ask()
        self.assertTrue(plugin.asked())
        plugin.send(2**47, (1, 2, 3, 4, 5, 6), (100, 200), (0, 1, 2, 3))
        view = app.read()
        self.assertEqual(view[1:], (2**47, (1, 2, 3, 4, 5, 6), (100, 200), (0, 1, 2, 3)))
        self.assertTrue(view.fresh)

    def test_settled_model_looks_the_same(self):
        """Points of a model keep their place when the canvas shift is taken in."""
        for flip in (1, -1):
            shift = QTransform.fromScale(flip * 1.5, 1.5) * QTransform().rotate(40)
            shift *= QTransform.fromTranslate(30, -70)
            center, size, roll, mirrored = follow.settle(shift, 200, 300, 0.2, 25)
            self.assertEqual(mirrored, flip < 0)
            rest = follow.mirror(center) if mirrored else QTransform()
            old = (
                QTransform().rotate(25) * QTransform.fromScale(0.2, 0.2) * QTransform.fromTranslate(200, 300)
            )
            new = QTransform().rotate(roll) * QTransform.fromScale(size, size)
            new *= QTransform.fromTranslate(center.x(), center.y())
            for point in (QPointF(0, 0), QPointF(100, 0), QPointF(30, 80)):
                a, b = (old * shift).map(point), (new * rest).map(point)
                self.assertAlmostEqual(a.x(), b.x())
                self.assertAlmostEqual(a.y(), b.y())


class GuidesTest(unittest.TestCase):
    def test_tiny_area_is_ignored(self):
        self.assertEqual(guides.load({"area": [0.48, 0.75, 0.08, 0.11]})["area"], [0.0, 0.0, 1.0, 1.0])
        self.assertEqual(guides.load({"area": [0.1, 0.1, 0.7, 0.8]})["area"], [0.1, 0.1, 0.7, 0.8])


class JournalTest(unittest.TestCase):
    def test_stroke_state_and_clear(self):
        with tempfile.TemporaryDirectory() as folder:
            other = Path(folder) / "contour.json"
            other.write_text("{}")
            log = Journal(Path(folder))
            for p in (10, 500, 20):
                log.pen(TIP | RANGE, 1, 2, p, lambda: "krita.exe")
            log.pen(RANGE, 1, 2, 0, None)
            log.state("Krita", "нет связи")
            log.state("Krita", "нет связи")
            text = log.tail()
            self.assertEqual(len(text.splitlines()), 3)
            self.assertIn("точек=3", text)
            self.assertIn("нажим=10..500", text)
            log.clear()
            self.assertEqual((log.size(), other.read_text()), (0, "{}"))
            log.enable(False)
            log.write("x")
            self.assertEqual(log.size(), 0)

    def test_size_is_limited(self):
        with tempfile.TemporaryDirectory() as folder, patch("contour.system.journal.FILE_SIZE", 2000):
            log = Journal(Path(folder))
            for i in range(500):
                log.write(f"строка {i}")
            self.assertLess(log.size(), 5 * 2100)
            self.assertIn("строка 499", log.tail())
            log.enable(False)


class InstallerTest(unittest.TestCase):
    def test_enable(self):
        on = b"enable_contour_pen=true"
        self.assertEqual(enable(b"[a]\nx=1\n"), b"[a]\nx=1\n\n[python]\n" + on + b"\n")
        self.assertEqual(enable(b"[python]\ny=1\n[b]\n"), b"[python]\n" + on + b"\ny=1\n[b]\n")
        off = b"[python]\r\nenable_contour_pen=false\r\n[b]\r\n"
        self.assertEqual(enable(off), off.replace(b"false", b"true"))
        self.assertEqual(enable(enable(off)), enable(off))


if __name__ == "__main__":
    unittest.main()
