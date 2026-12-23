"""Bone chains for wide sleeves (bell sleeves), so the cloth below the forearm swings and is pushed aside
by the hips and thighs instead of going through them (docs/formats/garments.md, Wide sleeves).

A sleeve is the cloth on an arm's bones (most of its weight) from just above the elbow on. Its wide
part, more than TIGHT from the forearm's middle line, is split by its angle round the forearm into
PARTS, and each part with enough cloth gets a chain of bones under the forearm: Sleeve_<L|R><n>_a, _b, ...
from where the cloth leaves the arm out to its hem, the last carrying nothing. Each vertex is weighted to
the two chains beside it by its angle and along them by its distance from where the chain starts, and
eased in from the arm's own weights over EASE, so the cuff and the cloth that lies on the arm stay on it.
The engine swings the chains as it does hair's (engine/adapter/SleeveSwing.cs).

Used by tools/importers/garment.py with --sleeves, before the skirt's chains (drape.py), which leave
the arms' cloth alone.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from hair_swing import frame  # noqa: E402

PARTS = 8                # round the forearm, 45 degrees apart
TIGHT = 0.06             # metres from the forearm's middle line: cloth nearer lies on the arm
EASE = 0.03              # metres further out over which the cloth goes from the arm's weights to the chain's
ABOVE = 0.15             # of the forearm's length above the elbow where a sleeve may start to widen
FEW = 6                  # vertices: a part with fewer wide ones gets no chain
LEVELS = (0.0, 0.4, 0.7, 1.0)   # of the way out along a part's cloth, where its chain's joints are
LETTERS = "abcdefg"
PREFIX = "Sleeve_"


def dense_weights(c):
    w = np.zeros((len(c.verts), len(c.names)))
    for q in range(4):
        np.add.at(w, (np.arange(len(c.verts)), c.joints[:, q]), c.weights[:, q])
    return w


def arm_frame(c, side):
    """Elbow, the forearm's direction (elbow to wrist), its length, and 'down' and 'across' at right
    angles to it, in the rest pose."""
    e, w = c.pos(side + "LowerArm"), c.pos(side + "Hand")
    if e is None or w is None:
        raise SystemExit(f"--sleeves: the skeleton has no {side}LowerArm and {side}Hand")
    ax = w - e
    length = float(np.linalg.norm(ax))
    ax = ax / length
    down = np.array([0, -1.0, 0]) - ax * -ax[1]
    down /= np.linalg.norm(down)
    return e, ax, length, down, np.cross(ax, down)


def add_sleeves(c):
    """C with chains added under each forearm for its wide sleeve, and that cloth weighted to them.
    Returns (C, [(chain name, bone names from the arm out, the last carrying nothing)])."""
    names, parents, rest = list(c.names), list(c.parents), list(c.rest)
    dense = dense_weights(c)
    made = []
    for side, letter in (("Left", "L"), ("Right", "R")):
        arm = c.subtree(c.bone(side + "UpperArm"))
        e, ax, length, down, across = arm_frame(c, side)
        d = c.verts - e
        t = d @ ax
        off = d - np.outer(t, ax)
        r = np.linalg.norm(off, axis=1)
        phi = np.degrees(np.arctan2(off @ across, off @ down)) % 360          # 0 hangs down from the arm
        sleeve = (dense[:, arm].sum(1) > 0.5) & (t > -ABOVE * length)
        wide = sleeve & (r > TIGHT)
        if wide.sum() < FEW:
            continue
        step = 360 / PARTS
        found = {}
        for n in range(PARTS):
            mine = wide & (np.abs((phi - n * step + 180) % 360 - 180) < step / 2)
            if mine.sum() < FEW:
                continue
            # the chain starts on the arm, where this part's cloth leaves it, and runs out to its hem
            start_t = np.percentile(t[mine], 5)
            direction = np.cos(np.radians(n * step)) * down + np.sin(np.radians(n * step)) * across
            root = e + start_t * ax + TIGHT * 0.7 * direction
            u = np.linalg.norm(c.verts[mine] - root, axis=1)
            far = np.percentile(u, 95)
            points = [root]
            for f in LEVELS[1:]:
                near = np.abs(u - f * far) < 0.12 * far
                points.append(np.median(c.verts[mine][near], 0) if near.sum() else root + f * (np.median(c.verts[mine], 0) - root) * 2)
            found[n] = np.array(points)
        if not found:
            continue
        forearm = c.bone(side + "LowerArm")
        chains = {}
        for n, points in found.items():
            bones = []
            for i in range(len(points)):
                names.append(f"{PREFIX}{letter}{n}_{LETTERS[i]}")
                parents.append(len(names) - 2 if i else forearm)
                rest.append(frame(points[i], points[i + 1]) if i + 1 < len(points) else frame(points[i], 2 * points[i] - points[i - 1]))
                bones.append(len(names) - 1)
            chains[n] = (bones[:-1], points)
            made.append((f"{PREFIX}{letter}{n}", [names[b] for b in bones]))
        grown = np.zeros((len(c.verts), len(names)))
        grown[:, :dense.shape[1]] = dense
        dense = grown
        chain = np.zeros_like(dense)
        at_angle = phi / step
        for part in (0, 1):
            k = (np.floor(at_angle).astype(int) + part) % PARTS
            share = 1 - np.abs(at_angle - np.floor(at_angle) - part)
            for n, (bones, points) in chains.items():
                on = (k == n) & sleeve
                if not on.any():
                    continue
                gaps = np.linalg.norm(np.diff(points, axis=0), axis=1)
                along = np.concatenate([[0], np.cumsum(gaps)])
                u = np.linalg.norm(c.verts[on] - points[0], axis=1)
                s = np.clip(np.interp(u, along, np.arange(len(points))), 0, len(bones) - 1e-6)
                low = np.floor(s).astype(int)
                into = s - low
                rows = np.flatnonzero(on)
                nxt = np.clip(low + 1, 0, len(bones) - 1)
                np.add.at(chain, (rows, np.array(bones)[low]), share[on] * (1 - into))
                np.add.at(chain, (rows, np.array(bones)[nxt]), share[on] * into)
        total = chain.sum(1, keepdims=True)
        has = total[:, 0] > 1e-6
        chain = np.where(has[:, None], chain / total.clip(1e-9), 0)
        ease = (np.clip((r - TIGHT) / EASE, 0, 1) * has * sleeve)[:, None]
        ease = ease * ease * (3 - 2 * ease)
        dense = dense * (1 - ease) + chain * ease
    if not made:
        return c, []
    joints = np.argsort(-dense, 1)[:, :4]
    weights = np.take_along_axis(dense, joints, 1)
    weights /= weights.sum(1, keepdims=True).clip(1e-9)
    c.names, c.parents, c.rest = names, np.array(parents), np.array(rest)
    c.joints, c.weights = joints, weights
    return c, made
