"""Finding the turn, size and shape of a head from places marked on a drawing.

The marks are where the user sees the eyes, the nose, the mouth and the ears. First the
whole head is turned, moved and slightly reshaped so that it comes as close to all marks
as a plausible head can. Then single points are pulled exactly to their marks.
"""

import copy
import math

import numpy as np

from . import editing, posing
from .figures import Rotation, view
from .skeleton import head_key, on_ball, skull, solve, unit

# What to ask for, and how much every mark says about the turn of the head.
MARKS = {
    "eyeL": 1,
    "eyeR": 1,
    "nose": 1,
    "lipL": 0.4,
    "lipR": 0.4,
    "chin": 0.5,
    "bridge": 0.4,
    "earL": 0.12,
    "earRimRootL": 0.35,
    "earEdgeRootL": 0.25,
    "earEdgeL": 0.05,
    "earR": 0.12,
    "earRimRootR": 0.35,
    "earEdgeRootR": 0.25,
    "earEdgeR": 0.05,
}
ENOUGH = 3
DEEP = 0.25  # How far the middle of the face may go forward or back: the drawing does not show it.
# Muzzle length, height of the nose, opening of the mouth, place of the eyes:
# the usual change, the limits and the step for derivatives.
SHAPE = (
    (0.3, -0.75, 0.75, 0.1),
    (0.12, -0.4, 0.4, 0.05),
    (0.35, 0, 1, 0.1),
    (8, -25, 25, 2),
    (7, -20, 20, 2),
)
TURN = ((60, 100), (18, 60), (45, 180))  # Yaw, pitch and roll: the usual size and the limit.
ERROR = 0.03  # Of the distance between the marks: nobody marks or draws exactly.


def plain(f):
    """Forget the pose and the shape of the head, keep its eyes, ears, horns and added parts."""
    changes = copy.deepcopy(f["custom"])
    for part in ("pose", "shift", "size"):
        changes.get(head_key(f), {}).pop(part, None)
    f = dict(f, muzzle=100, custom=editing.tidy(changes))
    return dict(f, custom=editing.mouth(f, open=0))


def shaped(f, shape):
    """Apply the common changes of both sides to a plain head."""
    longer, nose, mouth, side, up = shape
    g = dict(f, muzzle=round(100 * (1 + longer)))
    if abs(nose) > 0.005:
        g["custom"] = editing.shape(g, "nose", (0, nose, 0))
    if mouth > 0.03:
        g["custom"] = editing.mouth(g, open=round(100 * mouth))
    if abs(side) > 0.2 or abs(up) > 0.2:
        ball = skull(g)
        x, y, z = (v / r for v, r in zip(solve(g).in_head("eyeR"), ball))
        angle = math.degrees(math.atan2(x, z)) + side
        high = math.degrees(math.asin(max(-1, min(1, y / math.hypot(x, y, z))))) + up
        way = unit(on_ball(max(8, min(85, angle)), high, ball))
        g["custom"] = editing.place(g, "eyeR", way, None, True)
    return g


def places(f, names):
    joints = solve(f).joints
    return np.array([joints[name] for name in names], float)


def flat(turn, points):
    """Look at the points: x to the right, y down."""
    seen = np.array([Rotation(*turn)(p) for p in points])
    return seen[:, :2] * (1, -1)


def similar(points, marks, weights):
    """Return the roll, size and place that lay flat points over the marks best."""
    w = weights / weights.sum()
    a, b = (w[:, None] * points).sum(0), (w[:, None] * marks).sum(0)
    p, q = (points - a) @ (1, 1j), (marks - b) @ (1, 1j)
    k = (w * np.conj(p) * q).sum() / max((w * abs(p) ** 2).sum(), 1e-9)
    size = max(abs(k), 1e-6)
    turned = k * (a @ (1, 1j))
    return math.degrees(np.angle(k)), size, b - (turned.real, turned.imag)


def solve_turn(f, marks):
    """Return the cost and x, y, logarithm of the size, yaw, pitch, roll and shape."""
    names = list(marks)
    target = np.array([marks[n] for n in names], float)
    weights = np.array([MARKS[n] for n in names], float)
    spread = max(np.ptp(target, axis=0).max(), 1e-6)
    noise = np.array([s for s, *_ in SHAPE])
    low = np.array([-1e9, -1e9, -50, *(-m for _, m in TURN), *(v[1] for v in SHAPE)])
    high = np.array([1e9, 1e9, 50, *(m for _, m in TURN), *(v[2] for v in SHAPE)])
    zero = np.zeros(len(SHAPE))

    def tangent(shape):
        """Return the points of a head and how they move with its shape."""
        start = places(shaped(f, shape), names)
        ways = []
        for i, (*_, step) in enumerate(SHAPE):
            if shape[i] + step > SHAPE[i][2]:
                step = -step
            ways.append((places(shaped(f, shape + step * np.eye(len(SHAPE))[i]), names) - start) / step)
        return shape, start, np.array(ways)

    def misses(q, head):
        around, start, ways = head
        points = start + np.tensordot(q[6:] - around, ways, 1)
        seen = flat(q[3:6], points) * math.exp(q[2]) + q[:2]
        off = (seen - target) / spread / ERROR * weights[:, None]
        usual = [v / s for v, (s, _) in zip(q[3:6], TURN)]
        return np.concatenate([off.ravel(), usual, q[6:] / noise])

    def improve(q, head, rounds):
        step = np.array([spread * 1e-3] * 2 + [1e-3] + [0.1] * 3 + [1e-3] * 3 + [0.05] * 2)
        soft, now = 1e-2, misses(q, head)
        for _ in range(rounds):
            slope = np.array([(misses(q + d, head) - now) / d.sum() for d in np.diag(step)]).T
            whole = slope.T @ slope
            better = False
            for _ in range(5):
                way = np.linalg.solve(whole + soft * np.diag(np.diag(whole) + 1e-9), -slope.T @ now)
                new = np.clip(q + way, low, high)
                found = misses(new, head)
                if found @ found < now @ now:
                    better = found @ found < (now @ now) * 0.999
                    q, now, soft = new, found, soft * 0.3
                    break
                soft *= 6
            if not better:
                break
        return q, float(now @ now)

    usual = tangent(zero)
    starts = []
    for yaw in range(-80, 81, 20):
        for pitch in (-35, -12, 12, 35):
            roll, size, (x, y) = similar(flat((yaw, pitch, 0), usual[1]), target, weights)
            q = np.array([x, y, math.log(size), yaw, pitch, roll, *zero])
            cost = misses(q, usual)
            starts.append((float(cost @ cost), tuple(q)))
    results = [improve(np.array(q), usual, 12) for _, q in sorted(starts)[:6]]
    best = min(results, key=lambda r: r[1])[0]
    for _ in range(2):  # The shape has changed: measure the head again.
        best, cost = improve(best, tangent(best[6:]), 8)
    return cost, best


def flipped(marks):
    """Exchange the sides of marks without a pair: one eye may be either of the two."""
    return {
        editing.twin(n) if editing.twin(n) and editing.twin(n) not in marks else n: p
        for n, p in marks.items()
    }


def pull(f, marks, center, size):
    """Bring single points exactly to their marks."""
    marks = {n: tuple((v - c) / size for v, c in zip(p, center)) for n, p in marks.items()}
    aims = dict(marks)
    for side in "LR":  # An ear first moves as a whole.
        ends = [marks.get(n + side) for n in ("earRimRoot", "earEdgeRoot")]
        if all(ends):
            aims["earBase" + side] = tuple(sum(v) / 2 for v in zip(*ends))
    order = ("eyeL", "eyeR", "nose", "bridge", "chin", "lipL", "lipR")
    order += tuple(
        n + side for side in "LR" for n in ("earBase", "ear", "earRimRoot", "earEdgeRoot", "earEdge")
    )

    def far(f, name):
        x, y, _ = view(f)(solve(f).joints[name])
        return math.dist((x, -y), aims[name])

    for name in order:
        if name not in aims:
            continue
        for _ in range(3):
            before = far(f, name)
            if before < 0.01:
                break
            g = dict(f, custom=posing.drag(f, view(f), name, aims[name], stretch=name[:-1] == "ear"))
            if name in ("nose", "bridge", "chin"):
                _, y, z = g["custom"][head_key(g)]["shift"][name]
                g["custom"] = editing.shape(g, name, (0, y, max(-DEEP, min(DEEP, z))))
            if far(g, name) > before - 0.002:
                break
            f = g
    return f


def fit(f, marks):
    """Lay a head over marks: {part: (x, y)}, y down.

    Returns the settings of the model, its center and its radius in the units of the marks,
    or None if there are too few marks.
    """
    marks = {n: p for n, p in marks.items() if n in MARKS}
    head = plain(f)
    known = solve(head).joints
    marks = {n: p for n, p in marks.items() if n in known}
    if len(marks) < ENOUGH or np.ptp(np.array(list(marks.values())), axis=0).max() < 1e-6:
        return None
    ways = [marks]
    if flipped(marks) != marks:
        ways.append(flipped(marks))
    found = [(*solve_turn(head, way), way) for way in ways]
    _, q, marks = min(found, key=lambda r: r[0])
    x, y, size, yaw, pitch, roll, *shape = (float(v) for v in q)
    size = math.exp(size)
    turn = {"yaw": round(yaw, 1), "pitch": round(pitch, 1), "roll": round((roll + 180) % 360 - 180, 1)}
    head = pull(dict(shaped(head, shape), **turn), marks, (x, y), size)
    return {k: head[k] for k in ("muzzle", "custom", "yaw", "pitch", "roll")}, (x, y), size
