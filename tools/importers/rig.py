"""Put a body on its group's skeleton.

Every body in a group shares the group's skeleton, weights and animations
(docs/formats/group_skeleton.md). The skeleton comes with the reference body it is weighted
on (`<group>/skeleton/mesh.glb`).

conform(c, ref): a rigged body. Each of its bones is turned and scaled onto the group's
  (linear blend skinning with its own weights), then it takes the group's skeleton.

rig(target, ref): an unrigged body. The reference body is posed onto it limb by limb
  (articulated ICP, after a coarse search for the arms and legs), then finger by finger
  (fit_fingers), then wrapped onto its surface. Each target vertex takes the weights of the nearest point of the wrapped reference
  that faces the same way, and is then unposed into the group's rest pose. So the body ends up
  on the group's skeleton, in its rest pose and proportions, with weights like the reference's.
"""

import numpy as np
import trimesh
import scipy.sparse as sp
from scipy.sparse import csgraph
from scipy.spatial import cKDTree

import wrap as wrapmod
from character import Character, weld

# limbs fitted bone by bone, parents first; the coarse search turns the first of each chain
# about the body's forward axis
CHAINS = [[f"{s}{b}" for b in ("UpperArm", "LowerArm", "Hand")] for s in ("Left", "Right")] \
    + [[f"{s}{b}" for b in ("UpperLeg", "LowerLeg", "Foot")] for s in ("Left", "Right")]
COARSE = np.radians(np.arange(-80, 81, 5))
SCALE = (0.85, 1.15)            # how much a limb bone may grow or shrink to fit
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
TIP_APART = 0.012               # metres: a fingertip is the farthest point within this radius
TIP_GEODESIC = 0.025            # and at least this far, over the surface, from another tip
TIP_WEIGHT = 0.5                # how much a finger's tip distance counts against the hand's shape match
FINGER_SCALE = (0.85, 1.2)      # and a finger segment
SHIFT = 0.015                   # metres a finger's base may move across the hand in the coarse search


def dense_weights(joints, weights, nb):
    d = np.zeros((len(joints), nb))
    for q in range(joints.shape[1]):
        np.add.at(d, (np.arange(len(joints)), joints[:, q]), weights[:, q])
    return d


def top4(dense):
    nb = dense.shape[1]
    if nb < 4:
        dense = np.c_[dense, np.zeros((len(dense), 4 - nb))]
    j = np.argsort(-dense, 1)[:, :4]
    w = np.take_along_axis(dense, j, 1)
    return np.where(j < nb, j, 0), w / w.sum(1, keepdims=True).clip(1e-12)


def group_bone(c, ref):
    """For each of c's bones, the group bone it maps to: the same name, else its nearest ancestor's."""
    out = np.zeros(len(c.names), int)
    for i in range(len(c.names)):
        j = i
        while j >= 0 and ref.bone(c.names[j]) is None:
            j = c.parents[j]
        out[i] = ref.bone(c.names[j]) if j >= 0 else 0
    return out


def take_skeleton(c, ref, joints, weights):
    return Character(list(ref.names), ref.parents.copy(), ref.rest.copy(), c.verts, c.normals, c.uv, c.faces,
                     c.face_part, joints, weights, c.parts)


def conform(c, ref, along=False):
    """A rigged body onto the group's skeleton. Returns (character, how far its joints moved, max).
    ALONG: bones of another length stretch only along themselves, keeping the body's girth (a rig
    that splits the spine otherwise than the group's, such as Character Creator's)."""
    mats = wrapmod.pose_transforms(c, ref, along=along)
    moved = [np.linalg.norm(c.pos(n) - ref.pos(n)) for n in c.names if ref.bone(n) is not None]
    c.verts = wrapmod.skin(c.verts, c.joints, c.weights, mats)
    lin = sum(c.weights[:, q, None, None] * mats[c.joints[:, q], :3, :3] for q in range(4))
    n = np.einsum("nij,nj->ni", np.linalg.inv(lin).transpose(0, 2, 1), c.normals)
    c.normals = n / np.linalg.norm(n, axis=1, keepdims=True).clip(1e-12)
    j, w = top4(dense_weights(group_bone(c, ref)[c.joints], c.weights, len(ref.names)))
    return take_skeleton(c, ref, j, w), max(moved)


def surface_samples(verts, faces, n, seed=3):
    mesh = trimesh.Trimesh(verts, faces, process=False)
    pts, fi = trimesh.sample.sample_surface(mesh, n, seed=seed)
    return pts, mesh.face_normals[fi], fi


def subtree(ref, name):
    root = ref.bone(name)
    return [i for i in range(len(ref.names)) if root in ref.ancestors(i)]


def rotation_about(axis, angle):
    axis = axis / np.linalg.norm(axis)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k


def about(pivot, r):
    m = np.eye(4)
    m[:3, :3] = r
    m[:3, 3] = pivot - r @ pivot
    return m


def target_tips(tv, tf, region, wrist, w, thumb_near):
    """The fingertips of the target hand: the points of the hand farthest from the wrist along its
    surface (local maxima of the geodesic distance, at least TIP_APART from each other). Returns
    {finger: point}, the thumb the one nearest thumb_near, the others in order along w (from the
    little finger to the index), or None if the hand does not show five tips."""
    idx = np.flatnonzero(region)
    if len(idx) < 50:
        return None
    local = -np.ones(len(tv), int)
    local[idx] = np.arange(len(idx))
    f = tf[region[tf].all(1)]
    e = np.r_[f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]
    a, b = local[e[:, 0]], local[e[:, 1]]
    lens = np.linalg.norm(tv[e[:, 0]] - tv[e[:, 1]], axis=1)
    g = sp.coo_matrix((lens, (a, b)), shape=(len(idx), len(idx))).tocsr()
    v = tv[idx]
    seeds = np.flatnonzero(np.linalg.norm(v - wrist, axis=1) < 0.025)
    if len(seeds) == 0:
        return None
    dist = csgraph.dijkstra(g, directed=False, indices=seeds, min_only=True)
    dist[~np.isfinite(dist)] = -1
    tree = cKDTree(v)
    peaks = [k for k in np.argsort(-dist) if dist[k] > 0.03
             and dist[k] >= dist[tree.query_ball_point(v[k], TIP_APART)].max()]
    tips, apart = [], np.full(len(idx), np.inf)    # apart: surface distance to the nearest kept tip
    for k in peaks:
        if apart[k] > TIP_GEODESIC:                 # another finger: the surface between dips back
            tips.append(k)
            apart = np.minimum(apart, csgraph.dijkstra(g, directed=False, indices=k))
    if len(tips) < 5:
        return None
    th = min(tips, key=lambda k: np.linalg.norm(v[k] - thumb_near))
    four = sorted(sorted((k for k in tips if k != th), key=lambda k: -dist[k])[:4], key=lambda k: v[k] @ w)
    out = {"Thumb": v[th]}
    out.update({f: v[k] for f, k in zip(("Little", "Ring", "Middle", "Index"), four)})
    return out


def fit_fingers(ref, s, mats, posed, joint, dom, used, faces, pts, pn, tv, tf, log):
    """Pose the reference's fingers onto the target hand's. The limb fit places the hand as one
    block; fingers spread or curled differently would otherwise take the wrong finger's weights.
    1. Coarse: each finger in turn, from the middle out, is shifted across the hand, swung sideways
       (about the palm normal) and curled (every joint bent alike about the hand's width) over a
       grid, keeping the pose that best matches the whole hand both ways (reference hand to target
       hand and back) and puts its tip nearest the target's tip of the same finger (target_tips),
       so fingers keep their order across the hand.
    2. Fine: each segment, parents first, is turned (and scaled a little) onto its nearest target
       points facing the same way, as the limbs are."""
    hand = ref.bone(f"{s}Hand")
    hand_sub = subtree(ref, f"{s}Hand")
    mask = np.zeros(len(dom), bool)
    mask[used] = True
    hand_v = np.flatnonzero(mask & np.isin(dom, hand_sub))
    x = posed(mats)
    # the target's hand: points nearer to the reference hand than to the rest of the reference
    near_d, near_i = cKDTree(x[used]).query(pts, workers=-1)
    in_hand = np.isin(used[near_i], hand_v) & (near_d < 0.03)
    th, thn = pts[in_hand], pn[in_hand]
    if len(th) < 200:
        log(f"    {s} fingers: too few target points on the hand ({len(th)}), left as the hand placed them")
        return mats
    th_tree = cKDTree(th)

    def score(m, tip=None, goal=None):
        xa = posed(m)
        xv = xa[hand_v]
        d1, _ = th_tree.query(xv, workers=-1)
        d2, _ = cKDTree(xv).query(th, workers=-1)
        return d1.mean() + d2.mean() + (0 if goal is None else TIP_WEIGHT * np.linalg.norm(xa[tip] - goal))

    fingers = [[f"{s}{f}{seg}" for seg in (("Metacarpal", "Proximal", "Distal") if f == "Thumb"
                                           else ("Proximal", "Intermediate", "Distal"))]
               for f in ("Middle", "Index", "Ring", "Little", "Thumb")]     # from the middle out
    fingers = [[n for n in chain if ref.bone(n) is not None] for chain in fingers]
    fingers = [chain for chain in fingers if chain]
    before = score(mats)
    # each reference finger's tip: the vertex of its last segment farthest from that segment's joint
    tip_of = {}
    for chain in fingers:
        vs = np.flatnonzero(mask & (dom == ref.bone(chain[-1])))
        if len(vs):
            tip_of[chain[0]] = vs[np.argmax(np.linalg.norm(x[vs] - joint(mats, chain[-1]), axis=1))]
    tv_near_d, tv_near_i = cKDTree(x[used]).query(tv, workers=-1)
    region = np.isin(used[tv_near_i], hand_v) & (tv_near_d < 0.03)
    hp = joint(mats, f"{s}Hand")
    w0 = joint(mats, f"{s}IndexProximal") - joint(mats, f"{s}LittleProximal")
    thumb_tip = x[tip_of[f"{s}ThumbMetacarpal"]] if f"{s}ThumbMetacarpal" in tip_of else hp
    tips = target_tips(tv, tf, region, hp, w0, thumb_tip)
    if tips is None:
        log(f"    {s} fingers: five fingertips not found on the target hand, fitted by shape alone")
    for sweep in range(2):
        hp = joint(mats, f"{s}Hand")
        y = joint(mats, f"{s}MiddleProximal") - hp
        y /= np.linalg.norm(y)
        w = joint(mats, f"{s}IndexProximal") - joint(mats, f"{s}LittleProximal")
        w -= y * (w @ y)
        w /= np.linalg.norm(w)
        n = np.cross(w, y)
        span = 1.0 if sweep == 0 else 0.4
        for chain in fingers:
            root = chain[0]
            sub = subtree(ref, root)
            p = joint(mats, root)
            finger_name = next(f for f in FINGERS if f in root)
            tip, goal = (tip_of.get(root), tips[finger_name]) if tips and root in tip_of else (None, None)
            best = (score(mats, tip, goal), mats)
            for shift in np.arange(-SHIFT, SHIFT + 1e-9, SHIFT / 3) * span:
                for a in np.radians(np.arange(-30, 31, 10)) * span:
                    for b in np.radians(np.arange(-20, 61, 10)) * span:
                        m = mats.copy()
                        move = about(p, rotation_about(w, b) @ rotation_about(n, a))
                        move[:3, 3] += shift * w
                        m[sub] = move @ m[sub]
                        hinge = move[:3, :3] @ w
                        for seg in chain[1:]:           # the curl bends every joint of the finger
                            m[subtree(ref, seg)] = about(joint(m, seg), rotation_about(hinge, b)) @ m[subtree(ref, seg)]
                        sc = score(m, tip, goal)
                        if sc < best[0]:
                            best = (sc, m)
            mats = best[1]
    coarse = score(mats)
    for _ in range(4):
        x = posed(mats)
        xn = wrapmod.vertex_normals(x, faces)
        for chain in fingers:
            for name in chain:
                sel = np.isin(dom, subtree(ref, name)) & mask
                d, j = th_tree.query(x[sel], k=8, workers=-1)
                ok = np.einsum("nj,nkj->nk", xn[sel], thn[j]) > 0.5
                pick = np.argmax(ok, 1)
                good = ok[np.arange(len(pick)), pick] & (d[np.arange(len(pick)), pick] < 0.015)
                if good.sum() < 8:
                    continue
                src = x[sel][good]
                dst = th[j[np.arange(len(pick)), pick]][good]
                p = joint(mats, name)
                base = name == chain[0]                 # the finger's base may also shift
                o = (src.mean(0), dst.mean(0)) if base else (p, p)
                u, v = src - o[0], dst - o[1]
                uu, _, vt = np.linalg.svd(u.T @ v)
                r = vt.T @ uu.T
                if np.linalg.det(r) < 0:
                    vt[-1] *= -1
                    r = vt.T @ uu.T
                if np.degrees(np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1))) > 25:
                    continue                            # a jump that large is a wrong match
                sc = np.clip(np.sum(v * (u @ r.T)) / np.sum(u * u), *FINGER_SCALE)
                move = about(o[0], r * sc)
                if base:
                    step = o[1] - o[0]
                    move[:3, 3] += step * min(1.0, 0.01 / max(np.linalg.norm(step), 1e-12))
                sub = subtree(ref, name)
                mats[sub] = move @ mats[sub]
                x = posed(mats)
    log(f"    {s} fingers fitted: hand mismatch {before * 1000:.1f} -> {coarse * 1000:.1f} (coarse) -> {score(mats) * 1000:.1f} mm")
    return mats


def rig(target, ref, log=print):
    """target: an unrigged body (Character) already placed on the group's seam (its Neck rest set).
    ref: the group's reference body on its skeleton. Returns target on the group's skeleton."""
    tv, tf = target.verts, target.faces
    pts, pn, _ = surface_samples(tv, tf, 200_000)
    tree = cKDTree(pts)
    keep = ~(dense_weights(ref.joints, ref.weights, len(ref.names))[:, [ref.bone(e) for e in ("LeftEye", "RightEye")
                                                                       if ref.bone(e) is not None]].sum(1) > 0.5)
    welded, wpos = weld(ref.verts)
    faces = welded[ref.faces]
    faces = faces[keep[ref.faces].all(1)]
    first = np.zeros(len(wpos), int)
    first[welded] = np.arange(len(welded))
    rj, rw = ref.joints[first], ref.weights[first]
    nb = len(ref.names)
    dom = rj[np.arange(len(rj)), rw.argmax(1)]

    # 1. the whole reference, moved so its Neck lands on the target's Neck
    a = target.rest[target.bone("Neck")] @ np.linalg.inv(ref.rest[ref.bone("Neck")])
    mats = np.repeat(a[None], nb, 0)
    forward = target.rest[target.bone("Neck")][:3, 2]
    joint = lambda m, name: (m[ref.bone(name)] @ np.r_[ref.pos(name), 1])[:3]
    posed = lambda m: wrapmod.skin(wpos, rj, rw, m)
    used = np.unique(faces)

    def chamfer(x):
        d1, _ = tree.query(x[used], workers=-1)
        d2, _ = cKDTree(x[used]).query(pts[::4], workers=-1)
        return d1.mean() + d2.mean()

    # 2. the arms and legs: a coarse turn about the forward axis, then bone by bone
    for chain in CHAINS:
        sub = subtree(ref, chain[0])
        best = None
        for ang in COARSE:
            m = mats.copy()
            turn = about(joint(mats, chain[0]), rotation_about(forward, ang))
            m[sub] = turn @ m[sub]
            score = chamfer(posed(m))
            if best is None or score < best[0]:
                best = (score, m, ang)
        mats = best[1]
        log(f"    {chain[0]}: turned {np.degrees(best[2]):+.0f} degrees")
    for _ in range(8):
        x = posed(mats)
        xn = wrapmod.vertex_normals(x, faces)
        for chain in CHAINS:
            for name in chain:
                sub = subtree(ref, name)
                sel = np.isin(dom, sub)
                sel[np.setdiff1d(np.arange(len(sel)), used)] = False
                d, j = tree.query(x[sel], k=8, workers=-1)
                ok = np.einsum("nj,nkj->nk", xn[sel], pn[j]) > 0.5
                pick = np.argmax(ok, 1)
                good = ok[np.arange(len(pick)), pick] & (d[np.arange(len(pick)), pick] < 0.08)
                if good.sum() < 20:
                    continue
                src = x[sel][good]
                dst = pts[j[np.arange(len(pick)), pick]][good]
                p = joint(mats, name)
                u, v = src - p, dst - p
                h = u.T @ v
                uu, _, vt = np.linalg.svd(h)
                r = vt.T @ uu.T
                if np.linalg.det(r) < 0:
                    vt[-1] *= -1
                    r = vt.T @ uu.T
                s = np.clip(np.sum(v * (u @ r.T)) / np.sum(u * u), *SCALE)
                m = about(p, r * s)
                mats[sub] = m @ mats[sub]
                x = posed(mats)
    for s in ("Left", "Right"):
        if ref.bone(f"{s}Hand") is not None:
            mats = fit_fingers(ref, s, mats, posed, joint, dom, used, faces, pts, pn, tv, tf, log)
    x = posed(mats)
    d, _ = tree.query(x[used], workers=-1)
    log(f"    reference posed onto the body: surface distance median {np.median(d) * 1000:.1f} mm, "
        f"95% {np.quantile(d, 0.95) * 1000:.1f} mm")

    # 3. wrap the posed reference onto the body's surface
    tmesh = trimesh.Trimesh(tv, tf, process=False)
    sub_faces = np.searchsorted(used, faces)
    fit = wrapmod.wrap(x[used], sub_faces, tmesh, stiffness=(40, 15, 6, 3), steps=3,
                       max_dist=(0.06, 0.012), log=log)

    # 4. weights: each body vertex takes the nearest wrapped point facing its way
    sp, sn, sfi = surface_samples(fit, sub_faces, 400_000, seed=5)
    tri = fit[sub_faces[sfi]]
    bary = trimesh.triangles.points_to_barycentric(tri, sp)
    dense_ref = dense_weights(rj[used], rw[used], nb)
    sw = np.einsum("nk,nkb->nb", bary, dense_ref[sub_faces[sfi]])
    stree = cKDTree(sp)
    tn = wrapmod.vertex_normals(tv, tf)
    d, j = stree.query(tv, k=16, workers=-1)
    ok = np.einsum("nj,nkj->nk", tn, sn[j]) > 0.3
    pick = np.where(ok.any(1), np.argmax(ok, 1), 0)
    chosen = j[np.arange(len(tv)), pick]
    dist = d[np.arange(len(tv)), pick]
    jt, wt = top4(sw[chosen].clip(0))
    log(f"    weights from the wrapped reference: nearest point median {np.median(dist) * 1000:.1f} mm, "
        f"95% {np.quantile(dist, 0.95) * 1000:.1f} mm")

    # 5. unpose: each body vertex back through its own blend of the fitted bone transforms
    blend = sum(wt[:, q, None, None] * mats[jt[:, q]] for q in range(4))
    inv = np.linalg.inv(blend)
    verts = np.einsum("nij,nj->ni", inv, np.c_[tv, np.ones(len(tv))])[:, :3]
    nrm = np.einsum("nij,nj->ni", blend[:, :3, :3].transpose(0, 2, 1), target.normals)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True).clip(1e-12)
    out = Character(list(ref.names), ref.parents.copy(), ref.rest.copy(), verts, nrm, target.uv, target.faces,
                    target.face_part, jt, wt, target.parts)
    return out
