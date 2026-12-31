"""Three-dimensional drawing aids as flat lines.

Model axes: x to the viewer's right, y up, z towards the viewer. The result uses
screen direction, y down.

Construction follows common drawing lessons. Heads: Andrew Loomis for people; for
animals and dragons a skull ball, a tapering muzzle and a separate lower jaw.
Bodies: chest and hips as two masses joined by the spine, then limbs, neck, tail
and wings. Dragon anatomy follows the tutorials of Monika Zagrobelna.
"""

import math
from contextlib import contextmanager
from dataclasses import dataclass, field

from .hidden import Ball, Cone, Hull, Slab
from .skeleton import (
    ALL_TEETH,
    ALMOND,
    ANIMALS,
    ANTHRO_DRAGON,
    CAT,
    CIRCLE,
    CLOSED,
    CURLED,
    DRAGON,
    EASTERN,
    FANGS,
    FERALS,
    FIN,
    FOX,
    HEIGHTS,
    HORNS,
    HUMAN,
    NO_TEETH,
    PERSON,
    RABBIT,
    SCALED,
    SLEEPY,
    SLIT,
    STRICT,
    TALL,
    WOLF,
    Ear,
    Skin,
    brow_line,
    chin_low,
    dot,
    eye_base,
    eye_look,
    frame,
    jaw_hinge,
    lip_middle,
    masses,
    mouth_look,
    plus,
    rounded,
    smooth,
    snout,
    solve,
    swing,
    to_surface,
    top_look,
    turn,
    unit,
    waist_size,
)

HEAD, BODY, CUBE, CYLINDER, LIGHT, BALL, DISC = range(7)
STEPS = 36
WAVE = {
    n: [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    for n in (14, 24, STEPS, 72)
}
UPRIGHT = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


@dataclass
class Part:
    """A solid piece: it hides what is behind and has one common outline."""

    depth: float = -1e9
    masks: list = field(default_factory=list)
    solids: list = field(default_factory=list)  # The same shapes with their depth.
    # (points with depth, visible from the front, important)
    lines: list = field(default_factory=list)


@dataclass
class Figure:
    parts: list = field(default_factory=lambda: [Part()])
    shadow: list = field(default_factory=list)

    @property
    def lines(self):
        return [line for part in self.parts for line in part.lines]

    @property
    def solids(self):
        return [(i, solid) for i, part in enumerate(self.parts) for solid in part.solids]


class Rotation:
    """Pitch in the model's own frame, then yaw, then roll on the screen.

    Positive yaw looks to the viewer's right, positive pitch looks up.
    """

    def __init__(self, yaw, pitch, roll):
        a, b, c = math.radians(yaw), math.radians(pitch), math.radians(roll)
        self.yaw = math.cos(a), math.sin(a)
        self.pitch = math.cos(b), math.sin(b)
        self.roll = math.cos(c), math.sin(c)
        self.rows = tuple(zip(*(self.step(v) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))))

    def __call__(self, p):
        x, y, z = p
        a, b, c = self.rows
        return (
            a[0] * x + a[1] * y + a[2] * z,
            b[0] * x + b[1] * y + b[2] * z,
            c[0] * x + c[1] * y + c[2] * z,
        )

    def back(self, p):
        """Turn a screen direction (y up) into the model's axes."""
        return tuple(dot(column, p) for column in zip(*self.rows))

    def step(self, p):
        x, y, z = p
        c, s = self.pitch
        y, z = y * c + z * s, z * c - y * s
        c, s = self.yaw
        x, z = x * c + z * s, z * c - x * s
        c, s = self.roll  # Positive roll tilts clockwise.
        return x * c + y * s, y * c - x * s, z


def circle(center, u, v, start=0.0, end=2 * math.pi):
    """Arc center + u cos t + v sin t."""
    if start == 0 and end == 2 * math.pi:
        (x, y, z), (a, d, g), (e, h, k) = center, u, v
        return [(x + a * c + e * s, y + d * c + h * s, z + g * c + k * s) for c, s in WAVE[STEPS]]
    result = []
    for i in range(STEPS + 1):
        t = start + (end - start) * i / STEPS
        c, s = math.cos(t), math.sin(t)
        result.append(tuple(m + a * c + b * s for m, a, b in zip(center, u, v)))
    return result


def hull(points):
    """Convex outline of flat points."""
    points = sorted(set(points))
    if len(points) < 3:
        return points

    def half(source):
        found = []
        for p in source:
            while len(found) > 1:
                a, c = found[-2:]
                if (c[0] - a[0]) * (p[1] - a[1]) - (c[1] - a[1]) * (p[0] - a[0]) > 0:
                    break
                found.pop()
            found.append(p)
        return found[:-1]

    return half(points) + half(reversed(points))


class Builder:
    def __init__(self, rotation):
        self.rotation = rotation
        self.figure = Figure()
        self.current = self.figure.parts[0]
        self.place = None
        self.rows = rotation.rows
        self.shift = (0, 0, 0)

    @contextmanager
    def part(self, *middle):
        """Collect one solid piece. Its depth is the middle of the given points."""
        before = self.current
        depth = sum(self.turn(p)[2] for p in middle) / len(middle)
        self.current = Part(depth)
        self.figure.parts.append(self.current)
        try:
            yield
        finally:
            self.current = before

    @contextmanager
    def placed(self, center, axes, scale):
        """Draw in other axes: right, up and forward."""
        before = self.place, self.rows, self.shift
        self.place = center, axes, scale
        # Both turns at once: from these axes straight to the screen.
        columns = [self.rotation(tuple(x * scale for x in axis)) for axis in axes]
        self.rows = tuple(zip(*columns))
        self.shift = self.rotation(center)
        try:
            yield
        finally:
            self.place, self.rows, self.shift = before

    def swung(self, hinge, angle):
        """Draw in the axes of the open lower jaw."""
        center, axes, scale = self.place

        def world(v):
            return tuple(sum(a[i] * k for a, k in zip(axes, v)) for i in range(3))

        turned = [world(turn(v, (1, 0, 0), angle)) for v in UPRIGHT]
        return self.placed(plus(center, world(swing((0, 0, 0), hinge, angle)), scale), turned, scale)

    def direction(self, v):
        x, y, z = v
        a, b, c = self.rows
        return (
            a[0] * x + a[1] * y + a[2] * z,
            b[0] * x + b[1] * y + b[2] * z,
            c[0] * x + c[1] * y + c[2] * z,
        )

    def turn(self, p):
        x, y, z = self.direction(p)
        a, b, c = self.shift
        return x + a, y + b, z + c

    def add(self, points, normals, strong=False):
        """Add a polyline, split where it passes to the far side.

        normals is one outward direction for the whole line, or one per point.
        None means the line is always visible.
        """
        if normals is None or isinstance(normals, tuple):
            normals = [normals] * len(points)
        front = [n is None or self.direction(n)[2] >= -1e-9 for n in normals]
        flat = [(x, -y, z) for x, y, z in map(self.turn, points)]
        run, side = [flat[0]], None
        for i in range(1, len(flat)):
            now = front[i - 1] and front[i]
            if side is not None and now != side:
                self.current.lines.append((run, side, strong))
                run = [flat[i - 1]]
            side = now
            run.append(flat[i])
        self.current.lines.append((run, side, strong))

    def outline(self, points, strong=True):
        """Add a line that is already on the screen plane, y up."""
        self.current.lines.append(([(x, -y, 0.0) for x, y in points], True, strong))

    def mask(self, points):
        """Fill the convex shape around points of the model."""
        points = [(x, -y, z) for x, y, z in map(self.turn, points)]
        self.current.masks.append(hull([p[:2] for p in points]))
        self.current.solids.append(Hull(points))

    def ellipsoid(self, center, radii):
        """Add the silhouette of an ellipsoid: to the solid piece, or as a line."""
        cx, cy, cz = self.turn(center)
        axes = [self.direction(tuple(r if i == j else 0 for j in range(3))) for i, r in enumerate(radii)]
        xx = sum(a[0] * a[0] for a in axes)
        xy = sum(a[0] * a[1] for a in axes)
        yy = sum(a[1] * a[1] for a in axes)
        p = math.sqrt(max(xx, 1e-12))
        q = xy / p
        r = math.sqrt(max(0, yy - q * q))
        wave = WAVE[14 if p < 0.03 else STEPS if p < 0.4 else 72]
        points = [(cx + p * c, cy + q * c + r * s) for c, s in wave]
        if self.current is self.figure.parts[0]:
            self.outline(points)
        else:
            self.current.masks.append([(x, -y) for x, y in points])
            self.current.solids.append(Ball((cx, -cy, cz), tuple((x, -y, z) for x, y, z in axes)))

    def ring(self, center, axis, radius):
        """Cross-contour around a limb."""
        u, v, _ = frame(axis, (0, 1, 0))
        ring = circle((0, 0, 0), tuple(x * radius for x in u), tuple(x * radius for x in v))
        self.add([plus(center, n) for n in ring], ring)

    def tube(self, points, radii, rings=True):
        """Add a limb of changing thickness with contours at its joints."""
        for point, r in zip(points, radii):
            self.ellipsoid(point, (r, r, r))
        flat = [self.turn(p) for p in points]
        scale = self.place[2] if self.place else 1
        for (a, ra), (c, rc) in zip(zip(flat, radii), zip(flat[1:], radii[1:])):
            ra, rc = ra * scale, rc * scale
            distance = math.hypot(c[0] - a[0], c[1] - a[1])
            if distance <= abs(ra - rc) + 1e-6:
                continue
            base = math.atan2(c[1] - a[1], c[0] - a[0])
            spread = math.acos((ra - rc) / distance)
            quad = []
            for s, order in ((-1, 1), (1, -1)):
                x, y = math.cos(base + s * spread), math.sin(base + s * spread)
                quad += [(a[0] + ra * x, -a[1] - ra * y), (c[0] + rc * x, -c[1] - rc * y)][::order]
            self.current.masks.append(quad)
            (ax, ay, az), (cx, cy, cz) = a, c
            self.current.solids.append(Cone((ax, -ay, az), ra, (cx, -cy, cz), rc))
        if rings:
            for i in range(1, len(points) - 1):
                self.ring(points[i], plus(points[i + 1], points[i - 1], -1), radii[i])

    def loft(self, sections):
        """Add a body of oval sections along z: (z, half width, half height, height)."""
        ovals = [[(w * c, y + h * s, z) for c, s in WAVE[24]] for z, w, h, y in sections]
        x, y, z = self.shift
        rows = self.rows[0], tuple(-v for v in self.rows[1]), self.rows[2]
        flat = [[(x, -y, z) for x, y, z in map(self.turn, oval)] for oval in ovals]
        for i, (a, c) in enumerate(zip(flat, flat[1:])):
            self.current.masks.append(hull([p[:2] for p in a + c]))
            self.current.solids.append(Slab((x, -y, z), rows, sections[i], sections[i + 1], a + c))
        return ovals

    def bump(self, form, inner, thick, radius, size):
        """Grow the surface out to a point pulled by the user."""
        end = plus(form.place, form.out, -radius)
        self.tube([inner, end], [thick, radius * size], False)
        self.ring(end, form.out, radius * size)


def arrow(b, y, z):
    """Show where the character looks."""
    b.add([(0, y, z), (0, y, z + 0.6)], (0, 0, 1), True)
    for s in (-1, 1):
        b.add([(0, y, z + 0.6), (s * 0.09, y, z + 0.46)], (0, 0, 1), True)
        b.add([(0, y, z + 0.6), (0, y + s * 0.09, z + 0.46)], (0, 0, 1), True)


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


def eyes(b, f, s):
    """Eyes lie on the skull. The iris is cut by the eyelids."""
    look = eye_look(f)
    _, _, width, height = eye_base(f)
    shape = look["shape"]
    for name, side in (("eyeL", -1), ("eyeR", 1)):
        tall, wide = (v / 100 for v in s.sizes.get(name, (100, 100)))
        ru, rv = width * wide, height * tall * HEIGHTS[shape]
        middle = to_surface(s.local[name], s.ball)
        n = unit(tuple(x / r**2 for x, r in zip(middle, s.ball)))
        u, v, _ = frame(n, (0, 1, 0))
        slant = math.radians(look["tilt"]) * side
        u, v = turn(u, n, slant), turn(v, n, slant)

        def draw(points, strong):
            line = [plus(plus(middle, u, x * side * ru), v, y * rv) for x, y in points]
            line = [to_surface(p, s.ball) for p in line]
            b.add(line, [tuple(x / r**2 for x, r in zip(p, s.ball)) for p in line], strong)

        steps = [-math.cos(math.pi * i / 24) for i in range(25)]
        upper = [(t, lids(shape, t)[0]) for t in steps]
        draw(upper, True)
        if shape == CLOSED:
            continue
        draw([(t, lids(shape, t)[1]) for t in steps], shape != TALL)
        # A circle as wide as the iris, held inside the eyelids.
        radius = look["iris"] / 100 * (max(ru, rv) if shape != TALL else ru)

        def inside(x, y):
            x = max(-0.97, min(0.97, x))
            top, low = lids(shape, x)
            return x, max(low, min(top, y))

        def ring(rx, ry):
            angles = [2 * math.pi * i / 32 for i in range(33)]
            return [inside(rx / ru * math.cos(a), ry / rv * math.sin(a)) for a in angles]

        tall_iris = radius * min(1.25, max(1, rv / ru)) if shape == TALL else radius
        if radius > 0.02:
            draw(ring(radius, tall_iris), False)
        if look["pupil"] == CIRCLE:
            draw(ring(radius * 0.45, tall_iris * 0.45), False)
        elif look["pupil"] == SLIT:
            draw(ring(radius * 0.14, tall_iris * 0.75), False)


# Swellings of the skull: the ball they grow from, in parts of the skull, and the round top.
BUMPS = {"temple": (0.75, 0.24), "stop": (0.5, 0.16), "throat": (0.8, 0.26), "forehead": (0.8, 0.32)}


def surface(b, f, s):
    """Brows and everything that was pulled out of the skull."""
    small = min(s.ball)
    for name, form in s.forms.items():
        if name.startswith("brow"):
            if not form.moved and f["head"] != SCALED:
                continue
            line = brow_line(f, s, name[-1])
            line = [plus(p, form.shift, k) for p, k in zip(line, (0.5, 1, 0.8, 0.2))]
            if form.moved:
                size = 0.05 * s.thick(name)
                deep = [plus(p, unit(p), -0.05) for p in line]
                b.tube(deep, [size * 0.6, size, size * 0.8, size * 0.4], False)
            b.add(line, line, True)
        elif form.moved and name.rstrip("LR") in BUMPS:
            wide, top = BUMPS[name.rstrip("LR")]
            wide *= small
            far = math.sqrt(dot(form.base, form.base))
            b.bump(form, tuple(v * max(0, 1 - wide / far) for v in form.base), wide, top, s.thick(name))
            if name == "stop":  # The slope goes on to the bridge of the nose.
                end = plus(form.place, form.out, -top)
                b.tube([end, plus(s.forms["bridge"].place, (0, -top, 0))], [top * s.thick(name), top], False)
        elif form.moved and name.startswith(("crown", "nape", "cheek")):
            top = 0.2 if name.startswith("cheek") else 0.32
            b.bump(form, tuple(v * 0.4 for v in form.base), 0.5 * small, top, s.thick(name))


def lip(sections, height, wide=0.97):
    """Return points of the edge of a mouth from the cheek to the middle, and their normals."""
    line = [((w * wide, y + h * height, z), (1, -0.1, 0.1)) for z, w, h, y in sections]
    z, w, h, y = sections[-1]
    for i in range(1, 7):
        a = math.pi / 12 * i
        point = w * wide * math.cos(a), y + h * height, z + w * 0.5 * math.sin(a)
        line.append((point, (math.cos(a) + 0.02, 0, math.sin(a))))
    return line


def teeth(b, line, side, kind, up, size):
    """Draw teeth along the edge of a mouth: two fangs or a full row."""
    whole = sum(math.dist(a[0], c[0]) for a, c in zip(line, line[1:]))
    step = size * 0.9
    marks = [whole * 0.8] if kind == FANGS else [step * (i + 0.5) for i in range(int(whole / step))]
    passed = 0
    for (a, n), (c, _) in zip(line, line[1:]):
        length = math.dist(a, c)
        way = unit(plus(c, a, -1))
        for mark in marks:
            if not passed <= mark < passed + length:
                continue
            middle = plus(a, way, mark - passed)
            fang = kind == FANGS or abs(mark - whole * 0.8) < step / 2
            high = size * (1.25 if fang else 0.62)
            half = size * 0.36
            shape = [plus(middle, way, -half), plus(middle, (0, 1, 0), high * up), plus(middle, way, half)]
            b.add([(side * x, y, z) for x, y, z in shape], (side * n[0], 0, n[2]), True)
        passed += length


def animal(b, f, s, detail):
    """Skull ball, tapering muzzle with a separate lower jaw, eyes, ears or horns."""
    kind = f["head"]
    data = ANIMALS[kind]
    ball, forms = data["ball"], s.forms
    rx, ry, rz = ball
    wide = s.thick("muzzle")
    plain, rough, lower = snout(f, s)
    sections = smooth(rough)
    tip = plain[-1]
    look, open_jaw = mouth_look(f), jaw_hinge(f, ball)
    toothed, tooth = look["teeth"] != NO_TEETH, 0.1 + 0.28 * tip[2]
    with b.part((0, 0, 0)):
        b.ellipsoid((0, 0, 0), ball)
        brow = circle((0, 0, 0), (0, 0, rz), (rx, 0, 0))
        b.add(brow, brow)
        middle = circle((0, 0, 0), (0, 0, rz), (0, ry, 0), math.radians(25), math.pi)
        b.add(middle, middle)
        eyes(b, f, s)
        surface(b, f, s)
    cover = Skin(ball, rough)
    with b.part((0, 0, 0)):
        # Upper jaw: the top three quarters of the muzzle, closed by a round nose.
        upper = [(z, w, h * 0.8, y + h * 0.2) for z, w, h, y in sections]
        b.loft(rounded(upper))
        # The lower jaw hinges under the ear and is a little shorter and narrower.
        hinge = (-0.15, 0.5 * rx, 0.2, -0.45 * ry / 0.8)
        with b.swung(*open_jaw):
            b.loft(rounded(smooth([hinge, *lower]), 0.4))
            edge = [p for p in lip(smooth(lower), 0.45) if p[0][2] > 0.55]
            for side in (-1, 1) if look["open"] else ():
                line = [(side * x, y, z) for (x, y, z), _ in edge]
                b.add(line, [(side * n[0], 0.3, n[2]) for _, n in edge], True)
                if toothed and look["open"] >= 10:
                    teeth(b, edge, side, look["teeth"], 1, tooth)
        # Bridge of the nose, from between the eyes over the stop to the tip.
        start = (0, math.sin(math.radians(25)) * ry, math.cos(math.radians(25)) * rz)
        bridge = [start] + [(0, y + h, z) for z, _, h, y in sections if z > start[2] + 0.05]
        if forms["stop"].moved:
            before, after = (
                [p for p in bridge if (p[2] < forms["stop"].place[2]) == near] for near in (True, False)
            )
            b.add(
                [*cover.path(before or [start]), forms["stop"].place],
                (0, 0.7, 0.7),
                True,
            )
            b.add([forms["stop"].place, *(cover.path(after) if after else ())], (0, 0.7, 0.7), True)
        else:
            b.add(cover.path(bridge), (0, 0.7, 0.7), True)
        for z, w, h, y in rough[1:-1]:
            # The lower part of each contour belongs to the jaw.
            arc = circle((0, y, z), (w, 0, 0), (0, h, 0), math.radians(-25), math.radians(205))
            b.add(arc, [(p[0] / w, (p[1] - y) / h, 0.45) for p in arc])
        front, w, h, y = tip[0] + tip[1] * 0.4, *tip[1:]
        if kind != SCALED:  # A pad wide at the top, with a groove down to the mouth.
            pad = [(-0.7, 0.3), (-0.45, 0.8), (0.45, 0.8), (0.7, 0.3), (0.3, -0.2), (-0.3, -0.2), (-0.7, 0.3)]
            pad = cover.path([(x * w, y + v * h, front) for x, v in pad])
            b.add(pad, [cover.outward(p) for p in pad], True)
            b.add(cover.path([(0, y - 0.2 * h, front), (0, y - 0.42 * h, front)]), (0, 0, 1), True)
        for side in (-1, 1):
            name = "L" if side < 0 else "R"
            edge = lip(smooth(plain), -0.42)
            # The corner of the mouth lies on the cheek, a little higher.
            corner = forms["lip" + name].place
            edge = [(cover.snap(p), n) for p, n in edge if p[2] > corner[2] + 0.06]
            up, moved = forms["lipMid" + name].shift[1], forms["lipMid" + name].moved
            if moved:
                at, reach = lip_middle(plain, corner), max(0.1, plain[2][0] - corner[2]) / 2
                edge = [
                    (cover.beside(1, y + up * max(0, 1 - ((z - at) / reach) ** 2), z), n)
                    if abs(z - at) < reach
                    else ((x, y, z), n)
                    for (x, y, z), n in edge
                ]
            mouth = [corner] + [(side * x, y, z) for (x, y, z), _ in edge]
            mouth = [tuple(v * 1.01 for v in p) for p in mouth] if moved else cover.path(mouth)
            b.add(mouth, [cover.outward((x, y + 0.02, z)) for x, y, z in mouth], True)
            if toothed and (look["open"] >= 10 or look["teeth"] == ALL_TEETH):
                teeth(b, [p for p in edge if p[0][2] > 0.6], side, look["teeth"], -1, tooth)
            if look["shape"] == EASTERN and kind == SCALED:  # Long whiskers beside the nose.
                start = cover.snap((side * w, y + 0.1 * h, tip[0]))
                bend = plus(start, (side * 0.5, 0.3, -0.1))
                b.add(curve(start, bend, plus(start, (side * 0.7, -0.35, -0.8))), None, True)
            # Cheek: from the ear down to the hinge and along the jaw.
            cheek = [
                (side * rx * 0.86, 0.1, -0.3),
                forms["jaw" + name].place,
                (side * 0.42 * min(wide, 1.2), -0.62, 0.45),
            ]
            if forms["jaw" + name].moved:
                z, w, h, y = lower[1]
                end = plus(forms["jaw" + name].place, forms["jaw" + name].out, -0.16)
                b.tube([(0, -0.45 * ry, -0.1), end], [0.3 * ry, 0.16], False)
                b.tube([end, (side * w * 0.4, y, z)], [0.16, h], False)
            cheek = cover.path(cheek)
            b.add(cheek, [cover.outward(p) for p in cheek])
            nostril = forms["nostril" + name]
            if kind == SCALED or nostril.moved:
                size = s.thick("nostril" + name) * (0.07 if kind == SCALED else 0.045)
                u, v, n = frame(nostril.out, (side * 0.5, 1, 0))
                hole = [(-1, -0.1), (-0.5, 0.45), (0.3, 0.6), (0.9, 0.2), (1, -0.3), (0.2, -0.3), (-1, -0.1)]
                hole = [plus(plus(nostril.place, u, x * side * size), v, y * size) for x, y in hole]
                b.add(hole, n, True)
        if detail:
            arrow(b, tip[3], tip[0] + 0.15)
    if look["open"] >= 12:
        with b.swung(*open_jaw), b.part((0, -0.4, 0.8)):
            # The tongue lies on the lower jaw and is a little shorter.
            middle = smooth(lower)
            body = [(z, w * 0.62, h * 0.4, y + h * 0.8) for z, w, h, y in middle if z > 0.4]
            b.loft(rounded(body[:-1] if len(body) > 2 else body))
            b.add([(0, y + h, z) for z, _, h, y in body[:-1]], (0, 1, 0.2))


def crown(b, f, s):
    """Horns and ears."""
    look = top_look(f)
    for name, side in (("L", -1), ("R", 1)):
        if "hornA" + name in s.joints:
            radii = HORNS[look["horns"]][2]
            names = [n + name for n in ("hornBase", "hornA", "hornB", "hornC")[: len(radii)]]
            points = [s.in_head(n) for n in names]
            with b.part(*points):
                radii = [r * s.thick(n) for r, n in zip(radii, names)]
                if look["horns"] == CURLED:
                    *points, radii = zip(*smooth([(*p, r) for p, r in zip(points, radii)], 4))
                    points = list(zip(*points))
                    b.tube(points, radii, False)
                    for i in range(1, len(points) - 1):  # Ribs on the front half.
                        b.ring(points[i], plus(points[i + 1], points[i - 1], -1), radii[i])
                else:
                    b.tube(points, radii)
        if "ear" + name not in s.joints:
            continue
        ear = Ear(f, s, name)
        rim, edge = ear.edges(s, name)
        if look["ears"] == FIN:  # Skin between three spikes.
            rim, edge = ([line[round(i * (len(line) - 1) / 8)] for i in range(9)] for line in (rim, edge))
            spikes = [rim[5], rim[8], edge[5]]
            spikes = [plus(p, plus(p, ear.center, -1), k) for p, k in zip(spikes, (0.35, 0, 0.35))]
            notches = [plus(ear.center, plus(p, ear.center, -1), 0.72) for p in (rim[7], edge[7])]
            with b.part(ear.center, ear.top):
                corners = [ear.inner, *notches, ear.outer]
                for left, spike, right in zip(corners, spikes, corners[1:]):
                    b.mask([left, spike, right, ear.center, ear.back])
                for spike in spikes:
                    b.add([ear.center, spike], None)
            continue
        with b.part(ear.center, ear.top):
            if ear.curved:
                if len(rim) != len(edge):  # Only one of the edges was pulled in many places.
                    n = max(len(rim), len(edge)) - 1
                    rim, edge = (
                        [line[round(i * (len(line) - 1) / n)] for i in range(n + 1)] for line in (rim, edge)
                    )
                for i in range(len(rim) - 1):  # A bent ear is not convex.
                    b.mask([rim[i], rim[i + 1], edge[i], edge[i + 1]])
                b.mask([rim[0], edge[0], rim[2], edge[2], ear.back])
            else:
                b.mask([*rim, *edge[-2::-1], ear.back])
            # The opening of the ear, seen from the front.
            bowl = [plus(p, plus(ear.center, p, -1), 0.22) for p in [*rim, *edge[-2::-1]]]
            b.add(bowl, (side * 0.3, 0, 1))
            if not ear.curved:
                b.add([ear.back, ear.top], (0, 0.2, -1))


def head(b, f, skeleton, detail=True):
    """Ball, side planes and face thirds after Andrew Loomis."""
    forms = skeleton.forms
    chin, nose, bridge = (forms[n] for n in ("chin", "nose", "bridge"))
    lips = [forms["lipL"].place, *chin_low(f, (0, -0.89, 0.95)), forms["lipR"].place]
    tip = 0.24 * skeleton.thick("chin")
    opened = jaw_hinge(f, skeleton.ball)

    def low(*points):
        return chin_low(f, *points)

    third = 2 / 3
    side = math.sqrt(1 - third * third)
    with b.part((0, 0, 0)):
        b.ellipsoid((0, 0, 0), (1, 1, 1))
        jaws = {
            s: [
                (s * side, -0.2, 0.05),
                forms["jawL" if s < 0 else "jawR"].place,
                plus(swing(low((s * tip, -1.33, 0.78))[0], *opened), chin.shift),
                chin.place,
            ]
            for s in (-1, 1)
        }
        b.mask(jaws[-1] + jaws[1] + [(-0.6, -0.3, 0.75), (0.6, -0.3, 0.75), (0, -0.2, 1)])
        wing = 0.17 * skeleton.thick("nose")
        side_shift = tuple(v * 0.5 for v in nose.shift)
        wings = [
            plus(p, side_shift) for p in low((-wing, -third, 0.97), (0, -third, 1), (wing, -third, 0.97))
        ]
        b.mask([*wings, bridge.place, nose.place])
        brow = circle((0, 0, 0), (0, 0, 1), (1, 0, 0))
        b.add(brow, brow, True)
        middle = circle((0, 0, 0), (0, 0, 1), (0, 1, 0), 0, math.pi)
        b.add(middle, middle)
        for s in (-1, 1):
            out = (s, 0, 0)
            if detail:
                b.add(circle((s * side, 0, 0), (0, 0, third), (0, third, 0)), out)
                b.add([(s * side, third, 0), (s * side, -third, 0)], out)
                b.add([(s * side, 0, third), (s * side, 0, -third)], out)
            b.add(circle((s * 0.78, -0.33, -0.17), (0, 0, 0.15), (0, 0.31, 0.03)), out)
            b.add(jaws[s], [(s, 0, 0.35), (s, 0, 0.35), (s * 0.5, 0, 1), (0, 0, 1)], True)
        eyes(b, f, skeleton)
        face = (0, 0, 1)
        b.add([(0, 0, 1), bridge.place, wings[1], lips[1], chin.place], face)
        b.add([bridge.place, nose.place, wings[1]], face, True)
        b.add(wings, face, True)
        b.add(lips, face, True)
        if opened[1]:  # The lower lip goes down with the jaw.
            down = plus(swing(lips[1], *opened), chin.shift, 0.5)
            half = [plus(plus(down, (x, 0, 0)), (0, 0.04, -0.02)) for x in (-0.17, 0.17)]
            b.add([lips[0], half[0], down, half[1], lips[2]], face, True)
        surface(b, f, skeleton)
        if detail:
            hair = [
                to_surface((x / 8, third, math.sqrt(1 - third**2 - (x / 8) ** 2)), (1, 1, 1))
                for x in range(-4, 5)
            ]
            b.add(hair, face)
            arrow(b, -0.17, 1.3)


def any_head(b, f, s, detail=True):
    with b.placed(s.joints["head"], s.axes, s.scale):
        if f["head"] == PERSON:
            head(b, f, s, detail)
        else:
            animal(b, f, s, detail)
        crown(b, f, s)


def additions(b, s):
    """Parts added by the user: a round limb from the parent to the new joint."""

    def radius(bone):
        return bone.radius * s.thick(bone.name) * (s.scale if bone.in_head else 1)

    for bone in s.bones.values():
        if bone.radius is None:
            continue
        parent = s.bones.get(bone.parent)
        own = radius(bone)
        start = radius(parent) if parent and parent.radius is not None else own * 1.2
        a, c = s.joints[bone.parent], s.joints[bone.name]
        with b.part(a, c):
            b.tube([a, c], (start, own))
            b.ring(c, plus(c, a, -1), own)


# Tail thickness from root to tip, by kind of head.
TAILS = {
    PERSON: (0.05, 0.05, 0.045, 0.035, 0.02),
    WOLF: (0.05, 0.08, 0.1, 0.08, 0.02),
    FOX: (0.05, 0.1, 0.13, 0.11, 0.02),
    CAT: (0.04, 0.04, 0.038, 0.035, 0.03),
    RABBIT: (0.05, 0.05, 0.05, 0.05, 0.05),
    SCALED: (0.11, 0.085, 0.06, 0.04, 0.012),
}


def curve(a, middle, c):
    """Smooth line from a to c, pulled towards the middle point."""
    return [
        tuple((1 - t) ** 2 * x + 2 * t * (1 - t) * y + t * t * z for x, y, z in zip(a, middle, c))
        for t in (i / 12 for i in range(13))
    ]


def between(a, c, t=0.5):
    return plus(a, plus(c, a, -1), t)


def paw(b, a, c, width, claws, size=(100, 100)):
    """Foot with three toes, the middle one longest. size is for toes, in percent."""
    long, thick = (v / 100 for v in size)
    axes = frame(plus(c, a, -1), (0, 1, 0))
    with b.placed(a, axes, width):
        b.ellipsoid((0, 0, 0.5), (0.95, 0.6, 1.1))
        for x, z in ((-0.62, 1.3), (0, 1.65), (0.62, 1.3)):
            z = 0.7 + (z - 0.7) * long
            b.ellipsoid((x, -0.12, z), (0.36 * thick, 0.38 * thick, 0.6 * long))
            if claws:
                b.add([(x, 0, z + 0.45), (x * 1.1, -0.1, z + 0.95), (x * 1.1, -0.45, z + 1.1)], None, True)
        for x in (-0.31, 0.31):
            b.add([(x, 0.3, 1.0), (x, -0.05, 1.0 + 0.85 * long)], (0, 0.5, 0.8))


def torso(b, f, s, chest, pelvis, sizes):
    """Chest and hips as two masses with a gap, joined by the waist."""
    j, k = s.joints, s.thick
    feral = f["body"] in FERALS
    with b.part(j["chest"], j["root"]):
        for name, axes, size in (("chest", chest, sizes[0]), ("root", pelvis, sizes[1])):
            x, y, z = size = tuple(v * k(name) for v in size)
            with b.placed(j[name], axes, 1):
                b.ellipsoid((0, 0, 0), size)
                line = circle((0, 0, 0), (0, y, 0), (0, 0, z))
                b.add(line, line)
                ring = circle((0, 0, 0), (x, 0, 0), (0, y, 0) if feral else (0, 0, z))
                b.add(ring, ring, True)
        middle, waist = j["waist"], waist_size(s, sizes)
        side = 1 if feral else 0
        ends = [size[side] * r * k(n) for n, size, r in (("chest", sizes[0], 0.82), ("root", sizes[1], 0.82))]
        b.tube([j["chest"], middle, j["root"]], (ends[0], waist, ends[1]))
        for name, size in (
            ("belly", waist * 0.9),
            ("keel", sizes[0][0] * 0.8 * k("chest")),
            ("withers", sizes[0][0] * 0.7 * k("chest")),
            ("rump", sizes[1][0] * 0.8 * k("root")),
        ):
            form = s.forms[name]
            if form.moved:
                with b.placed(form.center, form.axes, 1):
                    b.bump(form, (0, 0, 0), size, size * 0.7, k(name))
        if not feral:  # Shoulders and the root of the neck hold together at any chest size.
            b.tube([j["chest"], j["neck0"]], (0.09 * k("chest"), 0.05 * k("neck0")), False)
            wide = 0.045 * k("chest")
            b.tube([j["shoulderL"], j["neck0"], j["shoulderR"]], (wide, wide, wide), False)


def body(b, f, s):
    """Figure on a skeleton: chest, hips, limbs, head, tail and wings."""
    j, d, k = s.joints, s.world, s.thick
    kind = f["body"]
    feral, dragon = kind in FERALS, kind in (ANTHRO_DRAGON, DRAGON)
    chest, pelvis, sizes = masses(f, s)
    if feral and dragon:
        limbs = {"arm": (0.11, 0.075, 0.05, 0.05), "leg": (0.15, 0.085, 0.045, 0.05)}
    elif feral:
        limbs = {"arm": (0.08, 0.055, 0.036, 0.036), "leg": (0.115, 0.062, 0.034, 0.036)}
    else:
        limbs = {"arm": (0.06, 0.045, 0.032), "leg": (0.09, 0.056, 0.038, 0.04)}
    torso(b, f, s, chest, pelvis, sizes)
    # The neck ends at the back of the skull, not under it.
    names = [n for n in ("neck0", "neck1", "neck2", "head") if n in j]
    path = [j[n] for n in names]
    if feral:
        path[-1] = plus(path[-1], s.axes[2], -0.45 * s.scale)
        path.insert(0, plus(j["chest"], d["neck0"], 0.08))
        thick = (0.2, 0.17, 0.13, 0.1, 0.085) if dragon else (0.15, 0.13, 0.085)
        wide = [k("neck0")] + [k(n) if n != "head" else k(names[-2]) for n in names]
    else:
        path[-1] = plus(path[-1], s.axes[2], -0.25 * s.scale)
        thick, wide = (0.06, 0.052), [k("neck0")] * 2
    with b.part(*path):
        b.tube(path, [r * w for r, w in zip(thick, wide)])
    any_head(b, f, s, False)
    for side in "LR":
        arm = [n + side for n in ("shoulder", "elbow", "wrist")] + (["hand" + side] if feral else [])
        leg = [n + side for n in ("hip", "knee", "ankle")] + (["foot" + side] if kind != HUMAN else [])
        with b.part(*[j[n] for n in arm]):
            b.tube([j[n] for n in arm], [r * k(n) for r, n in zip(limbs["arm"], arm)])
            wide = k("hand" + side)
            if feral:
                toe = "toe" + side + "1"
                width = (0.065 if dragon else 0.052) * wide
                paw(b, j["hand" + side], j[toe], width, dragon, s.sizes.get(toe, (100, 100)))
            else:
                # The joint of the hand is its tip: draw the palm half-way, then the thumb.
                wrist, tip = j["wrist" + side], j["hand" + side]
                axes = frame(d["hand" + side], (0, 0, 1))
                size = math.dist(wrist, tip)
                with b.placed(between(wrist, tip), axes, 1):
                    b.ellipsoid((0, 0, 0), (0.045 * wide, 0.028 * wide, size * 0.57))
                    b.ellipsoid((0, 0.035 * wide, -size * 0.05), (0.016 * wide, 0.03 * wide, size * 0.3))
        with b.part(*[j[n] for n in leg]):
            b.tube([j[n] for n in leg], [r * k(n) for r, n in zip(limbs["leg"], leg)])
            wide = k("foot" + side)
            if kind == HUMAN:
                a, c = j["ankle" + side], j["foot" + side]
                with b.placed(between(a, c, 0.45), frame(plus(c, a, -1), (0, 1, 0)), wide):
                    b.ellipsoid((0, -0.012, 0), (0.045, 0.034, math.dist(a, c) * 0.68))
            else:
                toe = "toe" + side + ("2" if feral else "")
                width = (0.065 if dragon else 0.052) * wide
                paw(b, j["foot" + side], j[toe], width, dragon, s.sizes.get(toe, (100, 100)))
    names = [n for n in (f"tail{i}" for i in range(6)) if n in j]
    if names:
        radii = TAILS[SCALED if dragon else f["head"]]
        if kind == DRAGON:
            radii = (0.15, 0.125, 0.1, 0.075, 0.052, 0.032, 0.012)
        points = [j["root"]] + [j[n] for n in names]
        with b.part(*points[1:]):
            if f["head"] == RABBIT and not dragon:
                size = 0.075 * k("tail0")
                b.ellipsoid(plus(j["root"], d["tail0"], sizes[1][2] + size * 0.6), (size,) * 3)
            else:
                b.tube(points, [radii[0]] + [r * k(n) for r, n in zip(radii[1:], names)])
    for side in "LR":
        if "wingA" + side in j:
            wing(b, s, side)


def wing(b, s, side):
    """Arm, forearm with a thumb and three fingers holding the membrane."""
    j, k = s.joints, s.thick
    names = [n + side for n in ("wingBase", "wingA", "wingB")]
    base, elbow, wrist = (j[n] for n in names)
    tips = [j[n + side] for n in ("fingerA", "fingerB", "fingerC")]
    # Fingers are slightly arched, away from the elbow.
    fingers = []
    for tip in tips:
        half = between(wrist, tip, 0.45)
        out = unit(plus(half, elbow, -1))
        fingers.append(curve(wrist, plus(half, out, 0.12 * math.dist(wrist, tip)), tip))
    with b.part(base, elbow, wrist, *tips):
        for i, finger in enumerate(fingers):
            r = 0.016 * k(("fingerA", "fingerB", "fingerC")[i] + side)
            b.tube(finger[::3], [r * 1.3, r * 1.15, r, r * 0.7, r * 0.4], False)
        b.tube([base, elbow, wrist], [r * k(n) for r, n in zip((0.075, 0.045, 0.03), names)])
        thumb = unit(plus(wrist, elbow, -1))
        b.tube([wrist, plus(wrist, thumb, 0.09)], (0.018, 0.004), False)
        # Between fingertips the edge sags towards the wrist, then runs to the hip.
        low = between(base, j["root"], 0.75)
        for a, c, pull in zip(tips, tips[1:] + [low], (wrist, wrist, elbow)):
            b.add(curve(a, between(between(a, c), pull, 0.45), c), None)
        b.add(curve(elbow, between(between(elbow, low), base, 0.2), low), None)


def body_marks(b):
    """Head heights beside the figure. They do not turn with it."""
    for i in range(9):
        width = 0.5 if i % 4 == 0 else 0.42
        b.outline([(-width, 1 - i * 0.25), (width, 1 - i * 0.25)], False)


def cube(b):
    a = 0.62
    for axis in range(3):
        j, k = (axis + 1) % 3, (axis + 2) % 3
        for sj in (-1, 1):
            for sk in (-1, 1):
                start, end = [0.0] * 3, [0.0] * 3
                start[axis], end[axis] = -a, a
                start[j] = end[j] = sj * a
                start[k] = end[k] = sk * a
                # An edge is visible when at least one of its two faces is.
                faces = []
                for index, sign in ((j, sj), (k, sk)):
                    normal = [0, 0, 0]
                    normal[index] = sign
                    faces.append(tuple(normal))
                b.add([tuple(start), tuple(end)], max(faces, key=lambda n: b.turn(n)[2]), True)
    # Centre of every face, to place details in perspective.
    for axis in range(3):
        for sign in (-1, 1):
            normal = [0, 0, 0]
            normal[axis] = sign
            for other in {0, 1, 2} - {axis}:
                start, end = [0.0] * 3, [0.0] * 3
                start[axis] = end[axis] = sign * a
                start[other], end[other] = -a, a
                b.add([tuple(start), tuple(end)], tuple(normal))


def cylinder(b):
    r, half = 0.5, 0.85
    for y, strong in ((-half, True), (-half / 3, False), (half / 3, False), (half, True)):
        points = circle((0, y, 0), (r, 0, 0), (0, 0, r))
        cap = (0, math.copysign(1, y), 0)
        if strong and b.turn(cap)[2] > 0:
            b.add(points, cap, True)
        else:
            b.add(points, [(x, 0, z) for x, _, z in points], strong)
    top, bottom = b.turn((0, half, 0)), b.turn((0, -half, 0))
    dx, dy = top[0] - bottom[0], top[1] - bottom[1]
    length = math.hypot(dx, dy)
    if length > 1e-6:
        nx, ny = -dy / length * r, dx / length * r
        for s in (-1, 1):
            b.outline([(p[0] + s * nx, p[1] + s * ny) for p in (top, bottom)])


def light(b):
    """Ball lit from the chosen side: shadow edge, half-tone and highlight."""
    b.ellipsoid((0, 0, 0), (1, 1, 1))
    lx, ly, lz = b.turn((0, 0, 1))
    angle = math.atan2(ly, lx)
    u = (-math.sin(angle), math.cos(angle), 0)
    w = (ly * u[2] - lz * u[1], lz * u[0] - lx * u[2], lx * u[1] - ly * u[0])
    if w[2] < 0:
        w = tuple(-v for v in w)
    edge = [p[:2] for p in circle((0, 0, 0), u, w, 0, math.pi)]
    b.outline(edge)
    dark = [
        (math.cos(t), math.sin(t))
        for t in (angle + 1.5 * math.pi - math.pi * i / STEPS for i in range(STEPS + 1))
    ]
    b.figure.shadow = [(x, -y) for x, y in edge + dark]
    if lz > -0.9:
        # The highlight sits halfway between the light and the viewer.
        size = math.sqrt(lx * lx + ly * ly + (lz + 1) ** 2)
        hx, hy, hz = lx / size, ly / size, (lz + 1) / size
        spot = 0.13
        c, s = math.cos(angle), math.sin(angle)
        b.outline(
            [
                (hx + p * spot * hz * c - q * spot * s, hy + p * spot * hz * s + q * spot * c)
                for p, q, _ in circle((0, 0, 0), (1, 0, 0), (0, 1, 0))
            ],
            False,
        )
    # Direction of the light, drawn from outside to the ball.
    if math.hypot(lx, ly) > 0.05:
        c, s = math.cos(angle), math.sin(angle)
        tip, tail = 1.08, 1.45
        b.outline([(tail * c, tail * s), (tip * c, tip * s)])
        for k in (-1, 1):
            b.outline(
                [(tip * c, tip * s), ((tip + 0.12) * c - k * 0.07 * s, (tip + 0.12) * s + k * 0.07 * c)]
            )


def ball(b):
    """Ball with a cross: the line of the eyes and the middle of the face go all the way around.

    The character looks where the lines cross. Nothing is hidden, the far side is dashed.
    """
    wave = [(math.cos(math.pi * i / 60), math.sin(math.pi * i / 60)) for i in range(121)]
    b.outline(wave)
    for line in ([(y, 0, x) for x, y in wave], [(0, y, x) for x, y in wave]):
        b.add(line, line, True)
    spot = [to_surface((x, y, 1), (1, 1, 1)) for x, y, _ in circle((0, 0, 0), (0.07, 0, 0), (0, 0.07, 0))]
    b.add(spot, spot, True)


def disc(b):
    """The same without the far side: a circle with two curved lines."""
    ball(b)
    part = b.figure.parts[0]
    part.lines = [line for line in part.lines if line[1]]


def view(f):
    return Rotation(f["yaw"], f["pitch"], f["roll"])


def build(f):
    """Return the lines of the model described by the settings."""
    b = Builder(view(f))
    kind = f["kind"]
    if kind in (HEAD, BODY):
        s = solve(f)
        if kind == HEAD:
            any_head(b, f, s)
        else:
            body(b, f, s)
            if f["body"] == HUMAN and str(HUMAN) not in f["custom"]:
                body_marks(b)
        additions(b, s)
    else:
        {CUBE: cube, CYLINDER: cylinder, LIGHT: light, BALL: ball, DISC: disc}[kind](b)
    return b.figure


def points(f):
    """Return screen points of the parts that can be chosen: x, y down, and depth."""
    if f["kind"] not in (HEAD, BODY):
        return {}
    s = solve(f)
    rotation = view(f)
    result = {}
    for name, point in s.joints.items():
        if not f.get("detail") and (name in s.forms or name.startswith("toe")):
            continue
        # The middle of the head is crowded: hold the neck by the top of the head.
        if name == "head" and f["kind"] == BODY:
            point = plus(point, s.axes[1], s.scale * 1.15)
        x, y, z = rotation(point)
        result[name] = x, -y, z
    return result


def handles(f):
    return {name: point[:2] for name, point in points(f).items()}
