"""Bone chains for the long parts of a hair, so they swing (docs/formats/hair.md, Swinging).

Hair below the head's joint (the base of the skull) hangs: on the neck, shoulders or back. It is
split by where it hangs around the head (behind, behind to one side, at one side), and each part
with enough hair gets a chain of bones down its middle: Hair_<where>_a, _b, ... from the head down,
the last at the tip, carrying nothing.
Each vertex is weighted along the chain by its height, shared with the chain next to it by angle so
that neighbouring parts do not tear apart, and blended into the head's weights where the hair
starts to hang. Short hair gets no chain.

Used by tools/importers/hair.py on import, and on its own to add chains to hair imported before:

  python hair_swing.py <group>/hair/<name>/mesh.glb ...
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from character import load_cooked, load_extras, load_morphs, write_glb  # noqa: E402

PLACES = {"back": 180, "back_left": 125, "back_right": -125, "left": 75, "right": -75}   # degrees, 0 is the face, + left
HANGS = 0.02             # metres below the head's joint where hair starts to hang
LONG = 0.04              # hair that hangs less than this keeps no chain: a bob's tips swing
SHARE = 0.04             # of the hanging hair: a place with less gets no chain of its own
BONE = 0.09              # metres: about the length of one bone of a chain
MOST = 4                 # bones in one chain
LETTERS = "abcde"        # bone names end in letters: numbers at the end of a name are taken off on loading
SPREAD = 35.0            # degrees: how far a chain's pull reaches round the head, sideways
EASE = 0.5               # of a bone's length: hair eases from the head into the chain over this


def angles(verts, head):
    d = verts - head
    return np.degrees(np.arctan2(d[:, 0], d[:, 2]))


def gap(a, b):
    return np.abs((a - b + 180) % 360 - 180)


def chains(c):
    """[(place, [bone points from the top down])] for the hair in C, on the group's skeleton."""
    head = c.pos("Head")
    top = head[1] - HANGS
    hang = c.verts[:, 1] < top
    if hang.sum() == 0 or top - c.verts[hang, 1].min() < LONG:
        return []
    a = angles(c.verts, head)
    names, centres = list(PLACES), np.array(list(PLACES.values()), float)
    nearest = np.argmin(gap(a[hang, None], centres[None]), 1)
    out = []
    for k, place in enumerate(names):
        mine = c.verts[hang][nearest == k]
        if len(mine) < SHARE * hang.sum() or top - mine[:, 1].min() < LONG:
            continue
        length = top - mine[:, 1].min()
        n = int(np.clip(round(length / BONE), 1, MOST))
        levels = top - length * np.arange(n + 1) / n
        points = []
        for y in levels:
            near = mine[np.abs(mine[:, 1] - y) < length / n / 2 + 0.01]
            xz = (near if len(near) else mine)[:, [0, 2]].mean(0)
            points.append([xz[0], y, xz[1]])
        out.append((place, np.array(points)))
    return out


def frame(a, b):
    """A bone at A whose +Y points to B, as a 4x4 world transform."""
    y = (b - a) / max(np.linalg.norm(b - a), 1e-9)
    x = np.cross(y, [0, 0, 1.0])
    if np.linalg.norm(x) < 1e-6:
        x = np.cross(y, [1.0, 0, 0])
    x /= np.linalg.norm(x)
    m = np.eye(4)
    m[:3, :3] = np.stack([x, y, np.cross(x, y)], 1)
    m[:3, 3] = a
    return m


def add_chains(c):
    """C with the chains' bones added and its hanging hair weighted to them. Returns (C, [(place, bones)])."""
    found = chains(c)
    if not found:
        return c, []
    head = c.bone("Head")
    names, parents, rest = list(c.names), list(c.parents), list(c.rest)
    made = []
    for place, points in found:
        bones = []
        for i in range(len(points)):                        # the last, at the tip, carries no hair: it ends the chain
            names.append(f"Hair_{place}_{LETTERS[i]}")
            parents.append(len(names) - 2 if i else head)
            rest.append(frame(points[i], points[i + 1]) if i + 1 < len(points) else frame(points[i], 2 * points[i] - points[i - 1]))
            bones.append(len(names) - 1)
        made.append((place, bones[:-1], points))
    nb = len(names)
    dense = np.zeros((len(c.verts), nb))
    for q in range(4):
        np.add.at(dense, (np.arange(len(c.verts)), c.joints[:, q]), c.weights[:, q])
    top = c.pos("Head")[1] - HANGS
    a = angles(c.verts, c.pos("Head"))
    pull = np.stack([np.exp(-(gap(a, PLACES[p]) / SPREAD) ** 2) for p, _, _ in made], 1)
    best = np.argsort(-pull, 1)[:, :2]                       # each vertex follows its two nearest chains
    share = np.take_along_axis(pull, best, 1)
    share /= share.sum(1, keepdims=True).clip(1e-9)
    chain = np.zeros_like(dense)
    ease = np.zeros(len(c.verts))
    for j in range(best.shape[1]):
        for k, (place, bones, points) in enumerate(made):
            on = best[:, j] == k
            if not on.any():
                continue
            seg = (top - points[-1][1]) / len(bones)
            s = (top - c.verts[on, 1]) / seg                   # along the chain, in bones
            ease[on] += share[on, j] * np.clip(s / EASE, 0, 1)
            at = np.clip(s - 0.5, 0, len(bones) - 1)           # bone i is strongest at its middle
            lo = np.floor(at).astype(int)
            hi = np.minimum(lo + 1, len(bones) - 1)
            f = at - lo
            rows = np.flatnonzero(on)
            np.add.at(chain, (rows, np.array(bones)[lo]), share[on, j] * (1 - f))
            np.add.at(chain, (rows, np.array(bones)[hi]), share[on, j] * f)
    total = chain.sum(1, keepdims=True)
    chain = np.where(total > 0, chain / total.clip(1e-9), 0)
    ease = np.where(c.verts[:, 1] < top, ease, 0)[:, None]
    dense = dense * (1 - ease) + chain * ease
    joints = np.argsort(-dense, 1)[:, :4]
    weights = np.take_along_axis(dense, joints, 1)
    weights /= weights.sum(1, keepdims=True).clip(1e-9)
    c.names, c.parents, c.rest = names, np.array(parents), np.array(rest)
    c.joints, c.weights = joints, weights
    return c, [(p, [names[b] for b in bones] + [f"Hair_{p}_{LETTERS[len(bones)]}"]) for p, bones, _ in made]


MATERIAL = {"name": "hair", "doubleSided": True, "pbrMetallicRoughness": {
    "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.6}}


def main():
    for path in map(Path, sys.argv[1:]):
        c = load_cooked(path)
        if any(n.startswith("Hair_") for n in c.names):
            print(f"{path}: has its chains already")
            continue
        c, made = add_chains(c)
        if made:
            write_glb(path, c, name="hair", material=MATERIAL, extras=load_extras(path), morphs=load_morphs(path))
        print(f"{path}: " + ("; ".join(f"{p} {len(b) - 1} bones" for p, b in made) or "short: no chain"))


if __name__ == "__main__":
    main()
