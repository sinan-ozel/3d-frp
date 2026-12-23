"""A head without its hair: the group's own head, shaped and coloured like a recovered scan.

  ./run dehair NAME [--group packs/core/groups/female_medium_humanoid_m] [--reference young_human]

Scans and generated people have their hair in the same surface as the head, so `human_group head`
keeps it. This replaces heads/NAME with the group's reference head (the head of the contract's
source, with eyes, teeth, eyelids and the group's expressions) fitted to the scan's face:

1. The reference head is placed on the scan's face (scale, turn and offset, from the face alone).
2. The scan is cut down to its face: what lies over the reference's scalp, ears and nape, or stands
   well out from its skin (hair over the forehead or cheeks), is left out.
3. The reference's skin is wrapped onto that face. Its scalp, ears and nape are not pulled to
   anything, so they follow the face smoothly. The neck band stays exactly as it is, so the head
   still meets the neck contract. Eyes, teeth and the inside of the mouth move with the skin
   around them, and so do their bones.
4. The face texture is baked from the scan onto the reference's UVs. Where nothing of the scan's
   skin lies (scalp, ears, the back of the neck) the reference's own texture is kept, tinted to
   the scan's skin.

The scan's head as `human_group head` wrote it is kept in build/heads_scan/<group>/NAME/, and read
from there when this runs again. Hair is an asset of its own (docs/formats/hair.md).
"""

import argparse
import shutil
import sys
from pathlib import Path

import json
import numpy as np
import trimesh
import yaml
from PIL import Image
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph
from scipy.spatial import cKDTree

import human_group as hg
import textures
import wrap as wrapmod
from character import components, face_normals_to_vertex, load_cooked, load_extras, load_morphs, submesh, weld, write_glb
from meshio import sample
from sliders import similarity
from uv_transfer import rasterize as rasterize_square

GROUP = Path("packs/core/groups/female_medium_humanoid_m")
SCANS = Path("build/heads_scan")
STANDS_OUT = 0.015        # scan surface this far outside the placed reference's skin is hair
MATCH = 0.004             # a texel takes the scan's colour where the scan lies this near
SCALE = (0.85, 1.15)      # how much larger or smaller the scan's face may be than the reference's
CHROMA_FLOOR = 0.008      # the least spread of the cheeks' chroma counted on
HAIR_CHROMA = 6.0         # how unlike the cheeks a colour must be to count as hair (Mahalanobis, in chroma)
HAIR_MARGIN = 0.005       # scan triangles this near hair are left out too: their colour is mixed
INSIDE = 0.002            # metres the mouth is kept under the skin
INNER_RED = 0.3           # a UV island of the reference this much redder than green is inside the mouth or eyelids
JOIN = 0.003              # triangles this near each other are one piece (or 1.5 edges, on a coarse scan)
EDGE = 0.01               # metres over which the scan's colour fades out at the edge of its face
RAMP = 0.012             # metres over which the face gives way to the scalp
LIDS = (0.016, 0.008)    # the eyelids, this near an eyeball's centre, keep the reference's shape (and fade out over the second)
LID_COLOUR = (0.013, 0.005)  # and this near, the reference's colour: a scan's eyes are painted, and rarely where its lids are


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def head_local(c, p):
    h = c.rest[c.bone("Head")]
    return (p - h[:3, 3]) @ h[:3, :3]


def face_weight(loc):
    """1 on the face, 0 on the scalp, ears and nape; in the Head bone's frame of the reference
    (Y up the head, Z forward, X to its left; the eyes 3 cm above the bone and 9.4 cm before it)."""
    x, y, z = loc[:, 0], loc[:, 1], loc[:, 2]
    # the hairline: across the forehead 7 cm above the eyes, at the temples down to their height,
    # and behind the ears down to the nape
    line = 0.10 - 0.06 * smoothstep((0.085 - z) / 0.06) - 0.12 * smoothstep((0.02 - z) / 0.04)
    face = smoothstep((line - y) / RAMP)
    ears = smoothstep((np.abs(x) - 0.062) / 0.008) * smoothstep((0.045 - z) / 0.02)
    return face * (1 - ears)


VIEW = (0.14, 0.02, 560)      # the front view: half its width and its centre's height above the Head bone (m), pixels


def front_view(verts, faces, uv, image, head):
    """The head seen from straight in front, in the Head bone's frame: per pixel, the point seen
    (or nan) and its colour."""
    half, mid, n = VIEW
    loc = (verts - head[:3, 3]) @ head[:3, :3]
    scr = np.c_[(loc[:, 0] + half) / (2 * half), (loc[:, 1] - mid + half) / (2 * half)]
    m = trimesh.Trimesh(np.c_[scr, np.zeros(len(scr))], faces, process=False)
    m.visual = trimesh.visual.TextureVisuals(uv=scr)
    ys, xs, tf, tb = rasterize_square(m, n)
    z = np.einsum("nk,nk->n", tb, loc[faces[tf]][:, :, 2])
    order = np.lexsort((-z, ys * n + xs))
    key = (ys * n + xs)[order]
    sel = order[np.r_[True, key[1:] != key[:-1]]]
    ys, xs, tf, tb = ys[sel], xs[sel], tf[sel], tb[sel]
    point = np.full((n, n, 3), np.nan)
    point[ys, xs] = np.einsum("nk,nkj->nj", tb, loc[faces[tf]])
    colour = np.zeros((n, n, 3))
    t_uv = np.einsum("nk,nkj->nj", tb, uv[faces[tf]])
    colour[ys, xs] = sample(image, np.c_[t_uv[:, 0], 1 - t_uv[:, 1]])
    return {"point": point, "colour": colour, "head": head}


def box(a, r):
    """Mean over a (2r+1)-pixel square; nan where the square has no value."""
    ok = np.isfinite(a)
    v = np.where(ok, a, 0.0)
    out = []
    for arr in (v, ok.astype(float)):
        c = arr.cumsum(0).cumsum(1)
        c = np.pad(c, ((1, 0), (1, 0)))
        n = arr.shape[0]
        i0, i1 = np.clip(np.arange(n) - r, 0, n), np.clip(np.arange(n) + r + 1, 0, n)
        out.append(c[i1][:, i1] - c[i0][:, i1] - c[i1][:, i0] + c[i0][:, i0])
    return np.where(out[1] > 0, out[0] / np.maximum(out[1], 1e-9), np.nan)


def landmarks(view):
    """Nose tip (the point furthest forward near the middle), the eyes (the darkest spots either
    side above it) and the middle of the mouth (the reddest spot below it), as points in the
    reference's frame."""
    p, col = view["point"], view["colour"]
    half, mid, n = VIEW
    px = 2 * half / n
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    window = np.isfinite(z) & (np.abs(x) < 0.025) & (y > -0.07) & (y < 0.08)
    bright = col.mean(-1)
    if window.sum() > 50:                  # dark hair hanging over the brow stands further forward than the nose
        window &= bright > 0.45 * np.percentile(bright[window], 90)
    # the nose tip stands out of the face round it, which the edge of a fringe or a forehead does not
    round_it = int(0.015 / px)
    full = box(np.isfinite(z).astype(float), round_it) > 0.97     # not at the edge of what is seen
    zz = np.where(window & full, 3 * box(z, 2) - 2 * box(z, round_it), -np.inf)   # forward, and standing out
    i, j = np.unravel_index(np.argmax(zz), zz.shape)
    nose = p[i, j]
    lum = box(np.where(np.isfinite(z), col.mean(-1), np.nan), int(0.003 / px))
    out = {"nose": nose}
    for name, side in (("left_eye", 1), ("right_eye", -1)):
        dx = side * (x - nose[0])
        dy = y - nose[1]
        m = np.isfinite(lum) & (dx > 0.014) & (dx < 0.055) & (dy > 0.015) & (dy < 0.048)
        k = np.where(m, lum, np.inf)
        i, j = np.unravel_index(np.argmin(k), k.shape)
        out[name] = p[i, j]
    red = box(np.where(np.isfinite(z), col[..., 0] - 0.5 * (col[..., 1] + col[..., 2]), np.nan), int(0.002 / px))
    dy = y - nose[1]
    m = np.isfinite(red) & (np.abs(x - nose[0]) < 0.03) & (dy < -0.01) & (dy > -0.05)
    if m.sum() > 20:
        cut = np.quantile(red[m], 0.95)
        top = m & (red >= cut)
        c = p[top].mean(0)
        i, j = np.unravel_index(np.nanargmin(np.where(m, np.linalg.norm(p - c, axis=-1), np.nan)), m.shape)
        out["mouth"] = p[i, j]
        # its corners: the ends of the red of the lips, level with the middle
        lips = m & (red >= np.quantile(red[m], 0.85)) & (np.abs(y - p[i, j][1]) < 0.006)
        if lips.sum() > 20:
            xs = np.where(lips, x, np.nan)
            for name, side in (("mouth_left", 1), ("mouth_right", -1)):
                end = np.nanquantile(xs, 0.98 if side > 0 else 0.02)
                k = lips & (np.abs(x - end) < px * 2)
                out[name] = p[k].mean(0)
    head = view["head"]
    return {k: head[:3, :3] @ v + head[:3, 3] for k, v in out.items()}


def turned(frame, yaw, pitch):
    a, b = np.radians(yaw), np.radians(pitch)
    ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    rx = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    out = frame.copy()
    out[:3, :3] = frame[:3, :3] @ ry @ rx
    return out


def skin_round(view, eyes, frame):
    """How little the eyes found look like eyes, 0 to 1 each: dark spots in brighter skin, not dark
    spots in dark hair."""
    pts = view["point"]
    ok = np.isfinite(pts[..., 0])
    lum = view["colour"].mean(-1)
    out = 0.0
    for e in eyes:
        d = np.linalg.norm(np.where(ok[..., None], pts, 1e9)[..., :2] - e[:2], axis=-1)
        spot, ring = lum[d < 0.003], lum[(d > 0.009) & (d < 0.016)]
        if not len(spot) or not len(ring):
            out += 1
            continue
        out += float(np.clip(1.5 - np.median(ring) / max(np.median(spot), 1e-3), 0, 1))
    return out


def facing_landmarks(verts, faces, uv, image, frame, ref=None):
    """Landmarks of a face that may be turned or tilted: seen from several directions round the
    frame's front, the one in which the face looks most frontal (eyes level and either side of the
    nose, the mouth under it, the nose in front of the eyes). Returns (view, landmarks, yaw, pitch)."""
    best = None
    for yaw in (-75, -55, -40, -25, -12, 0, 12, 25, 40, 55, 75):
        for pitch in (-15, 0, 15):
            for up in (-0.04, 0.0, 0.04):           # the face higher or lower than the frame expects
                f = turned(frame, yaw, pitch)
                f[:3, 3] += f[:3, 1] * up
                view = front_view(verts, faces, uv, image, f)
                marks = landmarks(view)
                if not all(np.isfinite(v).all() for v in marks.values()):
                    continue                            # too little of the head in view
                loc = {k: (v - f[:3, 3]) @ f[:3, :3] for k, v in marks.items()}
                le, re, nose = loc["left_eye"], loc["right_eye"], loc["nose"]
                score = abs((le[0] + re[0]) / 2 - nose[0]) + abs(le[1] - re[1])
                score += abs(loc["mouth"][0] - nose[0]) if "mouth" in loc else 0.02
                score += 0.05 * (nose[2] - (le[2] + re[2]) / 2 < 0.01)
                score += abs(le[2] - re[2])                     # a face seen from the front: its eyes equally deep
                span = abs(le[0] - re[0])
                score += 0.05 * (not 0.045 < span < 0.08)       # eyes a face's width apart, not found on hair
                score += 0.0005 * (abs(yaw) + abs(pitch)) / 12  # alike: the way the model was made to face
                score += 0.05 * skin_round(view, [le, re], f)
                if ref is not None:                 # the six points laid out as a face's are: as the reference's
                    names = [k for k in ref if k in marks]
                    a = np.array([ref[k] for k in names])
                    b = np.array([marks[k] for k in names])
                    sc, r, t = similarity(a, b)
                    score += 2 * np.median(np.linalg.norm(sc * a @ r.T + t - b, axis=1)) / max(sc, 1e-6)
                    score += 0.1 * abs(np.log(max(sc, 1e-6)))   # about the reference's size: not a pattern in hair
                if best is None or score < best[0]:
                    best = (score, view, marks, yaw, pitch)
    return best[1:]


def hair_coloured(scan, image, cen, marks, log=print):
    """Per scan triangle: whether its colour is unlike the skin of the cheeks and the bridge of
    the nose (hair lying flat on the forehead, the temples or the neck). Eyes, brows, nose and
    lips are never counted, whatever their colour."""
    uv = scan.uv[scan.faces].mean(1)
    col = sample(image, np.c_[uv[:, 0], 1 - uv[:, 1]])
    lum = col.mean(1)
    chroma = col[:, :2] / col.sum(1, keepdims=True).clip(1e-3)
    le, re, nose = marks["left_eye"], marks["right_eye"], marks["nose"]
    mouth = marks.get("mouth", nose + [0, -0.025, 0])
    across = (le - re) / np.linalg.norm(le - re)
    spots = [e + 0.55 * (mouth - e) + side * 0.012 * across for e, side in ((le, 1), (re, -1))]
    spots.append((le + re) / 2 + 0.3 * (nose - (le + re) / 2))
    d = np.min([np.linalg.norm(cen - p, axis=1) for p in spots], 0)
    sk = d < 0.012
    if sk.sum() < 30:
        log("  warning: too little skin found on the cheeks to tell hair by its colour")
        return np.zeros(len(cen), bool), np.zeros(len(cen), bool)
    mean = chroma[sk].mean(0)
    cov = np.cov(chroma[sk].T) + np.eye(2) * CHROMA_FLOOR ** 2   # evenly coloured skin: blush and shade are no hair
    md = np.sqrt(np.einsum("ni,ij,nj->n", chroma - mean, np.linalg.inv(cov), chroma - mean))
    lm = np.median(lum[sk])
    unlike = (md > HAIR_CHROMA) | (lum < 0.35 * lm) | (lum > 2.0 * lm)
    up = np.cross(across, [0.0, 0.0, 1.0])
    up = -up if up[1] < 0 else up
    # between the outer corners of the eyes, from the brows down to the chin, hair is never told by
    # its colour: hair hanging there stands out from the face, and is found so
    mid = (le + re) / 2
    half = 0.5 * np.linalg.norm(le - re) + 0.01
    rel = cen - mid
    middle = (np.abs(rel @ across) < half) & (rel @ up < 0.02) & (rel @ up > (mouth - mid) @ up - 0.03)
    unlike &= ~middle
    feature = np.zeros(len(cen), bool)
    for e in (le, re):
        feature |= np.linalg.norm(cen - e, axis=1) < 0.016
        feature |= np.linalg.norm(cen - (e + 0.013 * up), axis=1) < 0.02          # the brow
    feature |= np.linalg.norm(cen - mouth, axis=1) < 0.02
    feature |= np.linalg.norm(cen - nose, axis=1) < 0.016
    return unlike & ~feature, feature


def joined(cen, among, seeds, reach=JOIN):
    """Triangles of `among` joined through other triangles of `among` to one of `seeds`: two are
    joined if their centres lie within `reach` of each other, so that hair lying on the skin as a
    shell of its own counts too."""
    sel = np.nonzero(among)[0]
    pairs = cKDTree(cen[sel]).query_pairs(reach, output_type="ndarray")
    adj = sp.coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), (len(sel), len(sel)))
    _, lab = csgraph.connected_components(adj, directed=False)
    good = np.zeros(lab.max() + 1, bool)
    good[lab[seeds[sel]]] = True
    out = np.zeros(len(cen), bool)
    out[sel] = good[lab]
    return out


def visible(scan, head):
    """Per scan triangle: whether it can be seen from some direction in front of or beside the
    head (from above too). The inside of a shell of hair, close over the skull, cannot."""
    half, mid, n = VIEW
    cen = scan.verts[scan.faces].mean(1)
    out = np.zeros(len(cen), bool)
    for yaw in (-100, -60, -30, 0, 30, 60, 100):
        for pitch in (-20, 0, 30):
            a, b = np.radians(yaw), np.radians(pitch)
            ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
            rx = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
            turn = head.copy()
            turn[:3, :3] = head[:3, :3] @ ry @ rx
            v = front_view(scan.verts, scan.faces, scan.uv, np.zeros((2, 2, 3)), turn)
            depth = v["point"][..., 2]
            loc = (cen - turn[:3, 3]) @ turn[:3, :3]
            j = ((loc[:, 0] + half) / (2 * half) * n).astype(int)
            i = ((1 - (loc[:, 1] - mid + half) / (2 * half)) * n).astype(int)
            ok = (i >= 0) & (i < n) & (j >= 0) & (j < n)
            d = np.full(len(cen), np.nan)
            d[ok] = depth[i[ok], j[ok]]
            out |= np.isfinite(d) & (loc[:, 2] > d - 0.002)
    return out


def marked_kept(scan, image, kept, head, path):
    """The scan from the front, with what is kept as its face in colour and the rest dimmed."""
    a = front_view(scan.verts, scan.faces, scan.uv, image, head)
    if not kept.any():
        raise SystemExit("nothing of the scan's face was kept: its face was not found (see the _marks picture)")
    b = front_view(scan.verts, scan.faces[kept], scan.uv, image, head)
    img = np.where(np.isfinite(b["point"][..., :1]), b["colour"], a["colour"] * 0.3)
    Image.fromarray((img * 255).astype(np.uint8)).save(path)


def marked(ref_view, ref_marks, scan_view, scan_marks, path):
    """Both front views side by side with the landmarks found: for checking by eye."""
    tiles = []
    for view, marks in ((ref_view, ref_marks), (scan_view, scan_marks)):
        img = (view["colour"] * 255).astype(np.uint8)
        img[~np.isfinite(view["point"][..., 0])] = 40
        half, mid, n = VIEW
        head = view["head"]
        for p in marks.values():
            loc = (p - head[:3, 3]) @ head[:3, :3]
            j = int((loc[0] + half) / (2 * half) * n)
            i = int((1 - (loc[1] - mid + half) / (2 * half)) * n)
            img[max(i - 4, 0):i + 5, max(j - 1, 0):j + 2] = [0, 255, 0]
            img[max(i - 1, 0):i + 2, max(j - 4, 0):j + 5] = [0, 255, 0]
        tiles.append(img)
    Image.fromarray(np.concatenate(tiles, 1)).save(path)


def rasterize(uv, faces, w, h):
    """Texel centres covered by each UV triangle of a w x h texture: (ys, xs, face, barycentrics)."""
    px = np.stack([uv[:, 0] * w - 0.5, uv[:, 1] * h - 0.5], -1)[faces]       # glTF V runs down the image
    lo = np.floor(px.min(1)).astype(int)
    hi = np.ceil(px.max(1)).astype(int)
    ys, xs, fs, bs = [], [], [], []
    for f in range(len(faces)):
        gx, gy = np.meshgrid(np.arange(lo[f, 0], hi[f, 0] + 1), np.arange(lo[f, 1], hi[f, 1] + 1))
        gx, gy = gx.ravel(), gy.ravel()
        a, b, c = px[f]
        v0, v1 = b - a, c - a
        den = v0[0] * v1[1] - v1[0] * v0[1]
        if abs(den) < 1e-12:
            continue
        dx, dy = gx - a[0], gy - a[1]
        w1 = (dx * v1[1] - v1[0] * dy) / den
        w2 = (v0[0] * dy - dx * v0[1]) / den
        w0 = 1 - w1 - w2
        m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6) & (gx >= 0) & (gy >= 0) & (gx < w) & (gy < h)
        ys.append(gy[m]); xs.append(gx[m]); fs.append(np.full(m.sum(), f)); bs.append(np.stack([w0[m], w1[m], w2[m]], 1))
    return np.concatenate(ys), np.concatenate(xs), np.concatenate(fs), np.concatenate(bs)


def surface_colour(scan, image, tree, pts, pn, fidx, q, qn, limit):
    """The scan's colour, and how far away it is, at the scan surface nearest each query point
    facing its way."""
    d, near = wrapmod.nearest_facing(tree, pts, pn, q, qn, limit)
    found = near >= 0
    near = np.maximum(near, 0)
    face = fidx[near]
    tri = scan.verts[scan.faces[face]]
    bary = trimesh.triangles.points_to_barycentric(tri, trimesh.triangles.closest_point(tri, q)).clip(0, None)
    bary /= bary.sum(1, keepdims=True).clip(1e-12)
    uv = np.einsum("nk,nkj->nj", bary, scan.uv[scan.faces[face]])
    col = sample(image, np.c_[uv[:, 0], 1 - uv[:, 1]])
    return col, np.where(found, d, np.inf), face


def source_head(source, facing, eye_span, log=print, ref=None):
    """The head of a whole downloaded person (unrigged, Y up, facing +Z turned by `facing`
    degrees): its triangles near the head, its one texture, and a frame for seeing its face from
    the front: at about the height of the ears, Z forward. Scaled so its eyes are eye_span apart."""
    c = textures.merge(textures.drop_clear(hg.load_unrigged(source)))
    used = np.bincount(c.face_part, minlength=len(c.parts))
    image_of = next((c.parts[i].image for i in np.argsort(-used) if used[i] and c.parts[i].image is not None), None)
    if image_of is None:
        raise SystemExit(f"{source}: no texture")
    textured = np.array([p.image == image_of for p in c.parts])[c.face_part]
    a = np.radians(-facing)
    turn = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    v = c.verts @ turn.T
    # a whole person (more than twice as tall as wide) is made 1.7 m tall; a head or a bust is made
    # 0.25 m from its top to its bottom, a first guess that the eyes then set right
    tall = np.ptp(v[:, 1]) > 2 * max(np.ptp(v[:, 0]), np.ptp(v[:, 2]))
    k = (1.7 if tall else 0.25) / np.ptp(v[:, 1])
    placed = np.eye(4)                       # where the file's points went: v = placed applied to them
    placed[:3, :3] = turn * k
    placed[1, 3] = -v[:, 1].min() * k
    v = (v - [0, v[:, 1].min(), 0]) * k
    frame = np.eye(4)
    for _ in range(3):                       # the head from the top; then again at the eyes' scale
        top = v[:, 1].max()
        crown = v[v[:, 1] > top - 0.04]
        frame[:3, 3] = [np.median(crown[:, 0]), top - 0.14, np.median(crown[:, 2])]
        near = (np.linalg.norm(v[c.faces] - frame[:3, 3], axis=-1) < 0.3).all(1) & textured
        _, marks, _, _ = facing_landmarks(v, c.faces[near], c.uv, np.asarray(Image.open(image_of).convert("RGB"), np.float32) / 255, frame, ref)
        span = np.linalg.norm(marks["left_eye"] - marks["right_eye"])
        k = eye_span / max(span, 1e-3)
        if abs(k - 1) < 0.03:
            break
        v = frame[:3, 3] + (v - frame[:3, 3]) * k
        placed[:3] *= k
        placed[:3, 3] += frame[:3, 3] * (1 - k)
    keep = (np.linalg.norm(v[c.faces] - frame[:3, 3], axis=-1) < 0.3).all(1) & textured
    c.verts = v
    c, _ = submesh(c, keep)
    log(f"  the head of {source}: {len(c.faces)} triangles")
    return c, np.asarray(Image.open(image_of).convert("RGB"), np.float32) / 255, frame, placed


def placement(group, reference, source, facing=0.0, log=print):
    """How the points of SOURCE (a whole downloaded person, as hg.load_unrigged reads it) come onto
    the group's head REFERENCE: a 4x4 matrix, found as dehair finds it, by eyes, nose and mouth."""
    group = Path(group)
    ref_path = group / "heads" / reference / "mesh.glb"
    ref = load_cooked(ref_path)
    ref_rgb = np.asarray(Image.open(group / "faces" / f"{reference}.png").convert("RGB"), np.float32) / 255
    welded, wpos = weld(ref.verts)
    comp = components(len(wpos), welded[ref.faces])
    skin_comp = np.bincount(comp).argmax()
    eyes = [k for k in np.unique(comp) if k != skin_comp and (comp == k).sum() > 150 and min(
        np.linalg.norm(wpos[comp == k].mean(0) - ref.pos(b)) for b in ("LeftEye", "RightEye")) < 0.015]
    seen = np.isin(comp[welded[ref.faces][:, 0]], [skin_comp, *eyes])
    ref_marks = landmarks(front_view(ref.verts, ref.faces[seen], ref.uv, ref_rgb, ref.rest[ref.bone("Head")]))
    span = np.linalg.norm(ref_marks["left_eye"] - ref_marks["right_eye"])
    scan, scan_image, frame, placed = source_head(source, facing, span, log, ref_marks)
    _, scan_marks, _, _ = facing_landmarks(scan.verts, scan.faces, scan.uv, scan_image, frame, ref_marks)
    names = [k for k in ref_marks if k in scan_marks]
    s, r, t = similarity(np.array([ref_marks[k] for k in names]), np.array([scan_marks[k] for k in names]))
    off = np.linalg.norm(s * np.array([ref_marks[k] for k in names]) @ r.T + t - np.array([scan_marks[k] for k in names]), axis=1)
    log(f"  placed by {', '.join(names)}: landmarks {np.median(off) * 1000:.0f} mm off, median")
    to_ref = np.eye(4)
    to_ref[:3, :3], to_ref[:3, 3] = r.T / s, -r.T @ t / s
    return to_ref @ placed


def dehair(name, group, reference, source=None, facing=0.0, log=print):
    group = Path(group)
    head_path = group / "heads" / name / "mesh.glb"
    face_path = group / "faces" / f"{name}.png"
    keep = SCANS / group.name / name
    if source is None and not (keep / "mesh.glb").exists():
        keep.mkdir(parents=True, exist_ok=True)
        shutil.copy(head_path, keep / "mesh.glb")
        shutil.copy(face_path, keep / "face.png")
        log(f"  kept the scan's head in {keep}")
    if source is None:
        scan = load_cooked(keep / "mesh.glb")
        scan_image = np.asarray(Image.open(keep / "face.png").convert("RGB"), np.float32) / 255

    ref_path = group / "heads" / reference / "mesh.glb"
    ref = load_cooked(ref_path)
    morphs = load_morphs(ref_path)
    extras = load_extras(ref_path)
    ref_image = np.asarray(Image.open(group / "faces" / f"{reference}.png").convert("RGBA"), np.float32) / 255

    if source is None:
        # the scan in the reference's frame: their Neck bones, and so their seams, on each other
        m = ref.rest[ref.bone("Neck")] @ np.linalg.inv(scan.rest[scan.bone("Neck")])
        scan.verts = scan.verts @ m[:3, :3].T + m[:3, 3]

    welded, wpos = weld(ref.verts)
    wfaces = welded[ref.faces]
    comp = components(len(wpos), wfaces)
    skin_comp = np.bincount(comp).argmax()
    skin = comp == skin_comp
    loc = head_local(ref, wpos)
    # the inside of the mouth and of the eyelids belongs to the skin's surface, but lies inside:
    # their UV islands are the red ones
    islands = components(len(ref.verts), ref.faces)
    colour = sample(ref_image[..., :3], np.c_[ref.uv[:, 0], 1 - ref.uv[:, 1]])
    redness = np.bincount(islands, colour[:, 0] - colour[:, 1]) / np.bincount(islands)
    inner = np.zeros(len(wpos), bool)
    inner[welded[redness[islands] > INNER_RED]] = True
    outer = skin & ~inner
    face_w = np.where(outer, face_weight(loc), 0.0)
    seam_h = float(extras["seam_height"])
    up = hg.to_neck(ref, wpos)[:, 1] - seam_h
    band = up < hg.BAND[1]
    free = smoothstep((up - hg.BAND[1]) / 0.015)                    # 0 in the band, 1 a little above it
    wn = wrapmod.vertex_normals(wpos, wfaces)

    # 1. place the reference on the scan's face, by eyes, nose and mouth seen from the front
    head = ref.rest[ref.bone("Head")]
    ref_rgb = ref_image[..., :3]
    eyes = [k for k in np.unique(comp) if k != skin_comp and (comp == k).sum() > 150 and min(
        np.linalg.norm(wpos[comp == k].mean(0) - ref.pos(b)) for b in ("LeftEye", "RightEye")) < 0.015]
    seen = np.isin(comp[wfaces[:, 0]], [skin_comp, *eyes])
    ref_view = front_view(ref.verts, ref.faces[seen], ref.uv, ref_rgb, head)
    ref_marks = landmarks(ref_view)
    if source is not None:
        span = np.linalg.norm(ref_marks["left_eye"] - ref_marks["right_eye"])
        scan, scan_image, scan_frame, placed = source_head(source, facing, span, log, ref_marks)
    else:
        scan_frame = head
    scan_view, scan_marks, yaw, pitch = facing_landmarks(scan.verts, scan.faces, scan.uv, scan_image, scan_frame, ref_marks)
    if yaw or pitch:
        log(f"  the scan's face is seen best turned {yaw} degrees and tilted {pitch}")
    debug = Path("build/dehair")
    debug.mkdir(parents=True, exist_ok=True)
    marked(ref_view, ref_marks, scan_view, scan_marks, debug / f"{name}_marks.png")
    names = [k for k in ref_marks if k in scan_marks]
    a = np.array([ref_marks[k] for k in names])
    b = np.array([scan_marks[k] for k in names])
    s, r, t = similarity(a, b)
    off = np.linalg.norm(s * a @ r.T + t - b, axis=1)
    log(f"  the scan's face, by {', '.join(names)}: {s:.3f} times the reference's, turned "
        f"{np.degrees(np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1))):.1f} degrees; landmarks "
        + ", ".join(f"{k} {d * 1000:.0f}" for k, d in zip(names, off)) + " mm off")
    # The scan is brought to the reference's size and pose; the reference keeps its own, and its
    # band on the neck, and takes only the scan's shape.
    back = lambda q: (q - t) @ r / s
    if source is not None:
        # how the file's points come onto the reference's head: for its hair, placed the same way
        to_ref = np.eye(4)
        to_ref[:3, :3], to_ref[:3, 3] = r.T / s, -r.T @ t / s
        keep.mkdir(parents=True, exist_ok=True)
        (keep / "placed.json").write_text(json.dumps({"source": str(source), "facing": facing,
                                                      "matrix": (to_ref @ placed).tolist()}))
    scan.verts = back(scan.verts)
    scan_marks = {k: back(v) for k, v in scan_marks.items()}
    x0 = wpos

    # 2. the scan's face: over the reference's face, not standing out from it, and the colour of skin
    pn_ref = wrapmod.vertex_normals(x0, wfaces)
    skin_idx = np.nonzero(skin)[0]
    outer_idx = np.nonzero(outer)[0]
    cen = scan.verts[scan.faces].mean(1)
    _, j = cKDTree(x0[outer]).query(cen, workers=-1)
    j = outer_idx[j]
    out = np.sum((cen - x0[j]) * pn_ref[j], 1)
    unlike, feature = hair_coloured(scan, scan_image, cen, scan_marks, log)
    outside = (face_w[j] <= 0.5) | (out >= STANDS_OUT)
    edge = np.median(np.linalg.norm(scan.verts[scan.faces[:, 0]] - scan.verts[scan.faces[:, 1]], axis=1))
    reach = max(JOIN, 1.5 * edge)
    hair = outside | (unlike & joined(cen, unlike | outside, outside, reach))
    log(f"  {(hair & ~outside).mean():.0%} of the scan's triangles are hair lying on the face")
    near_hair = cKDTree(cen[hair]).query(cen, distance_upper_bound=HAIR_MARGIN, workers=-1)[0] < HAIR_MARGIN \
        if hair.any() else np.zeros(len(cen), bool)
    seen = visible(scan, head)
    kept = (face_w[j] > 0.5) & (~near_hair | feature) & ~hair & seen
    face_part = face_w[j] > 0.5
    log(f"  of the triangles over the reference's face: {(face_part & hair).sum() / face_part.sum():.0%} hair, "
        f"{(face_part & near_hair & ~feature).sum() / face_part.sum():.0%} next to hair, "
        f"{(face_part & ~seen).sum() / face_part.sum():.0%} hidden")
    # one piece with the face: specks of pale hair, cut off from it by darker hair, are left out
    kept = joined(cen, kept, kept & (np.linalg.norm(cen - scan_marks["nose"], axis=1) < 0.01), reach)
    marked_kept(scan, scan_image, kept, head, debug / f"{name}_kept.png")
    log(f"  the scan's face: {kept.mean():.0%} of its triangles; the rest is hair, scalp, ears and nape")
    target = trimesh.Trimesh(scan.verts, scan.faces[kept], process=False)

    # 3. wrap the skin onto it; everything else follows
    fixed = {int(i): wpos[i] for i in np.nonzero(band)[0]}
    reach = {"left_eye": 0.012, "right_eye": 0.012, "nose": 0.004, "mouth": 0.012, "mouth_left": 0.005, "mouth_right": 0.005}
    marks = []
    for k in names:
        idx = np.nonzero(skin & (np.linalg.norm(x0 - ref_marks[k], axis=1) < reach[k]))[0]
        if len(idx):
            # the skin round it keeps its offset from the mark: its centre moves as the mark does
            marks.append((idx, x0[idx].mean(0) + scan_marks[k] - ref_marks[k]))
    # the eyelids keep the reference's shape round its eyeballs and only move with the face: drawn onto
    # a scan's painted eyes, they would close over the eyeballs, which would bulge out through them
    to_eye = np.min([np.linalg.norm(x0 - ref.pos(b), axis=1) for b in ("LeftEye", "RightEye")], axis=0)
    lids = smoothstep((to_eye - LIDS[0]) / LIDS[1])
    x = wrapmod.wrap(x0, wfaces, target, fixed=fixed, landmarks=marks, stiffness=(40, 15, 6, 3, 1.5, 0.8), steps=3,
                     max_dist=(0.02, 0.006), data_weight=face_w * free * lids, log=log)
    moved = x - x0
    # eyeballs turn in their sockets, so they keep their shape and move as the skin round them;
    # the mouth, teeth and tongue bend with the skin nearest each of their points
    sk = cKDTree(x0[skin])
    # outer skin only: the inside of the lips moves with the lips, not with the jaw
    so = cKDTree(x0[outer])

    def follow(m):
        """Points that bend with the outer skin nearest them."""
        d, nn = so.query(x0[m], k=48, workers=-1)
        w = np.exp(-(d / 0.012) ** 2) + 1e-12
        x[m] = x0[m] + np.einsum("nk,nkj->nj", w, moved[outer_idx[nn]]) / w.sum(1, keepdims=True)
    for k in np.unique(comp):
        if k == skin_comp:
            continue
        m = np.nonzero(comp == k)[0]
        if k in eyes:
            near = sk.query_ball_point(x0[m].mean(0), 0.02)
            x[m] = x0[m] + moved[skin_idx[near]].mean(0)
        else:
            follow(m)
    follow(np.nonzero(inner)[0])
    # nothing comes down into the neck band, where no shape key may move anything: a longer face
    # than the reference's is taken up above it
    h = hg.to_neck(ref, x)[:, 1] - seam_h
    floor = hg.BAND[1] + 0.2 * (up - hg.BAND[1]) + 1e-4
    low = ~band & (h < floor)
    x[low] += (floor - h)[low, None] * hg.seam_frame(ref)[:3, 1]
    if low.any():
        log(f"  {low.sum()} points held above the neck band")
    moved = x - x0
    # bones move as the parts they carry; Neck and Head stay where the neck turns
    rest = ref.rest.copy()
    for bi, bone in enumerate(ref.names):
        if bone in ("Neck", "Head"):
            continue
        near = np.argsort(np.linalg.norm(x0 - rest[bi][:3, 3], axis=1))[:30]
        rest[bi][:3, 3] += moved[near].mean(0)
    # the reference's eyebrows are cards over the skin; the scan's own are in its texture
    brows = [k for k in np.unique(comp) if k != skin_comp and (comp == k).sum() < 150 and min(
        x0[comp == k].mean(0)[1] - ref.pos(e)[1] for e in ("LeftEye", "RightEye")) > 0.006]
    # they are folded away inside the head, so the vertices stay as the reference's shape keys have them
    hidden = np.isin(comp, brows)

    # 4. colour: the scan's face baked onto the reference's UVs
    h, w = ref_image.shape[:2]
    ys, xs, tf, tb = rasterize(ref.uv, ref.faces, w, h)
    fw = welded[ref.faces[tf]]
    on_skin = skin[fw[:, 0]]
    ys, xs, tf, tb, fw = ys[on_skin], xs[on_skin], tf[on_skin], tb[on_skin], fw[on_skin]
    q = np.einsum("nk,nkj->nj", tb, x[fw])
    qn = np.einsum("nk,nkj->nj", tb, wrapmod.vertex_normals(x, wfaces)[fw])
    qn /= np.linalg.norm(qn, axis=1, keepdims=True).clip(1e-12)
    blend = np.einsum("nk,nk->n", tb, face_w[fw])
    tpts, tfidx = trimesh.sample.sample_surface(target, 400_000, seed=4)
    ttree = cKDTree(tpts)
    col, dist, picked = surface_colour(scan, scan_image, ttree, tpts, target.face_normals[tfidx], np.nonzero(kept)[0][tfidx],
                               q, qn, 0.02)
    # the scan's colour fades out towards the edge of its face, so hair along the edge is not seen
    edge = cKDTree(cen[~kept]).query(cen[picked], workers=-1)[0]
    blend = blend * smoothstep((2 * MATCH - dist) / MATCH) * smoothstep(edge / EDGE)
    blend *= smoothstep((np.einsum("nk,nk->n", tb, to_eye[fw]) - LID_COLOUR[0]) / LID_COLOUR[1])
    refc = ref_image[ys, xs, :3]
    solid = blend > 0.9
    lum = col.mean(1)
    plain = solid & (np.abs(np.log(lum.clip(1e-3) / np.median(lum[solid]))) < np.log(1.6))   # skin, not brows or lashes
    tint = np.median(col[plain], 0) / np.median(refc[plain], 0).clip(1e-3)
    log(f"  baked the scan's colour on {solid.mean():.0%} of the skin's texels; the rest is the reference's, "
        f"tinted by {np.round(tint, 2).tolist()}")
    image = ref_image.copy()
    image[ys, xs, :3] = (blend[:, None] * col + (1 - blend[:, None]) * (refc * tint).clip(0, 1))
    # 5. write the head
    x[hidden] = head[:3, 3]
    ref.verts = x[welded]
    vn = face_normals_to_vertex(x, wfaces)[welded]
    keep_n = (band | hidden)[welded]
    ref.normals = np.where(keep_n[:, None], ref.normals, vn)
    ref.rest = rest
    head_path.parent.mkdir(parents=True, exist_ok=True)
    write_glb(head_path, ref, bones=ref.subtree(ref.bone("Neck")), name="head", extras=extras, morphs=morphs)
    Image.fromarray((image * 255).round().astype(np.uint8), "RGBA").save(face_path)
    normal = face_path.with_suffix(".normal.png")
    if normal.exists():                           # the scan's, on the scan's UVs: no longer the head's
        if not (keep / "face.normal.png").exists():
            shutil.copy(normal, keep / "face.normal.png")
        normal.unlink()
    if source is not None:
        prov = hg.provenance(source)
        hg.write_provenance(group / "heads" / name, prov, "")
        hg.write_provenance(group / "faces", prov, "", filename=f"{name}.png")
    for f in (group / "heads" / name / "provenance.yaml",):
        prov = yaml.safe_load(f.read_text())
        prov["changes"] = (f"the group's head ({reference}) shaped like the source's face, and its face texture baked from "
                           f"the source; the source's hair left out")
        f.write_text(yaml.safe_dump(prov, sort_keys=False, allow_unicode=True, width=120))
    faces_prov = group / "faces" / "provenance.yaml"
    if faces_prov.exists():
        data = yaml.safe_load(faces_prov.read_text()) or {}
        if f"{name}.png" in data:
            data[f"{name}.png"]["changes"] = (f"baked from the source's face onto the UVs of the group's head ({reference}); "
                                             f"scalp, ears and nape from that head's texture, tinted to the source's skin")
            faces_prov.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))
    log(f"  wrote {head_path} and {face_path}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="+")
    ap.add_argument("--group", default=str(GROUP))
    ap.add_argument("--source", help="a whole downloaded person (unrigged glTF, license.txt next to it) to take the face "
                                     "from, instead of heads/NAME as `human_group head` wrote it; one NAME only")
    ap.add_argument("--facing", type=float, default=0.0, help="with --source: degrees the person faces, turned from +Z")
    ap.add_argument("--reference", help="the group's head to shape (default: the head of the group's only body)")
    args = ap.parse_args(argv)
    group = Path(args.group)
    hg.use_group(group)
    reference = args.reference or next(p.name for p in sorted((group / "bodies").iterdir())
                                       if (group / "heads" / p.name).exists())
    for name in args.names:
        print(f"Taking the hair off {name}")
        dehair(name, group, reference, args.source, args.facing)
    print(f"check them with: ./run human_group check NAME --group {group}")


if __name__ == "__main__":
    main()
