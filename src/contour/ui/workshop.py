"""The character being edited: selected part, changes and undo."""

import math
import time

from PySide6.QtCore import QObject, Signal

from contour.core import editing, posing, skeleton
from contour.core.figures import BODY, HEAD, handles, scene, view

PLAIN = (
    "jaw",
    "lip",
    "lipMid",
    *skeleton.SYMMETRIC,
    *skeleton.EAR_FORMS,
    *skeleton.EYE_FORMS,
)  # Forms without a size.
PLACE = ("x", "y", "size", "roll")
KEPT = (
    "kind",
    "head",
    "body",
    "muzzle",
    "ears",
    "horns",
    "neck",
    "tail",
    "wings",
    "custom",
    "yaw",
    "pitch",
    *PLACE,
)
PROPORTIONS = ("muzzle", "ears", "horns", "neck", "tail", "wings")


class Workshop(QObject):
    changed = Signal()
    chosen = Signal()
    jumped = Signal(object)  # A large change at once, with the state before it.

    def __init__(self, f):
        super().__init__()
        self.f = f
        self.part = None
        self.mirror = True
        self.stretch = False
        self.whole = True  # A hand or a foot takes the limb along.
        self.history = []
        self.undone = []  # Steps taken back, until the next change.
        self.last = 0.0
        self.seen = None  # The character that was shown last.
        self.held = None  # The state before a drag, while the pen is down.

    def change(self, values):
        """Apply settings. Quick changes in a row become one step of undo."""
        values = {k: v for k, v in values.items() if self.f.get(k) != v}
        if not values:
            return
        now = time.monotonic()
        if any(k in KEPT for k in values):
            # A drag is one step, however long it takes.
            if not self.last or not self.held and now - self.last > 0.6:
                self.history = [*self.history[-99:], {k: self.f[k] for k in KEPT}]
            self.last = now
            self.undone = []
        before = dict(self.f)
        self.f.update(values)
        self.check()
        self.changed.emit()
        if any(before[k] != self.f[k] for k in ("kind", "head", "body")):
            self.jumped.emit(before)

    def leap(self, values):
        """Apply a ready pose, look or view. The views show the way to it."""
        before = dict(self.f)
        self.last = 0.0
        self.change(values)
        self.show_way(before)

    def show_way(self, before):
        same = all(before[k] == self.f[k] for k in ("kind", "head", "body"))
        if same and any(before[k] != self.f[k] for k in KEPT):
            self.jumped.emit(before)

    def undo(self):
        self.step(self.history, self.undone)

    def redo(self):
        self.step(self.undone, self.history)

    def step(self, source, target):
        """Go one step back or forward and remember the way to return."""
        if source:
            values, before = source.pop(), dict(self.f)
            target.append({k: self.f[k] for k in values})
            self.f.update(values)
            self.last = 0.0
            self.check()
            self.changed.emit()
            self.show_way(before)

    def hold(self):
        """Begin a drag."""
        self.last = 0.0
        self.held = {k: self.f[k] for k in KEPT}, self.history, self.undone

    def drop(self, keep=True):
        """End a drag, or take it back as if it never happened."""
        if self.held and not keep:
            values, self.history, self.undone = self.held
            self.f.update(values)
            self.check()
            self.changed.emit()
        self.held = None
        self.last = 0.0

    def fixed(self, name):
        """Hips and a separate head have nothing to turn around: they turn the model."""
        return name == "root" or name == "head" and self.f["kind"] == HEAD

    def trim(self, found, name, s):
        """A point of the surface lights up the swelling on top, not its root inside the body."""
        if not skeleton.is_form(name):
            return found
        return found.tips([s.joints[n] for n in (name, editing.twin(name)) if n in s.joints])

    def reaction(self, name, f):
        """Return what a part takes along, on the model seen as in f, and does its twin move too.

        Nothing is guessed: the part is pulled a little on a copy, and whatever moved is the answer.
        """
        now = scene(self.f)
        if self.fixed(name):
            return now, False
        seen, s = view(f), skeleton.solve(self.f)
        x, y, _ = seen(s.joints[name])
        other = editing.twin(name)
        for way in ((0.04, -0.03), (-0.03, -0.04), (-0.04, 0.03)):  # Some parts do not go every way.
            to = x + way[0], -y + way[1]
            g = dict(self.f)
            g["custom"] = posing.drag(g, seen, name, to, way, self.stretch, self.mirror, self.whole)
            after = scene(g)
            found, grown = now.without(after), after.without(now)
            if grown.solid > found.solid:  # A swelling that is not there yet.
                found = grown
            if found or grown:
                found = self.trim(found or grown, name, s)
                new = skeleton.solve(g).joints
                both = other in new and math.dist(new[other], s.joints[other]) > 0.002
                return found, both
        return None, False

    def moved(self, values):
        """Take a new place on the screen after the canvas has moved."""
        self.f.update(values)
        # Earlier places belong to another position of the canvas.
        self.history, self.undone = (
            [{k: v for k, v in step.items() if k not in PLACE} for step in steps]
            for steps in (self.history, self.undone)
        )
        self.changed.emit()

    def check(self):
        if self.part and self.part not in handles(self.f):
            self.choose(None)

    def choose(self, name):
        if name and name not in handles(self.f):
            name = None  # The point is hidden now.
        if name != self.part:
            self.part = name
            self.chosen.emit()

    def abilities(self):
        """Return what can be done with the selected part."""
        name = self.part
        if not name:
            return set()
        if editing.is_extra(self.f, name):
            return {"length", "thickness", "add", "remove", "depth"}
        if name == "gaze":
            return {"depth", "lean"}
        if skeleton.is_form(name):
            extra = {"mouth"} if name[:3] == "lip" or name in ("chin", "nose", "noseTop") else set()
            return (
                {"add", "form"}
                | extra
                | (set() if name in ("noseTop", "under") or name[:-1] in PLAIN else {"thickness"})
            )
        if name == "muzzle":
            return {"length", "thickness", "add", "mouth"}
        if name.startswith("toe"):
            return {"length", "thickness", "depth"}
        if skeleton.is_eye(name):
            return {"length", "thickness", "eye"}
        if name == "root" or name == "head" and self.f["kind"] == HEAD:
            return {"add", "thickness" if name == "root" else "lean"}
        found = {"length", "add"}
        if name == "head":
            found.add("lean")
        if name != "muzzle":
            found.add("depth")
        if posing.limb_of(self.f, name):
            found.add("limb")
        if not name.startswith("earBase"):  # The size of an ear belongs to its tip.
            found.add("thickness")
        return found

    def sizes(self):
        return skeleton.solve(self.f).sizes.get(self.part, (100, 100))

    def edit(self, custom):
        self.change({"custom": custom})

    def drag(self, name, to, step, f=None):
        """Move a part, on the model seen as in f."""
        seen = view(f or self.f)
        self.edit(posing.drag(self.f, seen, name, to, step, self.stretch, self.mirror, self.whole))

    def depth(self):
        return posing.depth(self.f, view(self.f), self.part, self.whole)

    def setDepth(self, value):
        self.edit(posing.set_depth(self.f, view(self.f), self.part, value, self.mirror, self.whole))

    def lean(self):
        """Return the tilt of the head and its limit. A separate head is the whole model."""
        if self.f["kind"] == HEAD:
            return self.f["roll"], 180
        return skeleton.lean(self.f), skeleton.LEAN

    def setLean(self, value):
        if self.f["kind"] == HEAD:
            self.change({"roll": value})
        else:
            self.edit(editing.lean(self.f, value))

    def resize(self, **sizes):
        self.edit(editing.resize(self.f, self.part, mirror=self.mirror, **sizes))

    def reset(self):
        self.last = 0.0
        custom = editing.reset(self.f, self.part, self.mirror)
        if self.part == "muzzle":
            custom = editing.mouth(dict(self.f, custom=custom), **skeleton.MOUTH)
        self.edit(custom)

    def add(self):
        self.last = 0.0
        custom, name = editing.add(self.f, self.part, self.mirror)
        self.edit(custom)
        if name:
            self.choose(name)

    def remove(self):
        self.last = 0.0
        parent = skeleton.solve(self.f).bones[self.part].parent
        self.edit(editing.remove(self.f, self.part, self.mirror))
        self.choose(parent)

    def eye(self, **look):
        self.edit(editing.eye(self.f, **look))

    def top(self, **look):
        self.last = 0.0
        self.edit(editing.top(self.f, **look))

    def mouth(self, **look):
        self.edit(editing.mouth(self.f, **look))

    def thick(self, value):
        """Thickness of the whole muzzle down to the chin."""
        self.edit(editing.resize(self.f, "muzzle", thickness=value))

    def style(self, name):
        self.leap(editing.style(self.f, name))

    def preset(self, name):
        self.leap({"custom": editing.preset(self.f, name)})

    def recall(self, look):
        self.leap(editing.recall(self.f, look))

    def plain(self):
        """Return the character to its usual shape and pose."""
        keys = {skeleton.head_key(self.f)} | ({str(self.f["body"])} if self.f["kind"] == BODY else set())
        custom = {k: v for k, v in self.f["custom"].items() if k not in keys}
        self.leap({"custom": custom, **dict.fromkeys(PROPORTIONS, 100)})
