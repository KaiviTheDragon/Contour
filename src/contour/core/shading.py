"""Filled models: the nearest shape is found for every pixel and lit like clay.

The same shapes hide the lines, so the filling and the lines always agree.
"""

import numpy as np

from .hidden import NOTHING, Hull, Solids

# Light comes from the upper left, over the viewer's shoulder. The screen has y down.
LIGHT = np.array((-0.45, -0.62, 0.64))
CLAY = np.array((176, 196, 205), float)
# Neighbouring parts differ a little, so that a hand can be told from the chest behind it.
TINTS = np.array(((0, 0, 0), (10, 2, -12), (-12, 2, 8), (2, -8, 6), (-4, 8, -8), (8, -4, 2)), float)
SOFT, TONES = range(2)


def surface(shapes, left, top, step, wide, high):
    """Return the depth and the number of the part for every pixel of a picture."""
    depth = np.full(wide * high, NOTHING)
    part = np.zeros(wide * high, int)
    for kind, owners, (x0, y0, x1, y1), data in Solids(shapes).groups:
        a = np.clip(np.ceil((x0 - left) / step).astype(int), 0, wide)
        b = np.clip(np.floor((x1 - left) / step).astype(int) + 1, 0, wide)
        c = np.clip(np.ceil((y0 - top) / step).astype(int), 0, high)
        d = np.clip(np.floor((y1 - top) / step).astype(int) + 1, 0, high)
        width, height = np.maximum(b - a, 0), np.maximum(d - c, 0)
        counts = width * height
        # Large groups are cut: arrays that fit into the cache of the processor are faster.
        start = 0
        while start < len(counts):
            stop = start + max(1, int(np.searchsorted(np.cumsum(counts[start:]), 60000)))
            size = counts[start:stop]
            which = np.repeat(np.arange(start, min(stop, len(counts))), size)
            start = stop
            if not len(which):
                continue
            number = np.arange(len(which)) - np.repeat(np.cumsum(size) - size, size)
            column, line = a[which] + number % width[which], c[which] + number // width[which]
            x, y = left + column * step, top + line * step
            if kind is Hull:
                z = np.empty(len(which))
                for i in np.unique(which):
                    its = which == i
                    z[its] = data[i].depth(x[its], y[its], 0.0)
            else:
                z = kind.depth(data[:, which], x, y, 0.0)
            at = line * wide + column
            hit = z > depth[at]
            at, z, which = at[hit], z[hit], which[hit]
            rank = np.argsort(z)  # The nearest comes last and stays.
            at, z, which = at[rank], z[rank], which[rank]
            depth[at] = z
            part[at] = owners[which]
    return depth.reshape(high, wide), part.reshape(high, wide)


def slopes(depth, step):
    """Return how fast the depth changes along both axes, without jumps between shapes."""
    found = []
    for axis in (1, 0):
        way = np.diff(depth, axis=axis) / step
        edge = np.full_like(np.take(way, [0], axis), np.inf)
        before, after = np.concatenate([edge, way], axis), np.concatenate([way, edge], axis)
        slope = np.where(np.abs(before) < np.abs(after), before, after)
        found.append(np.where(np.abs(slope) < 50, slope, 0))
    return found


def calm(light, part, there):
    """Even out the light between neighbours of one part: shapes leave thin seams where they join."""
    total, count = light.copy(), np.ones_like(light)
    whose = np.where(there, part, -1)
    for axis in (0, 1):
        for way in (-1, 1):
            same = np.roll(whose, way, axis) == whose
            total += np.where(same, np.roll(light, way, axis), 0)
            count += same
    return total / count


def fill(shapes, left, top, step, wide, high, look=SOFT):
    """Return a picture (height, width, 4), colours multiplied by alpha as Qt likes them."""
    depth, part = surface(shapes, left, top, step, wide, high)
    there = depth > NOTHING
    image = np.zeros((high, wide, 4), np.uint8)
    if not there.any():
        return image
    dx, dy = slopes(depth, step)
    size = np.sqrt(dx * dx + dy * dy + 1)
    light = (-dx * LIGHT[0] - dy * LIGHT[1] + LIGHT[2]) / size / np.linalg.norm(LIGHT)
    for _ in range(3 if look == TONES else 1):
        light = calm(light, part, there)
    low, near = depth[there].min(), depth.max()
    far = np.where(there, (near - depth) / max(near - low, 0.3), 0)
    if look == TONES:  # Light, half-tone and shadow with hard borders, as in animation.
        bright, half = (np.clip((light - edge) * 25 + 0.5, 0, 1) for edge in (0.62, 0.2))
        tone = 0.5 + 0.3 * half + 0.28 * bright
    else:
        tone = 0.42 + 0.62 * np.clip(light * 0.5 + 0.5, 0, 1) ** 1.6 + 0.12 * np.clip(light, 0, 1) ** 12
    # What is far is darker and bluer, like hills in the distance.
    color = (CLAY + TINTS[part % len(TINTS)]) * (tone * (1 - 0.42 * far))[..., None]
    color += np.array((-8, 0, 14)) * far[..., None]
    image[..., :3] = np.clip(color, 0, 255)[..., ::-1]
    image[..., 3] = 255
    image[~there] = 0
    return image
