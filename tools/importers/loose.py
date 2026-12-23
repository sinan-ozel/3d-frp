"""A garment downloaded on its own, with no body in it (a coat from Sketchfab), put on a body of the group
(./run garment --loose).

The garment is made for some person in a pose like ours (arms down and out); nothing says how tall. It
is scaled so the tops of its shoulders are at our body's, and moved so its trunk is centred on ours. Its
sleeves are found (the cloth out beyond the trunk below the armpits, and the arm it leads to above), and
each is bent onto our arm: a point keeps its distance along the sleeve's middle line and its offset from
it, and the line is laid on our arm from the shoulder joint through the elbow to the wrist. Then every
point is kept at least LOOSE outside our skin (LOOSE_SLEEVE on the arms), room for clothes under it.

The trunk's cloth is weighted as the nearest skin of the trunk and legs, a sleeve's as the nearest skin
of its arm, so neither is torn by the other. garment.py does the rest (sliders, covered skin, --hang).
"""

import numpy as np
import trimesh
from scipy.spatial import cKDTree

import human_group as hg
import rig as rigmod
from character import Character, load_cooked

LOOSE = 0.04          # metres the cloth stands off the skin, at least: room for a top under it (a tank top
                      # stands up to 4 cm off the skin under the bust)
LOOSE_SLEEVE = 0.025  # the same, for the sleeves
SAMPLES = 300_000     # points on the body's skin
CAP = 0.06            # metres along a sleeve from the shoulder joint over which it bends from the trunk's shape
                      # into the arm's


def axis_points(pts, direction, bins=12):
    """Centres of PTS in BINS slices along DIRECTION, from the lowest to the highest projection."""
    s = pts @ direction
    edges = np.linspace(s.min(), s.max(), bins + 1)
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        k = (s >= lo) & (s <= hi)
        if k.sum() > 5:
            out.append(pts[k].mean(0))
    return np.array(out)


def frame_between(a, b):
    """The rotation taking unit vector A onto unit vector B."""
    v, c = np.cross(a, b), float(a @ b)
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx / (1 + c)


def put_on(source, body_path, facing=0.0, log=print, debug=None):
    """Every mesh of SOURCE, a garment alone, put on the group's body in BODY_PATH. Returns a Character."""
    src = hg.load_unrigged(source)
    a = np.radians(-facing)
    turn = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    v = src.verts @ turn.T
    body = load_cooked(body_path)
    names = list(body.names)
    bp = {n: body.pos(n) for n in ("UpperChest", "Neck", "Hips")}

    # our shoulders' tops: the highest skin above each shoulder joint, out from the neck
    bv = body.verts
    sides = {}
    for side, sign in (("Left", 1), ("Right", -1)):
        sj, el, wr = body.pos(side + "UpperArm"), body.pos(side + "LowerArm"), body.pos(side + "Hand")
        near = (np.abs(bv[:, 0] - sj[0]) < 0.02) & (np.abs(bv[:, 2] - sj[2]) < 0.06)
        sides[side] = dict(sign=sign, joint=sj, elbow=el, wrist=wr, top=bv[near, 1].max())
    our_top = np.mean([s["top"] for s in sides.values()])
    our_half = np.mean([abs(s["joint"][0]) for s in sides.values()])

    # theirs: the trunk's width at each height; the shoulders' top where the trunk is widest above the armpits
    floor = 0.0 if v[:, 1].min() > -0.05 else v[:, 1].min()
    heights = np.arange(v[:, 1].min(), v[:, 1].max(), 0.01)
    centre_x = np.median(v[:, 0])
    width = np.array([np.abs(v[np.abs(v[:, 1] - h) < 0.006, 0] - centre_x).max(initial=0) for h in heights])
    top = v[:, 1].max()
    upper = heights > floor + 0.7 * (top - floor)
    # the collar stands above the shoulders: their top is where the cloth gets narrow going up
    widest = width[upper].max()
    shoulder_top = heights[upper][np.flatnonzero(width[upper] > 0.6 * widest).max()]
    s = (our_top - floor) / (shoulder_top - floor)
    v = (v - [centre_x, floor, 0]) * s
    v[:, 1] += body.verts[:, 1].min()
    chest = np.abs(v[:, 1] - bp["UpperChest"][1]) < 0.03
    ours_chest = np.abs(bv[:, 1] - bp["UpperChest"][1]) < 0.03
    v[:, 2] += np.median(bv[ours_chest, 2]) - np.median(v[chest, 2])
    log(f"  scaled {s:.3f}: shoulders' top at {our_top:.2f} m, hem at {v[:, 1].min():.2f} m")

    # the sleeves: below the armpits, the cloth out beyond the trunk; the line through their middles runs up to
    # the shoulder. A point's weight on the sleeve grows over CAP from where that line passes the shoulder joint
    sleeve_of = np.zeros(len(v), int)                          # 0 trunk, 1 left, -1 right
    bd = rigmod.dense_weights(body.joints, body.weights, len(names))
    on_arm = {side: bd[:, body.subtree(body.bone(side + "UpperArm"))].sum(1) > 0.5 for side in sides}
    trunk_skin = ~(on_arm["Left"] | on_arm["Right"])
    bend = np.zeros(len(v))
    moved = v.copy()
    for side, sd in sides.items():
        sign = sd["sign"]
        out = sign * v[:, 0]
        band = trunk_skin & (bv[:, 1] > bp["Hips"][1] + 0.1) & (bv[:, 1] < sd["joint"][1])
        trunk_half = np.abs(bv[band, 0]).max() + 0.03          # the trunk's skin, and the coat over it
        low = (out > trunk_half + 0.04) & (v[:, 1] < sd["joint"][1]) & (v[:, 1] > bp["Hips"][1] + 0.1)
        if low.sum() < 20:
            raise SystemExit(f"{source}: no {side.lower()} sleeve found below the armpit (out of the trunk past {trunk_half + 0.04:.2f} m, between {bp['Hips'][1] + 0.1:.2f} and {sd['joint'][1]:.2f} m; the cloth there reaches {out[(v[:, 1] < sd['joint'][1]) & (v[:, 1] > bp['Hips'][1] + 0.1)].max(initial=0):.2f})")
        pts = v[low]
        d0 = np.linalg.svd(pts - pts.mean(0))[2][0]
        d0 = d0 if d0[1] < 0 else -d0                          # down the sleeve
        line = axis_points(pts, d0)[::-1]                      # from the cuff up
        cuff, up = line[0], line[-1]
        direction = up - cuff
        direction /= np.linalg.norm(direction)
        # their shoulder joint: on the line, as high as ours (the shoulders were matched in height)
        t_sh = (sd["joint"][1] - cuff[1]) / direction[1]
        shoulder = cuff + t_sh * direction
        length = t_sh                                           # shoulder joint to cuff, along the line
        # ours: shoulder joint, elbow, wrist, the cuff a little past the wrist
        ours = np.array([sd["joint"], sd["elbow"], sd["wrist"] + 0.02 * (sd["wrist"] - sd["elbow"]) / np.linalg.norm(sd["wrist"] - sd["elbow"])])
        seg = np.linalg.norm(np.diff(ours, axis=0), axis=1)
        our_len = seg.sum()
        rel = v - shoulder
        along = rel @ -direction                                # 0 at the shoulder joint, length at the cuff
        offset = rel - np.outer(along, -direction)
        # a sleeve's cloth is within its own width of its middle line, from the shoulder joint out
        radius = 1.25 * np.percentile(np.linalg.norm(offset[low], axis=1), 95)
        mine = (along > -0.02) & (np.linalg.norm(offset, axis=1) < radius) & (sleeve_of == 0) & (sign * v[:, 0] > 0)
        sleeve_of[mine] = sign
        f = np.clip(along / length, 0, 1.05) * our_len          # distance along our arm
        i = np.clip(np.searchsorted(np.cumsum(seg), f), 0, 1)
        start = np.where(i == 0, 0.0, seg[0])
        dirs = np.diff(ours, axis=0) / seg[:, None]
        pos = ours[i] + dirs[i] * (f - start)[:, None]
        rots = [frame_between(-direction, dirs[k]) for k in range(2)]
        rotated = np.where((i == 0)[:, None], offset @ rots[0].T, offset @ rots[1].T)
        target = pos + rotated
        w = np.clip(along / CAP, 0, 1) * mine
        w = w * w * (3 - 2 * w)
        moved[mine] = v[mine] * (1 - w[mine, None]) + target[mine] * w[mine, None]
        bend[mine] = w[mine]
        log(f"  {side.lower()} sleeve: {mine.sum()} points, {length:.2f} m long, laid on our arm ({our_len:.2f} m)")
    if debug is not None:
        debug.update(before=v.copy(), after=moved.copy(), sleeve_of=sleeve_of.copy(), bend=bend.copy())
    v = moved

    # at least LOOSE outside the skin as clothes under the coat lie on it: stretched over its hollows and
    # hanging from the bust and the bottom (garment.filled, garment.hang), not dipping under them
    import garment
    cap = garment.span_max(body)
    fill, hung = garment.filled(bv, body.faces, cap), garment.hang(bv, garment.Torso(body), cap, bv)
    deeper = np.linalg.norm(hung, axis=1) > np.linalg.norm(fill, axis=1)
    fill[deeper] = hung[deeper]
    hung = bv + fill
    mesh = trimesh.Trimesh(hung, body.faces, process=False)
    bpts, bfi = trimesh.sample.sample_surface(mesh, SAMPLES, seed=6)
    bn = mesh.face_normals[bfi]
    tree = cKDTree(bpts)
    for _ in range(3):
        _, j = tree.query(v, workers=-1)
        depth = np.einsum("ij,ij->i", v - bpts[j], bn[j])
        push = np.clip(np.where(sleeve_of != 0, LOOSE_SLEEVE, LOOSE) - depth, 0, None)
        v = v + bn[j] * push[:, None]
    log(f"  {(push > 0).mean():.0%} of the points still pushed out on the last pass, up to {push.max() * 1000:.0f} mm")

    # weights: a sleeve's from its arm's skin, the rest from the skin of the trunk and legs
    dense = np.zeros((len(v), len(names)))
    for which, skin in ((0, trunk_skin), (1, on_arm["Left"]), (-1, on_arm["Right"])):
        rows = np.flatnonzero(sleeve_of == which)
        if not len(rows):
            continue
        idx = np.flatnonzero(skin)
        dist, near = cKDTree(bv[idx]).query(v[rows], k=6, workers=-1)
        wt = 1 / np.maximum(dist, 1e-4)
        wt /= wt.sum(1, keepdims=True)
        dense[rows] = np.einsum("nk,nkb->nb", wt, bd[idx[near]])
    joints, weights = rigmod.top4(dense)
    nrm = trimesh.Trimesh(v, src.faces, process=False).vertex_normals
    return Character(names, np.array(body.parents), np.array(body.rest), v, np.asarray(nrm), src.uv,
                     src.faces, src.face_part, joints, weights, src.parts)
