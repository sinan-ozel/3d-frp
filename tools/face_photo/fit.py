"""Step 4 of a face from a photo (docs/agents/face_from_photo.md): slider values and a face texture for a
group's head, from a portrait's landmarks (step 3, landmarks.py).

  ./run face_fit created/test-face.x4.landmarks --name photo_test \\
      [--group packs/core/groups/female_medium_humanoid_m] [--head young_human]

1. The head is drawn from straight in front, lit from the front so its shape shows, with its
   eyelash and eyebrow cards see-through, and the same landmarker finds its 478 points, in the drawing
   and in its mirror image. Each is tied to the triangle of the head it lies on (head_points); the head's measures
   are the two readings' mean (head_measures).
2. Sliders: the portrait's measures (MEASURES: landmarks.measures, lengths in its eyes-to-mouth height) are
   compared with the head's, and every slider is set at once to the values, between -1 and 1, that
   come nearest them (solve).
3. The head, with those sliders, is drawn again and its points found again.
4. Texture: every texel of the head's skin that is seen from the front is taken to the drawing, and from
   there to the portrait, triangle by triangle between the points (the points of both, joined the same way).
   The portrait's colour is laid on the face, fading out towards the face's outline and where the skin
   turns away or faces down; the rest of the head keeps its own texture, tinted to the portrait's skin,
   and the skin is grown out round its islands (padded), so mip-mapping does not bleed other colours into its seams.
   The portrait's plain skin joined to its outline (edge_fill: a flood fill from points round it, by
   colour, as a magic wand selects) is the light's falloff down the face's sides: it is brightened to the
   lit skin's colour (deshade), its detail kept, so the portrait's edge is the colour of the head's tinted skin.

Writes <group>/faces/<name>.png (the face texture, chosen in an NPC file with `face: <name>`) with an
entry in faces/provenance.yaml, and a folder next to the landmarks, <name>.fit/:

  sliders.yaml   the slider values, to copy into an NPC file
  front.png      the head as drawn for the landmarker, with its points: before and after the sliders
  compare.png    the portrait, the head before, the head after, with the new texture
  mask.png       where the portrait's colour was laid on the texture
  fill.png       the portrait's plain skin at its edges, brightened (edge_fill, deshade)
  deshaded.png   the portrait after it
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter, label, map_coordinates
from scipy.optimize import lsq_linear
from scipy.spatial import Delaunay

sys.path.insert(0, "/repo/tools/importers")
sys.path.insert(0, str(Path(__file__).parent))
import landmarks as lm                                     # noqa: E402
from character import components, load_cooked, load_extras, load_morphs, weld   # noqa: E402
from dehair import rasterize                               # noqa: E402
from meshio import dilate, sample                          # noqa: E402
from uv_transfer import rasterize as rasterize_square      # noqa: E402

import trimesh                                             # noqa: E402

GROUP = Path("packs/core/groups/female_medium_humanoid_m")
PAD = 16                            # texels the skin is grown out round its islands (padded)
HALF, MID, N = 0.13, 0.03, 1024     # the front drawing: half its width and its centre's height above the Head bone (m), pixels
SIDED = lambda *ks: tuple(f"{k}_{s}" for k in ks for s in ("left", "right"))
SLIDERS = ("nose_width", "nose_length",                     # as tools/importers/sliders.py FACE_SLIDERS
           *SIDED("mouth_width", "mouth_corner", "upper_lip"), "lower_lip",
           *SIDED("eye_width", "eye_height", "eye_distance", "eye_tilt", "upper_lid_tilt", "lower_lid_tilt", "lower_lid_curve"),
           "chin_length", "chin_width", "chin_point", *SIDED("jaw_width", "jaw_height", "cheek_width", "temple_width"),
           *SIDED("brow_inner", "brow_middle", "brow_outer"), "brow_distance", "face_width")
# the face's shape from the cheeks down to the chin is fitted by its outline's points (lm.OUTLINE), not by
# a measure a slider: these sliders all move the outline, together
BY_OUTLINE = ("chin_length", "chin_width", "chin_point", *SIDED("jaw_width", "jaw_height", "cheek_width", "temple_width"))
MEASURES = (*(s for s in SLIDERS if s not in BY_OUTLINE and s != "face_width"),   # face_width: by every width
            *(f"outline_{side}_{n}" for side in ("right", "left") for n in range(len(lm.OUTWARD))), "outline_chin",
            *(f"temple_{side}_{n}" for side in ("right", "left") for n in range(len(lm.TEMPLE_OUTWARD))))
ROUNDS = 8                          # times the sliders are solved, each round from the last
PULL_SHARE = {"face_width": 0.1}    # pulled towards 0 more weakly: a face that is wider or narrower all over is
                                    # face_width, not each width's own slider a little (the pull is on the squares)
REACH_LEAST = 0.02                  # face units: a measure no slider moves this far is weighted as if one did
PULL = 0.003                        # how hard each key's amount is pulled towards 0, against the measures
LID_MARGIN = 0.013                  # face units (lm.face_frame; 0.006 cheek-to-cheek widths): in a photo the landmarker puts the lids on the lash lines, outside
                                    # the lids' margins; on the drawing, which has none to see, at the white's edge. A
                                    # portrait's eye_height is taken as this much less (set by eye, f03 and photo_test)
FOREHEAD = {10: 0.2, 338: 0.14, 109: 0.14, 297: 0.07, 67: 0.07}   # the forehead's middle points, and how much further
                                    # from the nose's top the portrait is laid (of their distance from it)
FEATHER = 0.08                      # of the face's width: how far in from its outline the portrait fades in
TURN = (0.25, 0.55)                 # the skin's facing (normal's z) over which the portrait fades in
EDGE_SEEDS = (10, 297, 454, 365, 152, 136, 234, 67)   # round the face's outline: where the edge fill starts
SEED_IN = 0.12                      # each seed this share of the way from its outline point to the nose tip, on the skin
FILL_TOL = 0.05                     # how far (RGB, 0 to 1) a pixel's colour may be from its seed's and still be filled
FILL_BAND = 0.12                    # of the face's width: how far in from the outline the fill may reach
FILL_SOFT = 0.02                    # of the face's width: how softly the filled part's edge fades
SHADE_BLUR = 0.04                   # of the face's width: the light's falloff is the skin's colour blurred this much
LIT_BAND = (0.12, 0.25)             # of the face's width in from the outline: where the lit skin's colour is taken
GAIN_MAX = 2.5                      # the most the shaded skin is brightened
DOWN = (-0.65, -0.35)               # and its facing down (normal's y) over which it fades out: under the chin, in shadow


def drawn(loc, faces, uv, image, normals, alpha=False):
    """The head from in front, in the Head frame (loc): an RGB picture, lit from the front, and per pixel
    the triangle and barycentrics seen (triangle -1 where nothing is), the depth; alpha: also the texture's
    alpha per pixel (0 where nothing is)."""
    scr = np.c_[(loc[:, 0] + HALF) / (2 * HALF), (loc[:, 1] - MID + HALF) / (2 * HALF)]
    m = trimesh.Trimesh(np.c_[scr, np.zeros(len(scr))], faces, process=False)
    m.visual = trimesh.visual.TextureVisuals(uv=scr)
    ys, xs, tf, tb = rasterize_square(m, N)
    z = np.einsum("nk,nk->n", tb, loc[faces[tf]][:, :, 2])
    order = np.lexsort((-z, ys * N + xs))
    key = (ys * N + xs)[order]
    sel = order[np.r_[True, key[1:] != key[:-1]]]
    ys, xs, tf, tb = ys[sel], xs[sel], tf[sel], tb[sel]
    tri = np.full((N, N), -1)
    bary = np.zeros((N, N, 3))
    depth = np.full((N, N), -np.inf)
    tri[ys, xs], bary[ys, xs] = tf, tb
    depth[ys, xs] = z[sel]
    t_uv = np.einsum("nk,nkj->nj", tb, uv[faces[tf]])
    n = np.einsum("nk,nkj->nj", tb, normals[faces[tf]])
    n /= np.linalg.norm(n, axis=1, keepdims=True).clip(1e-9)
    light = 0.45 + 0.55 * np.clip(n[:, 2], 0, 1)
    rgb = np.full((N, N, 3), 0.75)
    rgb[ys, xs] = sample(image[..., :3], np.c_[t_uv[:, 0], 1 - t_uv[:, 1]]) * light[:, None]
    out = (rgb.clip(0, 1) * 255).astype(np.uint8), tri, bary, depth
    if alpha:
        a = np.zeros((N, N))
        a[ys, xs] = sample(image[..., 3:4], np.c_[t_uv[:, 0], 1 - t_uv[:, 1]])[:, 0]
        out = (*out, a)
    return out


def normals_of(loc, faces):
    fn = np.cross(loc[faces[:, 1]] - loc[faces[:, 0]], loc[faces[:, 2]] - loc[faces[:, 0]])
    vn = np.zeros_like(loc)
    for k in range(3):
        np.add.at(vn, faces[:, k], fn)
    return vn / np.linalg.norm(vn, axis=1, keepdims=True).clip(1e-12)


def head_points(rgb, tri, bary, label, eyeball=None, mirrored=False):
    """The landmarker on the drawing: (478 points in pixels, each one's triangle and barycentrics, the
    head's pose as the landmarker sees it: its matrix).
    eyeball: per face of the head, whether it is an eyeball's. The face's points (0-467) are tied to the
    skin: one that falls on an eyeball (a lid's edge, drawn against the eye) goes to the nearest skin,
    the lid, since no key moves an eyeball and the lids' points must move with the lids. The irises'
    (468-477) are on the eyeballs."""
    found = lm.detect(np.ascontiguousarray(rgb[:, ::-1]) if mirrored else rgb)
    if found is None:
        raise SystemExit(f"the landmarker found no face on the drawing of the head ({label})")
    px = found[0].copy()
    if mirrored:                                   # read in the mirror image: back to the drawing's pixels
        px[:, 0] = rgb.shape[1] - 1 - px[:, 0]
    ij = np.clip(np.round(px[:, :2]).astype(int), 0, N - 1)
    t, b = np.zeros(len(px), int), np.zeros((len(px), 3))
    skin = (tri >= 0) & (~eyeball[np.maximum(tri, 0)] if eyeball is not None else True)
    for points, ok in ((slice(0, 468), skin), (slice(468, None), tri >= 0)):
        _, (iy, ix) = distance_transform_edt(~ok, return_indices=True)       # nearest pixel allowed
        y, x = iy[ij[points, 1], ij[points, 0]], ix[ij[points, 1], ij[points, 0]]
        t[points], b[points] = tri[y, x], bary[y, x]
    return px, t, b, found[2]


def at(loc, faces, t, b):
    return np.einsum("nk,nkj->nj", b, loc[faces[t]])


SLIDING = (234, 93, 132, 58, 172, 454, 323, 361, 288, 397, 127, 162, 356, 389)   # outline points against the background or the
                                         # ears: as a key moves the side of the face, its outline is made by other skin.
                                         # Not the chin's: from the front it runs into the neck, with no edge to find
DEEP = (58, 172, 288, 397)     # the jaw's angle, whose outline is skin far back along the jaw
EDGE_BAND, EDGE_ALONG = 0.0015, (-0.006, 0.008)   # metres: across the point's direction, and along it, the edge is looked for
EDGE_Z = (0.012, 0.04, 0.010)            # metres behind the point (most points, DEEP) and in front of it


def direction(i, p):
    """Outline point i's outward direction in the Head frame (x, y), as lm.OUTWARD, on the side it lies on."""
    for (side, pts), (_, up) in zip([*lm.OUTLINE.items(), *lm.TEMPLES.items()],
                                    [*((s, lm.OUTWARD) for s in lm.OUTLINE), *((s, lm.TEMPLE_OUTWARD) for s in lm.TEMPLES)]):
        if i in pts:
            a = np.radians(up[pts.index(i)])
            return np.array([np.sign(p[i, 0] - p[lm.NASION, 0]) * np.cos(a), np.sin(a)])
    return np.array([0.0, -1.0])


def edges(p, loc, normals):
    """For each sliding outline point, how far out along its direction the head's outline is from it (metres),
    or None: the furthest skin near its line, near its depth, facing out along it and nearly across the view
    (the outline seen from the front)."""
    out = {}
    for i in SLIDING:
        u = direction(i, p)
        rel = loc[:, :2] - p[i, :2]
        along = rel @ u
        dz = loc[:, 2] - p[i, 2]
        back = EDGE_Z[1] if i in DEEP else EDGE_Z[0]
        ok = (np.abs(rel @ [-u[1], u[0]]) < EDGE_BAND) & (along > EDGE_ALONG[0]) & (along < EDGE_ALONG[1]) \
            & (dz > -back) & (dz < EDGE_Z[2]) & (normals[:, :2] @ u > 0.6) & (normals[:, 2] > -0.02) & (normals[:, 2] < 0.35)
        out[i] = float(along[ok].max()) if ok.any() else None
    return out


def slide(p, loc, faces, rest):
    """The outline points moved with the head's outline. The landmarker puts them on the drawing's outline,
    and a point tied to the skin stays on that skin as a key moves it: when the jaw narrows, the outline is
    made by skin further back, and the tied point is left inside it. Each point moves out by how much
    further its edge (edges) is from it now than at rest, so that at rest the points are the landmarker's,
    as the portrait's are."""
    now = edges(p, loc, normals_of(loc, faces))
    p = p.copy()
    for i, e in now.items():
        if e is not None and rest.get(i) is not None:
            p[i, :2] += (e - rest[i]) * direction(i, p)
    return p


def to_pixels(p):
    """Head-frame points (x, y) in the front drawing's pixels (x right, y down)."""
    return np.c_[(p[:, 0] + HALF) / (2 * HALF) * N - 0.5, (1 - (p[:, 1] - MID + HALF) / (2 * HALF)) * N - 0.5]


def head_pixels(p, loc, faces, mirrored, rest, z0, p0):
    """A reading's points as the landmarker would give them: in the drawing's pixels (of the mirror image,
    for a mirrored reading), with its depths at rest plus how far the sliders move them; the outline's
    points slid along the outline (slide; not with loc None: at rest)."""
    if loc is not None:
        p = slide(p, loc, faces, rest)
    q = to_pixels(p)
    if mirrored:
        q[:, 0] = N - 1 - q[:, 0]
    return np.c_[q, z0 - (p[:, 2] - p0[:, 2]) * N / (2 * HALF)]          # nearer the camera is smaller


def head_measures(loc, faces, ties):
    """The landmarks' measures on the head, as a portrait's are taken (lm.measures): the points in the
    drawing's pixels, with the depth the landmarker gave them, turned face-on by the pose it saw. ties:
    per reading of the drawing, (triangles, barycentrics, mirrored, pose, its outline's edges at rest
    (edges), the landmarker's depths and the points' places at rest). The depth is the landmarker's at
    rest plus how far the sliders move the point: turned by the head's true depths, which are deeper than
    the landmarker's flattened ones, a pitch of a few degrees lengthened the chin by a tenth. The measures
    are the readings' mean, each in its face frame at rest (lm.face_frame), which no slider is to move. A mirrored reading's points are mirrored back into a face, its left and right swapped: the head
    is symmetric, so what the drawing's shading and the landmarker make of one side and not the other
    cancels, and only the sliders make the sides differ. The outline points follow the outline (slide)."""
    out = []
    for t, b, mirrored, pose, rest, z0, p0 in ties:
        m = lm.measures(head_pixels(at(loc, faces, t, b), loc, faces, mirrored, rest, z0, p0), pose,
                        lm.face_frame(lm.face_on(head_pixels(p0, None, faces, mirrored, None, z0, p0), pose))[2])
        if mirrored:
            m = lm.swap_sides(m)
        out.append(m)
    return {k: float(np.mean([m[k] for m in out])) for k in out[0]}


def solve(loc0, faces, keys, ties, target, log):
    """Slider values that give the portrait's measures, each between -1 and 1, all at once.

    Each slider has two keys, its halves (more, at 1, and _minus, at -1), each used between 0 and 1. How
    each measure changes with each key is measured around the current values, and the keys' amounts
    that come nearest the portrait's measures are found together (bounded least squares), each measure
    weighted by how far the sliders can move it, with a little pull towards 0 so that a slider uses one
    half, not both. ROUNDS times, since the measures are not quite straight in the keys."""
    names = [s for s in SLIDERS if s in keys]
    for s in SLIDERS:
        if s not in keys:
            log(f"  the head has no {s} slider: left at 0 (./run sliders face, then refresh)")
    cols = [(s, s) for s in names] + [(s, s + "_minus") for s in names if s + "_minus" in keys]
    sign = np.array([1.0 if k == s else -1.0 for s, k in cols])
    fitted = [m for m in MEASURES if m in target]
    want = np.array([target[m] for m in fitted])
    measure = lambda loc: np.array([head_measures(loc, faces, ties)[m] for m in fitted])
    x = np.zeros(len(cols))
    shape = lambda x: loc0 + sum(v * keys[k] for v, (_, k) in zip(x, cols) if v)
    w = None
    pull = np.array([PULL * PULL_SHARE.get(s, 1.0) for s, _ in cols])
    cost = lambda m, x: float(np.sum((w * (m - want)) ** 2) + np.sum(pull * x * x))
    for _ in range(ROUNDS):
        here = shape(x)
        m0 = measure(here)
        J = np.stack([(measure(here + 0.25 * keys[k]) - m0) / 0.25 for _, k in cols], 1)
        if w is None:                    # each measure in the reach of the slider that moves it most, from the head at 0
            w = 1 / np.maximum(np.abs(J).max(1), REACH_LEAST)
        A = np.r_[w[:, None] * J, np.diag(np.sqrt(pull))]
        rhs = np.r_[w * (want - m0 + J @ x), np.zeros(len(cols))]
        step = lsq_linear(A, rhs, bounds=(0, 1)).x - x
        # as far along the step as the measures, measured, keep getting nearer
        now, a = cost(m0, x), 1.0
        while a > 0.05 and cost(measure(shape(x + a * step)), x + a * step) > now:
            a /= 2
        if a <= 0.05:
            break
        x = x + a * step
    values = {s: 0.0 for s in names}
    for v, sg, (s, _) in zip(x, sign, cols):
        values[s] += sg * v
    final, start = measure(shape(x)), measure(loc0)
    for i, m in enumerate(fitted):
        at_value = f" at {values[m]:+.2f}" if m in values else ""
        log(f"  {m}: the portrait {want[i]:.3f}, the head {start[i]:.3f} at 0, {final[i]:.3f}{at_value}")
    log("  by the outline and the widths: " + ", ".join(f"{s} {values[s]:+.2f}" for s in (*BY_OUTLINE, "face_width") if s in values))
    return {s: round(float(v), 2) for s, v in values.items()}, shape(x)


def bilinear(image, x, y):
    return np.stack([map_coordinates(image[..., c], [y, x], order=1, mode="nearest") for c in range(3)], -1)


def edge_fill(photo, photo_px, log=print):
    """Where the portrait's plain skin, at its edges, is left out: from EDGE_SEEDS, each moved a little in
    on the skin, every pixel joined to it whose colour is within FILL_TOL of the seed's (a flood fill),
    inside the face's outline and no further in from it than FILL_BAND: the skin darkening down the face's
    sides, away from a light in front. 0 to 1 per portrait pixel, softened."""
    h, w = photo.shape[:2]
    hull = Delaunay(photo_px[:468, :2])
    x0, y0 = np.floor(photo_px[:468, :2].min(0)).astype(int).clip(0)
    x1, y1 = np.ceil(photo_px[:468, :2].max(0)).astype(int) + 1
    x1, y1 = min(x1, w), min(y1, h)
    gy, gx = np.mgrid[y0:y1, x0:x1]
    inside = (hull.find_simplex(np.c_[gx.ravel(), gy.ravel()]) >= 0).reshape(gx.shape)
    crop = photo[y0:y1, x0:x1]
    width = np.ptp(photo_px[:468, 0])
    inside &= distance_transform_edt(inside) < FILL_BAND * width          # the edges only
    filled = np.zeros(inside.shape, bool)
    tip = photo_px[lm.NOSE_TIP, :2]
    for i in EDGE_SEEDS:
        sx, sy = (photo_px[i, :2] + SEED_IN * (tip - photo_px[i, :2])).round().astype(int) - (x0, y0)
        colour = np.median(crop[max(sy - 3, 0):sy + 4, max(sx - 3, 0):sx + 4].reshape(-1, 3), 0)
        near = inside & (np.linalg.norm(crop - colour, axis=2) < FILL_TOL)
        parts, _ = label(near)
        if parts[sy, sx]:
            filled |= parts == parts[sy, sx]
    out = np.zeros((h, w))
    out[y0:y1, x0:x1] = gaussian_filter(filled.astype(float), FILL_SOFT * width)
    log(f"  the edge fill: {filled.sum() / max(inside.sum(), 1) * 100:.0f}% of the band round the face's outline")
    return out


def deshade(photo, photo_px, fill, log=print):
    """The portrait with the shading taken out where fill (edge_fill) says: each pixel times the lit skin's
    colour over the skin's colour there, blurred (SHADE_BLUR, over the face only, so the background does not
    bleed in), so the falloff goes and the pores, freckles and hairs stay. The lit skin is the face's plain
    skin LIT_BAND in from the outline. Only brightened, at most GAIN_MAX times."""
    h, w = photo.shape[:2]
    width = np.ptp(photo_px[:468, 0])
    sigma = SHADE_BLUR * width
    m = int(3 * sigma) + 2                                           # the face's box, and room for the blur
    x0, y0 = (np.floor(photo_px[:468, :2].min(0)).astype(int) - m).clip(0)
    x1, y1 = np.minimum(np.ceil(photo_px[:468, :2].max(0)).astype(int) + m, (w, h))
    gy, gx = np.mgrid[y0:y1, x0:x1]
    face = (Delaunay(photo_px[:468, :2]).find_simplex(np.c_[gx.ravel(), gy.ravel()]) >= 0).reshape(gx.shape)
    crop, f = photo[y0:y1, x0:x1], fill[y0:y1, x0:x1]
    weight = gaussian_filter(face.astype(float), sigma)
    blurred = np.stack([gaussian_filter(crop[..., k] * face, sigma) for k in range(3)], -1) / weight[..., None].clip(1e-6)
    inward = distance_transform_edt(face)
    ring = face & (inward > LIT_BAND[0] * width) & (inward < LIT_BAND[1] * width) & (f < 0.1)
    lum = crop.mean(2)
    ring &= np.abs(np.log(lum.clip(1e-3) / np.median(lum[ring]))) < np.log(1.25)      # plain skin: not brows, lips, eyes
    lit = np.median(crop[ring], 0)
    gain = (lit / blurred.clip(1e-3)).clip(1, GAIN_MAX)
    out = photo.copy()
    out[y0:y1, x0:x1] = crop * (1 + f[..., None] * (gain - 1))
    shaded = f > 0.5
    log(f"  deshade: the lit skin {np.round(lit * 255).astype(int).tolist()}, the shaded edge brightened "
        f"{float(np.mean(gain[shaded].mean(1))) if shaded.any() else 1:.2f} times on the whole")
    return out.clip(0, 1)


def texture(photo, photo_px, head_px, loc, faces, uv, skin_faces, ref, tri_seen, depth):
    """The face texture: the portrait over the head's own, and where it was laid (0 to 1)."""
    h, w = ref.shape[:2]
    ys, xs, tf, tb = rasterize(uv, faces[skin_faces], w, h)
    tf = skin_faces[tf]
    q = np.einsum("nk,nkj->nj", tb, loc[faces[tf]])
    qn = np.einsum("nk,nkj->nj", tb, normals_of(loc, faces)[faces[tf]])
    qn /= np.linalg.norm(qn, axis=1, keepdims=True).clip(1e-9)
    # where the texel is in the drawing, and whether it is the skin seen there (not behind it)
    sx = (q[:, 0] + HALF) / (2 * HALF) * N - 0.5
    sy = (1 - (q[:, 1] - MID + HALF) / (2 * HALF)) * N - 0.5
    ix, iy = np.clip(np.round(sx).astype(int), 0, N - 1), np.clip(np.round(sy).astype(int), 0, N - 1)
    seen = q[:, 2] >= depth[iy, ix] - 0.002
    # the drawing's points joined into triangles; the same triangles join the portrait's points. Not the
    # brows' points: the head's brows (its cards, or a guess) are thinner than many a portrait's, and the
    # portrait's would be squeezed into them; the lids' and the forehead's points carry the brows whole.
    # The forehead's middle points are taken a little further up in both, so the portrait covers more of it
    keep = np.setdiff1d(np.arange(468), lm.BROW_POINTS)
    up = lambda px: np.array([px[i, :2] + k * (px[i, :2] - px[lm.NASION, :2]) for i, k in FOREHEAD.items()])
    head_px, photo_px = np.r_[head_px[keep, :2], up(head_px)], np.r_[photo_px[keep, :2], up(photo_px)]
    mesh_pts = slice(None)
    tris = Delaunay(head_px[mesh_pts, :2])
    s = tris.find_simplex(np.c_[sx, sy])
    inside = (s >= 0) & seen
    T = tris.transform[s[inside]]
    bc = np.einsum("nij,nj->ni", T[:, :2], np.c_[sx, sy][inside] - T[:, 2])
    bc = np.c_[bc, 1 - bc.sum(1)]
    corners = tris.simplices[s[inside]]
    p = np.einsum("nk,nkj->nj", bc, photo_px[mesh_pts][corners][:, :, :2])
    col = bilinear(photo, p[:, 0], p[:, 1])
    # fade in from the face's outline (in the drawing) and as the skin turns to face the front, not down
    outline = np.zeros((N, N), bool)
    gy, gx = np.mgrid[0:N, 0:N]
    outline.ravel()[tris.find_simplex(np.c_[gx.ravel(), gy.ravel()]) >= 0] = True
    inward = distance_transform_edt(outline)
    width = np.ptp(head_px[mesh_pts, 0])
    fade = np.clip(inward[iy[inside], ix[inside]] / (FEATHER * width), 0, 1)
    fade *= np.clip((qn[inside, 2] - TURN[0]) / (TURN[1] - TURN[0]), 0, 1)
    fade *= np.clip((qn[inside, 1] - DOWN[0]) / (DOWN[1] - DOWN[0]), 0, 1)    # not under the chin: the portrait's shadow there
    fade = fade * fade * (3 - 2 * fade)
    plain_fade = fade
    # the rest of the head: its own colour, tinted to the portrait's skin (the plain skin of the face)
    own = ref[ys[inside], xs[inside], :3]
    lum = col.mean(1)
    plain = (plain_fade > 0.9) & (np.abs(np.log(lum.clip(1e-3) / np.median(lum[plain_fade > 0.9]))) < np.log(1.4))
    tint = np.median(col[plain], 0) / np.median(own[plain], 0).clip(1e-3)
    out = ref.copy()
    out[ys, xs, :3] = (ref[ys, xs, :3] * tint).clip(0, 1)      # the skin only: not the eyes' whites, nor the lashes
    out[ys[inside], xs[inside], :3] = fade[:, None] * col + (1 - fade[:, None]) * out[ys[inside], xs[inside], :3]
    mask = np.zeros((h, w))
    mask[ys[inside], xs[inside]] = fade
    out[..., :3] = padded(out[..., :3], ys, xs, uv, faces)
    return out, mask, tint


def padded(rgb, ys, xs, uv, faces):
    """RGB with the skin's texels (ys, xs) grown PAD texels out over those no triangle of the head uses:
    the head's own colour round its islands, lighter or darker than the portrait's skin, would otherwise
    bleed into the skin's seams as the texture is mip-mapped, and show as thin lines (on the neck)."""
    h, w = rgb.shape[:2]
    used = np.zeros((h, w), bool)
    uy, ux, _, _ = rasterize(uv, faces, w, h)
    used[uy, ux] = True
    skin = np.zeros((h, w), bool)
    skin[ys, xs] = True
    grown, reached = dilate(rgb.astype(np.float32), skin, PAD)
    put = reached & ~used
    out = rgb.copy()
    out[put] = grown[put]
    return out


def marked(rgb, px):
    im = Image.fromarray(rgb)
    d = ImageDraw.Draw(im)
    for x, y, _ in px:
        d.ellipse([x - 1.5, y - 1.5, x + 1.5, y + 1.5], fill=(60, 255, 120))
    return im


def fit(landmarks_dir, name, group, head, log=print):
    data = json.loads((landmarks_dir / "landmarks.json").read_text())
    photo = np.asarray(Image.open(data["image"]).convert("RGB"), np.float32) / 255
    photo_px = np.array(data["points"])
    out_dir = landmarks_dir.parent / f"{name}.fit"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = group / "heads" / head / "mesh.glb"
    c = load_cooked(path)
    keys = {n: d for n, d, _ in load_morphs(path)}
    hb = c.rest[c.bone("Head")]
    to_loc = lambda v: (v - hb[:3, 3]) @ hb[:3, :3]
    loc0 = to_loc(c.verts)
    # the keys that move the eyes (face_width, eye_distance) move the eye bones in the game (bone_moves), and
    # the eyeballs on them: here the eyeballs' vertices go with them, so the drawing and its irises are the game's
    for k, bones in load_extras(path).get("bone_moves", {}).items():
        for bone, move in bones.items():
            if k in keys and bone in ("LeftEye", "RightEye"):
                w = np.where(c.joints == c.bone(bone), c.weights, 0).sum(1)
                keys[k] = keys[k] + w[:, None] * np.array(move)
    keys = {n: d @ hb[:3, :3] for n, d in keys.items()}          # into the Head frame too
    ref = np.asarray(Image.open(group / "faces" / f"{head}.png").convert("RGBA"), np.float32) / 255
    welded, wpos = weld(c.verts)
    comp = components(len(wpos), welded[c.faces])
    sizes = np.bincount(comp)
    skin_faces = np.nonzero(comp[welded[c.faces[:, 0]]] == sizes.argmax())[0]
    # the head's eyelashes and eyebrows are cards over the skin, see-through but for the hairs. Drawn
    # without their alpha they are black bands, and the landmarker takes their edges for the lids' and
    # brows'. The drawings it reads leave the brows out, and draw the lashes by their alpha (drawn_shown):
    # without them, the lids' bare edges are higher than a portrait's lash line, and the eyes were opened too far
    eyes = np.array([to_loc(c.pos(e)) for e in ("LeftEye", "RightEye")])
    part_at = np.stack([np.bincount(comp, to_loc(wpos)[:, k]) / sizes for k in range(3)], 1)
    near_eye = np.linalg.norm(part_at[:, None, :2] - eyes[None, :, :2], axis=2).min(1)
    small = (sizes < 150) & (np.arange(len(sizes)) != sizes.argmax())
    brows = np.nonzero(small & (part_at[:, 1] - eyes[:, 1].mean() > 0.006))[0]
    lashes = np.nonzero(small & (near_eye < 0.025) & (part_at[:, 1] - eyes[:, 1].mean() <= 0.006))[0]
    part_of_face = comp[welded[c.faces[:, 0]]]
    brow_faces = np.isin(part_of_face, brows)
    on_eye = np.zeros(len(c.verts))
    for e in ("LeftEye", "RightEye"):
        on_eye += np.where(c.joints == c.bone(e), c.weights, 0).sum(1)
    eyeball = (on_eye > 0.45)[c.faces].all(1)
    shown = np.nonzero(~np.isin(part_of_face, np.r_[brows, lashes]))[0]
    lash_faces = np.nonzero(np.isin(part_of_face, np.r_[brows, lashes]))[0]     # the cards, drawn by their alpha

    def drawn_shown(loc, image):
        """The drawing the landmarker reads: the head without its cards, then the lashes over it, see-through
        by the texture's alpha, as the engine draws them. The points stay tied to what is under the lashes."""
        normals = normals_of(loc, c.faces)
        rgb, tri, bary, depth = drawn(loc, c.faces[shown], c.uv, image, normals)
        if len(lash_faces):
            over, _, _, lash_depth, a = drawn(loc, c.faces[lash_faces], c.uv, image, normals, alpha=True)
            a = np.where(lash_depth >= depth, a, 0)[..., None]
            rgb = (a * over + (1 - a) * rgb).round().astype(np.uint8)
        return rgb, np.where(tri >= 0, shown[np.maximum(tri, 0)], -1), bary, depth

    log(f"Fitting {head} of {group.name} to {data['image']}")
    log(f"  drawn for the landmarker with its {len(brows)} eyebrow and {len(lashes)} eyelash cards see-through")
    rgb0, tri, bary, _ = drawn_shown(loc0, ref)
    px0, t, b, pose = head_points(rgb0, tri, bary, "before", eyeball)
    px0m, t2, b2, pose2 = head_points(rgb0, tri, bary, "before, mirrored", eyeball, mirrored=True)
    log(f"  the drawing's pose, as the landmarker sees it: {lm.angles(pose)}; the portrait's: {data.get('pose')}")
    target = {k: v - LID_MARGIN if k.startswith("eye_height") else v for k, v in data["measures"].items()}
    n0 = normals_of(loc0, c.faces)
    ties = [(tt, bb, mir, ps, edges(at(loc0, c.faces, tt, bb), loc0, n0), pp[:, 2], at(loc0, c.faces, tt, bb))
            for tt, bb, mir, ps, pp in ((t, b, False, pose, px0), (t2, b2, True, pose2, px0m))]
    values, loc1 = solve(loc0, c.faces, keys, ties, target, log)
    rgb1, tri1, bary1, depth1 = drawn_shown(loc1, ref)
    px1, _, _, _ = head_points(rgb1, tri1, bary1, "after", eyeball)
    fill = edge_fill(photo, photo_px, log)
    Image.fromarray((fill * 255).astype(np.uint8)).save(out_dir / "fill.png")
    photo = deshade(photo, photo_px, fill, log)
    Image.fromarray((photo * 255).round().astype(np.uint8)).save(out_dir / "deshaded.png")
    image, mask, tint = texture(photo, photo_px, px1, loc1, c.faces, c.uv, skin_faces, ref, tri1, depth1)
    log(f"  the portrait laid on {np.mean(mask > 0.5) * 100:.1f}% of the texture; the rest tinted by {np.round(tint, 2).tolist()}")
    # the portrait's own brows are in the texture now, so the eyebrow cards' texels are made clear (the
    # engine draws the face's alpha)
    if brow_faces.any():
        h, w = image.shape[:2]
        ys, xs, _, _ = rasterize(c.uv, c.faces[brow_faces], w, h)
        clear = np.zeros((h, w), bool)
        clear[ys, xs] = True
        clear = distance_transform_edt(~clear) <= 2
        image[clear, 3] = 0
        log(f"  the head's eyebrow cards ({len(brows)}) made clear: the portrait's brows show")

    face_path = group / "faces" / f"{name}.png"
    Image.fromarray((image * 255).round().astype(np.uint8), "RGBA").save(face_path)
    prov_path = group / "faces" / "provenance.yaml"
    prov = yaml.safe_load(prov_path.read_text()) if prov_path.exists() else {}
    prov[f"{name}.png"] = {
        "source": data["image"], "title": f"face from a portrait, {name}",
        "author": "generated: see the portrait's own record", "licence": "that of the portrait",
        "made": date.today().isoformat(),
        "changes": f"the portrait warped onto the UVs of {head}'s face by its 478 MediaPipe landmarks and the head's "
                   f"(tools/face_photo/fit.py); the rest of {head}'s texture tinted to the portrait's skin",
    }
    prov_path.write_text(yaml.safe_dump(prov, sort_keys=False, allow_unicode=True, width=120))
    (out_dir / "sliders.yaml").write_text(
        f"# for an NPC with head: {head}, face: {name}\nsliders:\n" + "".join(f"  {k}: {v}\n" for k, v in values.items()))
    a, b2 = marked(rgb0, px0), marked(rgb1, px1)
    both = Image.new("RGB", (2 * N, N))
    both.paste(a, (0, 0))
    both.paste(b2, (N, 0))
    both.save(out_dir / "front.png")
    rgb2, _, _, _ = drawn_shown(loc1, image)
    face_box = lm.crop_box(px1, np.array([N, N]), margin=0.25)
    crop = lambda im: Image.fromarray(im).crop(face_box).resize((600, 600))
    side = Image.open(data["image"]).convert("RGB")
    box = lm.crop_box(photo_px, np.array(side.size), margin=0.25)
    sheet = Image.new("RGB", (1800, 600))
    sheet.paste(side.crop(box).resize((600, 600)), (0, 0))
    sheet.paste(crop(rgb0), (600, 0))
    sheet.paste(crop(rgb2), (1200, 0))
    sheet.save(out_dir / "compare.png")
    Image.fromarray((mask * 255).astype(np.uint8)).save(out_dir / "mask.png")
    log(f"  sliders {values}")
    log(f"  wrote {face_path} and {out_dir}/sliders.yaml, front.png, compare.png, mask.png")
    return values


def pad_face(name, group, head, log=print):
    """Pad a face texture written before fit() padded them (padded): <group>/faces/<name>.png, in place."""
    path = group / "heads" / head / "mesh.glb"
    c = load_cooked(path)
    welded, wpos = weld(c.verts)
    comp = components(len(wpos), welded[c.faces])
    skin_faces = np.nonzero(comp[welded[c.faces[:, 0]]] == np.bincount(comp).argmax())[0]
    face_path = group / "faces" / f"{name}.png"
    image = np.asarray(Image.open(face_path).convert("RGBA"), np.float32) / 255
    h, w = image.shape[:2]
    ys, xs, _, _ = rasterize(c.uv, c.faces[skin_faces], w, h)
    before = image[..., :3].copy()
    image[..., :3] = padded(image[..., :3], ys, xs, c.uv, c.faces)
    Image.fromarray((image * 255).round().astype(np.uint8), "RGBA").save(face_path)
    log(f"{face_path}: padded, {int((np.abs(image[..., :3] - before).max(-1) > 1 / 255).sum())} texels changed")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("landmarks", nargs="?", help="the folder landmarks.py wrote")
    ap.add_argument("--name", required=True, help="the face texture's name: <group>/faces/<name>.png")
    ap.add_argument("--group", default=str(GROUP))
    ap.add_argument("--head", default="young_human", help="the group's head to fit (default young_human)")
    ap.add_argument("--pad", action="store_true", help="only pad <group>/faces/<name>.png, written before fits padded them")
    args = ap.parse_args(argv)
    if args.pad:
        return pad_face(args.name, Path(args.group), args.head)
    if not args.landmarks:
        ap.error("give the landmarks' folder")
    fit(Path(args.landmarks), args.name, Path(args.group), args.head)


if __name__ == "__main__":
    main()
