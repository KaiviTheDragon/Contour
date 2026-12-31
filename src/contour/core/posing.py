"""Moving parts with the pen on a flat screen.

A pen has no depth, so the depth of a part never changes by itself: parts swing in
the plane of the screen, a hand or a foot takes the whole limb along, and the body
does not let them inside. Depth has its own control.
"""

import math
from typing import NamedTuple

from . import editing
from .skeleton import BODY_KIND, PERSON, dot, is_eye, is_mount, masses, plus, skin, solve, turn, unit

# The tip of a limb and the two bones that follow it.
LIMBS = {
    "wrist": ("elbow", "wrist"),
    "hand": ("elbow", "wrist"),
    "ankle": ("knee", "ankle"),
    "foot": ("knee", "ankle"),
}
# These belong inside the body or on its surface.
INNER = ("chest", "neck", "head", "shoulder", "hip", "wingBase", "gaze", "muzzle", "tail0")
GAP = 0.03


class Solid(NamedTuple):
    center: tuple
    axes: tuple
    radii: tuple

    def cut(self, point, way):
        """Return how far to go along a line to both sides of the surface, None from outside."""
        offset = plus(point, self.center, -1)
        p = [dot(axis, offset) / r for axis, r in zip(self.axes, self.radii)]
        d = [dot(axis, way) / r for axis, r in zip(self.axes, self.radii)]
        a, b, c = dot(d, d), dot(p, d), dot(p, p) - 1
        if c >= 0:
            return None
        root = math.sqrt(b * b - a * c)
        return (-b - root) / a, (-b + root) / a


def solids(f, s, name):
    """Return the masses that a part must stay out of."""
    head = Solid(s.joints["head"], s.axes, tuple(r * s.scale for r in s.ball))
    if s.bones[name].in_head or f["kind"] != BODY_KIND:
        return [head]
    chest, pelvis, sizes = masses(f, s)
    result = [head._replace(radii=tuple(r + GAP for r in head.radii))]
    for joint, axes, size in (("chest", chest, sizes[0]), ("root", pelvis, sizes[1])):
        radii = tuple(v * s.thick(joint) + GAP for v in size)
        result.append(Solid(s.joints[joint], axes, radii))
    return result


def outside(around, point):
    return all(solid.cut(point, (0, 0, 1)) is None for solid in around)


def push(around, point, before, near):
    """Slide a point along the view until it is out of the body.

    near is the direction to the viewer. A part keeps to the side it came from.
    """
    for _ in range(3):
        for solid in around:
            found = solid.cut(point, near)
            if found:
                front = dot(plus(before, solid.center, -1), near) >= -0.02
                point = plus(point, near, found[1] * 1.001 if front else found[0] * 1.001)
    return point


def limb_of(f, name, whole=True):
    """Return the two bones that follow a hand or a foot, or None."""
    if whole and f["kind"] == BODY_KIND and name[-1] in "LR" and name[:-1] in LIMBS:
        return tuple(bone + name[-1] for bone in LIMBS[name[:-1]])
    return None


def reach_limb(f, name, target, near):
    """Bend a limb so that its second bone ends at the target."""
    s = solve(f)
    upper, lower = limb_of(f, name)
    start, middle, end = (s.joints[n] for n in (s.bones[upper].parent, upper, lower))
    around = solids(f, s, lower)
    if outside(around, end):
        target = push(around, target, end, near)
    tip = plus(target, s.joints[name], 1)
    tip = plus(tip, end, -1)  # The hand or foot beyond the wrist or ankle.
    if name not in (upper, lower) and outside(around, s.joints[name]):
        target = plus(target, plus(push(around, tip, s.joints[name], near), tip, -1))
    a, b = s.length(upper), s.length(lower)
    way = plus(target, start, -1)
    depth = dot(way, near)
    flat = plus(way, near, -depth)
    most = (a + b) * 0.999
    if dot(way, way) > most * most:
        # Out of reach: keep the depth and stop on the way to the pen.
        depth = max(-most, min(most, depth))
        room = math.sqrt(max(0, most * most - depth * depth))
        way = plus(tuple(v * room for v in unit(flat)), near, depth)
    distance = max(math.sqrt(dot(way, way)), abs(a - b) * 1.02, 0.02)
    axis = unit(way)
    bend = plus(middle, start, -1)
    bend = plus(bend, axis, -dot(bend, axis))
    if dot(bend, bend) < 1e-5:  # A straight limb: elbows bend back, knees forward.
        bend = (0, 0, -1) if upper.startswith("elbow") else (0, 0, 1)
        bend = plus(bend, axis, -dot(bend, axis))
    bend = unit(bend)
    along = (a * a + distance * distance - b * b) / (2 * a * distance)
    along = max(-1, min(1, along))
    across = math.sqrt(1 - along * along)
    final = plus(start, axis, distance)

    def knee(angle):
        side = turn(bend, axis, math.radians(angle))
        return plus(plus(start, axis, a * along), side, a * across)

    best = knee(0)
    if outside(around, middle):
        for angle in (0, 15, -15, 30, -30, 45, -45, 60, -60, 80, -80, 100, -100, 130, -130, 180):
            point = knee(angle)
            half = tuple((x + y) / 2 for x, y in zip(point, final))
            if outside(around, point) and outside(around, half):
                best = point
                break
    g = dict(f)
    kept = {n: s.local[n] for n in s.below(lower)[1:]} if upper.startswith("knee") else {}
    g["custom"] = editing.aim(g, upper, plus(best, start, -1))
    g["custom"] = editing.aim(g, lower, plus(final, best, -1))
    if kept:  # The foot stays flat on the ground.
        pose = editing.entry(g["custom"], str(f["body"]), "pose")
        pose.update({n: [round(v, 4) for v in way] for n, way in kept.items()})
    return g["custom"]


def settle(f, s, name, direction, near):
    """Turn a direction until the end of the part is outside of the body."""
    if name.startswith(INNER) or is_mount(name) or is_eye(name):
        return direction
    around = solids(f, s, name)
    old = s.joints[name]
    if not outside(around, old):
        return direction
    start, length = s.joints[s.bones[name].parent], s.length(name)
    for _ in range(6):
        point = plus(start, direction, length)
        if outside(around, point):
            break
        direction = unit(plus(push(around, point, old, near), start, -1))
    return direction


def drag(f, rotation, name, to, step=(0, 0), stretch=False, mirror=False, whole=True):
    """Move the end of a part to a place on the screen, y down.

    step is the last movement of the pen, used only by the gaze.
    """
    s = solve(f)
    if name in s.forms:
        return mould(f, s, rotation, name, to, mirror)
    if name not in s.bones:
        return f["custom"]
    near = rotation.back((0, 0, 1))
    length = s.length(name)
    x, y, z = (v * length for v in rotation(s.world[name]))
    if name == "gaze":  # Rolls around the head, so it can also look back.
        v = turn((x, y, z), (0, 1, 0), step[0] / length)
        v = turn(v, (1, 0, 0), step[1] / length)
        return editing.aim(f, name, rotation.back(v))
    px, py, _ = rotation(s.joints[s.bones[name].parent])
    tx, ty = to[0] - px, -to[1] - py
    size = s.sizes.get(name, (100, 100))[0]
    if name == "muzzle":
        flat = x * x + y * y
        if flat < length * length * 0.01:
            return f["custom"]
        return editing.resize(f, name, length=size * (x * tx + y * ty) / flat)
    stretch = stretch and not is_eye(name) or editing.is_extra(f, name)
    if not stretch and limb_of(f, name, whole):
        shift = rotation.back((tx - x, ty - y, 0))
        return reach_limb(f, name, plus(s.joints[limb_of(f, name)[1]], shift), near)
    percent = None
    if stretch:
        x, y = tx, ty
        percent = size * math.sqrt(x * x + y * y + z * z) / length
    elif is_eye(name) or is_mount(name) or math.hypot(x, y) < length * 0.3:
        # On the skull, or pointing at the viewer: follow the pen over a ball.
        flat = math.hypot(tx, ty)
        k = min(1, length * 0.999 / max(flat, 1e-9))
        x, y = tx * k, ty * k
        z = math.copysign(math.sqrt(max(0, length * length - x * x - y * y)), z)
    elif math.hypot(tx, ty) > length * 0.1:
        # Swing in the plane of the screen.
        angle = math.atan2(ty, tx) - math.atan2(y, x)
        x, y, z = turn((x, y, z), (0, 0, 1), angle)
    direction = settle(f, s, name, unit(rotation.back((x, y, z))), near)
    return editing.place(f, name, editing.own_axes(s, name, direction), percent, mirror)


def mould(f, s, rotation, name, to, mirror):
    """Pull a point of the surface after the pen."""
    form = s.forms[name]
    x, y, _ = rotation(s.joints[name])
    dx, dy = to[0] - x, -to[1] - y
    if name[:-1] in ("lip", "nostril") and f["head"] != PERSON:  # Slides over the skin.
        target = rotation.back((to[0], -to[1], rotation(s.joints[name])[2]))
        target, near = (
            tuple(dot(axis, v) for axis in form.axes)
            for v in (plus(target, form.center, -1), rotation.back((0, 0, 1)))
        )
        target = skin(f, s).under(tuple(v / form.scale for v in target), near)
        return editing.shape(f, name, plus(target, form.base, -1), mirror)
    if editing.twin(name):  # Moves in the plane of the screen.
        way = rotation.back((dx, dy, 0))
        way = tuple(dot(axis, way) / form.scale for axis in form.axes)
    else:
        # The middle of the body moves only up, down, forward and back: take the closest
        # way to the pen, and do not run along an axis that points at the viewer.
        (a, c, _), (b, d, _) = (rotation(tuple(v * form.scale for v in axis)) for axis in form.axes[1:])
        soft = 0.03 * form.scale**2
        aa, ab, bb = a * a + c * c + soft, a * b + c * d, b * b + d * d + soft
        p, q = a * dx + c * dy, b * dx + d * dy
        whole = aa * bb - ab * ab
        way = 0, (p * bb - q * ab) / whole, (q * aa - p * ab) / whole
    return editing.shape(f, name, plus(form.shift, way), mirror)


def depth(f, rotation, name, whole=True):
    """Return how much a part comes to the viewer, from -100 to 100."""
    s = solve(f)
    if name not in s.bones:
        return 0
    limb = limb_of(f, name, whole)
    if limb:
        way = plus(s.joints[limb[1]], s.joints[s.bones[limb[0]].parent], -1)
        return round(100 * rotation(way)[2] / (s.length(limb[0]) + s.length(limb[1])))
    return round(100 * rotation(s.world[name])[2])


def set_depth(f, rotation, name, value, mirror=False, whole=True):
    """Bring a part to the viewer or away, keeping its direction on the screen."""
    s = solve(f)
    if name not in s.bones:
        return f["custom"]
    near = rotation.back((0, 0, 1))
    value = max(-0.98, min(0.98, value / 100))
    limb = limb_of(f, name, whole)
    if limb:
        start = s.joints[s.bones[limb[0]].parent]
        most = (s.length(limb[0]) + s.length(limb[1])) * 0.999
        x, y, _ = rotation(plus(s.joints[limb[1]], start, -1))
        way = rotation.back((x, y, value * most))
        return reach_limb(f, name, plus(start, way), near)
    x, y, _ = rotation(s.world[name])
    flat = math.hypot(x, y)
    if flat < 1e-3:
        x, y, flat = 0, -1, 1
    k = math.sqrt(1 - value * value) / flat
    direction = settle(f, s, name, rotation.back((x * k, y * k, value)), near)
    return editing.place(f, name, editing.own_axes(s, name, unit(direction)), None, mirror)
