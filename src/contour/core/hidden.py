"""Hidden lines: every point of a line is compared with the depth of all solid shapes.

So a limb goes behind the body little by little instead of all at once. Coordinates are
those of the screen: x to the right, y down, z towards the viewer.
"""

import math
from functools import lru_cache
from typing import NamedTuple

import numpy as np

STEP = 0.03  # Distance between checked points.
TOUCH = 0.006  # Shapes that touch do not hide each other's lines.
OWN = 0.035  # The same inside one piece, where lines lie on the surface.
NOTHING = -1e9


class Ball(NamedTuple):
    """Ellipsoid: a center and three half axes."""

    center: tuple
    axes: tuple

    def box(self):
        x, y, _ = self.center
        wide, high = (math.sqrt(sum(a[i] * a[i] for a in self.axes)) for i in (0, 1))
        return x - wide, y - high, x + wide, y + high

    @staticmethod
    def pack(shapes):
        """Return the numbers that depth needs, one row for each ball."""
        m = np.array([s.axes for s in shapes])
        q = np.linalg.inv(m.transpose(0, 2, 1) @ m)
        size = np.sqrt((m * m).sum(2).max(1))
        columns = q[:, 0, 0], q[:, 0, 1], q[:, 0, 2], q[:, 1, 1], q[:, 1, 2], q[:, 2, 2], size
        return np.column_stack([np.array([s.center for s in shapes]), *columns])

    @staticmethod
    def depth(data, x, y, room):
        cx, cy, cz, xx, xy, xz, yy, yz, zz, size = data
        x, y = x - cx, y - cy
        b = (xz * x + yz * y) / zz
        inside = b * b - (x * (xx * x + 2 * xy * y) + yy * y * y - 1) / zz
        z = cz - b + np.sqrt(np.maximum(inside, 0))
        return np.where(inside * zz >= -4 * room / size, z, NOTHING)


class Cone(NamedTuple):
    """Side of a limb between two balls."""

    a: tuple
    ra: float
    c: tuple
    rc: float

    def box(self):
        (ax, ay, _), (cx, cy, _), ra, rc = self.a, self.c, self.ra, self.rc
        return min(ax - ra, cx - rc), min(ay - ra, cy - rc), max(ax + ra, cx + rc), max(ay + ra, cy + rc)

    @staticmethod
    def pack(shapes):
        return np.array([(*s.a, s.ra, *s.c, s.rc) for s in shapes])

    @staticmethod
    def depth(data, x, y, room):
        ax, ay, az, ra, cx, cy, cz, rc = data
        dx, dy = cx - ax, cy - ay
        length = np.maximum(np.hypot(dx, dy), 1e-9)
        t = ((x - ax) * dx + (y - ay) * dy) / length**2
        off = ((x - ax) * dy - (y - ay) * dx) / length
        r = ra + (rc - ra) * np.clip(t, 0, 1)
        slope = np.minimum(4, np.hypot(1, (cz - az) / length))
        z = az + (cz - az) * t + np.sqrt(np.maximum(r * r - off * off, 0)) * slope
        edge = room / length
        return np.where((t >= -edge) & (t <= 1 + edge) & (np.abs(off) <= r + room), z, NOTHING)


class Slab(NamedTuple):
    """Body between two ovals across one axis: (place along the axis, half sizes, height)."""

    origin: tuple
    rows: tuple  # From its own axes to the screen.
    a: tuple
    c: tuple
    points: list

    def box(self):
        x, y, _ = zip(*self.points)
        return min(x), min(y), max(x), max(y)

    @staticmethod
    def pack(shapes):
        known = {}  # All slabs of a muzzle have the same axes.
        for s in shapes:
            if s.rows not in known:
                known[s.rows] = np.linalg.inv(np.array(s.rows)).ravel()
        return np.array([(*s.origin, *known[s.rows], *s.a, *s.c) for s in shapes])

    @staticmethod
    def depth(data, x, y, room):
        ox, oy, oz, xx, xy, n0, yx, yy, n1, zx, zy, n2, z0, w0, h0, y0, z1, w1, h1, y1 = data
        x, y = x - ox, y - oy
        p0, p1, p2 = xx * x + xy * y, yx * x + yy * y, zx * x + zy * y
        k = 1 / np.maximum(z1 - z0, 1e-6)
        ratio = (w0 + w1) / (h0 + h1)
        grow, lift = (w1 - w0) * k, (y1 - y0) * k
        # Width and height of the oval change evenly along the axis.
        w = w0 + room + grow * (p2 - z0)
        v = (p1 - y0 - lift * (p2 - z0)) * ratio
        dw, dv = grow * n2, (n1 - lift * n2) * ratio
        a = n0**2 + dv * dv - dw * dw
        b = p0 * n0 + v * dv - w * dw
        c = p0**2 + v * v - w * w
        inside = b * b - a * c
        root = np.sqrt(np.maximum(inside, 0))
        curved, flat = np.abs(a) > 1e-9, np.abs(n2) > 1e-6
        a, n = np.where(curved, a, 1), np.where(flat, n2, 1)
        best = np.full_like(x, NOTHING)
        for sign in (-1, 1):
            s = (-b + sign * root) / a
            z = p2 + s * n2
            good = curved & (inside >= 0) & (z >= z0 - 1e-6 - room) & (z <= z1 + 1e-6 + room)
            best = np.where(good & (w + dw * s >= 0), np.maximum(best, s), best)
        for z, wide, high, middle in ((z0, w0, h0, y0), (z1, w1, h1, y1)):  # Flat ends.
            s = (z - p2) / n
            u, v = (p0 + s * n0) / (wide + room), (p1 + s * n1 - middle) / (high + room)
            best = np.where(flat & (u * u + v * v <= 1), np.maximum(best, s), best)
        return best + np.where(best > NOTHING, oz, 0)


@lru_cache(128)
def faces(points):
    """Return normals and distances of the faces of a convex shape.

    They belong to the model, so turning it does not ask for them again.
    """
    p = np.array(points)
    _, sizes, ways = np.linalg.svd(p - p.mean(0))
    if len(p) > 3 and sizes[2] < 1e-4:  # A flat piece of a bent ear gets a little thickness.
        p = np.vstack([p - ways[2] * 0.002, p + ways[2] * 0.002])
    i, j, k = triples(len(p))
    n = np.cross(p[j] - p[i], p[k] - p[i])
    size = np.linalg.norm(n, axis=1)
    good = size > 1e-9
    n, start = n[good] / size[good, None], p[i][good]
    far = n @ p.T - (n * start).sum(1)[:, None]
    n = np.where((far.max(1) > 1e-6)[:, None], -n, n)
    side = np.minimum(far.max(1), -far.min(1)) <= 1e-6  # All points on one side: a face.
    n = n[side]
    found = np.column_stack([n, (n * start[side]).sum(1)])
    if not len(found):
        return found
    return found[np.unique(found.round(6), axis=0, return_index=True)[1]]


@lru_cache(32)
def triples(count):
    return np.array([(i, j, k) for i in range(count) for j in range(i) for k in range(j)]).T


class Hull(NamedTuple):
    """Convex shape around a few points."""

    points: list
    model: tuple = None  # The same points before the turn, and the turn: rows and shift.
    rows: tuple = None
    shift: tuple = None

    box = Slab.box

    def planes(self):
        if self.model is None:
            return faces(tuple(map(tuple, self.points)))
        found, rows = faces(self.model), np.array(self.rows)
        scale = np.linalg.norm(rows[0])
        n = found[:, :3] @ rows.T / scale
        return np.column_stack([n, found[:, 3] * scale + n @ np.array(self.shift)])

    def depth(self, x, y, room):
        found = self.planes()
        n, d = found[:, :3], found[:, 3:] + room
        front, back, edge = n[:, 2] > 1e-6, n[:, 2] < -1e-6, np.abs(n[:, 2]) <= 1e-6
        if not front.any() or not back.any():
            return np.full_like(x, NOTHING)

        def plane(which):
            m = n[which]
            return (d[which] - m[:, :1] * x - m[:, 1:2] * y) / m[:, 2:]

        top, low = plane(front).min(0), plane(back).max(0)
        inside = top >= low
        if edge.any():
            inside &= (n[edge][:, :1] * x + n[edge][:, 1:2] * y <= d[edge]).all(0)
        return np.where(inside, top, NOTHING)


class Solids:
    """All solid shapes of a figure, each belongs to a numbered piece."""

    def __init__(self, shapes):
        self.groups = []  # Shapes of one kind are compared with all points at once.
        for kind in (Ball, Cone, Slab, Hull):
            found = [(owner, shape) for owner, shape in shapes if type(shape) is kind]
            if found:
                owners, items = zip(*found)
                data = items if kind is Hull else kind.pack(items).T
                self.groups.append((kind, np.array(owners), np.array([s.box() for s in items]).T, data))

    def depths(self, points, owners, rooms=None):
        """Return the nearest depth of the own piece and of all others.

        rooms widen the own piece, so that points of its outline are found on it.
        """
        order = np.argsort(points[:, 0])
        x, y, owners = points[order, 0], points[order, 1], owners[order]
        rooms = np.zeros(len(x)) if rooms is None else rooms[order]
        room = rooms.max(initial=0)
        own, others = np.full(len(x), NOTHING), np.full(len(x), NOTHING)
        for kind, whose, (left, top, right, low), data in self.groups:
            starts = np.searchsorted(x, left - room)
            counts = np.searchsorted(x, right + room) - starts
            which = np.repeat(np.arange(len(whose)), counts)
            at = np.arange(len(which)) + np.repeat(starts - np.cumsum(counts) + counts, counts)
            inside = (y[at] >= top[which] - room) & (y[at] <= low[which] + room)
            at, which = at[inside], which[inside]
            if not len(at):
                continue
            mine = owners[at] == whose[which]
            extra = np.where(mine, rooms[at], 0.0)
            if kind is Hull:
                z = np.empty(len(at))
                for i in np.unique(which):
                    its = which == i
                    z[its] = data[i].depth(x[at[its]], y[at[its]], extra[its])
            else:
                z = kind.depth(data[:, which], x[at], y[at], extra)
            hit = z > NOTHING
            at, z, mine = at[hit], z[hit], mine[hit]
            # The nearest of all shapes over the same point comes last and stays.
            rank = np.argsort(z)
            at, z, mine = at[rank], z[rank], mine[rank]
            for target, chosen in ((own, mine), (others, ~mine)):
                nearest = np.full(len(x), NOTHING)
                nearest[at[chosen]] = z[chosen]
                np.maximum(target, nearest, out=target)
        result = np.empty((2, len(x)))
        result[:, order] = own, others
        return result


def dense(lines):
    """Put lines into one array with extra points in long parts.

    Returns the points, the number of the line for each and whether it was there before.
    """
    points = np.array([p for line in lines for p in line], float)
    number = np.repeat(np.arange(len(lines)), [len(line) for line in lines])
    way = np.diff(points, axis=0, append=points[-1:])
    last = np.diff(number, append=-1) != 0  # Nothing between the end of a line and the next one.
    counts = np.ceil(np.hypot(way[:, 0], way[:, 1]) / STEP).astype(int)
    counts = np.where(last, 1, np.maximum(1, counts))
    start = np.repeat(np.arange(len(points)), counts)
    t = (np.arange(len(start)) - np.repeat(np.cumsum(counts) - counts, counts)) / counts[start]
    return points[start] + way[start] * t[:, None], number[start], t == 0


def visible(shapes, contours, lines):
    """Return the visible parts of lines as (points, strong).

    shapes    (piece, solid shape)
    contours  (piece, flat points) of the outlines; their depth is found here
    lines     (piece, points with depth, strong)
    """
    solids = Solids(shapes)
    edge = len(contours)
    pieces = np.array([line[0] for line in [*contours, *lines]])
    strong = [True] * edge + [line[2] for line in lines]
    points, line, corner = dense([p for _, p, _ in lines])
    line += edge
    if contours:
        flat, number, bend = dense([p for _, p in contours])
        points = np.vstack([np.column_stack([flat, np.zeros(len(flat))]), points])
        line = np.concatenate([number, line])
        corner = np.concatenate([bend, corner])
    outer = line < edge
    owners = pieces[line]
    own, others = solids.depths(points, owners, np.where(outer, 0.012, 0.0))
    lost = outer & (own == NOTHING)
    if lost.any() and (outer & ~lost).any():  # Between two shapes: the depth of the neighbours.
        known = np.flatnonzero(outer & ~lost)
        own[lost] = np.interp(np.flatnonzero(lost), known, own[known])
    points[:, 2] = np.where(outer, own, points[:, 2])

    def seen(z, own, others, outer):
        # An outline is never hidden by its own piece.
        return (others <= z + TOUCH) & ((own <= z + OWN) | outer) | (z == NOTHING)

    good = seen(points[:, 2], own, others, outer)
    # Find the exact place where a line goes behind something.
    turns = np.flatnonzero((good[:-1] != good[1:]) & (line[:-1] == line[1:]))
    a, c = np.where(good[turns], turns, turns + 1), np.where(good[turns], turns + 1, turns)
    shown = points[a]
    if len(turns):
        parts = 4
        between = np.concatenate([points[a] + (points[c] - points[a]) * k / parts for k in range(1, parts)])
        which = np.tile(a, parts - 1)
        own, others = solids.depths(between, owners[which])
        clear = seen(between[:, 2], own, others, outer[which]).reshape(parts - 1, -1)
        steps = np.logical_and.accumulate(clear).sum(0)[:, None] / parts
        shown = shown + (points[c] - shown) * steps
    ends = {int(i): p for i, p in zip(turns, shown)}
    result = []
    start = 0
    breaks = np.flatnonzero((good[:-1] != good[1:]) | (line[:-1] != line[1:])) + 1
    for stop in [*breaks.tolist(), len(points)]:
        if good[start]:
            needed = corner[start:stop].copy()  # Points added for the check are of no use now.
            needed[[0, -1]] = True
            run = points[start:stop, :2][needed]
            before, after = ends.get(start - 1), ends.get(stop - 1)
            run = np.vstack(
                [run if before is None else np.vstack([before[None, :2], run])]
                + ([] if after is None else [after[None, :2]])
            )
            checked = stop - start + (before is not None) + (after is not None)
            if checked > 3 or np.ptp(run, axis=0).max() > (
                0.05 if line[start] < edge else 0.015
            ):  # Without loose dots.
                result.append((run.tolist(), strong[line[start]]))
        start = stop
    return result
