"""Bone chains for the cloth of a garment that hangs free below the hips, such as a long skirt, so it
swings and the legs push it aside instead of tearing it apart (docs/formats/garments.md, Hanging cloth).

The cloth is split by its angle around the body into CHAINS parts, every 360/CHAINS degrees from the
front. Each gets a chain of bones from the hips down its middle, on the cloth: Drape_<n>_a, _b, ...
the last at the hem, carrying nothing. Each vertex below the hips is weighted to the two chains
beside it by its angle, along them by its height, and eased into the weights it had (the skin's)
over EASE above, so the waistband stays on the body. Below that it hangs on the chains alone: the
engine moves them as one cloth, and the legs push it (engine/adapter/DrapeCloth.cs). No part of the
garment is carried by the legs: their weights go to Hips, so a raised thigh does not open the cloth
at the waist.

A narrow skirt (a pencil skirt) hangs with --hang knee: its chains have joints only at the hips and the
knees, so the cloth over each thigh is one stiff panel that a thigh swings out whole. With --bulge the
cloth below the hips first stands that much further out from the legs.

A skirt in layers (tiers, frills) hangs with --hang outer: its chains run down its outline, the outside
of the layers, widening as they go down, rather than through the middle of the cloth; the layers are
carried as one skirt, not each by a chain that runs inside it.

Used by tools/importers/garment.py with --hang; on its own, to add chains to a garment imported before:

  python drape.py [--knee | --outer] [--bulge 0.015] <group>/garments/<name>/mesh.glb ...
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from character import load_cooked, load_extras, load_morphs, write_glb  # noqa: E402
from hair_swing import frame  # noqa: E402

CHAINS = 16              # around the body, 22.5 degrees apart: closer than a thigh is wide, so a leg pushes one aside
BONE = 0.1               # metres: about the length of one bone of a chain
MOST = 6                 # bones in one chain
LONG = 0.05              # cloth that hangs less than this below the hips keeps no chain: a mini hangs on short chains
BELOW = -0.06            # metres below the hip joints where the cloth starts to hang: above them, so a thigh
                         # raised to the front goes under the cloth, not through where it is held
EASE = 0.04              # metres over which the cloth eases from the body's weights into the chains: short, or a
                         # raised thigh comes through the cloth held half on the hips
JOIN = 0.3              # of a bone, either side of a joint, over which a vertex goes from one bone to the next
LETTERS = "abcdefg"     # bone names end in letters: numbers at the end of a name are taken off on loading
PREFIX = "Drape_"
KNEE_BELOW = 0.05        # metres: with knee joints, cloth that ends less than this below the knee has none there
OUTLINE = 0.9           # with --hang outer: the share of the cloth at a height inside the chain
BULGE_OVER = 0.12        # metres below the hips over which a bulge grows to its full width


def top_of(c):
    """Height in the rest pose where the cloth starts to hang: at the hip joints."""
    legs = [c.pos(n) for n in ("LeftUpperLeg", "RightUpperLeg")]
    if any(p is None for p in legs):
        raise SystemExit("the skeleton has no LeftUpperLeg and RightUpperLeg to hang the cloth below")
    return float(np.mean([p[1] for p in legs])) - BELOW


def hanging(c, top):
    """The cloth that hangs below TOP: not a sleeve's, though a wide sleeve reaches below the hips. A
    vertex with most of its weight on an arm's bones is a sleeve's (sleeve.py swings wide ones)."""
    arms = [i for n in ("LeftUpperArm", "RightUpperArm") if c.bone(n) is not None for i in c.subtree(c.bone(n))]
    on_arms = np.isin(c.joints, arms) * c.weights
    return (c.verts[:, 1] < top) & (on_arms.sum(1) < 0.5)


def angles(verts, centre):
    d = verts[:, [0, 2]] - centre
    return np.degrees(np.arctan2(d[:, 0], d[:, 1])) % 360       # 0 is the front, 90 the left


def knee_of(c):
    """Height of the knees in the rest pose."""
    legs = [c.pos(n) for n in ("LeftLowerLeg", "RightLowerLeg")]
    if any(p is None for p in legs):
        raise SystemExit("the skeleton has no LeftLowerLeg and RightLowerLeg for joints at the knees")
    return float(np.mean([p[1] for p in legs]))


def bulge(c, top, by):
    """Moves the cloth below TOP BY metres further out from the middle of the hanging cloth, growing over
    BULGE_OVER from the hips down: room for a thigh to swing before it reaches the cloth."""
    hang = hanging(c, top)
    if not hang.any() or by <= 0:
        return
    centre = c.verts[hang][:, [0, 2]].mean(0)
    out = c.verts[:, [0, 2]] - centre
    out /= np.linalg.norm(out, axis=1, keepdims=True).clip(1e-6)
    grow = np.clip((top - c.verts[:, 1]) / BULGE_OVER, 0, 1)
    grow = grow * grow * (3 - 2 * grow)
    c.verts[:, [0, 2]] += out * (by * grow)[:, None]


def chains(c, top, knee=None, outer=False):
    """[(n, [points from the top down])] on the cloth below TOP; [] if it is too short. With KNEE (a
    height), the joints are at the top, at KNEE if the cloth goes on far enough below it, and at the hem.
    OUTER: on the outline of the cloth (OUTLINE of it further out), never narrowing down the chain."""
    hang = hanging(c, top)
    if hang.sum() == 0 or top - c.verts[hang, 1].min() < LONG:
        return []
    centre = c.verts[hang][:, [0, 2]].mean(0)
    a = angles(c.verts, centre)
    step = 360 / CHAINS
    out = []
    for n in range(CHAINS):
        mine = hang & (np.abs((a - n * step + 180) % 360 - 180) < step / 2)
        if not mine.any():
            continue
        v = c.verts[mine]
        length = top - v[:, 1].min()
        if length < LONG:
            continue
        if knee is None:
            count = int(np.clip(round(length / BONE), 2, MOST))
            levels = top - length * np.arange(count + 1) / count
        else:
            hem = top - length
            levels = np.array([top, knee, hem] if hem < knee - KNEE_BELOW else [top, hem])
            count = len(levels) - 1
        direction = np.array([np.sin(np.radians(n * step)), np.cos(np.radians(n * step))])
        points = []
        for y in levels:
            half = length / count / 2 + 0.01 if knee is None else 0.03
            ring = hang & (np.abs(c.verts[:, 1] - y) < half)
            mid = c.verts[ring][:, [0, 2]].mean(0) if ring.any() else centre
            near = v[np.abs(v[:, 1] - y) < half]
            along = (near[:, [0, 2]] - mid) @ direction
            r = (np.quantile(along, OUTLINE) if outer else np.median(along)) if len(near) else 0.0
            points.append([mid[0], y, mid[1], max(r, 0.0), direction[0], direction[1]])
        p = np.array(points)
        if outer:
            p[:, 3] = np.maximum.accumulate(p[:, 3])     # a skirt's outline widens down; a tier's top is inside the one above
        out.append((n, np.column_stack([p[:, 0] + p[:, 3] * p[:, 4], p[:, 1], p[:, 2] + p[:, 3] * p[:, 5]])))
    return out


def legs_of(names, parents):
    """The bones of both legs: LeftUpperLeg and RightUpperLeg and every bone under them."""
    legs = {names.index(n) for n in ("LeftUpperLeg", "RightUpperLeg") if n in names}
    grew = True
    while grew:
        more = {i for i, p in enumerate(parents) if p in legs} - legs
        legs |= more
        grew = bool(more)
    return sorted(legs)


def add_chains(c, knee=False, by=0.0, outer=False):
    """C with the chains' bones added under Hips and its hanging cloth weighted to them; KNEE: joints only
    at the hips and the knees; OUTER: chains on the outline of a skirt in layers; BY: metres of bulge (bulge()).
    Returns (C, [(n, bone names from the top down, the last carrying nothing)], top)."""
    top = top_of(c)
    bulge(c, top, by)
    found = chains(c, top, knee_of(c) if knee else None, outer)
    if not found:
        return c, [], top
    hips = c.bone("Hips")
    names, parents, rest = list(c.names), list(c.parents), list(c.rest)
    made = []
    for n, points in found:
        bones = []
        for i in range(len(points)):
            names.append(f"{PREFIX}{n}_{LETTERS[i]}")
            parents.append(len(names) - 2 if i else hips)
            rest.append(frame(points[i], points[i + 1]) if i + 1 < len(points) else frame(points[i], 2 * points[i] - points[i - 1]))
            bones.append(len(names) - 1)
        made.append((n, bones[:-1], points))
    nb = len(names)
    dense = np.zeros((len(c.verts), nb))
    for q in range(4):
        np.add.at(dense, (np.arange(len(c.verts)), c.joints[:, q]), c.weights[:, q])
    legs = legs_of(names, parents)
    dense[:, hips] += dense[:, legs].sum(1)          # the legs do not carry the cloth: they push it, in the engine
    dense[:, legs] = 0
    hang = hanging(c, top)
    centre = c.verts[hang][:, [0, 2]].mean(0)
    step = 360 / CHAINS
    at_angle = angles(c.verts, centre) / step
    by_n = {n: (bones, points) for n, bones, points in made}
    chain = np.zeros_like(dense)
    for side in (0, 1):
        k = (np.floor(at_angle).astype(int) + side) % CHAINS
        share = 1 - np.abs(at_angle - np.floor(at_angle) - side)
        for n, (bones, points) in by_n.items():
            on = (k == n) & hang
            if not on.any():
                continue
            s = np.interp(-c.verts[on, 1], -points[:, 1], np.arange(len(points)))   # along the chain, in bones
            at = np.clip(s, 0, len(bones) - 1e-6)
            rows = np.flatnonzero(on)
            # on its own bone, blended with the next only near the joint between them: a long blend of two that
            # bend sharply (at a knee) pulls the cloth in, through the leg; none tears cloth that stands out from
            # the chain (a tier's frill) at the joint
            low = np.floor(at - JOIN).astype(int)
            into = np.clip((at - low - 1 + JOIN) / (2 * JOIN), 0, 1)
            first, second = np.clip(low, 0, len(bones) - 1), np.clip(low + 1, 0, len(bones) - 1)
            np.add.at(chain, (rows, np.array(bones)[first]), share[on] * (1 - into))
            np.add.at(chain, (rows, np.array(bones)[second]), share[on] * into)
    total = chain.sum(1, keepdims=True)
    has = total[:, 0] > 1e-6
    chain = np.where(has[:, None], chain / total.clip(1e-9), 0)
    ease = (np.clip((top - c.verts[:, 1]) / EASE, 0, 1) * has)[:, None]
    ease = ease * ease * (3 - 2 * ease)
    dense = dense * (1 - ease) + chain * ease
    joints = np.argsort(-dense, 1)[:, :4]
    weights = np.take_along_axis(dense, joints, 1)
    weights /= weights.sum(1, keepdims=True).clip(1e-9)
    c.names, c.parents, c.rest = names, np.array(parents), np.array(rest)
    c.joints, c.weights = joints, weights
    return c, [(n, [names[b] for b in bones] + [f"{PREFIX}{n}_{LETTERS[len(bones)]}"]) for n, bones, _ in made], top


def free_below(extras, body_verts, body_faces, top):
    """EXTRAS with no skin hidden or tucked below TOP: the cloth there moves away from the legs, so the
    skin under it must be whole. Body points in the rest pose, as fitted."""
    import base64
    n = len(body_faces)
    bits = np.unpackbits(np.frombuffer(base64.b64decode(extras["hidden"]), np.uint8), bitorder="little")[:n].astype(bool)
    low = body_verts[:, 1] < top
    bits &= ~low[body_faces].any(1)
    tuck = np.frombuffer(base64.b64decode(extras["tuck"]), np.uint8).copy()
    tuck[low] = 0
    return {**extras, "hidden": base64.b64encode(np.packbits(bits, bitorder="little").tobytes()).decode(),
            "tuck": base64.b64encode(tuck.tobytes()).decode(), "hangs_below": round(float(top), 4)}


MATERIAL = {"name": "garment", "doubleSided": True, "pbrMetallicRoughness": {
    "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.85}}


def main():
    args = sys.argv[1:]
    knee, outer = "--knee" in args, "--outer" in args
    by = float(args[args.index("--bulge") + 1]) if "--bulge" in args else 0.0
    skip = {i for i, a in enumerate(args) if a in ("--knee", "--outer", "--bulge")} | \
        ({args.index("--bulge") + 1} if "--bulge" in args else set())
    for path in [Path(a) for i, a in enumerate(args) if i not in skip]:
        c = load_cooked(path)
        if any(n.startswith(PREFIX) for n in c.names):
            print(f"{path}: has its chains already")
            continue
        c, made, top = add_chains(c, knee, by, outer)
        if made:
            extras = {**load_extras(path), "hangs_below": round(top, 4)}
            write_glb(path, c, name="garment", material=MATERIAL, extras=extras,
                      morphs=[(n, d, dn) for n, d, dn in load_morphs(path)])
        print(f"{path}: " + (f"{len(made)} chains of {', '.join(str(len(b) - 1) for _, b in made)} bones below "
                             f"{top:.2f} m" if made else "short: no chain"))


if __name__ == "__main__":
    main()
