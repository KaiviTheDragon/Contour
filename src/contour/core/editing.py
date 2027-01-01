"""Changes to a character: pose, size of single parts and added parts.

Every function takes the settings and returns a new "custom" value for them.
"""

import copy
import math
import re

from .skeleton import (
    ALMOND,
    CIRCLE,
    EAR_FORMS,
    EYE_FORMS,
    HEAD,
    HEIGHTS,
    HUMAN,
    LIMIT,
    MOUTH,
    PERSON,
    REACH,
    ROUND,
    SYMMETRIC,
    TALL,
    cross,
    custom,
    dot,
    eye_base,
    eye_look,
    head_key,
    is_eye,
    on_ball,
    presets,
    skull,
    solve,
    top_look,
    turn,
    unit,
)

# Added parts grow in pairs from these joints when symmetry is on.
PAIRED = ("head", "chest", "root")
# The pose of arms and legs is never mirrored, or walking would be impossible.
FREE = ("shoulder", "elbow", "wrist", "hand", "hip", "knee", "ankle", "foot", "toe")


def twin(name):
    """Return the same part on the other side, or None."""
    match = re.fullmatch(r"(.*)([LR])(\d?)", name)  # Toes have a number after the side.
    if match:
        stem, side, number = match.groups()
        return stem + ("R" if side == "L" else "L") + number
    return None


def is_extra(f, name):
    return any(name == e["name"] for key in f["custom"] for e in custom(f, key)[2])


def entry(changes, key, part):
    return changes.setdefault(key, {}).setdefault(part, [] if part == "extra" else {})


def aim(f, name, direction):
    """Point a bone along a direction in its own axes; attached parts turn too."""
    s = solve(f)
    changes = copy.deepcopy(f["custom"])
    if name not in s.bones:
        return changes
    old, new = s.local[name], unit(direction)
    axis = cross(old, new)
    if dot(axis, axis) < 1e-12:  # Same or exactly opposite direction.
        axis = cross(old, (1, 0, 0) if abs(old[0]) < 0.9 else (0, 1, 0))
    axis, angle = unit(axis), math.acos(max(-1, min(1, dot(old, new))))
    pose = entry(changes, s.bones[name].key, "pose")
    for bone in s.below(name):
        pose[bone] = [round(v, 4) for v in unit(turn(s.local[bone], axis, angle))]
    return changes


def own_axes(s, name, v):
    """Turn a direction of the model into the axes of a bone."""
    return tuple(dot(axis, v) for axis in s.axes) if s.bones[name].in_head else v


def place(f, name, direction, length, mirror):
    """Aim a bone (own axes) and set its length in percent, on both sides if asked."""
    names = [(name, 1)]
    other = twin(name)
    if mirror and other and not name.startswith(FREE):
        names.append((other, -1))
    g = dict(f)
    for bone, side in names:
        g["custom"] = aim(g, bone, (direction[0] * side, direction[1], direction[2]))
    if length is not None:
        g["custom"] = resize(g, name, length=length, mirror=mirror)
    return g["custom"]


def shape(f, name, shift, mirror=False):
    """Move a point of the surface away from its usual place."""
    form = solve(f).forms[name]
    changes = copy.deepcopy(f["custom"])
    most = REACH["head" if form.key[0] == "h" else "body"]
    x, y, z = shift
    if name[:-1] in SYMMETRIC:
        mirror, z = True, 0
    if name[:-1] in EYE_FORMS:  # They stay on the skull.
        z = 0
    if name in ("noseTop", "under") or name[:-1] == "lipMid":  # Only up and down.
        x = z = 0
    k = min(1, most / max(math.sqrt(dot(shift, shift)), 1e-9))
    names = [(name, k)] if twin(name) else [(name, 0)]  # The middle stays in the middle.
    if mirror and twin(name):
        names.append((twin(name), -k))
    for part, side in names:
        entry(changes, form.key, "shift")[part] = [round(v, 4) for v in (x * side, y * k, z * k)]
    return changes


def resize(f, name, length=None, thickness=None, mirror=False):
    """Set length and thickness of one part in percent."""
    s = solve(f)
    changes = copy.deepcopy(f["custom"])
    names = [name] + ([twin(name)] if mirror and twin(name) else [])
    for part in names:
        if part in s.bones:
            key = s.bones[part].key
        elif part in s.forms:
            key = s.forms[part].key
        elif part == "root":
            key = str(f["body"])
        else:
            continue
        old = s.sizes.get(part, (100, 100))
        new = [
            round(max(LIMIT[0], min(LIMIT[1], value if value is not None else before)), 1)
            for value, before in zip((length, thickness), old)
        ]
        entry(changes, key, "size")[part] = new
    return changes


def add(f, parent, mirror=False):
    """Grow a new part from a joint. Returns changes and the name of the part."""
    s = solve(f)
    if parent == "gaze" or parent not in s.joints:
        return f["custom"], None
    form = s.forms.get(parent)
    owner = form or s.bones.get(parent)
    on_head = parent == "head" or owner is not None and owner.key[0] == "h"
    key = head_key(f) if on_head else str(f["body"])
    changes = copy.deepcopy(f["custom"])
    used = {int(e["name"].strip("xLR")) for k in changes for e in custom(f, k)[2]}
    number = next((n for n in range(1000) if n not in used), None)
    if number is None:
        return f["custom"], None
    unit_size = s.scale if on_head else 1
    parts = entry(changes, key, "extra")
    known = {e["name"]: e for e in parts}
    if form:  # A beard, a crest or a spike grows straight out of the surface.
        way = form.world(form.out)
        if on_head:  # Back into the axes of the head.
            way = tuple(dot(axis, way) for axis in s.axes)
        step, radius = (0.5, 0.1) if on_head else (0.16, 0.035)
    elif parent in s.bones and parent not in PAIRED:
        # Continue the part: a little shorter and thinner.
        way = s.local[parent]
        step = max(0.6 * s.length(parent), 0.08) / unit_size
        radius = (
            0.7 * known[parent]["r"] * s.thick(parent) if parent in known else (0.09 if on_head else 0.035)
        )
    else:
        way, step, radius = unit((0, 1, -0.2)), 1.5 if on_head else 0.35, 0.14 if on_head else 0.05
    sides = [("", parent, way)]
    if twin(parent):
        side = re.fullmatch(r".*([LR])\d?", parent)[1]  # "earRimLowL" is on the left.
        sides = [(side, parent, way)]
        if mirror and twin(parent) in s.joints:
            sides.append((twin(side), twin(parent), (-way[0], way[1], way[2])))
    elif mirror and parent in PAIRED:
        way = unit((0.55, 0.8, -0.2))
        sides = [("R", parent, way), ("L", parent, (-way[0], way[1], way[2]))]
    for side, joint, direction in sides:
        parts.append(
            {
                "name": f"x{number}{side}",
                "parent": joint,
                "v": [round(v * step, 4) for v in direction],
                "r": round(max(radius, 0.01), 4),
            }
        )
    return changes, f"x{number}{sides[0][0]}"


def remove(f, name, mirror=False):
    """Delete an added part with everything that grows from it."""
    changes = copy.deepcopy(f["custom"])
    gone = {name} | ({twin(name)} if mirror and twin(name) else set())
    for key, found in changes.items():
        extra = found.get("extra", [])
        for e in extra:  # Parents always come first.
            if e["parent"] in gone:
                gone.add(e["name"])
        found["extra"] = [e for e in extra if e["name"] not in gone]
        for part in ("pose", "size"):
            found[part] = {k: v for k, v in found.get(part, {}).items() if k not in gone}
    return tidy(changes)


def reset(f, name, mirror=False):
    """Give one part its usual size and direction."""
    changes = copy.deepcopy(f["custom"])
    for found in changes.values():
        for part in ("pose", "size", "shift"):
            for bone in (name, twin(name) if mirror else None):
                found.get(part, {}).pop(bone, None)
    if is_eye(name):
        changes.get(head_key(f), {}).pop("eye", None)
    if name == "gaze":
        changes.get(str(f["body"]), {}).pop("lean", None)
    return tidy(changes)


def tidy(changes):
    """Drop empty entries, so that untouched characters stay untouched."""
    changes = {key: {k: v for k, v in found.items() if v} for key, found in changes.items()}
    return {key: found for key, found in changes.items() if found}


def preset(f, name):
    """Apply a ready pose to the body, None or an unknown name means standing."""
    key = str(f["body"])
    changes = copy.deepcopy(f["custom"])
    for part in ("pose", "lean"):
        changes.get(key, {}).pop(part, None)
    g = dict(f, custom=tidy(changes))
    for bone, *directions in presets(f["body"]).get(name, []):
        g["custom"] = aim(g, bone, directions[0 if f["body"] == HUMAN else -1])
    return g["custom"]


def lean(f, angle):
    """Lean the head of the body to a shoulder."""
    changes = copy.deepcopy(f["custom"])
    changes.setdefault(str(f["body"]), {})["lean"] = angle
    return tidy(changes)


def top(f, **look):
    """Choose the kinds of ears and horns."""
    changes = copy.deepcopy(f["custom"])
    found = entry(changes, head_key(f), "top")
    found.update(look)
    usual = top_look(dict(f, custom={}))
    for name, value in usual.items():
        if found.get(name) == value:
            del found[name]
    if "ears" in look:  # Changes of the edges belong to the old shape.
        for name in [n for n in changes[head_key(f)].get("shift", {}) if n[:-1] in EAR_FORMS]:
            del changes[head_key(f)]["shift"][name]
    return tidy(changes)


def eye(f, **look):
    """Change shape, pupil, tilt or iris of both eyes."""
    changes = copy.deepcopy(f["custom"])
    entry(changes, head_key(f), "eye").update(look)
    if "place" in look:  # Both eyes go to their new usual place.
        for name in ("eyeL", "eyeR"):
            changes[head_key(f)].get("pose", {}).pop(name, None)
        changes = tidy(changes)
    return changes


def mouth(f, **look):
    """Change the shape of the muzzle, open the mouth, set its height, jaw or teeth."""
    changes = copy.deepcopy(f["custom"])
    found = entry(changes, head_key(f), "mouth")
    found.update(look)
    for name, value in MOUTH.items():
        if found.get(name) == value:
            del found[name]
    return tidy(changes)


# Ready looks. eye: angles to the side and up, half width and half height in head radii.
# size: length and thickness of parts in percent. Everything can be changed afterwards.
STYLES = {
    "Обычный": {},
    # Animal: small eyes without white, longer muzzle.
    "Дикий зверь": dict(eye=(None, None, 0.15, 0.07), shape=ALMOND, iris=100, muzzle=115, head=95),
    # Cartoon: round eyes close together with much white, big hands and feet.
    "Мультяшный": dict(
        eye=(25, 18, 0.27, 0.33), shape=ROUND, pupil=CIRCLE, tilt=0, iris=45, muzzle=95, head=130, paws=145
    ),
    # Japanese kemono: big low eyes with a large iris, short muzzle, lower body, big paws.
    "Кемоно": dict(
        eye=(37, 2, 0.29, 0.38),
        shape=TALL,
        tilt=6,
        iris=90,
        muzzle=45,
        snout=72,
        chin=75,
        head=150,
        neck=80,
        legs=82,
        arms=88,
        chest=88,
        paws=145,
    ),
    "Аниме": dict(
        eye=(32, -5, 0.26, 0.27),
        shape=TALL,
        tilt=5,
        iris=75,
        muzzle=60,
        snout=75,
        chin=85,
        head=112,
        neck=95,
    ),
    # Two and a half heads high: the head is a third to a half of the figure.
    "Чиби": dict(
        eye=(38, -8, 0.32, 0.41),
        shape=TALL,
        tilt=0,
        iris=95,
        muzzle=32,
        snout=55,
        chin=60,
        head=245,
        neck=60,
        legs=38,
        arms=55,
        chest=66,
        paws=125,
    ),
}
LEGS, ARMS, PAWS = ("knee", "ankle"), ("elbow", "wrist"), ("hand", "foot")


def style(f, name):
    """Return settings for a ready look. Pose, added parts and other sizes stay."""
    look = STYLES[name]
    front = eye_look(f)["place"]
    g = dict(f, custom=reset(f, "eyeR", mirror=True))
    if front:
        g["custom"] = eye(g, place=front)
    if f["kind"] != HEAD:
        body = g["custom"].setdefault(str(f["body"]), {}).setdefault("size", {})
        sizes = {"head": (100, look.get("head", 100)), "chest": (look.get("chest", 100), 100)}
        for side in "LR":
            for group, bones in (("legs", LEGS), ("arms", ARMS)):
                sizes.update({bone + side: (look.get(group, 100), 100) for bone in bones})
            sizes.update({bone + side: (100, look.get("paws", 100)) for bone in PAWS})
        for bone, size in sizes.items():
            body.pop(bone, None)
            if size != (100, 100):
                body[bone] = list(size)
        g["custom"] = tidy(g["custom"])
    g.update({k: look.get(k, 100) for k in ("muzzle", "ears", "horns", "neck")})
    if f["head"] == PERSON:
        g["muzzle"] = look.get("chin", 100)
    else:
        g["custom"] = reset(g, "muzzle")
        if "snout" in look:
            g["custom"] = resize(g, "muzzle", thickness=look["snout"])
    if "eye" in look:
        angle, up, width, height = look["eye"]
        if f["head"] == PERSON and up is not None:
            up = min(up, -6)  # Below the brow line.
        base = eye_base(f)
        if angle is not None:
            place_at = unit(on_ball(angle, up, skull(f)))
            g["custom"] = place(g, "eyeR", place_at, None, True)
        kind = look["shape"]
        height /= HEIGHTS[kind]
        g["custom"] = resize(g, "eyeR", height / base[3] * 100, width / base[2] * 100, True)
        g["custom"] = eye(g, **{k: look[k] for k in ("shape", "pupil", "tilt", "iris") if k in look})
    return {k: g[k] for k in ("custom", "muzzle", "ears", "horns", "neck")}


def character(f):
    """Return what makes this character, to keep it under a name."""
    keys = (head_key(f),) if f["kind"] == HEAD else (head_key(f), str(f["body"]))
    look = {k: f[k] for k in ("kind", "head", "body", "muzzle", "ears", "horns", "neck", "tail", "wings")}
    look["custom"] = copy.deepcopy({k: f["custom"][k] for k in keys if k in f["custom"]})
    return look


def recall(f, look):
    """Return settings for a kept character. Other bodies keep their changes."""
    keys = {f"h{look['head']}"} | (set() if look["kind"] == HEAD else {str(look["body"])})
    changes = {k: v for k, v in f["custom"].items() if k not in keys}
    return {**look, "custom": copy.deepcopy({**changes, **look["custom"]})}
