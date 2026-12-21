"""Fit a template mesh onto a target surface: pose by skeleton, then non-rigid wrap.

pose_to(): moves the template's vertices with its skin weights so its bones line up with the
target's bones (linear blend skinning). Each standard bone turns to point at the target's
corresponding child and scales by the bone-length ratio.

wrap(): non-rigid fit. Each step pulls template vertices to the nearest compatible point on the
target surface while a Laplacian term keeps the template's own shape detail; the stiffness drops
step by step (as in optimal-step non-rigid ICP). Fixed vertices stay exactly where they are put,
and landmarks (a group of template vertices whose centre must land on a point) steer features
such as the eyes.
"""

import numpy as np
import scipy.sparse as sp
import trimesh
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

from character import components

# Which child decides each standard bone's direction.
CHILD = {
    "Hips": "Spine", "Spine": "Chest", "Chest": "UpperChest", "UpperChest": "Neck", "Neck": "Head",
    "Head": "HeadTop",
    "LeftUpperLeg": "LeftLowerLeg", "LeftLowerLeg": "LeftFoot", "LeftFoot": "LeftToes",
    "RightUpperLeg": "RightLowerLeg", "RightLowerLeg": "RightFoot", "RightFoot": "RightToes",
}
for s in ("Left", "Right"):
    CHILD.update({f"{s}Shoulder": f"{s}UpperArm", f"{s}UpperArm": f"{s}LowerArm", f"{s}LowerArm": f"{s}Hand",
                  f"{s}Hand": f"{s}MiddleProximal",
                  f"{s}ThumbMetacarpal": f"{s}ThumbProximal", f"{s}ThumbProximal": f"{s}ThumbDistal"})
    for f in ("Index", "Middle", "Ring", "Little"):
        CHILD.update({f"{s}{f}Proximal": f"{s}{f}Intermediate", f"{s}{f}Intermediate": f"{s}{f}Distal"})


def rotation_between(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), float(np.dot(a, b))
    if c < -0.999999:
        axis = np.cross(a, [1, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1, 0])
        axis /= np.linalg.norm(axis)
        return 2 * np.outer(axis, axis) - np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def pose_transforms(template, target, along=False):
    """Per template bone: a 4x4 taking the template's bind pose to the target's. ALONG: a bone of
    another length is stretched only along itself, so the body around it keeps its girth (two rigs
    that split the spine differently would otherwise pinch and swell it); a leaf takes only its
    parent's turn."""
    out = np.array([np.eye(4) for _ in template.names])
    done = np.zeros(len(template.names), bool)

    def solve(i):
        if done[i]:
            return out[i]
        name = template.names[i]
        child = CHILD.get(name)
        p_t, p_s = template.pos(name), target.pos(name)
        parent = template.parents[i]
        if p_s is None:                                       # not in the target: follow the parent
            out[i] = solve(parent) if parent >= 0 else np.eye(4)
        elif name == "Head" and all(c.pos(e) is not None for c in (template, target) for e in ("LeftEye", "RightEye", "Neck")):
            # Rigs disagree on where the head bone and its tip sit; the eyes do not. Turn and
            # scale the head so its eyes land on the target's eyes.
            def frame(c):
                left, right, neck = c.pos("LeftEye"), c.pos("RightEye"), c.pos("Neck")
                mid = (left + right) / 2
                x = (left - right) / np.linalg.norm(left - right)
                up = mid - neck
                z = np.cross(x, up)
                z /= np.linalg.norm(z)
                return np.c_[x, np.cross(z, x), z], mid, np.linalg.norm(left - right)
            ft, mt, wt = frame(template)
            fs, ms, ws = frame(target)
            r, s = fs @ ft.T, ws / wt
            m = np.eye(4)
            m[:3, :3] = r * s
            m[:3, 3] = ms - (r * s) @ mt
            out[i] = m
        else:
            if child and template.pos(child) is not None and target.pos(child) is not None:
                d_t, d_s = template.pos(child) - p_t, target.pos(child) - p_s
                r = rotation_between(d_t, d_s)
                s = np.linalg.norm(d_s) / max(np.linalg.norm(d_t), 1e-9)
                u = d_t / max(np.linalg.norm(d_t), 1e-9)
                lin = r @ (np.eye(3) + (s - 1) * np.outer(u, u)) if along else r * s
            else:                                             # leaf: keep the parent's turn and scale
                pm = solve(parent) if parent >= 0 else np.eye(4)
                s = np.cbrt(abs(np.linalg.det(pm[:3, :3])))
                if along:
                    uu, _, vt = np.linalg.svd(pm[:3, :3])
                    lin = uu @ vt
                else:
                    lin = pm[:3, :3]
            m = np.eye(4)
            m[:3, :3] = lin
            m[:3, 3] = p_s - lin @ p_t
            out[i] = m
        done[i] = True
        return out[i]

    for i in range(len(template.names)):
        solve(i)
    return out


def skin(verts, joints, weights, mats):
    hom = np.c_[verts, np.ones(len(verts))]
    return sum(weights[:, k:k + 1] * np.einsum("nij,nj->ni", mats[joints[:, k]], hom)[:, :3] for k in range(4))


def laplacian(n, faces):
    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    e = np.unique(np.sort(e, 1), axis=0)
    a = sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n))
    a = ((a + a.T) > 0).astype(float)
    deg = np.asarray(a.sum(1)).ravel()
    return sp.diags(deg) - a


def vertex_normals(verts, faces):
    fn = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
    n = np.zeros_like(verts)
    for k in range(3):
        np.add.at(n, faces[:, k], fn)
    return n / np.linalg.norm(n, axis=1, keepdims=True).clip(1e-12)


def nearest_facing(tree, pts, pnormals, x, nx, limit, k=8):
    """The nearest target sample facing the same way as nx, within limit. (distance, index or -1)."""
    d, j = tree.query(x, k=k, workers=-1)
    good = (np.einsum("nj,nkj->nk", nx, pnormals[j]) > 0.3) & (d < limit)
    first = np.argmax(good, 1)
    rows = np.arange(len(x))
    found = good[rows, first]
    return np.where(found, d[rows, first], np.inf), np.where(found, j[rows, first], -1)


def outermost(tree, pts, pnormals, x, nx, limit, reach=(0.0, 0.01, 0.02, 0.03), side=0.004):
    """For each query point x with outward normal nx: the target surface point on the line along
    nx that lies furthest out, up to max(reach). With layered sources (a shirt under an open
    jacket, skin under a sleeve) this picks the visible layer, without sliding sideways.
    Returns (distance, sample index or -1)."""
    rows = np.arange(len(x))
    best_j = -np.ones(len(x), int)
    best_out = np.full(len(x), -np.inf)
    for r in reach:
        _, j = tree.query(x + nx * r, workers=-1)
        v = pts[j] - x
        along = np.sum(v * nx, 1)
        lateral = np.linalg.norm(v - along[:, None] * nx, axis=1)
        ok = (lateral < np.maximum(side, 0.5 * np.abs(along).clip(0, side * 2))) & (np.sum(nx * pnormals[j], 1) > 0.3) \
            & (np.linalg.norm(v, axis=1) < limit) & (along > best_out)
        best_j = np.where(ok, j, best_j)
        best_out = np.where(ok, along, best_out)
    d0, j0 = tree.query(x, workers=-1)
    fallback = (best_j < 0) & (d0 < limit) & (np.sum(nx * pnormals[j0], 1) > 0.3)
    best_j = np.where(fallback, j0, best_j)
    d = np.where(best_j >= 0, np.linalg.norm(pts[np.maximum(best_j, 0)] - x, axis=1), np.inf)
    return d, best_j


LOOSE = 1e-6                 # holds an island of the template that matches nothing where it started


def wrap(verts, faces, target, fixed=None, landmarks=(), stiffness=(50, 20, 8, 3, 1.5, 0.8),
         steps=4, samples=400_000, max_dist=(0.12, 0.02), data_weight=None, layered=None, log=print):
    """verts, faces: welded template. target: trimesh.Trimesh. fixed: {vertex index: position}.
    landmarks: [(vertex indices, point)]. data_weight: per vertex, how strongly it is pulled to
    the target (0 = only follows its neighbours). layered: per vertex, whether the target may have
    layers there (clothing): those vertices match the outermost layer, the rest the nearest
    surface. Returns fitted vertices."""
    layered = np.zeros(len(verts), bool) if layered is None else np.asarray(layered, bool)
    dw = np.ones(len(verts)) if data_weight is None else np.asarray(data_weight, float)
    n = len(verts)
    pts, fidx = trimesh.sample.sample_surface(target, samples, seed=3)
    tnormals = target.face_normals[fidx]
    tree = cKDTree(pts)
    lap = laplacian(n, faces)
    ltl = (lap.T @ lap).tocsr()
    island = components(n, faces)
    x0 = verts.copy()
    x = verts.copy()
    fixed = fixed or {}
    fi = np.array(list(fixed), int)
    fp = np.array([fixed[i] for i in fi]) if len(fi) else np.zeros((0, 3))
    if len(fi):
        x[fi] = fp
    big = 1e4
    rows = []
    for idx, point in landmarks:
        a = sp.coo_matrix((np.full(len(idx), 1 / len(idx)), (np.zeros(len(idx), int), idx)), (1, n)).tocsr()
        rows.append((a, np.asarray(point, float)))
    total = len(stiffness) * steps
    for k, alpha in enumerate(np.repeat(stiffness, steps)):
        limit = max_dist[0] * (max_dist[1] / max_dist[0]) ** (k / max(total - 1, 1))
        nx = vertex_normals(x, faces)
        d, j = nearest_facing(tree, pts, tnormals, x, nx, limit)
        if layered.any():
            do, jo = outermost(tree, pts, tnormals, x[layered], nx[layered], limit)
            d[layered], j[layered] = do, jo
        ok = j >= 0
        j = np.where(ok, j, 0)
        # reverse matches pull the template into extremities the forward pass misses; points
        # under the current surface (inner layers of clothing, skin under a sleeve) are ignored
        back = cKDTree(x)
        sel = np.random.default_rng(k).choice(len(pts), min(len(pts), 4 * n), replace=False)
        db, jb = back.query(pts[sel], workers=-1)
        okb = (db < limit) & (np.sum(nx[jb] * tnormals[sel], 1) > 0.3) \
            & (np.sum((pts[sel] - x[jb]) * nx[jb], 1) > -0.005)
        w = ok.astype(float)
        target_pos = np.where(ok[:, None], pts[j], 0) * w[:, None]
        wb = np.bincount(jb[okb], minlength=n).astype(float) * 0.5
        target_pos += np.stack([np.bincount(jb[okb], pts[sel][okb][:, c], minlength=n) for c in range(3)], 1) * 0.5
        w, wb = w * dw, wb * dw
        target_pos *= dw[:, None]
        wt = w + wb
        loose = np.where(np.bincount(island, wt)[island] == 0, LOOSE, 0.0)
        a = alpha * ltl + sp.diags(wt + loose)
        rhs = alpha * (ltl @ x0) + target_pos + loose[:, None] * x0
        if len(fi):
            a = a + sp.coo_matrix((np.full(len(fi), big), (fi, fi)), (n, n))
            rhs[fi] += big * fp
        for row, point in rows:
            a = a + big * 0.01 * (row.T @ row)
            rhs += big * 0.01 * np.asarray(row.T.toarray() * point[None, :])
        x = spsolve(a.tocsc(), rhs)
        if (k + 1) % steps == 0:
            dd, _ = tree.query(x, workers=-1)
            log(f"    stiffness {alpha:>5}: matched {ok.mean():.0%}, distance to target median "
                f"{np.median(dd) * 1000:.1f} mm, 95% {np.quantile(dd, 0.95) * 1000:.1f} mm")
    return x
