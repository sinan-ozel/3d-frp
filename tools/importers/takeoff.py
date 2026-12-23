"""Clothes taken off an unrigged person and put on a body of the group (./run garment --person).

A person from Sketchfab whose clothes are meshes of their own (not one scan with the clothes fused to
the skin) has a body under them. Both bodies, theirs and the group's, are measured the same way: at
each height, how far the skin is from the middle of the body, all the way round (arms left out). A
point of the cloth keeps its height (matched at the feet, the waist, the bust and the neck), its
direction from the middle, and its distance outside the skin; it then lies as far outside the group's
body as it lay outside theirs.

Sleeves: cloth nearest their arm's skin keeps its distance along the arm (shoulder joint to fingertip,
as a share of the arm's length), its direction round it and its distance outside it, and is laid on
our arm (shoulder joint, elbow, wrist, fingertip) the same way. Their shoulder joint is on the middle
line of their arm, as far out from the middle of the body as ours, for the chests' widths. Over CAP
from the joint, the cloth goes over from the trunk's move to the arm's.

The cloth is then kept CLEAR outside the skin, and weighted as the skin nearest it: a sleeve as its
arm's, the rest as the trunk's and legs'. garment.py does the rest.
"""

import re

import numpy as np
import trimesh
from scipy.spatial import cKDTree

import human_group as hg
import rig as rigmod
from character import Character, load_cooked, submesh
from loose import frame_between

SLICE = 0.01        # metres: the height of one slice of the body
ANGLES = 90         # directions round the body
GAP = 0.012         # metres: points of a slice further apart across than this are on different limbs
CLEAR = 0.003       # metres the cloth is kept outside the group's skin, at least
SAMPLES = 300_000   # points on each body's skin
CAP = 0.06          # metres along the arm from the shoulder joint over which cloth goes from the trunk's move
                    # to the arm's
ARM_BINS = 16       # slices along their arm for its middle line


def measure(points):
    """Per slice from the floor up: the middle (x, z) of the trunk or legs, and their width across;
    the points that are trunk or legs, not arms; and the armpits' height above the floor. Followed up
    from the feet: a limb of a slice is trunk or leg if it overlaps one of the slice below; the arms
    start at the fingertips, apart, until they meet the trunk at the armpits."""
    floor = points[:, 1].min()
    k = ((points[:, 1] - floor) / SLICE).astype(int)
    n = k.max() + 1
    axis, width = np.zeros((n, 2)), np.zeros(n)
    trunk = np.zeros(len(points), bool)
    order = np.argsort(k, kind="stable")
    starts = np.searchsorted(k[order], np.arange(n + 1))
    below, arms_below, armpit = [], [], None
    for i in range(n):
        idx = order[starts[i]:starts[i + 1]]
        if len(idx) < 5:
            axis[i] = axis[i - 1] if i else 0
            width[i] = width[i - 1] if i else 0
            continue
        x = points[idx, 0]
        o = np.argsort(x)
        groups = np.split(o, np.flatnonzero(np.diff(x[o]) > GAP) + 1)
        span = [(x[g].min(), x[g].max()) for g in groups]
        meets = lambda s, among: any(s[0] < b + GAP and s[1] > a - GAP for a, b in among)
        if i * SLICE < 0.03:
            mine = list(range(len(groups)))                      # the feet
        else:
            mine = [j for j, s in enumerate(span) if meets(s, below)]
            # one piece below and several here: the hands touched the hips, and the arms leave the
            # trunk here; the widest piece is the trunk
            if len(below) == 1 and len(mine) > 1:
                mine = [max(mine, key=lambda j: span[j][1] - span[j][0])]
            if armpit is None and i * SLICE > 0.4 * (n * SLICE) and any(meets(span[j], arms_below) for j in mine):
                armpit = i * SLICE
        if not mine:
            mine = [int(np.argmax([len(g) for g in groups]))]
        arms_below = [s for j, s in enumerate(span) if j not in mine]
        below = [span[j] for j in mine]
        sel = idx[np.concatenate([groups[j] for j in mine])]
        trunk[sel] = True
        p = points[sel]
        axis[i] = [(p[:, 0].min() + p[:, 0].max()) / 2, (p[:, 2].min() + p[:, 2].max()) / 2]
        width[i] = np.ptp(p[:, 0])
    if armpit is None:                     # arms touching the sides all the way: where armpits are on people
        armpit = 0.72 * n * SLICE
    # above the armpits the arms are joined to the trunk: only as wide as the chest below them
    a = int(round(armpit / SLICE))
    half = 0.55 * width[a - 2]
    up = (points[:, 1] - floor) >= armpit
    ks = np.clip(k, 0, n - 1)
    trunk &= ~(up & (np.abs(points[:, 0] - axis[ks, 0]) > half))
    width[a:] = np.minimum(width[a:], 2 * half)
    return floor, axis, width, trunk, armpit


def marks(floor, points, trunk, width, armpit, top=None):
    """Heights above the floor that match on both bodies: the floor, the waist and the bust (the
    shallowest and the deepest front to back, where they are on people: arms hanging at the sides do
    not change the depth) and the neck: the top of a body without a head, or the narrowest of a
    person with one."""
    n = len(width)
    tops = [w for w in width[-4:] if w > 0]
    if top is None and tops and max(tops) > 0.04 * n * SLICE:
        top = floor + (n - 2) * SLICE          # skin that ends at an open neck, as a body without its head does
    if top is not None:
        neck = int((top - floor) / SLICE)
    else:
        lo, hi = int(0.72 * n), int(0.92 * n)
        neck = lo + int(np.argmin(width[lo:hi]))
    k = ((points[:, 1] - floor) / SLICE).astype(int)
    depth = np.array([np.ptp(points[trunk & (k == i), 2]) if (trunk & (k == i)).sum() > 3 else 0 for i in range(n)])
    lo, hi = int(0.60 * neck), int(0.80 * neck)
    waist = lo + int(np.argmin(depth[lo:hi]))
    lo, hi = max(waist + 3, int(0.78 * neck)), int(0.94 * neck)
    bust = lo + int(np.argmax(depth[lo:hi])) if hi > lo else (waist + neck) // 2
    return np.array([0.0, waist, bust, neck]) * np.array([1, SLICE, SLICE, SLICE])


def radii(points, trunk, floor, axis):
    """[slice, direction]: how far the skin of the trunk and legs reaches from the middle (the
    farthest, so the legs together make one outline, as a skirt sees them)."""
    p = points[trunk]
    k = np.clip(((p[:, 1] - floor) / SLICE).astype(int), 0, len(axis) - 1)
    d = p[:, [0, 2]] - axis[k]
    a = ((np.arctan2(d[:, 0], d[:, 1]) / (2 * np.pi) * ANGLES).round().astype(int)) % ANGLES
    r = np.full((len(axis), ANGLES), np.nan)
    np.fmax.at(r, (k, a), np.linalg.norm(d, axis=1))
    for row in r:                                   # gaps round the slice: from the directions either side
        ok = np.isfinite(row)
        if ok.sum() >= 2:
            j = np.flatnonzero(ok)
            row[~ok] = np.interp(np.flatnonzero(~ok), j, row[j], period=ANGLES)
    for col in r.T:                                 # empty slices: from those above and below
        ok = np.isfinite(col)
        if ok.any():
            col[~ok] = np.interp(np.flatnonzero(~ok), np.flatnonzero(ok), col[ok])
    return r


def at(r, h, a):
    """r at fractional slice H and direction A (radians), bilinear."""
    k = np.clip(h, 0, len(r) - 1.001)
    k0, f = k.astype(int), k - k.astype(int)
    u = (a / (2 * np.pi) * ANGLES) % ANGLES
    a0, g = u.astype(int), u - u.astype(int)
    a1 = (a0 + 1) % ANGLES
    top = r[k0, a0] * (1 - g) + r[k0, a1] * g
    bot = r[k0 + 1, a0] * (1 - g) + r[k0 + 1, a1] * g
    return top * (1 - f) + bot * f


def surface(c):
    pts, fi = trimesh.sample.sample_surface(trimesh.Trimesh(c.verts, c.faces, process=False), SAMPLES, seed=5)
    return pts


def arm_line(points, sign, centre_x, bins=ARM_BINS):
    """The middle line of an arm's skin POINTS (on the side SIGN of CENTRE_X), from the shoulder out."""
    d0 = np.linalg.svd(points - points.mean(0), full_matrices=False)[2][0]
    d0 = d0 if d0[0] * sign > 0 else -d0
    s = points @ d0
    edges = np.linspace(s.min(), s.max(), bins + 1)
    return np.array([points[(s >= a) & (s <= b)].mean(0) for a, b in zip(edges[:-1], edges[1:])
                     if ((s >= a) & (s <= b)).sum() > 5])


def project(q, line, arc):
    """For points Q: the arc length of the nearest point on LINE (whose ends go on), the line's
    direction there, and the offset from it."""
    a, ab = line[:-1], np.diff(line, axis=0)
    seg = np.linalg.norm(ab, axis=1)
    t = np.einsum("nsk,sk->ns", q[:, None] - a[None], ab) / (seg * seg)
    t[:, 1:] = np.maximum(t[:, 1:], 0)
    t[:, :-1] = np.minimum(t[:, :-1], 1)
    foot = a[None] + t[..., None] * ab[None]
    j = np.linalg.norm(q[:, None] - foot, axis=2).argmin(1)
    n = np.arange(len(q))
    return arc[j] + t[n, j] * seg[j], ab[j] / seg[j, None], q - foot[n, j]


def along(s, line, arc):
    """Points at arc lengths S on LINE (going on past its ends), and its direction there."""
    j = np.clip(np.searchsorted(arc, s) - 1, 0, len(arc) - 2)
    tan = (line[j + 1] - line[j]) / (arc[j + 1] - arc[j])[:, None]
    return line[j] + tan * (s - arc[j])[:, None], tan


def radius_along(points, line, arc, bins=24):
    """(arc lengths, the skin's median distance from LINE there)."""
    s, _, off = project(points, line, arc)
    r = np.linalg.norm(off, axis=1)
    edges = np.linspace(0, arc[-1], bins + 1)
    mids = (edges[:-1] + edges[1:]) / 2
    k = np.clip(np.searchsorted(edges, s) - 1, 0, bins - 1)
    rad = np.array([np.median(r[k == i]) if (k == i).sum() > 5 else np.nan for i in range(bins)])
    ok = np.isfinite(rad)
    return mids, np.interp(mids, mids[ok], rad[ok])


def take(source, body_path, wanted, skin_pattern, facing=0.0, log=print):
    """The meshes of SOURCE named like WANTED, moved from the person's body onto the group's body in
    BODY_PATH, on its skeleton, weighted as its skin. Returns a Character."""
    src = hg.load_unrigged(source)
    names = [p.source for p in src.parts]
    skin = np.array([bool(re.search(skin_pattern, n)) for n in names])
    cloth = np.array([any(w.lower() in n.lower() for w in wanted) for n in names]) & ~skin
    if not skin.any() or not cloth.any():
        raise SystemExit(f"{source}: --person {skin_pattern} and --part {', '.join(wanted)} must each name meshes "
                         f"of the person; it has {', '.join(names)}")
    a = np.radians(-facing)
    turn = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    src.verts = src.verts @ turn.T
    src.normals = src.normals @ turn.T
    body = load_cooked(body_path)
    theirs, _ = submesh(src, skin[src.face_part])
    garment, _ = submesh(src, cloth[src.face_part])
    used = np.unique(garment.face_part)
    garment.parts = [garment.parts[i] for i in used]
    garment.face_part = np.searchsorted(used, garment.face_part)

    ours_pts = surface(body)
    of, oaxis, owidth, otrunk, opit = measure(ours_pts)
    ours_marks = marks(of, ours_pts, otrunk, owidth, opit, top=body.verts[:, 1].max() - 0.01)
    # theirs: first made as tall as ours, then by the height of the neck above the floor
    their_pts = surface(theirs)
    s = (ours_marks[3] + 0.25) / np.ptp(their_pts[:, 1])
    for _ in range(2):
        pts = their_pts * s
        tf, taxis, twidth, ttr, tpit = measure(pts)
        first = marks(tf, pts, ttr, twidth, tpit)
        s *= ours_marks[3] / first[3]
    shift = np.array([np.median(ours_pts[:, 0]) - s * np.median(their_pts[:, 0]), of - s * their_pts[:, 1].min(),
                      np.median(ours_pts[:, 2]) - s * np.median(their_pts[:, 2])])
    their_pts = their_pts * s + shift
    tf, taxis, twidth, ttrunk, tpit = measure(their_pts)
    their_marks = marks(tf, their_pts, ttrunk, twidth, tpit)
    log(f"  their body: waist, bust, neck at {', '.join(f'{m:.2f}' for m in their_marks[1:])} m; "
        f"ours at {', '.join(f'{m:.2f}' for m in ours_marks[1:])} m (scaled {s:.3f})")
    rt = radii(their_pts, ttrunk, tf, taxis)
    ro = radii(ours_pts, otrunk, of, oaxis)

    g = garment.verts * s + shift
    h = g[:, 1] - tf
    if (h > their_marks[3] + 0.02).any() or (h < 0).any():
        log("  warning: some of the cloth is above the neck or below the feet; it is placed by the nearest")
    h2 = np.interp(h, their_marks, ours_marks)
    kt = h / SLICE
    ko = h2 / SLICE
    centre_t = np.c_[np.interp(kt, np.arange(len(taxis)), taxis[:, 0]), np.interp(kt, np.arange(len(taxis)), taxis[:, 1])]
    centre_o = np.c_[np.interp(ko, np.arange(len(oaxis)), oaxis[:, 0]), np.interp(ko, np.arange(len(oaxis)), oaxis[:, 1])]
    d = g[:, [0, 2]] - centre_t
    ang = np.arctan2(d[:, 0], d[:, 1])
    off = np.linalg.norm(d, axis=1) - at(rt, kt, ang)
    r2 = at(ro, ko, ang) + off
    v = np.c_[centre_o[:, 0] + r2 * np.sin(ang), of + h2, centre_o[:, 1] + r2 * np.cos(ang)]

    # sleeves: from their arm to ours
    bd = rigmod.dense_weights(body.joints, body.weights, len(body.names))
    _, nearest = cKDTree(their_pts).query(g, workers=-1)
    cx_t, cx_o = np.median(their_pts[:, 0]), np.median(ours_pts[:, 0])
    chests = twidth[int(their_marks[2] / SLICE)] / owidth[int(ours_marks[2] / SLICE)]
    sleeve_of = np.zeros(len(g), int)
    on_arm = {}
    for side, sign in (("Left", 1), ("Right", -1)):
        on_arm[sign] = bd[:, body.subtree(body.bone(side + "UpperArm"))].sum(1) > 0.5
        arm = ~ttrunk & (sign * (their_pts[:, 0] - cx_t) > 0)
        mine = np.flatnonzero(arm[nearest])
        if len(mine) == 0:
            continue
        # ours: the skeleton, from the shoulder joint to the fingertip
        sj, el, wr = body.pos(side + "UpperArm"), body.pos(side + "LowerArm"), body.pos(side + "Hand")
        fwd = (wr - el) / np.linalg.norm(wr - el)
        hand = bd[:, body.subtree(body.bone(side + "Hand"))].sum(1) > 0.5
        ol = np.array([sj, el, wr, wr + fwd * ((body.verts[hand] - wr) @ fwd).max()])
        oa = np.r_[0, np.cumsum(np.linalg.norm(np.diff(ol, axis=0), axis=1))]
        om, orad = radius_along(body.verts[on_arm[sign]], ol, oa)
        # theirs: their arm's middle line, from a shoulder joint as far out as ours
        line = arm_line(their_pts[arm], sign, cx_t)
        d = (line[-1] - line[0]) / np.linalg.norm(line[-1] - line[0])
        start = line[0] + d * (cx_t + (sj[0] - cx_o) * chests - line[0][0]) / d[0]
        tl = np.vstack([start, line[sign * (line[:, 0] - start[0]) > 0.01]])
        ta = np.r_[0, np.cumsum(np.linalg.norm(np.diff(tl, axis=0), axis=1))]
        tm, trad = radius_along(their_pts[arm], tl, ta)
        st, tan_t, off = project(g[mine], tl, ta)
        so = st / ta[-1] * oa[-1]
        pos, tan_o = along(so, ol, oa)
        off = np.einsum("nij,nj->ni", np.array([frame_between(a, b) for a, b in zip(tan_t, tan_o)]), off)
        r_t, r_o = np.interp(st, tm, trad), np.interp(so, om, orad)
        size = np.linalg.norm(off, axis=1)
        off *= (np.maximum(size - r_t + r_o, r_o + CLEAR) / np.maximum(size, 1e-9))[:, None]
        w = np.clip(st / CAP, 0, 1)
        w = (w * w * (3 - 2 * w))[:, None]
        v[mine] = v[mine] * (1 - w) + (pos + off) * w
        sleeve_of[mine[w[:, 0] > 0.5]] = sign
        log(f"  {side.lower()} sleeve: {(w > 0.5).sum()} points, their arm {ta[-1]:.2f} m, ours {oa[-1]:.2f} m")

    # outside the skin, at least CLEAR
    bpts, bfi = trimesh.sample.sample_surface(trimesh.Trimesh(body.verts, body.faces, process=False), SAMPLES, seed=6)
    bn = trimesh.Trimesh(body.verts, body.faces, process=False).face_normals[bfi]
    _, j = cKDTree(bpts).query(v, workers=-1)
    depth = np.einsum("ij,ij->i", v - bpts[j], bn[j])
    push = np.clip(CLEAR - depth, 0, None)
    v = v + bn[j] * push[:, None]
    log(f"  {(push > 0).mean():.0%} of the cloth's points pushed out of the skin, up to {push.max() * 1000:.0f} mm")

    # weighted as the skin nearest it: a sleeve as its arm's, the rest as the trunk's and legs'
    dense = np.zeros((len(v), len(body.names)))
    for which, skin_of in ((0, ~(on_arm[1] | on_arm[-1])), (1, on_arm[1]), (-1, on_arm[-1])):
        rows = np.flatnonzero(sleeve_of == which)
        if not len(rows):
            continue
        idx = np.flatnonzero(skin_of)
        dist, near = cKDTree(body.verts[idx]).query(v[rows], k=6, workers=-1)
        wt = 1 / np.maximum(dist, 1e-4)
        wt /= wt.sum(1, keepdims=True)
        dense[rows] = np.einsum("nk,nkb->nb", wt, bd[idx[near]])
    joints, weights = rigmod.top4(dense)
    nrm = trimesh.Trimesh(v, garment.faces, process=False).vertex_normals
    return Character(list(body.names), np.array(body.parents), np.array(body.rest), v, np.asarray(nrm), garment.uv,
                     garment.faces, garment.face_part, joints, weights, garment.parts)
