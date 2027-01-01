"""Poseable skeletons for people, anthro characters, animals and dragons.

Axes: x to the viewer's right, y up, z towards the viewer. Bones of the head
(ears, horns, muzzle and everything added to them) live in the head's own axes,
so they follow the gaze and are shared by every body with the same head.

Changes are kept in f["custom"][key], where key is the number of the body, or
"h" and the number of the head:
  pose   bone -> unit direction
  size   bone -> [length, thickness] in percent
  extra  parts added by the user: name, parent, offset and radius
  eye    look of the eyes, only for heads: shape, pupil, tilt and iris
  top    only for heads: kinds of ears and horns
  mouth  only for heads: shape of the muzzle, open mouth, height, lower jaw and teeth
  lean   only for bodies: tilt of the head to a shoulder, in degrees
  shift  form -> how far a point of the surface is moved, see FORMS
"""

import math
import re
from dataclasses import dataclass, field, replace

HUMAN, ANTHRO, ANTHRO_DRAGON, FERAL, DRAGON = range(5)
FERALS = (FERAL, DRAGON)
WINGED = (ANTHRO_DRAGON, DRAGON)
# Kinds of heads.
PERSON, WOLF, FOX, CAT, RABBIT, SCALED = range(6)
HEAD, BODY_KIND = 0, 1  # f["kind"]: a separate head or a whole figure.
LIMIT = (20, 300)
EXTRA = re.compile(r"x\d{1,3}[LR]?")
# How much taller than an almond every eye shape is.
HEIGHTS = (1, 1.4, 1.9, 1.3, 1.2, 1)
# Points of the surface that change the form of the head and of the body.
HEAD_FORMS = ("nose", "bridge", "chin", "crown", "nape", "brow", "cheek", "jaw", "lip", "nostril")
HEAD_FORMS += (
    "forehead",
    "temple",
    "stop",
    "throat",
    "noseTop",
    "noseWing",
    "pad",
    "lipMid",
    "jowl",
    "snout",
    "under",
)
# Points along both edges of an ear, in its own axes, see Ear.
EDGES = {"Root": 0, "Low": 0.25, "": 0.5, "High": 0.75}
EAR_FORMS = (*(edge + part for edge in ("earRim", "earEdge") for part in EDGES), "earBend")
HEAD_FORMS += EAR_FORMS
# Corners of the eye and its lids, in the axes of the eye; tips of the fur on the cheeks.
EYE_FORMS = ("lidIn", "lidOut", "lidTop", "lidLow")
TUFTS = ("tuft", "tuftLow")
HEAD_FORMS += EYE_FORMS + TUFTS
SYMMETRIC = ("noseWing", "pad", "jowl", "snout")  # Widths of the muzzle: both sides always change together.
BODY_FORMS = ("waist", "belly", "keel", "withers", "rump", "loin", "groin", "neckFront", "neckBack")
BODY_FORMS += ("rib", "flank", "haunch", "pec")
# Landmarks of arms and legs: limb, its bone, part of the bone's length, side.
# Bulges of muscles lie along a bone, points of joints stick out of it.
FRONT, BACK, OUT = range(3)
MUSCLES = {
    "bicep": ("arm", 0, 0.42, FRONT),
    "tricep": ("arm", 0, 0.5, BACK),
    "forearm": ("arm", 1, 0.28, OUT),
    "thigh": ("leg", 0, 0.38, FRONT),
    "ham": ("leg", 0, 0.45, BACK),
    "shin": ("leg", 1, 0.45, FRONT),
    "calf": ("leg", 1, 0.3, BACK),
}
JOINTS = {
    "deltoid": ("arm", 0, 0, OUT),
    "elbowTip": ("arm", 1, 0, BACK),
    "kneeTip": ("leg", 1, 0, FRONT),
    "hock": ("leg", 1, 1, BACK),
}
BODY_FORMS += (*MUSCLES, *JOINTS)
FORMS = HEAD_FORMS + BODY_FORMS
REACH = {"head": 1.5, "body": 0.5}  # The longest shift, in head radii and in model units.

# Muzzle: length and cross-sections (part of the length, half width, half height, height).
# Eyes: turn to the side, height, half width and half height, in degrees and units.
ANIMALS = {
    WOLF: dict(
        ball=(0.9, 0.86, 1),
        length=1.2,
        muzzle=(
            (0, 0.52, 0.42, -0.18),
            (0.35, 0.34, 0.3, -0.26),
            (0.92, 0.2, 0.19, -0.34),
            (1, 0.13, 0.13, -0.33),
        ),
        eyes=(30, 9, 0.16, 0.08),
    ),
    FOX: dict(
        ball=(0.95, 0.82, 0.95),
        length=1.25,
        muzzle=(
            (0, 0.48, 0.38, -0.2),
            (0.35, 0.26, 0.23, -0.29),
            (0.92, 0.13, 0.13, -0.38),
            (1, 0.09, 0.09, -0.37),
        ),
        eyes=(32, 7, 0.16, 0.07),
    ),
    CAT: dict(
        ball=(0.98, 0.88, 0.95),
        length=0.62,
        muzzle=(
            (0, 0.5, 0.4, -0.2),
            (0.6, 0.38, 0.28, -0.32),
            (0.95, 0.27, 0.18, -0.35),
            (1, 0.16, 0.12, -0.33),
        ),
        eyes=(29, 4, 0.2, 0.15),
    ),
    RABBIT: dict(
        ball=(0.85, 0.88, 1),
        length=0.8,
        muzzle=(
            (0, 0.55, 0.48, -0.12),
            (0.5, 0.38, 0.36, -0.24),
            (0.93, 0.24, 0.23, -0.32),
            (1, 0.15, 0.15, -0.32),
        ),
        eyes=(56, 10, 0.18, 0.17),
    ),
    SCALED: dict(
        ball=(0.82, 0.72, 1),
        length=1.6,
        muzzle=(
            (0, 0.6, 0.46, -0.12),
            (0.35, 0.44, 0.34, -0.2),
            (0.85, 0.37, 0.28, -0.26),
            (1, 0.32, 0.25, -0.27),
        ),
        eyes=(47, 16, 0.13, 0.075),
    ),
}
# Ears: inner, outer and back corner, then the way to the tip and how much it bulges.
# The first ones belong to the animals with the same numbers.
NO_EARS, LEAF, FLOPPY, FIN = 0, 5, 6, 7
EARS = {
    WOLF: ((0.16, 0.8, 0.0), (0.72, 0.5, -0.1), (0.45, 0.6, -0.5), (0.16, 0.8, 0), 0.05),
    FOX: ((0.14, 0.8, 0.0), (0.82, 0.38, -0.1), (0.45, 0.6, -0.5), (0.26, 1.1, 0), 0.08),
    CAT: ((0.24, 0.82, 0.02), (0.84, 0.36, -0.05), (0.5, 0.6, -0.4), (0.2, 0.66, 0.05), 0.05),
    RABBIT: ((0.06, 0.86, -0.2), (0.44, 0.74, -0.3), (0.25, 0.7, -0.55), (0.2, 1.8, -0.35), 0.2),
    LEAF: ((0.56, 0.5, -0.12), (0.74, 0.08, -0.22), (0.55, 0.3, -0.5), (0.78, 0.3, -0.6), 0.2),
    FLOPPY: ((0.42, 0.78, -0.05), (0.8, 0.46, -0.12), (0.5, 0.6, -0.45), (0.6, -0.75, 0.12), 0.2),
    FIN: ((0.56, 0.52, -0.15), (0.74, 0.0, -0.2), (0.55, 0.25, -0.5), (0.7, 0.25, -0.6), 0.25),
}
DROOP = {FLOPPY: (0.34, 0.36, 0.02)}  # These ears go up and out before they hang.
# Horns: the place on the skull, the ways to the joints and the thickness at every joint.
NO_HORNS, SWEPT, UPRIGHT, CURLED, SHORT = range(5)
HORNS = {
    SWEPT: ((0.4, 0.42, -0.62), ((0.12, 0.36, -0.5), (0.02, 0.02, -0.65)), (0.17, 0.11, 0.03)),
    UPRIGHT: ((0.4, 0.66, -0.3), ((0.16, 0.6, -0.12), (-0.06, 0.6, 0.1)), (0.15, 0.1, 0.03)),
    CURLED: (
        (0.48, 0.56, -0.3),
        ((0.32, 0.2, -0.42), (0.22, -0.55, -0.12), (0.08, -0.12, 0.5)),
        (0.21, 0.19, 0.13, 0.04),
    ),
    SHORT: ((0.36, 0.68, -0.15), ((0.05, 0.2, -0.06), (0.02, 0.18, -0.1)), (0.12, 0.08, 0.03)),
}
TOP_RANGES = {"ears": (0, 7), "horns": (0, 4)}
# Eyes of a person in the same form as above.
HUMAN_EYES = (22, -10, 0.15, 0.09)
ALMOND, ROUND, TALL, SLEEPY, STRICT, CLOSED = range(6)
CIRCLE, SLIT, NO_PUPIL = range(3)
# Eyes that look forward like those of a person, in the same form.
FRONT_EYES = {
    WOLF: (22, 13, 0.16, 0.09),
    FOX: (23, 12, 0.16, 0.08),
    CAT: (23, 6, 0.2, 0.15),
    RABBIT: (27, 11, 0.18, 0.17),
    SCALED: (25, 27, 0.17, 0.1),
}
EYE_RANGES = {"place": (0, 1), "shape": (0, 5), "pupil": (0, 2), "tilt": (-45, 45), "iris": (20, 100)}
# Muzzle. Shapes change the width, top and bottom of the last three sections: the width is
# a factor, the others are parts of the half height of the section, up is positive.
USUAL, STRAIGHT, BLUNT, EASTERN, BEAK, UPTURNED, POINTED = range(7)
SNOUTS = {
    BLUNT: ((1.05, 0.05, 0), (1.12, 0.15, -0.1), (1.4, 0.45, -0.35)),
    EASTERN: ((0.85, -0.2, 0), (1.0, 0.2, 0), (1.35, 0.85, -0.15)),
    BEAK: ((1, 0.15, 0), (0.8, 0.05, -0.05), (0.5, -0.85, -0.75)),
    UPTURNED: ((1, -0.1, 0), (1, 0.25, 0.15), (0.95, 0.9, 0.4)),
    POINTED: ((0.85, 0, 0), (0.62, -0.25, 0.15), (0.45, -0.35, 0.35)),
}
NO_TEETH, FANGS, ALL_TEETH = range(3)
MOUTH = {"shape": USUAL, "open": 0, "height": 100, "jaw": 100, "teeth": FANGS}
MOUTH_RANGES = {"shape": (0, 6), "open": (0, 100), "height": (50, 200), "jaw": (50, 250), "teeth": (0, 2)}
# Fur on the cheeks: how long it is, in head radii.
FUR = {WOLF: 0.24, FOX: 0.3, CAT: 0.14}
LEAN = 60  # The most that a head leans to a shoulder.
MUZZLE = 0.45  # Where the muzzle starts, in head radii.


def plus(a, b, k=1.0):
    return tuple(x + y * k for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(v):
    size = math.sqrt(dot(v, v))
    return tuple(x / size for x in v) if size > 1e-9 else (0.0, 0.0, 1.0)


def turn(v, axis, angle):
    """Rotate v around a unit axis."""
    c, s = math.cos(angle), math.sin(angle)
    k = dot(axis, v) * (1 - c)
    w = cross(axis, v)
    return tuple(x * c + y * s + z * k for x, y, z in zip(v, w, axis))


def frame(forward, up):
    """Return right, up and forward axes; up is only a hint."""
    f = unit(forward)
    side = cross(up, f)
    if dot(side, side) < 0.02:
        side = cross((0, 1, 0) if abs(f[1]) < 0.9 else (0, 0, -1), f)
    r = unit(side)
    return r, cross(f, r), f


def on_ball(side, up, ball=(1, 1, 1)):
    """Return a point of the skull from two angles in degrees."""
    a, b = math.radians(side), math.radians(up)
    return math.sin(a) * math.cos(b) * ball[0], math.sin(b) * ball[1], math.cos(a) * math.cos(b) * ball[2]


def skull(f):
    return (1, 1, 1) if f["head"] == PERSON else ANIMALS[f["head"]]["ball"]


def to_surface(v, ball):
    """Move a point along its ray to the surface of the skull."""
    k = math.sqrt(sum((x / r) ** 2 for x, r in zip(v, ball)))
    return tuple(x / k for x in v)


def eye_base(f):
    """Return angles and half sizes of the usual eye of this head."""
    if f["head"] == PERSON:
        return HUMAN_EYES
    return FRONT_EYES[f["head"]] if eye_look(f)["place"] else ANIMALS[f["head"]]["eyes"]


def eye_look(f):
    """Return shape, pupil, tilt and iris of the eyes."""
    head = f["head"]
    soft = head in (CAT, RABBIT)
    look = {
        "place": 0,
        "shape": ROUND if soft else ALMOND,
        "pupil": SLIT if head in (FOX, CAT, SCALED) else CIRCLE,
        "tilt": 0 if head == PERSON else 7 if soft else 18,
        # Animals hardly show the white of the eye.
        "iris": 55 if head == PERSON else 85,
    }
    return {**look, **f["custom"].get(head_key(f), {}).get("eye", {})}


def mouth_look(f):
    """Return shape, opening, height, lower jaw and teeth of this head."""
    return {**MOUTH, **f["custom"].get(head_key(f), {}).get("mouth", {})}


def jaw_hinge(f, ball):
    """Return the place and the angle of the open lower jaw, in the axes of the head."""
    person = f["head"] == PERSON
    angle = mouth_look(f)["open"] / 100 * math.radians(20 if person else 36)
    return ((0, -0.2, 0) if person else (0, -0.3 * ball[1], -0.15)), angle


def swing(p, hinge, angle):
    """Turn a point together with the lower jaw."""
    return plus(hinge, turn(plus(p, hinge, -1), (1, 0, 0), angle)) if angle else tuple(p)


def body_bones(f):
    """Return the root position and (name, parent, offset) of the plain body."""
    body = f["body"]
    result = []

    def add(name, parent, *v):
        result.append((name, parent, v))

    neck, tail, wings = f["neck"] / 100, f["tail"] / 100, f["wings"] / 100
    if body in FERALS:
        dragon = body == DRAGON
        # Elbows and knees are level. An animal's chest hangs a little less than its own
        # height above the ground; a dragon stands lower, with a deep chest tilted down.
        root = (0, 0.15, -0.4) if dragon else (0, 0.1, -0.38)
        add("chest", "root", 0, -0.05 if dragon else -0.02, 0.84 if dragon else 0.72)
        if dragon:
            # The neck leaves the front of the chest, rises and bends to the back of the skull.
            add("neck0", "chest", 0, 0.12, 0.2)
            add("neck1", "neck0", 0, 0.17 * neck, 0.21 * neck)
            add("neck2", "neck1", 0, 0.31 * neck, 0.03 * neck)
            add("head", "neck2", 0, 0.17 * neck, 0.25 * neck)
        else:
            add("neck0", "chest", 0, 0.1, 0.15)
            add("head", "neck0", 0, 0.25 * neck, 0.22 * neck)
        for side, s in (("L", -1), ("R", 1)):
            add("shoulder" + side, "chest", s * (0.17 if dragon else 0.12), 0, 0.12)
            add("elbow" + side, "shoulder" + side, 0, -0.24 if dragon else -0.2, -0.14)
            add("wrist" + side, "elbow" + side, 0, -0.27, 0.05)
            add("hand" + side, "wrist" + side, 0, -0.15, 0.03)
            add("toe" + side + "1", "hand" + side, 0, -0.03, 0.09)
            add("hip" + side, "root", s * (0.13 if dragon else 0.1), 0, -0.02)
            add("knee" + side, "hip" + side, s * 0.02, -0.29 if dragon else -0.22, 0.17)
            add("ankle" + side, "knee" + side, 0, -0.21, -0.23)
            add("foot" + side, "ankle" + side, 0, -0.21, 0.05)
            add("toe" + side + "2", "foot" + side, 0, -0.03, 0.09)
        if dragon:  # At least as long as the rest of the body, in three soft curves.
            steps = (
                (0, 0.0, -0.34),
                (0, -0.1, -0.32),
                (0, -0.14, -0.28),
                (0, -0.05, -0.29),
                (0, 0.05, -0.28),
                (0, 0.02, -0.28),
            )
        else:
            steps = ((0, 0.03, -0.24), (0, -0.12, -0.2), (0, -0.17, -0.12), (0, -0.12, -0.12))
        length, base, size = 1.0, "chest", 1.0
    else:
        root = (0, 0.06, 0)
        add("chest", "root", 0, 0.4, 0)
        add("neck0", "chest", 0, 0.18, 0)
        add("head", "neck0", 0, 0.225 * (neck if body != HUMAN else 1), 0.0 if body == HUMAN else 0.02)
        for side, s in (("L", -1), ("R", 1)):
            add("shoulder" + side, "neck0", s * 0.22, -0.03, 0)
            add("elbow" + side, "shoulder" + side, s * 0.05, -0.34, -0.02)
            add("wrist" + side, "elbow" + side, s * 0.02, -0.3, 0.05)
            add("hand" + side, "wrist" + side, 0, -0.14, 0.03)
            add("hip" + side, "root", s * 0.1, -0.06, 0)
            if body == HUMAN:
                add("knee" + side, "hip" + side, 0, -0.5, 0.02)
                add("ankle" + side, "knee" + side, 0, -0.44, -0.03)
                add("foot" + side, "ankle" + side, 0, -0.04, 0.17)
            else:
                add("knee" + side, "hip" + side, s * 0.03, -0.41, 0.15)
                add("ankle" + side, "knee" + side, 0, -0.3, -0.28)
                add("foot" + side, "ankle" + side, 0, -0.23, 0.1)
                add("toe" + side, "foot" + side, 0, -0.03, 0.1)
        steps = ((0, -0.03, -0.2), (0, -0.14, -0.16), (0, -0.15, -0.08), (0, -0.06, -0.17))
        length, base, size = (1.6 if body == ANTHRO_DRAGON else 1.1), "chest", 0.85
    add("gaze", "head", 0, 0, 0.36)
    if body != HUMAN and tail:
        for i, step in enumerate(steps):
            add(f"tail{i}", f"tail{i - 1}" if i else "root", *(v * length * tail for v in step))
    if body in WINGED and wings:
        # A second pair of arms on the back: arm, forearm and three long fingers.
        k = wings * size
        back = (0.09, 0.22, -0.08) if body in FERALS else (0.07, 0.1, -0.1)
        for side, s in (("L", -1), ("R", 1)):
            add("wingBase" + side, base, s * back[0], back[1], back[2])
            for name, parent, x, y, z in (
                ("wingA", "wingBase", 0.3, 0.32, -0.26),
                ("wingB", "wingA", 0.3, 0.34, 0.26),
                ("fingerA", "wingB", 0.7, 0.12, -0.28),
                ("fingerB", "wingB", 0.66, -0.38, -0.52),
                ("fingerC", "wingB", 0.28, -0.56, -0.5),
            ):
                add(name + side, parent + side, s * x * k, y * k, z * k)
    return root, result


def top_look(f):
    """Return the kinds of ears and horns of this head."""
    head = f["head"]
    usual = {"ears": head if head in EARS and head != SCALED else NO_EARS, "horns": NO_HORNS}
    if head == SCALED:
        usual["horns"] = SWEPT
    return {**usual, **f["custom"].get(head_key(f), {}).get("top", {})}


def head_bones(f):
    """Return (name, parent, offset) of ears, horns and muzzle in head radii."""
    side, up, _, _ = eye_base(f)
    result = [("eye" + n, "head", on_ball(s * side, up, skull(f))) for n, s in (("L", -1), ("R", 1))]
    if f["head"] != PERSON:
        data = ANIMALS[f["head"]]
        y = data["muzzle"][-1][3]
        # Even the shortest muzzle comes out of the skull a little.
        tip = max(MUZZLE + data["length"] * f["muzzle"] / 100, data["ball"][2] + 0.08)
        result.append(("muzzle", "head", (0, y, tip)))
    look = top_look(f)
    ears, horns = f["ears"] / 100, f["horns"] / 100
    for side, s in (("L", -1), ("R", 1)):
        if look["ears"] and ears:
            inner, outer, _, tip, _ = EARS[look["ears"]]
            base = tuple((a + c) / 2 for a, c in zip(inner, outer))
            if look["ears"] != f["head"]:  # Made for another skull.
                base = tuple(v * 0.98 for v in to_surface(base, skull(f)))
            result.append(("earBase" + side, "head", (s * base[0], *base[1:])))
            result.append(("ear" + side, "earBase" + side, (s * tip[0] * ears, tip[1] * ears, tip[2] * ears)))
        if look["horns"] and horns:
            base, ways, _ = HORNS[look["horns"]]
            if f["head"] != SCALED or look["horns"] != SWEPT:
                base = tuple(v * 0.94 for v in to_surface(base, skull(f)))
            before = "hornBase" + side
            result.append((before, "head", (s * base[0], *base[1:])))
            for letter, (x, y, z) in zip("ABC", ways):
                name = "horn" + letter + side
                result.append((name, before, (s * x * horns, y * horns, z * horns)))
                before = name
    return result


class Ear:
    """Corners and edges of an ear in head radii."""

    def __init__(self, f, s, name):
        side = -1 if name == "L" else 1
        kind = top_look(f)["ears"]
        inner, outer, back, _, bulge = EARS[kind]
        middle = tuple((x + y) / 2 for x, y in zip(inner, outer))
        self.center, self.top = s.in_head("earBase" + name), s.in_head("ear" + name)
        size = s.thick("ear" + name)
        self.inner, self.outer, self.back = (
            plus(self.center, (side * (p[0] - middle[0]), p[1] - middle[1], p[2] - middle[2]), size)
            for p in (inner, outer, back)
        )
        half = plus(self.outer, self.inner, -1)
        # Its own axes: across, along and out of the opening. Both sides are mirrored.
        along = unit(plus(self.top, self.center, -1))
        across = plus(half, along, -dot(half, along))
        across = unit(tuple(side * v for v in across))
        self.axes = across, along, cross(across, along)
        # The usual middle points of both edges and of the ear itself.
        self.rim = plus(plus(self.inner, plus(self.top, self.inner, -1), 0.5), half, -bulge)
        self.edge = plus(plus(self.outer, plus(self.top, self.outer, -1), 0.5), half, bulge)
        droop = DROOP.get(kind)
        self.curved = droop is not None or any(part + name in s.shifts for part in EAR_FORMS)
        if droop:
            droop = tuple(v * f["ears"] / 100 for v in (side * droop[0], *droop[1:]))
            self.rim, self.edge = plus(self.rim, droop), plus(self.edge, droop)
        self.bend = tuple((x + y) / 2 for x, y in zip(self.rim, self.edge))

    def way(self, shift):
        return tuple(sum(a[i] * k for a, k in zip(self.axes, shift)) for i in range(3))

    def edges(self, s, name):
        """Return the inner and the outer edge from the skull to the tip, after all changes."""
        bend = self.way(s.shifts.get("earBend" + name, (0, 0, 0)))
        result = []
        for start, middle, edge in ((self.inner, self.rim, "earRim"), (self.outer, self.edge, "earEdge")):
            middle = plus(plus(middle, bend), self.way(s.shifts.get(edge + name, (0, 0, 0))))
            places = {part: s.shifts.get(edge + part + name) for part in EDGES if part}
            pulled = any(places.values())
            line = []
            for t in EDGES.values() if pulled else [i / 8 for i in range(8)]:
                a, c, e = (1 - t) * (1 - 2 * t), 4 * t * (1 - t), t * (2 * t - 1)
                line.append(tuple(a * p + c * q + e * r for p, q, r in zip(start, middle, self.top)))
            if pulled:
                line = [plus(p, self.way(places.get(part) or (0, 0, 0))) for p, part in zip(line, EDGES)]
                line = smooth([*line, self.top], 4)
            else:
                line.append(self.top)
            result.append(line)
        return result


class Eye:
    """Place, axes and lids of one eye in head radii."""

    def __init__(self, f, s, name):
        side = -1 if name == "L" else 1
        look = eye_look(f)
        _, _, width, height = eye_base(f)
        tall, wide = (v / 100 for v in s.sizes.get("eye" + name, (100, 100)))
        self.shape = look["shape"]
        self.side, self.ball = side, s.ball
        self.wide, self.high = width * wide, height * tall * HEIGHTS[self.shape]
        self.middle = to_surface(s.local["eye" + name], s.ball)
        n = unit(tuple(x / r**2 for x, r in zip(self.middle, s.ball)))
        u, v, _ = frame(n, (0, 1, 0))
        slant = math.radians(look["tilt"]) * side
        self.axes = turn(u, n, slant), turn(v, n, slant), n

        def moved(part):
            x, y, _ = s.shifts.get(part + name, (0, 0, 0))
            return x * side, y  # Outward and up.

        least = 0.25 * self.wide
        (x, self.inUp), (z, self.outUp) = moved("lidIn"), moved("lidOut")
        self.inner, self.outer = max(least, self.wide - x), max(least, self.wide + z)
        self.top, self.low = moved("lidTop"), moved("lidLow")

    def lid(self, t, upper):
        """Return a point of an eyelid, t runs from the inner corner (-1) to the outer one (1)."""
        x, y = self.top if upper else self.low
        x = self.across(t) + x * (1 - t * t)
        return x, self.corner(t) + lids(self.shape, t)[0 if upper else 1] * self.high + y * (1 - t * t)

    def across(self, t):
        return t * (self.outer if t > 0 else self.inner)

    def corner(self, t):
        return (self.outUp if t > 0 else self.inUp) * t * t

    def inside(self, x, y):
        """Keep a point of the iris between the lids."""
        t = max(-0.97, min(0.97, x / (self.outer if x > 0 else self.inner)))
        top, low = self.lid(t, True)[1], self.lid(t, False)[1]
        return self.across(t), max(low, min(top, y))

    def point(self, x, y):
        """Lay a point of the eye on the skull."""
        u, v, _ = self.axes
        return to_surface(plus(plus(self.middle, u, x * self.side), v, y), self.ball)


def lids(shape, t):
    """Return the upper and lower edge of an eye, t runs from the inner corner to the outer."""
    arc = math.sqrt(max(0, 1 - t * t))
    if shape == ALMOND:
        return 1 - t * t, -0.75 * (1 - t * t)
    if shape == TALL:  # Nearly a rounded box, a little narrower below.
        return (1 - t**4) ** 0.6, -((1 - abs(t) ** 2.6) ** 0.6)
    if shape == SLEEPY:
        return 0.2 * (1 - t**4), -arc
    if shape == STRICT:
        return arc * (0.5 + 0.35 * t), -0.75 * arc
    if shape == CLOSED:
        return arc, arc
    return arc, -arc


def head_key(f):
    return f"h{f['head']}"


def custom(f, key):
    """Return pose, sizes and added parts stored under a key."""
    found = f["custom"].get(key, {})
    return found.get("pose", {}), found.get("size", {}), found.get("extra", [])


def is_eye(name):
    return name.startswith("eye")


def is_form(name):
    """A point of the surface, not a bone."""
    return name in FORMS or name[-1] in "LR" and name[:-1] in FORMS


def is_mount(name):
    """The place where an ear or a horn grows: it slides on the skull."""
    return name.startswith(("earBase", "hornBase"))


@dataclass
class Bone:
    name: str
    parent: str
    offset: tuple
    key: str  # Where its changes are stored; also tells which axes it uses.
    radius: float | None = None  # Only for parts added by the user.

    @property
    def in_head(self):
        return self.key.startswith("h")


@dataclass
class Form:
    """A point of the surface that can be pulled anywhere."""

    key: str
    center: tuple  # Its axes start here.
    axes: tuple
    scale: float
    base: tuple  # The usual place in these axes.
    place: tuple  # The place after the shift.
    out: tuple  # Away from the body.
    moved: bool  # Changed by the user.

    @property
    def shift(self):
        return plus(self.place, self.base, -1)

    def world(self, v):
        """Turn a direction of these axes into the model's axes."""
        return tuple(sum(a[i] * k for a, k in zip(self.axes, v)) for i in range(3))


@dataclass
class Skeleton:
    bones: dict
    joints: dict
    local: dict  # Directions as stored, in the bone's own axes.
    world: dict  # The same directions in the model's axes.
    sizes: dict
    axes: tuple  # The head: right, up and forward.
    scale: float  # Head radius.
    ball: tuple = (1, 1, 1)  # Half sizes of the skull in head radii.
    grown: float = 0  # A bigger head rises above the shoulders.
    forms: dict = field(default_factory=dict)
    shifts: dict = field(default_factory=dict)

    def thick(self, name):
        return self.sizes.get(name, (100, 100))[1] / 100

    def length(self, name):
        bone = self.bones[name]
        if is_eye(name):  # Eyes slide on the skull, their sizes are width and height.
            v = to_surface(self.local[name], self.ball)
            return math.sqrt(dot(v, v)) * self.scale
        size = math.sqrt(dot(bone.offset, bone.offset)) * self.sizes.get(name, (100, 100))[0] / 100
        if is_mount(name):
            old, new = (to_surface(v, self.ball) for v in (unit(bone.offset), self.local[name]))
            size *= math.sqrt(dot(new, new) / dot(old, old))
        if name == "head":
            size = max(0.02, size + self.grown)
        return size * (self.scale if bone.in_head else 1)

    def in_head(self, name):
        """Return a joint's place in head radii, from the middle of the head."""
        way = plus(self.joints[name], self.joints["head"], -1)
        return tuple(dot(axis, way) / self.scale for axis in self.axes)

    def below(self, name):
        """Return the bone and everything attached to it in the same axes."""
        result = [name]
        for bone in self.bones.values():  # Parents always come first.
            if bone.parent in result and bone.key == self.bones[name].key:
                result.append(bone.name)
        return result


def lean(f):
    """Return how much the head of the body leans to a shoulder."""
    return f["custom"].get(str(f["body"]), {}).get("lean", 0)


PROPORTIONS = ("kind", "head", "body", "muzzle", "ears", "horns", "neck", "tail", "wings")
solved = {}


def solve(f):
    """Put all joints in place for the current character and pose.

    The result does not depend on the view and is shared: nobody may change it. One frame
    asks for it about ten times.
    """
    key = repr([f[k] for k in PROPORTIONS]), repr(f["custom"])
    found = solved.get(key)
    if found is None:
        while len(solved) > 15:
            solved.pop(next(iter(solved)))
        found = solved[key] = _solve(f)
    return found


def _solve(f):
    skeleton = Skeleton({}, {}, {}, {}, {}, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), 1.0, skull(f))

    def grow(found, key):
        pose, sizes, extra = custom(f, key)
        attach([Bone(*bone, key) for bone in found], pose, sizes)
        skeleton.shifts.update(f["custom"].get(key, {}).get("shift", {}))
        skeleton.sizes.update({name: size for name, size in sizes.items() if is_form(name)})
        for name, form in (head_forms if key[0] == "h" else body_forms)(f, skeleton).items():
            skeleton.forms[name] = form
            skeleton.joints[name] = plus(form.center, form.world(form.place), form.scale)
        # Additions come last: they can grow from any bone or form.
        attach([Bone(e["name"], e["parent"], tuple(e["v"]), key, e["r"]) for e in extra], pose, sizes)

    def attach(found, pose, sizes):
        for bone in found:
            name = bone.name
            mass = {"shoulder": "chest", "wingBase": "chest", "hip": "root"}.get(name[:-1])
            if mass:  # Limbs stay on the sides of a thinner or wider body.
                x, y, z = bone.offset
                bone.offset = x * sizes.get(mass, (100, 100))[1] / 100, y, z
            if bone.parent not in skeleton.joints or name in skeleton.bones:
                continue  # The parent is hidden now, for example a tail of zero length.
            skeleton.bones[name] = bone
            if name in sizes:
                skeleton.sizes[name] = sizes[name]
            local = tuple(pose[name]) if name in pose else unit(bone.offset)
            skeleton.local[name] = world = local
            if bone.in_head:
                world = tuple(sum(a[i] * k for a, k in zip(skeleton.axes, local)) for i in range(3))
            skeleton.world[name] = world
            skeleton.joints[name] = plus(skeleton.joints[bone.parent], world, skeleton.length(name))

    if f["kind"] == HEAD:
        skeleton.joints["head"] = (0, 0, 0)
        skeleton.scale = 1.0 if f["head"] == PERSON else 0.78
    else:
        root, found = body_bones(f)
        skeleton.joints["root"] = root
        sizes = custom(f, str(f["body"]))[1]
        if "root" in sizes:
            skeleton.sizes["root"] = sizes["root"]
        feral = f["body"] in FERALS
        base = 0.13 if feral else 0.105 if f["head"] == PERSON else 0.12
        skeleton.grown = base * 0.9 * (sizes.get("head", (100, 100))[1] / 100 - 1)
        grow(found, str(f["body"]))
        # The head keeps its top along the neck and faces the gaze.
        up = (0, 1, 0) if feral else skeleton.world["head"]
        right, up, ahead = frame(skeleton.world["gaze"], up)
        angle = -math.radians(lean(f))  # Clockwise for the one who looks at the face.
        skeleton.axes = turn(right, ahead, angle), turn(up, ahead, angle), ahead
        skeleton.scale = base * skeleton.thick("head")
    grow(head_bones(f), head_key(f))
    return skeleton


def snout(f, s):
    """Return cross-sections of the muzzle: usual ones, upper jaw and lower jaw.

    A section is z, half width, half height and height, in head radii.
    """
    data = ANIMALS[f["head"]]
    wide = s.thick("muzzle")
    length = max(0.1, s.in_head("muzzle")[2] - MUZZLE)
    short = min(1, length / data["length"]) ** 0.6
    _, up, ahead = s.shifts.get("nose", (0, 0, 0))
    ahead = max(ahead, data["ball"][2] + 0.05 - MUZZLE - length)
    nose = s.thick("nose")
    look = mouth_look(f)
    # The muzzle always starts from the skull itself; its thickness grows towards the tip.
    root = data["muzzle"][0]
    plain = []
    for t, w, h, y in data["muzzle"]:
        grow = 1 + (wide - 1) * min(1, 0.25 + t * 1.5)
        grow *= 1 + (nose - 1) * t**3
        tall = 1 + (look["height"] / 100 - 1) * min(1, 0.25 + t * 1.5)
        height = root[3] + (y - root[3]) * short + up * t * t
        plain.append((MUZZLE + t * (length + ahead), w * grow, h * grow * tall, height))
    plain = reshape(plain, look["shape"])
    for i, name in ((1, "snoutR"), (2, "padR"), (3, "noseWingR")):
        side, up, _ = s.shifts.get(name, (0, 0, 0))
        z, w, h, y = plain[i]
        plain[i] = z, max(w * 0.3, w + side), h, y + up
    # The bridge lifts the top of the upper jaw only.
    _, up, ahead = s.shifts.get("bridge", (0, 0, 0))
    top = s.shifts.get("noseTop", (0, 0, 0))[1]
    upper = []
    for (z, w, h, y), k, t in zip(plain, (0.3, 1, 0.3, 0), (0, 0.2, 1, 0.3)):
        rise = max(up * k + top * t, -0.7 * h)
        upper.append((z, w * (1 + (s.thick("bridge") - 1) * k), h + rise / 2, y + rise / 2))
        if h + rise / 2 < h * 0.45:
            upper[-1] = z, upper[-1][1], h * 0.45, y - h * 0.55
    z = max(plain[0][0] + 0.05, min(plain[2][0] - 0.05, plain[1][0] + ahead))
    upper[1] = (z, *upper[1][1:])
    # The lower jaw is a little shorter and narrower. Its tip opens the mouth.
    tip = plain[-1]
    jaw = [(z, w * 0.84, h * 0.42, y - h * 0.72) for z, w, h, y in plain[:-1]]
    z, w, h, y = jaw[-1]
    jaw.append((z + (tip[0] - z) * 0.55, w * 0.62, h * 0.7, y + h * 0.15))
    # The chin is pulled in the axes of the head, the open jaw has its own.
    hinge, angle = jaw_hinge(f, s.ball)
    _, up, ahead = turn(s.shifts.get("chin", (0, 0, 0)), (1, 0, 0), -angle)
    up = min(up, 0.12)
    ahead = max(ahead, (jaw[0][0] - jaw[-1][0]) * 0.6)
    side, down, _ = s.shifts.get("jowlR", (0, 0, 0))
    under = s.shifts.get("under", (0, 0, 0))[1]
    lower = []
    for (z, w, h, y), k, u in zip(jaw, (0, 0.8, 1, 0.4), (0.3, 1, 1, 0.2)):
        t = (z - jaw[0][0]) / (jaw[-1][0] - jaw[0][0])
        grow = 1 + (s.thick("chin") - 1) * t * t
        deep = (look["jaw"] / 100 - 1) * min(1, 0.4 + t)
        high = h * (grow + deep)
        low = y + up * t - h * (grow - 1) * 0.5 - h * deep
        change = min(down * k + under * u, high * 1.4)  # The bottom moves, the top stays.
        lower.append((z + ahead * t, max(w * 0.3, w * grow + side * k), high - change / 2, low + change / 2))
    return plain, upper, lower


def reshape(sections, shape):
    """Give the muzzle one of the ready shapes."""
    z, _, h, y = sections[0]
    result = [sections[0]]
    top, last = y + h, sections[2][3] + sections[2][2]
    for i, (z1, w, h, y) in enumerate(sections[1:]):
        wide, up, down = SNOUTS.get(shape, ((1, 0, 0),) * 3)[i]
        high, low = y + h + up * h, y - h + down * h
        if shape == STRAIGHT:  # One line from the forehead to the nose.
            t = min(1, (z1 - z) / (sections[2][0] - z))
            high = top + (last + 0.05 - top) * t
            wide = (1, 1.05, 1.2)[i]
        result.append((z1, w * wide, (high - low) / 2, (high + low) / 2))
    return result


def rounded(sections, depth=0.5):
    """Close the end of a muzzle with a round tip."""
    z, w, h, y = sections[-1]
    cap = [(z + w * depth * t, w * k, h * k, y) for t, k in ((0.5, 0.87), (0.8, 0.6), (0.96, 0.28))]
    return [*sections, *cap]


def smooth(sections, steps=3):
    """Return more sections on a soft curve through the given ones."""
    result = []
    last = len(sections) - 1
    for i in range(last):
        a, c = sections[i], sections[i + 1]
        before, after = sections[max(0, i - 1)], sections[min(last, i + 2)]
        for n in range(steps):
            t = n / steps
            result.append(
                tuple(
                    q + 0.5 * t * (r - p + t * (2 * p - 5 * q + 4 * r - v + t * (3 * (q - r) + v - p)))
                    for p, q, r, v in zip(before, a, c, after)
                )
            )
    return [*result, sections[-1]]


def across(sections, z):
    """Return the section of a muzzle at some depth."""
    for a, c in zip(sections, sections[1:]):
        if z <= c[0]:
            t = max(0, (z - a[0]) / (c[0] - a[0]))
            return tuple(x + (y - x) * t for x, y in zip(a, c))
    return sections[-1]


class Skin:
    """Surface of an animal's skull and upper jaw together."""

    def __init__(self, ball, upper):
        self.ball = ball
        self.sections = smooth([(z, w, h * 0.8, y + h * 0.2) for z, w, h, y in upper])

    def oval(self, z):
        """Return the middle of the muzzle at this depth and its three half sizes."""
        last = self.sections[-1][0]
        at, w, h, y = across(self.sections, min(z, last))
        return (0, y, min(z, last)), (w, h, w * 0.5)

    def level(self, p):
        """Return less than 1 inside and more than 1 outside."""
        found = sum((v / r) ** 2 for v, r in zip(p, self.ball))
        if p[2] > self.sections[0][0]:
            middle, half = self.oval(p[2])
            found = min(found, sum(((v - m) / r) ** 2 for v, m, r in zip(p, middle, half)))
        return found

    def beside(self, side, y, z):
        """Return the point of the side of the head at this height, or below its edge."""
        middle, half = self.oval(z)
        t = max(-0.95, min(0.95, (y - middle[1]) / half[1]))
        x = half[0] * math.sqrt(1 - t * t if t > 0 else 1)
        rest = 1 - (y / self.ball[1]) ** 2 - (z / self.ball[2]) ** 2
        return side * max(x, self.ball[0] * math.sqrt(max(0, rest))), y, z

    def snap(self, p):
        """Bring a point to the surface."""
        if p[2] > self.sections[0][0]:
            middle, half = self.oval(p[2])
            way = plus(p, middle, -1)
            k = math.sqrt(sum((v / r) ** 2 for v, r in zip(way, half)))
            place = plus(middle, way, 1 / k) if k > 1e-6 else plus(middle, (0, half[1], 0))
            if sum((v / r) ** 2 for v, r in zip(place, self.ball)) >= 1:
                return place
        return to_surface(p, self.ball)

    def path(self, points):
        """Lay a line on the surface, a hair above it."""
        result = []
        for a, c in zip(points, points[1:]):
            n = max(1, math.ceil(math.dist(a, c) / 0.1))
            result += [plus(a, plus(c, a, -1), i / n) for i in range(n)]
        return [tuple(v * 1.008 for v in self.snap(p)) for p in [*result, points[-1]]]

    def outward(self, p):
        """Return roughly the way out of the surface, much faster than normal."""
        if p[2] > self.sections[0][0]:
            middle, half = self.oval(p[2])
            if sum((v / r) ** 2 for v, r in zip(p, self.ball)) > 1.03:
                return tuple((v - m) / r**2 for v, m, r in zip(p, middle, half))
        return tuple(v / r**2 for v, r in zip(p, self.ball))

    def normal(self, p):
        around = ((0.01, 0, 0), (0, 0.01, 0), (0, 0, 0.01))
        return unit(tuple(self.level(plus(p, v)) - self.level(plus(p, v, -1)) for v in around))

    def under(self, p, near):
        """Return the point of the surface that the viewer sees at the same place."""
        steps = [plus(p, near, 3 - i * 0.05) for i in range(121)]
        for before, after in zip(steps, steps[1:]):
            if self.level(after) <= 1:
                for _ in range(12):
                    half = tuple((x + y) / 2 for x, y in zip(before, after))
                    before, after = (before, half) if self.level(half) <= 1 else (half, after)
                return after
        return self.snap(min(steps, key=self.level))


def skin(f, s):
    return Skin(s.ball, snout(f, s)[1])


def brow_line(f, s, name):
    """Return four points of the usual brow, from the nose to the temple."""
    x, y, z = unit(tuple(v / r for v, r in zip(s.local["eye" + name], s.ball)))
    side, up = math.degrees(math.atan2(abs(x), z)), math.degrees(math.asin(y))
    tall = s.sizes.get("eye" + name, (100, 100))[0] / 100
    up += math.degrees(eye_base(f)[3] * tall * HEIGHTS[eye_look(f)["shape"]]) + 7
    if f["head"] == SCALED:  # Heavy brow over a small eye.
        up = max(0, up - 34)
        line = [(12, 26 + up), (35, 34 + up), (62, 32 + up), (88, 20 + up)]
        if eye_look(f)["place"]:
            line = [(5, 30 + up), (24, 38 + up), (46, 34 + up), (64, 22 + up)]
    else:
        line = [(max(4, side - 16), up - 3), (side, up), (side + 13, up - 1), (side + 24, up - 8)]
    k = 1.04 if f["head"] == SCALED else 1.0
    sign = -1 if name == "L" else 1
    return [tuple(v * k for v in on_ball(sign * a, min(e, 80), s.ball)) for a, e in line]


def chin_low(f, *points):
    """A shorter or longer chin of a person moves everything below the eyes."""
    k = f["muzzle"] / 100
    return [(x, y if y > -0.2 else -0.2 + (y + 0.2) * k, z) for x, y, z in points]


def head_forms(f, s):
    """Return the points of the surface of the head, in head radii."""
    rx, ry, rz = ball = s.ball
    result = {}

    def add(name, base, out, place=None, skin=False):
        shift = s.shifts.get(name, (0, 0, 0))
        place = place or plus(base, shift)
        if skin and sum((v / r) ** 2 for v, r in zip(place, ball)) < 1:
            place = to_surface(place, ball)  # Never inside the skull.
        moved = name in s.shifts or name in s.sizes
        result[name] = Form(
            head_key(f), s.joints["head"], s.axes, s.scale, tuple(base), tuple(place), unit(out), moved
        )

    if f["head"] == PERSON:
        nose, chin = chin_low(f, (0, -0.58, 1.22), (0, -1.33, 0.84))
        hinge, angle = jaw_hinge(f, ball)
        chin = swing(chin, hinge, angle)
        add("nose", nose, (0, 0, 1))
        add("bridge", (0, -0.2, 1), (0, 0, 1))
        add("chin", chin, (0, -1, 0.3))
        cheek = 0.78, -0.3, 0.55
    else:
        plain, upper, lower = snout(f, s)
        shift = s.shifts.get("nose", (0, 0, 0))
        z, w, h, y = plain[-1]
        tip = (0, y + h * 0.3, z + w * 0.47)
        back = snout(f, _without(s, "nose"))[0][-1] if any(shift) else plain[-1]
        add("nose", (0, back[3] + back[2] * 0.3, back[0] + back[1] * 0.47), (0, 0.2, 1), tip)
        z, _, h, y = plain[1]
        add("bridge", (0, y + h, z), (0, 1, 0.2), (0, upper[1][3] + upper[1][2], upper[1][0]))
        z, _, h, y = upper[2]
        place = 0, y + h, z
        add("noseTop", plus(place, s.shifts.get("noseTop", (0, 0, 0)), -1), (0, 1, 0.1), place)
        still = snout(f, _without(s, "chin"))[2] if "chin" in s.shifts else lower
        (z, _, h, y), (z1, _, h1, y1) = still[-1], lower[-1]
        hinge, angle = jaw_hinge(f, ball)
        base, place = (swing(p, hinge, angle) for p in ((0, y - h, z), (0, y1 - h1, z1)))
        add("chin", base, turn((0, -1, 0.2), (1, 0, 0), angle), place)
        cheek = 0.8, -0.25, 0.3
        cover = Skin(ball, upper)
    add("crown", (0, ry, 0), (0, 1, 0), skin=True)
    high = (0, 0.72, 0.7) if f["head"] == PERSON else (0, 0.88, 0.48)
    add("forehead", to_surface(high, ball), high, skin=True)
    if f["head"] == PERSON:
        base = 0, -0.98, 0.1
    else:
        # Under the jaw, where the head meets the neck.
        low = min(-ry * 0.98, min(y - h for _, _, h, y in lower[:2]))
        base = 0, low, 0.2
        over = where_nose_starts(ball, upper)
        place = plus(over, s.shifts.get("stop", (0, 0, 0)))
        z = (lower[1][0] + lower[2][0]) / 2
        _, _, h, y = across(lower, z)
        bottom = swing((0, y - h, z), *jaw_hinge(f, ball))
        add("under", plus(bottom, s.shifts.get("under", (0, 0, 0)), -1), (0, -1, 0), bottom)
        add("stop", over, (0, 0.8, 0.6), place if cover.level(place) >= 1 else cover.snap(place))
    _, down, ahead = s.shifts.get("throat", (0, 0, 0))
    add("throat", base, (0, -1, 0), (0, base[1] + min(0, down), base[2] + ahead))
    add("nape", (0, 0.1 * ry, -rz * 0.995), (0, 0.1, -1), skin=True)
    for name, side in (("L", -1), ("R", 1)):
        add("brow" + name, brow_line(f, s, name)[1], (side * 0.4, 0.5, 0.8), skin=True)
        x, y, z = cheek
        base = to_surface((side * x, y, z), ball)
        temple = to_surface((side * 0.86, 0.42, 0.3), ball)
        add("temple" + name, temple, tuple(v / r**2 for v, r in zip(temple, ball)), skin=True)
        add("cheek" + name, base, tuple(v / r**2 for v, r in zip(base, ball)), skin=True)
        if f["head"] == PERSON:
            jaw_at, lip = chin_low(f, (side * 0.66, -0.86, 0.1), (side * 0.27, -0.89, 0.88))
            add("jaw" + name, swing(jaw_at, hinge, angle * 0.4), (side, -0.5, 0))
            add("lip" + name, lip, (side * 0.4, 0, 1))
            continue
        add("jaw" + name, (side * rx * 0.72, -0.42, -0.1), (side, -0.6, -0.2))
        for part, (z, w, _, y) in (
            ("snout", plain[1]),
            ("pad", plain[2]),
            ("noseWing", plain[3]),
            ("jowl", lower[2]),
        ):
            place = side * w, y, z
            if part == "jowl":
                place = swing((side * w * 0.8, y - lower[2][2] * 0.6, z), hinge, angle)
            shift = s.shifts.get(part + name, (0, 0, 0))
            add(part + name, plus(place, shift, -1), (side, 0, 0), place)
        # Nostrils sit at the very tip and slide over the skin, like the corners of the mouth.
        middle, half = cover.oval(9)
        base = cover.snap(plus(middle, (side * half[0] * 0.55, half[1] * 0.45, half[2] * 0.6)))
        place = cover.snap(plus(base, s.shifts.get("nostril" + name, (0, 0, 0))))
        add("nostril" + name, base, cover.normal(place), place)
        base = to_surface((side * 0.62, -0.22, 0.42), ball)
        x, y, z = plus(base, s.shifts.get("lip" + name, (0, 0, 0)))
        place = cover.snap((x, y, max(-0.3, min(plain[2][0], z))))
        add("lip" + name, base, (side, -0.2, 0.2), place)
        middle = lip_middle(plain, place)
        shift = 0, s.shifts.get("lipMid" + name, (0, 0, 0))[1], 0
        _, h, y = across(plain, middle)[1:]
        place = cover.beside(side, y - 0.42 * h + shift[1], middle)
        base = cover.beside(side, y - 0.42 * h, middle)
        add("lipMid" + name, base, (side, -0.1, 0.1), place)
        for part, (base, out) in tufts(f, side).items():
            place = plus(base, s.shifts.get(part + name, (0, 0, 0)))
            k = math.sqrt(sum((v / r) ** 2 for v, r in zip(place, ball)))
            add(part + name, base, out, place if k >= 1 else tuple(v / k for v in place))

    def model(axes):
        """Turn axes inside the head into the model's axes."""
        return tuple(tuple(sum(a[i] * k for a, k in zip(s.axes, v)) for i in range(3)) for v in axes)

    for name in "LR":
        eye = Eye(f, s, name)
        side = eye.side
        center = plus(s.joints["head"], model([eye.middle])[0], s.scale)
        for part, spot, out in (
            ("lidIn", eye.lid(-1, True), (-side, 0, 0.6)),
            ("lidOut", eye.lid(1, True), (side, 0, 0.6)),
            ("lidTop", eye.lid(0, True), (0, 1, 0.6)),
            ("lidLow", eye.lid(0, False), (0, -1, 0.6)),
        ):
            if part == "lidLow" and eye.shape == CLOSED:
                continue
            way = plus(eye.point(*spot), eye.middle, -1)
            place = tuple(dot(axis, way) for axis in eye.axes)
            base = plus(place, s.shifts.get(part + name, (0, 0, 0)), -1)
            moved = part + name in s.shifts
            result[part + name] = Form(
                head_key(f), center, model(eye.axes), s.scale, base, place, unit(out), moved
            )
        if "ear" + name not in s.joints:
            continue
        ear = Ear(f, s, name)
        axes = model(ear.axes)
        side = -1 if name == "L" else 1
        points = {"earBend": (plus(ear.bend, ear.way(s.shifts.get("earBend" + name, (0, 0, 0)))), (0, 0, 1))}
        for edge, line, out in zip(("earRim", "earEdge"), ear.edges(s, name), (-side, side)):
            points.update(
                {
                    edge + part: (line[round(at * (len(line) - 1))], (out, 0, 0))
                    for part, at in EDGES.items()
                    if not part or top_look(f)["ears"] != FIN  # A fin has only three spikes.
                }
            )
        for part, (point, out) in points.items():
            way = plus(point, ear.center, -1)
            place = tuple(dot(axis, way) for axis in ear.axes)
            base = plus(place, s.shifts.get(part + name, (0, 0, 0)), -1)
            center, moved = s.joints["earBase" + name], part + name in s.shifts
            result[part + name] = Form(head_key(f), center, axes, s.scale, base, place, out, moved)
    return result


def tufts(f, side):
    """Return the usual tips of the fur on a cheek and the ways it grows."""
    long, ball = FUR.get(f["head"]), skull(f)
    if not long:
        return {}
    result = {}
    for name, root, way in (
        ("tuft", (0.8, -0.3, -0.02), (0.6, -0.74, -0.3)),
        ("tuftLow", (0.6, -0.62, 0.08), (0.36, -0.9, -0.2)),
    ):
        root = to_surface((side * root[0], *root[1:]), ball)
        way = unit((side * way[0], *way[1:]))
        result[name] = plus(root, way, long), way
    return result


def where_nose_starts(ball, upper):
    """Return the point of the skull just above the place where the muzzle begins."""
    for i in range(41):
        z = 0.4 * ball[2] + (upper[1][0] - 0.4 * ball[2]) * i / 40
        _, _, h, y = across(upper, z)
        skull = ball[1] * math.sqrt(max(0, 1 - (z / ball[2]) ** 2))
        if y + h >= skull:
            break
    start = 0, max(y + h, skull), z
    angle = math.acos(min(1, z / ball[2]))
    place = start
    while math.dist(place, start) < 0.22:  # Clear of the point of the bridge.
        angle += 0.03
        place = 0, ball[1] * math.sin(angle), ball[2] * math.cos(angle)
    return place


def lip_middle(plain, corner):
    """Return the depth of the middle of the mouth line."""
    return (corner[2] + plain[2][0]) / 2


def _without(s, name):
    """The same skeleton before one form was moved."""
    return replace(s, shifts={k: v for k, v in s.shifts.items() if k != name})


def body_forms(f, s):
    """Return the points of the surface of the body."""
    chest, pelvis, sizes = masses(f, s)
    j, feral = s.joints, f["body"] in FERALS
    top, low = (tuple(v * s.thick(n) for v in size) for n, size in zip(("chest", "root"), sizes))
    middle = plus(j["root"], plus(j["chest"], j["root"], -1), 0.45)
    if feral:  # Straight back, belly pulled up in front of the hips.
        middle = plus(middle, chest[1], sizes[0][1] * 0.22)
    waist = waist_size(s, sizes)
    result = {}

    def add(name, center, axes, base, out):
        shift = s.shifts.get(name, (0, 0, 0))
        moved = name in s.shifts or name in s.sizes
        key = str(f["body"])
        result[name] = Form(key, center, axes, 1.0, base, plus(base, shift), unit(out), moved)

    add("waist", middle, chest, (0, 0, 0), (0, 1, 0) if feral else (0, 0, -1))
    middle = plus(middle, result["waist"].world(result["waist"].place))
    if feral:
        add("belly", middle, chest, (0, -waist, 0), (0, -1, 0))
        add("keel", j["chest"], chest, (0, -0.6 * top[1], 0.8 * top[2]), (0, -0.6, 0.8))
        add("withers", j["chest"], chest, (0, top[1], 0), (0, 1, 0))
        add("rump", j["root"], pelvis, (0, 0.8 * low[1], -0.6 * low[2]), (0, 0.8, -0.6))
    else:
        add("belly", middle, chest, (0, 0, waist), (0, 0, 1))
        add("keel", j["chest"], chest, (0, 0, top[2]), (0, 0, 1))
        add("withers", j["chest"], chest, (0, 0.5 * top[1], -0.86 * top[2]), (0, 0.4, -0.9))
        add("rump", j["root"], pelvis, (0, -0.3 * low[1], -0.95 * low[2]), (0, -0.2, -1))
    # The loin is behind the ribs, the belly is pulled up towards the hips below it.
    last = plus(middle, plus(j["root"], middle, -1), 0.5)
    add("loin", middle, chest, (0, waist, 0) if feral else (0, 0, -waist), (0, 1, 0) if feral else (0, 0, -1))
    add("groin", last, pelvis, (0, -waist, 0) if feral else (0, 0, waist), (0, -1, 0) if feral else (0, 0, 1))
    way = plus(j["head"], j["neck0"], -1)
    if feral:
        way = plus(way, unit(s.world["gaze"]), -0.06)
    at = plus(j["neck0"], way, 0.45)
    axes = frame(way, chest[2])
    r = {DRAGON: 0.12, FERAL: 0.11}.get(f["body"], 0.056) * s.thick("neck0")
    add("neckFront", at, axes, (0, r, 0), (0, 1, 0))
    add("neckBack", at, axes, (0, -r, 0), (0, -1, 0))
    for name, side in (("L", -1), ("R", 1)):
        out = side, 0, 0
        add("rib" + name, j["chest"], chest, (side * top[0], 0, 0), out)
        add("flank" + name, middle, chest, (side * waist, 0, 0), out)
        add("haunch" + name, j["root"], pelvis, (side * low[0], 0, 0), out)
        if not feral:
            place = side * 0.5 * top[0], 0.15 * top[1], 0.85 * top[2]
            add("pec" + name, j["chest"], chest, place, (side * 0.3, 0, 1))
        for part, (kind, index, t, way) in {**MUSCLES, **JOINTS}.items():
            names, radii = limb(f, kind, name)
            a, c = (j[n] for n in names[index : index + 2])
            ra, rc = (r * s.thick(n) for r, n in zip(radii[index:], names[index : index + 2]))
            r = ra + (rc - ra) * t
            if part in SWELL:
                offset, grow = SWELL[part]
                r *= offset + grow
            axes = limb_axes(f, s, kind, name, index, chest if kind == "arm" else pelvis)
            way = out if way == OUT else (0, 1 if way == FRONT else -1, 0)
            add(part + name, plus(a, plus(c, a, -1), t), axes, tuple(r * v for v in way), way)
    return result


# Muscles that are always drawn: how far they lie from the bone and their thickness, in radii of the limb.
SWELL = {"bicep": (0.08, 1.06), "thigh": (0.1, 1.06), "calf": (0.26, 1.02)}


def limb(f, kind, side):
    """Return the joints of an arm or a leg and its thickness at each of them."""
    body = f["body"]
    if body == DRAGON:
        radii = {"arm": (0.11, 0.075, 0.05, 0.05), "leg": (0.15, 0.085, 0.045, 0.05)}[kind]
    elif body == FERAL:
        radii = {"arm": (0.08, 0.055, 0.036, 0.036), "leg": (0.115, 0.062, 0.034, 0.036)}[kind]
    else:
        radii = {"arm": (0.06, 0.045, 0.032), "leg": (0.09, 0.056, 0.038, 0.04)}[kind]
    if kind == "arm":
        names = ("shoulder", "elbow", "wrist", *(["hand"] if body in FERALS else []))
    else:
        names = ("hip", "knee", "ankle", *(["foot"] if body != HUMAN else []))
    return [n + side for n in names], radii[: len(names)]


def limb_axes(f, s, kind, side, index, trunk):
    """Return side, front and direction of a bone. Knees bend forward and elbows back."""
    names, _ = limb(f, kind, side)
    start, middle, end = (s.joints[n] for n in names[:3])
    way = unit(plus(end, start, -1))
    bend = plus(middle, start, -1)
    bend = plus(bend, way, -dot(bend, way))
    # A straight limb looks where the body does.
    front = plus(trunk[2], bend, 8 if kind == "leg" else -8)
    along = unit(plus(s.joints[names[index + 1]], s.joints[names[index]], -1))
    front = plus(front, along, -dot(front, along))
    return frame(along, unit(front) if dot(front, front) > 1e-6 else trunk[1])


def waist_size(s, sizes):
    return sizes[2] * (s.thick("chest") + s.thick("root")) / 2 * s.thick("waist")


def masses(f, s):
    """Return axes of chest and hips, then sizes of chest, hips and waist."""
    j = s.joints
    shoulders = plus(j["shoulderR"], j["shoulderL"], -1)
    hips = plus(j["hipR"], j["hipL"], -1)
    spine = s.world["chest"]
    # Axes of chest and hips follow the spine; shoulders and hips show the twist.
    if f["body"] not in FERALS:
        chest = frame(cross(shoulders, spine), spine)
        pelvis = frame(cross(hips, spine), spine)
        return chest, pelvis, ((0.175, 0.2, 0.125), (0.155, 0.11, 0.115), 0.11)
    chest = frame(spine, cross(spine, shoulders))
    pelvis = frame(spine, cross(spine, hips))
    if f["body"] != DRAGON:
        return chest, pelvis, ((0.145, 0.205, 0.26), (0.125, 0.15, 0.19), 0.12)
    # A bean: huge chest for the wing muscles, smaller hips.
    chest = tuple(turn(v, chest[0], 0.22) for v in chest)
    return chest, pelvis, ((0.21, 0.27, 0.34), (0.15, 0.18, 0.23), 0.16)


def load_custom(values):
    """Take only well-formed changes from the settings file."""
    result = {}
    if not isinstance(values, dict):
        return result

    def number(v, low, high):
        return type(v) in (int, float) and low <= v <= high  # Also rejects NaN.

    def vector(v):
        return isinstance(v, list) and len(v) == 3 and all(number(x, -5, 5) for x in v)

    for key in [str(i) for i in range(5)] + [f"h{i}" for i in range(6)]:
        entry = values.get(key)
        if not isinstance(entry, dict):
            continue
        pose, size, extra = entry.get("pose"), entry.get("size"), entry.get("extra")
        good = {
            "pose": {
                bone: v
                for bone, v in (pose.items() if isinstance(pose, dict) else ())
                if vector(v) and abs(dot(v, v) - 1) < 0.01
            },
            "size": {
                bone: v
                for bone, v in (size.items() if isinstance(size, dict) else ())
                if isinstance(v, list) and len(v) == 2 and all(number(x, *LIMIT) for x in v)
            },
            "extra": [
                {k: e[k] for k in ("name", "parent", "v", "r")}
                for e in (extra[:200] if isinstance(extra, list) else ())
                if isinstance(e, dict)
                and isinstance(e.get("name"), str)
                and EXTRA.fullmatch(e["name"])
                and isinstance(e.get("parent"), str)
                and vector(e.get("v"))
                and dot(e["v"], e["v"]) > 1e-6
                and number(e.get("r"), 0.001, 2)
            ],
        }
        shift = entry.get("shift")
        good["shift"] = {
            name: v
            for name, v in (shift.items() if isinstance(shift, dict) else ())
            if name and is_form(name) and vector(v)
        }
        if not key.startswith("h") and number(entry.get("lean"), -LEAN, LEAN):
            good["lean"] = entry["lean"]
        eye = entry.get("eye")
        if key.startswith("h") and isinstance(eye, dict):
            good["eye"] = {
                k: eye[k]
                for k, (low, high) in EYE_RANGES.items()
                if type(eye.get(k)) is int and low <= eye[k] <= high
            }
        top = entry.get("top")
        if key.startswith("h") and isinstance(top, dict):
            good["top"] = {
                k: top[k]
                for k, (low, high) in TOP_RANGES.items()
                if type(top.get(k)) is int and low <= top[k] <= high
            }
        mouth = entry.get("mouth")
        if key.startswith("h") and isinstance(mouth, dict):
            good["mouth"] = {
                k: mouth[k]
                for k, (low, high) in MOUTH_RANGES.items()
                if type(mouth.get(k)) is int and low <= mouth[k] <= high
            }
        good = {k: v for k, v in good.items() if v}
        if good:
            result[key] = good
    return result


# Bone and direction, with another direction for legs with a raised heel.
BIPED = {
    "Идёт": [
        ("kneeL", (0, -0.9, 0.5)),
        ("kneeR", (0, -0.95, -0.25)),
        ("elbowL", (-0.15, -0.9, -0.4)),
        ("elbowR", (0.15, -0.9, 0.35)),
        ("wristR", (0, -0.7, 0.7)),
    ],
    "Бежит": [
        ("chest", (0, 0.95, 0.3)),
        ("gaze", (0, 0, 1)),
        ("kneeL", (0, -0.45, 0.9)),
        ("kneeR", (0, -0.8, -0.6)),
        ("elbowL", (-0.2, -0.7, -0.7)),
        ("wristL", (0, -0.5, 0.85)),
        ("elbowR", (0.2, -0.75, 0.6)),
        ("wristR", (-0.1, 0.5, 0.85)),
    ],
    "Сидит": [
        ("kneeL", (-0.2, -0.1, 1)),
        ("kneeR", (0.2, -0.1, 1)),
        ("ankleL", (0, -1, -0.15), (0, -0.85, -0.5)),
        ("ankleR", (0, -1, -0.15), (0, -0.85, -0.5)),
        ("footL", (0, -0.25, 1), (0, -0.95, 0.3)),
        ("footR", (0, -0.25, 1), (0, -0.95, 0.3)),
        ("wristL", (0.15, -0.5, 0.85)),
        ("wristR", (-0.15, -0.5, 0.85)),
    ],
    "Машет рукой": [("elbowR", (0.9, 0.1, 0.2)), ("wristR", (0.25, 0.95, 0.15)), ("gaze", (0.35, 0.1, 0.9))],
}
QUADRUPED = {
    "Идёт": [
        ("elbowL", (0, -0.95, 0.35)),
        ("elbowR", (0, -0.85, -0.65)),
        ("kneeL", (0, -1, -0.05)),
        ("kneeR", (0, -0.75, 0.75)),
    ],
    "Сидит": [
        ("chest", (0, 0.62, 0.62)),
        ("neck0", (0, 0.9, 0.35)),
        ("gaze", (0, 0, 1)),
        ("elbowL", (0, -0.95, -0.25)),
        ("elbowR", (0, -0.95, -0.25)),
        ("kneeL", (-0.3, 0.05, 0.9)),
        ("kneeR", (0.3, 0.05, 0.9)),
        ("ankleL", (0, -0.55, -0.8)),
        ("ankleR", (0, -0.55, -0.8)),
        ("footL", (0, -0.12, 1)),
        ("footR", (0, -0.12, 1)),
    ],
    "Прыжок": [
        ("chest", (0, 0.3, 0.95)),
        ("elbowL", (0, -0.25, 0.95)),
        ("elbowR", (0, -0.45, 0.9)),
        ("kneeL", (0, -0.6, -0.8)),
        ("kneeR", (0, -0.75, -0.65)),
        ("tail0", (0, 0.2, -1)),
    ],
    "Оглядывается": [("head", (0.45, 0.8, 0.2)), ("gaze", (0.95, 0.05, -0.3))],
}


def presets(body):
    return QUADRUPED if body in FERALS else BIPED
