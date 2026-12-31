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
        return (x - wide, y - high), (x + wide, y + high)

    def depth(self, x, y, room):
        xx, xy, xz, yy, yz, zz, size = self.form()
        x, y = x - self.center[0], y - self.center[1]
        b = (xz * x + yz * y) / zz
        inside = b * b - (x * (xx * x + 2 * xy * y) + yy * y * y - 1) / zz
        z = self.center[2] - b + np.sqrt(np.maximum(inside, 0))
        return np.where(inside * zz >= -4 * room / size, z, NOTHING)

    @lru_cache(256)
    def form(self):
        """Return the quadratic form that equals 1 on the surface, and the longest axis."""
        m = np.array(self.axes)
        q = np.linalg.inv(m.T @ m)
        found = q[0, 0], q[0, 1], q[0, 2], q[1, 1], q[1, 2], q[2, 2], np.sqrt((m * m).sum(1).max())
        return tuple(float(v) for v in found)


class Cone(NamedTuple):
    """Side of a limb between two balls."""

    a: tuple
    ra: float
    c: tuple
    rc: float

    def box(self):
        (ax, ay, _), (cx, cy, _), ra, rc = self.a, self.c, self.ra, self.rc
        return (min(ax - ra, cx - rc), min(ay - ra, cy - rc)), (max(ax + ra, cx + rc), max(ay + ra, cy + rc))

    def depth(self, x, y, room):
        (ax, ay, az), (cx, cy, cz) = self.a, self.c
        dx, dy = cx - ax, cy - ay
        length = max(math.hypot(dx, dy), 1e-9)
        t = ((x - ax) * dx + (y - ay) * dy) / length**2
        off = ((x - ax) * dy - (y - ay) * dx) / length
        r = self.ra + (self.rc - self.ra) * np.clip(t, 0, 1)
        slope = min(4, math.hypot(1, (cz - az) / length))
        z = az + (cz - az) * t + np.sqrt(np.maximum(r * r - off * off, 0)) * slope
        return np.where(
            (t >= -room / length) & (t <= 1 + room / length) & (np.abs(off) <= r + room), z, NOTHING
        )


class Slab(NamedTuple):
    """Body between two ovals across one axis: (place along the axis, half sizes, height)."""

    origin: tuple
    rows: tuple  # From its own axes to the screen.
    a: tuple
    c: tuple
    points: list

    def box(self):
        x, y, _ = zip(*self.points)
        return (min(x), min(y)), (max(x), max(y))

    def depth(self, x, y, room):
        back = np.linalg.inv(np.array(self.rows))
        p = back @ np.stack([x - self.origin[0], y - self.origin[1], np.zeros_like(x)])
        n = back[:, 2]
        (z0, w0, h0, y0), (z1, w1, h1, y1) = self.a, self.c
        k = 1 / max(z1 - z0, 1e-6)
        ratio = (w0 + w1) / (h0 + h1)
        grow, lift = (w1 - w0) * k, (y1 - y0) * k
        # Width and height of the oval change evenly along the axis.
        w = w0 + room + grow * (p[2] - z0)
        v = (p[1] - y0 - lift * (p[2] - z0)) * ratio
        dw, dv = grow * n[2], (n[1] - lift * n[2]) * ratio
        a = n[0] ** 2 + dv * dv - dw * dw
        b = p[0] * n[0] + v * dv - w * dw
        c = p[0] ** 2 + v * v - w * w
        best = np.full_like(x, NOTHING)
        if abs(a) > 1e-9:
            inside = b * b - a * c
            root = np.sqrt(np.maximum(inside, 0))
            for sign in (-1, 1):
                s = (-b + sign * root) / a
                z = p[2] + s * n[2]
                good = (inside >= 0) & (z >= z0 - 1e-6 - room) & (z <= z1 + 1e-6 + room) & (w + dw * s >= 0)
                best = np.where(good, np.maximum(best, s), best)
        if abs(n[2]) > 1e-6:  # Flat ends.
            for z, wide, high, middle in (self.a, self.c):
                s = (z - p[2]) / n[2]
                u, v = (p[0] + s * n[0]) / (wide + room), (p[1] + s * n[1] - middle) / (high + room)
                best = np.where(u * u + v * v <= 1, np.maximum(best, s), best)
        return best + np.where(best > NOTHING, self.origin[2], 0)


class Hull(NamedTuple):
    """Convex shape around a few points."""

    points: list

    box = Slab.box

    def depth(self, x, y, room):
        p = np.array(self.points)
        i, j, k = np.array([(i, j, k) for i in range(len(p)) for j in range(i) for k in range(j)]).T
        n = np.cross(p[j] - p[i], p[k] - p[i])
        size = np.linalg.norm(n, axis=1)
        good = size > 1e-9
        n, start = n[good] / size[good, None], p[i][good]
        far = n @ p.T - (n * start).sum(1)[:, None]
        n = np.where((far.max(1) > 1e-6)[:, None], -n, n)
        side = np.minimum(far.max(1), -far.min(1)) <= 1e-6  # All points on one side: a face.
        n, start = n[side], start[side]
        d = (n * start).sum(1)[:, None] + room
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
        self.shapes = [(owner, shape, *shape.box()) for owner, shape in shapes]

    def depths(self, points, owners, rooms=None):
        """Return the nearest depth of the own piece and of all others.

        rooms widen the own piece, so that points of its outline are found on it.
        """
        order = np.argsort(points[:, 0])
        x, y, owners = points[order, 0], points[order, 1], owners[order]
        rooms = np.zeros(len(x)) if rooms is None else rooms[order]
        room = rooms.max(initial=0)
        own, others = np.full(len(x), NOTHING), np.full(len(x), NOTHING)
        starts = np.searchsorted(x, [low[0] - room for _, _, low, _ in self.shapes])
        ends = np.searchsorted(x, [high[0] + room for _, _, _, high in self.shapes])
        for (owner, shape, low, high), i, j in zip(self.shapes, starts.tolist(), ends.tolist()):
            found = np.flatnonzero((y[i:j] >= low[1] - room) & (y[i:j] <= high[1] + room))
            if not len(found):
                continue
            found += i
            mine = owners[found] == owner
            z = shape.depth(x[found], y[found], np.where(mine, rooms[found], 0.0))
            own[found] = np.maximum(own[found], np.where(mine, z, NOTHING))
            others[found] = np.maximum(others[found], np.where(mine, NOTHING, z))
        result = np.empty((2, len(x)))
        result[:, order] = own, others
        return result


def dense(lines):
    """Put lines into one array with extra points in long parts, and number them."""
    points = np.array([p for line in lines for p in line], float)
    number = np.repeat(np.arange(len(lines)), [len(line) for line in lines])
    way = np.diff(points, axis=0, append=points[-1:])
    last = np.diff(number, append=-1) != 0  # Nothing between the end of a line and the next one.
    counts = np.ceil(np.hypot(way[:, 0], way[:, 1]) / STEP).astype(int)
    counts = np.where(last, 1, np.maximum(1, counts))
    start = np.repeat(np.arange(len(points)), counts)
    t = (np.arange(len(start)) - np.repeat(np.cumsum(counts) - counts, counts)) / counts[start]
    return points[start] + way[start] * t[:, None], number[start]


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
    points, line = dense([p for _, p, _ in lines])
    line += edge
    if contours:
        flat, number = dense([p for _, p in contours])
        points = np.vstack([np.column_stack([flat, np.zeros(len(flat))]), points])
        line = np.concatenate([number, line])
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
            run = points[start:stop, :2]
            before, after = ends.get(start - 1), ends.get(stop - 1)
            run = np.vstack(
                [run if before is None else np.vstack([before[None, :2], run])]
                + ([] if after is None else [after[None, :2]])
            )
            if len(run) > 3 or np.ptp(run, axis=0).max() > (
                0.05 if line[start] < edge else 0.015
            ):  # Without loose dots.
                result.append((run.tolist(), strong[line[start]]))
        start = stop
    return result
