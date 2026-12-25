"""Turn something an MPFB character wears into a garment of its group (docs/formats/garments.md).

  ./run garment SOURCE --pack packs/core --group female_medium_humanoid_m --name jeans
                --slots legs,thighs,waist --look blue_jeans --label "Blue Jeans"
                --author "Who made it" --licence CC0-1.0 [--body young_human] [--url https://...]
                [--part jeans_mesh] [--shorten 0.1] [--hang [knee|outer]] [--bulge 0.015] [--overwrite]

SOURCE is the .mhclo file of a garment downloaded from MakeHuman's community, with its other files next
to it; no Blender is needed (tools/importers/mhclo.py). Several .mhclo files make one garment, such as a
tunic with its trousers. Or it is a .glb: Blender's glTF export of a
person whose body the group already has, wearing the garment. Written:

  <pack>/groups/<group>/garments/<name>/mesh.glb           the garment, on the group's skeleton, with
                                                           the body's sliders, and which skin it covers
                                       /textures/<look>.png, .normal.png
                                       /garment.yaml       its slots
                                       /<look>.yaml        label and texture: more looks are written by hand
                                       /provenance.yaml

--hang hangs the cloth below the hips on chains of bones of its own, which swing and are pushed aside by
the legs (tools/importers/drape.py): for long and full skirts. The skin below the hips is then never hidden.
--hang knee puts the chains' joints only at the hips and the knees, so a narrow skirt moves in stiff panels;
--hang outer runs the chains down the outline of a skirt in layers (tiers), so its layers swing as one skirt.
--bulge 0.015 stands the cloth below the hips that far further out, room for the thighs.
--sleeves gives wide sleeves (bell sleeves) chains of their own under the forearms, which swing and are
pushed aside by the hips and thighs (tools/importers/sleeve.py).

Or it is a .glb of a person from Sketchfab (unrigged) whose clothes are meshes of their own: --person
names their skin's meshes (a pattern), --part the clothes; they are moved from that body onto the group's
(tools/importers/takeoff.py), sleeves too.

Or it is a .glb of a garment alone, with no body (a coat): --loose scales it to the body's shoulders, bends
its sleeves onto the arms and stands it off the skin, room for clothes under it (tools/importers/loose.py).

--part picks the mesh to take by (part of) its name in Blender, if the person wears more than one
thing; give it several times to make one garment of several meshes.

How the cloth sits: it is stretched over the body's hollows (under the breasts, above the belly,
the small of the back) instead of dipping into them, as cloth does; it is never moved nearer the
skin. At each slider it follows the skin under it, smoothed, and is stretched over the hollows of
the body at that slider again, so it keeps its shape instead of copying every bump of the skin.

How the skin is hidden: a skin vertex is covered if the garment lies just over it, at rest, at each
slider's ends and with all at 1 or all at -1 together, or if the author of an .mhclo file hides it (its delete_verts: toes in a shoe, say). Triangles whose corners are all covered, and at least MARGIN from any bare skin (more
where the cloth is loose, so nobody sees the hole), are listed in the mesh's extras, and the engine leaves them out. The covered skin that stays, under the
garment's edges, is listed too, with how far the engine moves it inwards: TUCK, or as much as keeps
it under the cloth at every slider.
"""

import argparse
import base64
import datetime
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph
import yaml
from PIL import Image, ImageFile
from scipy.spatial import cKDTree

import drape as hanging
import sleeve as sleeves
import human_group as hg
import mhclo
import mpfb
import packcheck
import rig as rigmod
import sliders as sl
import textures
from character import face_normals_to_vertex, load_cooked, load_extras, load_morphs, submesh, weld, write_glb

OVER = 0.03              # metres: skin with the garment this far over it, or less, is covered
UNDER = 0.015            # metres: so is skin that has come this far out through the garment
SAMPLES = 250_000        # points per square metre of cloth: 2 mm apart
ASIDE = 0.005            # metres sideways the garment may be from the line straight out of the skin
FOLD = 0.04              # metres: how near the covered skin around a fold is
FOLD_OVER = 0.08         # metres the cloth may be from the bottom of a fold
FOLD_VERTS = 400         # a bare patch with more vertices is no fold
MARGIN = 0.012           # metres of covered skin kept next to bare skin, so no gap shows at a hem,
LOOK_IN = 3.0            # and this many times the cloth's distance more: one sees further into a loose neckline
TUCK = 0.004             # metres that kept skin is moved inwards, at least
BELOW = 0.002            # metres it ends up under the cloth, at least, at every slider
TUCK_MAX = 0.02          # metres it is moved, at most
TUCK_STEP = 0.0001       # metres: the unit the depths are stored in (engine/adapter/Outfit.cs)
SPAN_ROUNDS = 150        # rounds of filling the body's hollows: the cloth spans hollows up to about 12 cm across
# metres the filled surface lies above the skin, at most, by the bone the skin follows (bones not
# listed take their parent's): deep on the chest and belly, where cloth hangs from the bust, shallow
# where the limbs meet, so trousers do not bridge the crotch nor sleeves the armpit
SPAN_MAX = {"Hips": 0.02, "Spine": 0.06, "Chest": 0.06, "UpperChest": 0.06, "Neck": 0.01, "Shoulder": 0.015,
            "UpperArm": 0.015, "UpperLeg": 0.015}
HANG = 0.15             # below a bulge of the torso, cloth comes back in this much per metre it falls
HANG_BONES = ("Hips", "Spine", "Chest", "UpperChest", "LeftBreast", "RightBreast", "LeftButtock", "RightButtock")   # the torso
THICK = 0.004            # metres the cloth keeps above a filled hollow: its own gap there, at most this
MIN_GAP = 0.001          # metres the cloth keeps above the skin, at least, where it lies on it
NEAR = 0.05              # metres: cloth this far from the skin, or further, hangs as it is
FOLLOW_SMOOTH = 6        # rounds of smoothing of how the cloth follows each slider
TEX = 2048               # largest texture side
DENSE = 1000             # texels per metre of cloth that are enough: a larger texture is halved while it has more
LICENCES = ("CC0-1.0", "CC-BY-3.0", "CC-BY-4.0", "CC-BY-SA-3.0", "CC-BY-SA-4.0")

ImageFile.LOAD_TRUNCATED_IMAGES = True      # some downloads have a PNG whose colour profile is damaged; its picture is fine


# ---- fitting a garment to a body ---------------------------------------------------------------

def cloth_samples(verts, faces):
    """Points spread over the garment, about SAMPLES to a square metre, and the way each faces."""
    e = verts[faces]
    area = np.linalg.norm(np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0]), axis=1).sum() / 2
    return rigmod.surface_samples(verts, faces, int(np.clip(area * SAMPLES, 2_000, 400_000)), seed=7)[:2]


def offsets(verts, normals, gverts, gfaces):
    """Per skin vertex, how far straight out of the skin the garment is (negative: the skin has come
    through), or nan where there is none over it. Only cloth that faces the way the skin does counts,
    so an arm next to a shirt is not covered by it."""
    pts, pn = cloth_samples(gverts, gfaces)
    out = np.full(len(verts), np.nan)
    tree = cKDTree(pts)
    reach = np.hypot(OVER, ASIDE)
    near = np.flatnonzero(tree.query(verts, distance_upper_bound=reach)[0] < np.inf)
    for i in near:                                            # one at a time: all at once is gigabytes
        hits = tree.query_ball_point(verts[i], reach)
        d = pts[hits] - verts[i]
        along = d @ normals[i]
        ok = (along > -UNDER) & (along < OVER) & (pn[hits] @ normals[i] > 0.3) & \
            (np.linalg.norm(d - along[:, None] * normals[i], axis=1) < ASIDE)
        if ok.any():
            out[i] = along[ok][np.abs(along[ok]).argmin()]
    return out


def folds(places, faces, normals, covered, gverts, gfaces):
    """Bare patches that are really under the garment: a fold of the body whose skin faces sideways,
    with covered skin all round it. One counts if the cloth is over it in the direction the covered
    skin around it faces; a hole cut in the garment has no cloth there, and stays bare."""
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    bare = edges[~covered[edges].any(1)]
    patch = csgraph.connected_components(sp.coo_matrix((np.ones(len(bare)), bare.T), (len(places),) * 2), directed=False)[1]
    out = np.zeros(len(places), bool)
    skin, cloth = cKDTree(places[covered]), cKDTree(cloth_samples(gverts, gfaces)[0])
    ids, sizes = np.unique(patch[~covered], return_counts=True)
    for i in ids[sizes < FOLD_VERTS]:
        v = np.flatnonzero((patch == i) & ~covered)
        around = [normals[covered][h].sum(0) if h else np.zeros(3) for h in skin.query_ball_point(places[v], FOLD)]
        steps = np.arange(0, FOLD_OVER, ASIDE)[:, None]
        under = [np.linalg.norm(n) > 0 and cloth.query(p + steps * n / np.linalg.norm(n))[0].min() < ASIDE for p, n in zip(places[v], around)]
        if np.mean(under) > 0.9:
            out[v] = True
    return out


def span_max(body):
    """Per body vertex, how far the filled surface may lie above it (SPAN_MAX)."""
    dense = rigmod.dense_weights(body.joints, body.weights, len(body.names))
    return sl.smooth_field(dense @ sl.bone_factor(body, SPAN_MAX), body.verts, body.faces, rounds=6)


def filled(verts, faces, cap):
    """The body with its hollows filled, as cloth stretched over it lies: per vertex, the way out
    to that surface, (n, 3), up to CAP (per vertex) long. Each round, a vertex rises to its
    neighbours' average where that is further out; none sinks, and the mesh's open edges (the
    neck) stay."""
    welded, wpos = weld(verts)
    most = np.zeros(len(wpos))
    np.maximum.at(most, welded, cap)
    f = welded[faces]
    n = face_normals_to_vertex(wpos, f)
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    one = np.sort(edges, 1)
    pairs, count = np.unique(one, axis=0, return_counts=True)
    pinned = np.zeros(len(wpos), bool)
    pinned[pairs[count == 1].ravel()] = True
    edges = np.concatenate([edges, edges[:, ::-1]])
    a = sp.coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), (len(wpos),) * 2).tocsr()
    a.data[:] = 1
    deg = np.asarray(a.sum(1)).ravel().clip(1)
    depth = np.zeros(len(wpos))
    for _ in range(SPAN_ROUNDS):
        p = wpos + n * depth[:, None]
        rise = np.einsum("ij,ij->i", (a @ p) / deg[:, None] - p, n)
        depth = np.where(pinned, 0, np.minimum(depth + rise.clip(0), most))
    return (n * depth[:, None])[welded]


class Torso:
    """Where a body's torso is, for hang(): which vertices, and the vertical line through it."""

    def __init__(self, body):
        dense = rigmod.dense_weights(body.joints, body.weights, len(body.names))
        bones = [body.bone(b) for b in HANG_BONES if body.bone(b) is not None]
        arms = [b for b, n in enumerate(body.names) if n.endswith(("Shoulder", "Arm", "Hand"))]
        # not where the arms are: cloth does not hang from the shoulder over the armpit
        self.mask = np.isin(dense.argmax(1), bones) & (dense[:, arms].sum(1) < 0.02)
        lo, hi = body.verts[self.mask][:, [0, 2]].min(0), body.verts[self.mask][:, [0, 2]].max(0)
        self.axis = (lo + hi) / 2                              # the middle of the torso, seen from above


def hang(verts, torso, cap, cloth):
    """Per vertex, the way out to where cloth hanging from the torso's bulges lies: (n, 3),
    horizontal, up to CAP. Around the torso's vertical line, cloth below a point of the torso is at
    least as far out as it, less HANG per metre down. Only bulges the CLOTH (points) is over count:
    trousers do not hang from the bust."""
    out = np.zeros_like(verts)
    i = np.flatnonzero(torso.mask)
    under = cKDTree(cloth).query(verts[i], distance_upper_bound=NEAR)[0] < NEAR
    d = verts[i][:, [0, 2]] - torso.axis
    r = np.linalg.norm(d, axis=1)
    sector = np.floor((np.arctan2(d[:, 0], d[:, 1]) + np.pi) / np.radians(2)).astype(int)
    y = verts[i, 1]
    reach = np.zeros(len(i))
    for k in np.unique(sector):
        for near in (k - 1, k, k + 1):                    # a sector takes its neighbours' bulges too
            src, dst = np.flatnonzero((sector == near) & under), np.flatnonzero(sector == k)
            order = src[np.argsort(-y[src])]                  # top down
            best = np.maximum.accumulate(r[order] - HANG * y[order])
            at = np.searchsorted(-y[order], -y[dst], side="left") - 1      # the last point strictly above
            ok = at >= 0
            reach[dst[ok]] = np.maximum(reach[dst[ok]], best[at[ok]] + HANG * y[dst[ok]] - r[dst[ok]])
    reach = np.minimum(reach, cap[i])
    out[i, 0], out[i, 2] = (d / r[:, None].clip(1e-9) * reach[:, None]).T
    return out


def drape(cloth, faces, body, body_faces, cap, torso):
    """How far to move each point of the cloth (n, 3) so that it lies over the body's hollows
    filled (filled()) and hangs from the torso's bulges (hang()), keeping its own gap up to THICK
    above that, and at least MIN_GAP above the skin. Cloth further than NEAR from the skin, or
    facing away from it, stays."""
    fill, hung = filled(body, body_faces, cap), hang(body, torso, cap, cloth)
    deeper = np.linalg.norm(hung, axis=1) > np.linalg.norm(fill, axis=1)
    fill[deeper] = hung[deeper]
    keys = np.stack([fill, body, sl.smooth_normals(body, body_faces)], 1)
    at, dist = sl.carry(body, body_faces, keys, cloth, faces)
    fill, skin, n = at[:, 0], at[:, 1], at[:, 2]
    n = n / np.linalg.norm(n, axis=1, keepdims=True).clip(1e-9)
    depth = np.linalg.norm(fill, axis=1)
    u = np.where(depth[:, None] > 1e-6, fill / depth[:, None].clip(1e-9), n)       # the way it is lifted
    gap, along = np.einsum("ij,ij->i", cloth - skin, n), np.einsum("ij,ij->i", cloth - skin, u)
    target = np.maximum(along, depth + gap.clip(MIN_GAP, THICK))
    facing = np.einsum("ij,ij->i", sl.smooth_normals(cloth, faces), n) > 0
    lift = (target - along) * (facing & (dist < NEAR) & (gap < NEAR))
    return sl.smooth_vectors(cloth, faces, u * lift[:, None], 2)


def renormal(c, verts):
    """c's normals for its vertices moved to VERTS: each turned as its smooth normal turns, so the
    hard edges stay."""
    welded, places = weld(c.verts)
    before = face_normals_to_vertex(places, welded[c.faces])
    at = np.zeros_like(places)
    at[welded] = verts
    n = c.normals + (face_normals_to_vertex(at, welded[c.faces]) - before)[welded]
    return n / np.linalg.norm(n, axis=1, keepdims=True).clip(1e-9)


def covered_skin(body, body_keys, garment, garment_keys, given=None, shape=None):
    """GIVEN: skin that is covered whatever the cloth's shape says (a mask of vertices). SHAPE: the
    garment's own slider values ({slider: value}, garment.yaml's shape), at which it is always worn,
    so the skin must stay covered there too. Which of the body's triangles the garment hides, and which of its vertices stay under the
    garment's edge. Returns (hidden per triangle, metres to tuck per vertex, offsets at each slider's ends)."""
    states = [(body.verts, garment.verts)]
    ours = {n: d for n, d, _ in garment_keys}
    for name, d, _ in body_keys:
        states.append((body.verts + d, garment.verts + ours.get(name, 0)))
    for less in (False, True):                   # every slider at 1 at once, and every one at -1
        names = [n for n, _, _ in body_keys if n.endswith(sl.LESS) == less]
        if len(names) > 1:
            d = dict((n, d) for n, d, _ in body_keys)
            states.append((body.verts + sum(d[n] for n in names), garment.verts + sum(ours.get(n, 0) for n in names)))
    if shape:                                    # as worn: the garment's own slider values together
        d = dict((n, d) for n, d, _ in body_keys)
        at = [(n if v > 0 else n + sl.LESS, abs(v)) for n, v in shape.items() if v]
        at = [(k, v) for k, v in at if k in d]
        if at:
            states.append((body.verts + sum(d[k] * v for k, v in at), garment.verts + sum(ours.get(k, 0) * v for k, v in at)))
    welded, places = weld(body.verts)
    off = []
    for bv, gv in states:
        off.append(offsets(bv, sl.smooth_normals(bv, body.faces), gv, garment.faces))
    covered = ~np.isnan(off).any(0)
    if given is not None:
        covered |= given
    whole = np.ones(len(places), bool)                       # vertices in one place are one
    np.logical_and.at(whole, welded, covered)
    first = np.zeros(len(places), int)
    first[welded] = np.arange(len(welded))
    if whole.any():
        whole |= folds(places, welded[body.faces], sl.smooth_normals(body.verts, body.faces)[first], whole, garment.verts, garment.faces)
    covered = whole[welded]
    deep = covered.copy()
    if (~covered).any():
        gap = np.nan_to_num(np.array(off), nan=0).max(0).clip(0)
        deep &= cKDTree(body.verts[~covered]).query(body.verts)[0] > MARGIN + LOOK_IN * gap
    hidden = deep[body.faces].all(1)
    shown = np.zeros(len(body.verts), bool)
    shown[body.faces[~hidden]] = True
    tuck = np.zeros(len(body.verts))
    edge = covered & shown
    tuck[edge] = (BELOW - np.nan_to_num(np.array(off)[:, edge], nan=OVER).min(0)).clip(TUCK, TUCK_MAX)
    np.maximum.at(deepest := np.zeros(len(places)), welded, tuck)
    return hidden, deepest[welded], off


def pack_bits(mask):
    return base64.b64encode(np.packbits(mask, bitorder="little").tobytes()).decode()


def unpack_bits(text, n):
    return np.unpackbits(np.frombuffer(base64.b64decode(text), np.uint8), bitorder="little")[:n].astype(bool)


def multipliers(folder):
    """garment.yaml's slider_multiplier: {slider: {x: k}}, as {slider: k}. A slider's movement across
    the body (x) is multiplied by k, for a garment that should widen more or less than the skin under it."""
    f = Path(folder) / "garment.yaml"
    found = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("slider_multiplier") if f.exists() else None
    out = {}
    for name, axes in (found or {}).items():
        if not isinstance(axes, dict) or set(axes) - {"x"} or not isinstance(axes.get("x"), (int, float)) or axes["x"] <= 0:
            raise SystemExit(f"{f}: slider_multiplier.{name} takes one number above 0, as x: 1.1")
        out[name] = float(axes["x"])
    return out


def shaped(folder):
    """garment.yaml's shape: {slider: value}, the slider values the garment adds while worn
    (docs/formats/garments.md, Garments that shape the body), or {}."""
    f = Path(folder) / "garment.yaml"
    found = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("shape") if f.exists() else None
    return {str(k): float(v) for k, v in (found or {}).items()}


def fit(c, body_name, body_path, log=print, given=None, multiplier=None, shape=None):
    """The garment's sliders, taken from the skin under it, and the skin it hides: (morphs, extras).
    GIVEN: points on the skin its author hides, or the extras of the mesh as it was fitted before.
    MULTIPLIER: {slider: k} from garment.yaml, each slider's sideways movement times k.
    SHAPE: garment.yaml's shape, the slider values it is worn at (covered_skin)."""
    body, keys = load_cooked(body_path), load_morphs(body_path)
    cap, torso = span_max(body), Torso(body)
    lift = drape(c.verts, c.faces, body.verts, body.faces, cap, torso)
    log(f"  stretched over the body's hollows: up to {np.linalg.norm(lift, axis=1).max() * 1000:.1f} mm out")
    c.normals = renormal(c, c.verts + lift)
    c.verts = c.verts + lift
    morphs = []
    if keys:
        moved, _ = sl.carry(body.verts, body.faces, np.stack([d for _, d, _ in keys], 1), c.verts, c.faces)
        moved = sl.smooth_vectors(c.verts, c.faces, moved, FOLLOW_SMOOTH)
        welded, places = weld(c.verts)
        base = face_normals_to_vertex(places, welded[c.faces])
        for q, (name, d, _) in enumerate(keys):
            if k := (multiplier or {}).get(name.removesuffix(sl.LESS)):
                moved[:, q, 0] *= k                                 # then hung over the body again, so never inside it
            moved[:, q] += drape(c.verts + moved[:, q], c.faces, body.verts + d, body.faces, cap, torso)
            size = np.linalg.norm(moved[:, q], axis=1).max()
            if size < sl.TINY:
                continue
            at = np.zeros_like(places)
            at[welded] = c.verts + moved[:, q]
            morphs.append((name, moved[:, q], (face_normals_to_vertex(at, welded[c.faces]) - base)[welded]))
            log(f"  {name}: up to {size * 1000:.1f} mm, with the skin under it")
    if isinstance(given, dict):
        same = given.get("body_vertices") == len(body.verts) and "given" in given
        given = unpack_bits(given["given"], len(body.verts)) if same else None
    elif given is not None:
        given = cKDTree(given).query(body.verts)[0] < mpfb.SAME_BODY if len(given) else None
    hidden, tuck, off = covered_skin(body, keys, c, morphs, given, shape)
    log(f"  hides {hidden.sum()} of the {len(body.faces)} triangles of bodies/{body_name}; "
        f"{(tuck > 0).sum()} vertices stay under its edges")
    labels = ["as it is", *(f"{n.removesuffix(sl.LESS)} at -1" if n.endswith(sl.LESS) else f"{n} at 1" for n, _, _ in keys),
              "every slider at 1", "every slider at -1", "as worn (its shape)"]
    for label, o in zip(labels, off):
        through = lambda mask: int((o[mask] < 0).sum())
        all_covered = ~np.isnan(o)
        log(f"    {label}: skin through the cloth at {through(all_covered)} vertices before, "
            f"{int((o + tuck < 0)[tuck > 0].sum())} after")
    sole = round(float(body.verts[:, 1].min() - c.verts[:, 1].min()), 4)          # the engine stands them on it
    return morphs, {**({"sole": sole} if sole > 0.001 else {}), **({"given": pack_bits(given)} if given is not None else {}), "body": body_name, "body_triangles": len(body.faces), "body_vertices": len(body.verts),
                    "hidden": pack_bits(hidden), "tuck": base64.b64encode(np.round(tuck / TUCK_STEP).astype(np.uint8).tobytes()).decode()}


def write(path, c, morphs, extras):
    material = {"name": "garment", "doubleSided": True, "pbrMetallicRoughness": {
        "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.85}}
    path.parent.mkdir(parents=True, exist_ok=True)
    write_glb(path, c, name="garment", material=material, extras=extras, morphs=morphs)


# ---- the group's bodies and garments, in every pack --------------------------------------------

def group_folders(name):
    """The folder of the pack that defines the group, then those of packs that add to it."""
    found = [p / "groups" / name for p in packcheck.pack_folders(packcheck.ROOT) if (p / "groups" / name).is_dir()]
    defining = [g for g in found if any((g / d).is_dir() for d in packcheck.DEFINES)]
    if not defining:
        raise SystemExit(f"no pack defines the group '{name}'")
    return defining[:1] + [g for g in found if g != defining[0]]


def bodies(folders):
    return {f.parent.name: f for g in folders for f in sorted((g / "bodies").glob("*/mesh.glb"))}


def refresh(group_name, only_body=None, log=print):
    """Fit the group's garments again to bodies or sliders that changed."""
    folders = group_folders(group_name)
    there = bodies(folders)
    for path in [f for g in folders for f in sorted((g / "garments").glob("*/mesh.glb"))]:
        extras = load_extras(path)
        body = extras.get("body")
        if body not in there or only_body not in (None, body):
            continue
        log(f"  garment {path.parent.name}")
        c = load_cooked(path)
        morphs, fitted = fit(c, body, there[body], log, extras, multipliers(path.parent), shaped(path.parent))
        if "hangs_below" in extras:
            b = load_cooked(there[body])
            fitted = hanging.free_below(fitted, b.verts, b.faces, extras["hangs_below"])
        write(path, c, morphs, fitted)


# ---- from an export ----------------------------------------------------------------------------

def pick(c, worn, wanted, source):
    names = {i: c.parts[i].source or c.parts[i].name for i in worn}
    listing = ", ".join(names.values()) or "nothing"
    if not worn:
        raise SystemExit(f"{source}: the person wears nothing. Load the garment in Blender (Clothes library) and export again.")
    if not wanted:
        if len(worn) > 1:
            raise SystemExit(f"{source}: the person wears {listing}. Pick one with --part.")
        return worn
    out = []
    for w in wanted:
        hits = [i for i, n in names.items() if w.lower() in n.lower()]
        if len(hits) != 1:
            raise SystemExit(f"--part {w} fits {len(hits)} of the things worn: {listing}")
        out += hits
    return sorted(set(out))


def load_worn(source, group, wanted):
    """What the person in SOURCE wears, on the group's skeleton, and their bare body."""
    mpfb.check_export(source)
    c, base, on_head, worn = mpfb.load(source)
    chosen = pick(c, worn, wanted, source)
    _, moved, jaw = mpfb.face_shapes(c, base, on_head)
    mpfb.fit_to_group(c, base, jaw, moved, group)
    c, skin = mpfb.bare_skin(c, base, group)
    return mpfb.select(c, chosen), skin


def load_download(sources, group, body):
    """(the garment of one or more .mhclo files on a body of the group, on the group's skeleton; the
    points of the body's skin that the files hide)"""
    c, hides, ref = None, set(), hg.load_group_skeleton(group)
    for s in sources:
        one, clothes, form = mhclo.dress(s, body.parent)
        hides |= set(clothes["hides"])
        about = clothes["about"]
        print(f"{Path(s).name} says: author {about.get('author', '?')}, licence {about.get('licence', '?')}")
        if c is None:
            c = one
            continue
        join = lambda what: np.concatenate([getattr(c, what), getattr(one, what)])
        c = replace(c, verts=join("verts"), normals=join("normals"), uv=join("uv"), joints=join("joints"), weights=join("weights"),
                    faces=np.r_[c.faces, one.faces + len(c.verts)], face_part=np.r_[c.face_part, one.face_part + len(c.parts)],
                    parts=[*c.parts, *one.parts])
    return rigmod.conform(c, ref)[0], rigmod.conform(form, ref)[0].verts[sorted(hides)]


def pick_body(there, wanted, group):
    if not there:
        raise SystemExit(f"{group.name} has no bodies")
    if wanted not in there and (wanted or len(there) > 1):
        raise SystemExit(f"{group.name} has the bodies {', '.join(there)}. Pick the one the garment is for with --body.")
    return wanted or next(iter(there))


LENGTHEN_REACH = 0.15   # metres above the hem that lengthen draws the cloth down from


def shorten(c, by):
    """The garment without its lowest BY metres: cut level, in the rest pose. Sleeves stay whole: cloth on the
    arms' bones (most of its weight) is not cut, though a sleeve hangs lower than the hem."""
    arms = ~hanging.hanging(c, np.inf)
    low, top = c.verts[~arms, 1].min() if (~arms).any() else c.verts[:, 1].min(), c.verts[:, 1].max()
    if not 0 < by < top - low:
        raise SystemExit(f"--shorten {by}: the garment is {top - low:.2f} m high; give metres, such as 0.1")
    c, _, above = hg.cut(c, c.verts.copy(), low + by)
    on_arms = (~hanging.hanging(c, np.inf))[c.faces].all(1)
    return submesh(c, above | on_arms)[0]


def lengthen(c, by, body):
    """The garment with its hem carried BY metres further down the body (the reverse of shorten): the cloth
    below LENGTHEN_REACH above the hem (not the sleeves') is drawn down, the hem by BY, less and less higher
    up, each point as far off the skin as before. Its folds (a turned-up hem) and texture go with it, the
    texture drawn out a little. For a top that ends above the trousers' waistband."""
    sleeve = ~hanging.hanging(c, np.inf)
    if sleeve.all():
        raise SystemExit("--lengthen: the garment is all sleeves")
    low = c.verts[~sleeve, 1].min()
    reach = max(LENGTHEN_REACH, 3 * by)
    w = np.clip((low + reach - c.verts[:, 1]) / reach, 0, 1) * ~sleeve
    b = load_cooked(body)
    tree, bn = cKDTree(b.verts), sl.smooth_normals(b.verts, b.faces)
    off = lambda p, at: np.einsum("ij,ij->i", p - b.verts[at], bn[at])     # how far off the skin, along its normal
    _, at = tree.query(c.verts)
    gap = off(c.verts, at)
    moved = c.verts - np.outer(w * by, [0, 1, 0])
    _, at2 = tree.query(moved)
    moved += bn[at2] * ((gap - off(moved, at2)) * (w > 0))[:, None]
    return replace(c, verts=moved)


def find_body(skin, there, group):
    """Which of the group's bodies the person in the export has."""
    far = {n: float(np.quantile(cKDTree(load_cooked(f).verts).query(skin)[0], 0.9)) for n, f in there.items()}
    best = min(far, key=far.get) if far else None
    if best is None or far[best] > mpfb.SAME_BODY:
        near = f" (the nearest, {best}, is {far[best] * 1000:.0f} mm off)" if best else ""
        raise SystemExit(f"the person in this export has none of the bodies of {group.name}{near}. A garment is made for one "
                         f"body: dress the person one of them was exported from, with the same shape.")
    return best


def texture_side(c, size):
    """The longer side to give a texture of SIZE on the garment."""
    side = min(TEX, max(size))
    cross = lambda a, b: np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum()
    t, p = c.uv[c.faces] * np.array(size) / max(size), c.verts[c.faces]
    cloth = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum()
    per_metre = np.sqrt(cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / max(cloth, 1e-9))
    while side > 256 and side / 2 * per_metre > DENSE:
        side //= 2
    return side


def save_texture(part, c, folder, name):
    """The part's texture and normal map, no larger than the garment C needs. Returns the files written."""
    files, uv = [], c.uv
    for src, suffix in ((part.image, ""), (part.normal_image, ".normal")):
        out = folder / f"{name}{suffix}.png"
        if src is None or (suffix and not textures.is_normal_map(src)):
            out.unlink(missing_ok=True)
            continue
        im = Image.open(src)
        side = texture_side(c, im.size)
        if max(im.size) > side:
            im = im.resize([max(1, round(s * side / max(im.size))) for s in im.size], Image.LANCZOS)
        holes = False
        if not suffix and im.mode == "RGBA":                 # see-through only where the mesh uses it
            a = np.asarray(im)[..., 3]
            spots = ((uv % 1.0) * [a.shape[1], a.shape[0]]).astype(int).clip(0, [a.shape[1] - 1, a.shape[0] - 1])
            holes = bool((a[spots[:, 1], spots[:, 0]] < 128).any())
        folder.mkdir(parents=True, exist_ok=True)
        im.convert("RGBA" if holes else "RGB").save(out, optimize=True)
        files.append(out.name)
    return files


def credit(args, ap):
    """Fill in who made the garment, and its licence and source, from the credits.yaml beside each download."""
    files = [Path(s).parent / "credits.yaml" for s in args.source]
    if files and all(f.exists() for f in files):
        all_of = [yaml.safe_load(f.read_text(encoding="utf-8")) for f in files]
        join = lambda key: ", ".join(dict.fromkeys(str(c[key]) for c in all_of))
        licences = [c["licence"] for c in all_of]
        strictest = next((x for x in licences if x not in LICENCES), None) or max(licences, key=LICENCES.index)
        args.author, args.licence, args.url = args.author or join("author"), args.licence or strictest, args.url or join("source")
    if not args.author or not args.licence:
        ap.error("--author and --licence are needed: this source has no credits.yaml")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="+")
    ap.add_argument("--pack", required=True, help="the pack's folder, such as mods/my_clothes")
    ap.add_argument("--group", required=True, help="the group's name; any pack may define it")
    ap.add_argument("--name", required=True, help="the garment's name, such as jeans")
    ap.add_argument("--slots", required=True, help="the slots it occupies, such as legs,thighs,waist")
    ap.add_argument("--look", help="the name of its first look, such as blue_jeans (default: the garment's name)")
    ap.add_argument("--label", help='what players see, such as "Blue Jeans" (default: made from the look)')
    ap.add_argument("--body", help="with an .mhclo file: the body it is for, if the group has more than one")
    ap.add_argument("--url", help="where the garment was downloaded, for its credits")
    ap.add_argument("--part", action="append", default=[], help="the mesh to take, by part of its name in Blender")
    ap.add_argument("--texture", help="its texture, if the download names none or the wrong file")
    ap.add_argument("--shorten", type=float, metavar="METRES", help="cut this much off the bottom, such as 0.1 for a top that reaches over the hips")
    ap.add_argument("--lengthen", type=float, metavar="METRES", help="carry the hem this much further down the body, such as 0.04 for a top that ends above the trousers")
    ap.add_argument("--author", help="who made the garment (not needed for a download of ./run makehuman)")
    ap.add_argument("--licence", help=f"its licence: {', '.join(LICENCES)}")
    ap.add_argument("--person", metavar="SKIN", help="the .glb is an unrigged person: SKIN names the meshes of their skin (a regular expression)")
    ap.add_argument("--loose", action="store_true", help="the .glb is a garment alone, with no body: a coat")
    ap.add_argument("--facing", type=float, default=0.0, help="with --person or --loose: degrees the model is turned from facing +Z")
    ap.add_argument("--hang", nargs="?", const="free", choices=["free", "knee", "outer"],
                    help="the cloth below the hips hangs on chains of bones that swing, as a long skirt; "
                         "knee: joints only at the hips and knees, stiff panels, for a narrow skirt; "
                         "outer: chains down the outline of a skirt in layers")
    ap.add_argument("--bulge", type=float, default=0.0, metavar="M",
                    help="with --hang: metres the cloth below the hips stands further out from the legs")
    ap.add_argument("--sleeves", action="store_true",
                    help="wide sleeves hang on chains of bones under the forearms that swing, as bell sleeves")
    ap.add_argument("--overwrite", action="store_true", help="replace the mesh, slots and this look of a garment that exists")
    args = ap.parse_args(argv)
    credit(args, ap)
    look = args.look or args.name
    for what, value in (("--group", args.group), ("--name", args.name), ("--look", look)):
        if not value.replace("_", "").isalnum() or value != value.lower():
            raise SystemExit(f"{what} {value}: use lowercase letters, digits and underscores")
    if look in packcheck.GARMENT_FILES:
        raise SystemExit(f"--look {look}: that name is taken by a file every garment has")
    pack = Path(args.pack)
    if not (pack / "pack.yaml").exists() and pack.resolve() not in [p.resolve() for p in packcheck.pack_folders(packcheck.ROOT)] \
            and pack.resolve().parent.name not in ("packs", "mods"):
        raise SystemExit(f"--pack {pack}: a pack is a folder in packs/ or mods/, such as mods/my_clothes")
    if args.licence not in LICENCES and not hg.is_local(pack):
        raise SystemExit(f"--licence {args.licence}: only {', '.join(LICENCES)} can go in a pack that is shared. "
                         f"Use --pack packs/local to try it on your own computer.")
    folders = group_folders(args.group)
    group = folders[0]
    slots = [s.strip() for s in args.slots.split(",") if s.strip()]
    if errors := packcheck.slot_errors(slots, packcheck.group_slots(group), args.group):
        raise SystemExit("--slots: " + "; ".join(errors))
    out = pack / "groups" / args.group / "garments" / args.name
    if out.exists() and not args.overwrite:
        raise SystemExit(f"{out} exists. Give a new --name, or add --overwrite to replace it. "
                         f"Another look of the same mesh needs no command: add a .yaml file and a texture.")

    there = bodies(folders)
    downloads = [s for s in args.source if Path(s).suffix.lower() == ".mhclo"]
    if missing := [s for s in args.source if not Path(s).is_file()]:
        raise SystemExit(f"no such file: {', '.join(missing)}")
    if len(args.source) > 1 and len(downloads) < len(args.source):
        raise SystemExit("give several files only if all are .mhclo files; from a .glb, pick meshes with --part")
    if downloads:
        if args.part:
            raise SystemExit("--part picks one of several things worn in a .glb; an .mhclo file is one garment")
        body = pick_body(there, args.body, group)
        c, hides = load_download(downloads, group, there[body])
        origin = "a MakeHuman garment, hung on the body's base mesh by tools/importers/mhclo.py"
    elif args.loose:
        import loose
        hides = None
        body = pick_body(there, args.body, group)
        c = loose.put_on(args.source[0], there[body], args.facing)
        origin = (f"a garment alone, scaled to the shoulders of bodies/{body}, its sleeves bent onto the arms and "
                  f"stood {loose.LOOSE * 100:g} cm off the skin, {loose.LOOSE_SLEEVE * 100:g} on the arms (tools/importers/loose.py)")
    elif args.person:
        import takeoff
        hides = None
        body = pick_body(there, args.body, group)
        c = takeoff.take(args.source[0], there[body], args.part, args.person, args.facing)
        origin = (f"taken off an unrigged person and moved onto bodies/{body}, keeping its distance from the skin "
                  f"round the body at each height, and its sleeves along the arms (tools/importers/takeoff.py)")
    else:
        hides = None
        c, skin = load_worn(args.source[0], group, args.part)
        body = find_body(skin, there, group)
        origin = "taken from a character made with MPFB"
    if args.shorten is not None:
        c = shorten(c, args.shorten)
        hides = hides[hides[:, 1] > c.verts[:, 1].min()] if hides is not None else None
    if args.lengthen is not None:
        c = lengthen(c, args.lengthen, there[body])
    used = [c.parts[i] for i in np.unique(c.face_part)]
    if args.texture:
        if len(used) > 1 or not Path(args.texture).is_file():
            raise SystemExit("--texture: give one file that exists, for a garment of one piece")
        used[0].image = Path(args.texture)
    if any(p.image is None for p in used):
        raise SystemExit(f"{', '.join(p.source for p in used if p.image is None)} has no texture. Name its file with --texture.")
    title = ", ".join(p.source for p in used)
    if len(used) > 1:
        c = textures.merge(c)
        used = [c.parts[i] for i in np.unique(c.face_part)]
    keep = set(range(len(c.names))) - set(c.subtree(c.bone("Neck"))) | {c.bone("Neck")}
    hg.reassign(c, sorted(keep), c.bone("Neck"))              # a garment hangs on the body's bones, not the head's
    print(f"{args.name}: {title}, {len(c.faces)} triangles, on bodies/{body}")
    morphs, fitted = fit(c, body, there[body], given=hides, multiplier=multipliers(out), shape=shaped(out))
    if args.sleeves:
        c, made = sleeves.add_sleeves(c)
        if not made:
            raise SystemExit(f"--sleeves: no sleeve stands more than {sleeves.TIGHT:g} m off the forearm; leave it out")
        print(f"  sleeves on {len(made)} chains")
    if args.hang:
        b = load_cooked(there[body])
        c, made, top = hanging.add_chains(c, knee=args.hang == "knee", by=args.bulge, outer=args.hang == "outer")
        if not made:
            raise SystemExit(f"--hang: the cloth hangs less than {hanging.LONG:g} m below the hips; leave it out")
        fitted = hanging.free_below(fitted, b.verts, b.faces, top)
        print(f"  hangs below {top:.2f} m on {len(made)} chains of {', '.join(str(len(x) - 1) for _, x in made)} bones; "
              f"the skin below is never hidden")
    write(out / "mesh.glb", c, morphs, fitted)
    files = save_texture(used[0], c, out / "textures", look)
    # the slots are new; any other line (swing, running) is kept
    kept = [x for x in (out / "garment.yaml").read_text().splitlines() if not x.startswith("slots:")] \
        if (out / "garment.yaml").exists() else []
    (out / "garment.yaml").write_text("\n".join([f"slots: [{', '.join(slots)}]", *kept]) + "\n")
    label = args.label or look.replace("_", " ").capitalize()
    (out / f"{look}.yaml").write_text(yaml.safe_dump({"label": label, "texture": f"{look}.png"}, sort_keys=False, allow_unicode=True))
    hg.write_provenance(out, {"title": title, **({"source": args.url} if args.url else {}), "file": ", ".join(Path(s).name for s in args.source),
                              "author": args.author, "licence": args.licence,
                              "fetched": datetime.date.today().isoformat()},
                        f"{origin}; put on the group's skeleton, with the sliders of bodies/{body}; "
                        f"textures at most {TEX} pixels wide, and no sharper than needed" + (f"; {args.shorten:g} m cut off the bottom" if args.shorten else "")
                        + (f"; its hem carried {args.lengthen:g} m further down" if args.lengthen else ""))
    if not (pack / "pack.yaml").exists():
        (pack / "pack.yaml").write_text(mpfb.PACK_YAML)
    print(f"wrote {out}: mesh.glb, garment.yaml, {look}.yaml, textures/{', '.join(files)}")
    errors = packcheck.check()
    for e in errors:
        print("ERROR " + e)
    print("FAILED" if errors else f"passed. To wear it, add to an NPC file:\ninitial_outfit:\n  - {args.name}/{look}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
