"""A group's sliders, and refreshing its heads and bodies from the group (docs/formats/sliders.md).

  ./run sliders seed [--group G] [--force]    write <group>/sliders/mesh.glb with the group's sliders
  ./run sliders refresh [--group G] [--only heads/carla]
  ./run sliders size s|l [--group G] [--force]   make the group's other clothing size, from a group
                                              whose name ends in _m (female_medium_humanoid_s)
  ./run sliders bake [--group G]              once, for a man's group without garments: give it the
                                              chest it rests with (CHEST)
  ./run sliders targets FOLDER                once: pack MakeHuman's targets (*.target.gz) into
                                              tools/importers/mh_targets.npz

The body sliders are made from MakeHuman's own targets (CC0), which MPFB keeps in its data/targets
folder, applied to the base mesh in the shape of the group's first body (its makehuman.glb). Each
slider has a key for 0 to 1 (`belly`) and one for 0 to -1 (`belly_minus`, LESS): an NPC file gives
values from -1 to 1.

Sliders are shape keys on one mesh per group, `<group>/sliders/mesh.glb`: the group's reference
body (from `skeleton/mesh.glb`, untextured, head included) with one shape key per slider. Body
sliders move the body, face sliders the head; a slider may move both. They change the mesh only,
never the bones (CH-04, CH-07); the engine moves bones for `height` and for the end bones in
SOFT (docs/formats/sliders.md, Bones).

`refresh` brings every head and body of the group up to date with the group:
  1. Bones the group's skeleton has and the piece lacks are added, placed relative to their parent
     as in the group's skeleton and carrying no weight: end bones added to the group (a ponytail,
     a tail) reach every piece. A head takes only bones below Neck.
  2. Every slider is carried onto the piece as a shape key of the same name. The slider mesh is
     wrapped onto the piece's surface (the part on the piece's side of the neck seam), and each
     vertex of the piece takes the slider's movement at the nearest point of the wrapped mesh that
     faces the same way. Nothing moves within the neck band, so the seam stays exact (CH-11); the
     movement fades in over the next FADE metres. A slider that moves the piece by less than
     TINY is left off it.
`size` makes the next clothing size down or up (docs/design.md, Groups). It copies the _m group
and moves its reference body, every body and every garment by its own weight key, times
SIZES[size]'s middle over m's half-width (MakeHuman's weight is linear on each side of its average,
so 1.5 of `weight_minus` is MakeHuman's weight -0.75). Heads stay: weight does not move them. Then
it seeds the new group's sliders, for its own stretch of weight, and refreshes it, which fits the
garments again.
`human_group head` and `body` refresh the piece they write, so new pieces get the sliders too.
"""

import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import trimesh
import yaml
from scipy.spatial import cKDTree

import human_group as hg
import mhclo
import physics
import rig as rigmod
import wrap as wrapmod
from gltfio import Gltf
from character import face_normals_to_vertex, load_cooked, load_extras, load_morphs, weld, write_glb

SLIDERS = "sliders/mesh.glb"
EXPRESSIONS = "expressions/mesh.glb"
FADE = 0.02            # metres beyond the neck band over which a slider fades in
TINY = 1e-4            # metres: a slider moving a piece less than this is left off it
REACH = 0.01           # metres past the seam the slider mesh is taken, on the piece's side, for the wrap
INSIDE = 0.003        # metres from the carried surface beyond which a vertex is inside the mouth
SMOOTH = 3            # rounds of neighbour averaging of a head's carried movement (lips that are one surface)
EYE_CLEAR = 0.001     # metres a shape key keeps the skin above an eyeball's surface
JAW_LOWER, JAW_UPPER = 0.7, 0.3   # Jaw weight above which a vertex is lower lip or chin, below which upper lip

TARGETS = Path(__file__).with_name("mh_targets.npz")
LESS = "_minus"        # the key of a slider's negative half: belly_minus
BODY_POINTS = 13380    # MakeHuman's base mesh: its first points are the body, the rest helper shapes

# The body sliders: (more, less), each a sum of MakeHuman targets times a share. {sex} is the group's.
# A macro target is the whole body at an age, muscle and weight; a slider is the step between two.
_MACRO = "universal-{sex}-young-%s"
_AVERAGE = [(_MACRO % "averagemuscle-averageweight", -1.0)]
_CUP = "female-young-averagemuscle-averageweight-%scup-%sfirmness"
LIFT = 1.2             # breast-trans-up added to each step of the largest cup: they grow forward, not down
_MORE_CUP = [(_CUP % ("max", "max"), 1.0), ("breast-trans-up", LIFT)]
_LESS_CUP = [(_CUP % ("min", "average"), 1.0)]
# a group's clothing size (the last letter of its name: female_medium_humanoid_s) is a stretch of
# MakeHuman's weight, -1 (its lightest) to 1 (its heaviest): (middle, half-width). The middle is the
# group's own body; the weight slider reaches the ends. Neighbouring sizes meet (docs/design.md, Groups).
SIZES = {"s": (-0.75, 0.25), "m": (0.0, 0.5), "l": (0.75, 0.25)}
# on a female body, each step of MakeHuman's weight brings this much of a step of cup size
WEIGHT_BREASTS = 0.8
# the share of MakeHuman's cup range the breasts slider covers: with weight at 1 in size m as well,
# the largest cup
BREASTS_RANGE = 0.6
# A man's weight above the average is a mix of MakeHuman's heaviest bodies, without and with muscle:
# its average-muscle one adds 6 litres only. At size m's end (weight 1) he is at the top of the
# healthy range: 75 kg at 173 cm, a body mass index of 25.
_HEAVY = [(_MACRO % "maxmuscle-maxweight", 0.5), (_MACRO % "minmuscle-maxweight", 0.5)]
HEAVY = 0.88
# A man's chest: MakeHuman's has a fold under it, so it is lifted, and SMOOTH rounds of neighbour
# averaging run it into the ribs. `bake` makes it the group's rest shape; the strong chest of
# upper_body_tone is smoothed the same way.
CHEST = [("breast-trans-up", 0.5), ("nipple-point-decr", 1.0)]
SMOOTH_CHEST = 10
# what a man's upper_body_tone adds to MakeHuman's muscles: a lifted chest and broad shoulders
STRONG = [("torso-muscle-pectoral-incr", 0.4, "male"), ("breast-trans-up", 0.3, "male"),
          ("torso-vshape-incr", 0.25, "male"), ("measure-shoulder-dist-incr", 1.3, "male"),
          ("l-upperarm-shoulder-muscle-incr", 1.0, "male"), ("r-upperarm-shoulder-muscle-incr", 1.0, "male")]
_MUSCLE = [(_MACRO % "maxmuscle-averageweight", 1.0), *_AVERAGE]
# a slider that counts for less as others go up, by these shares at 1: muscle tone takes off fat
EASED = {"male": {"weight": {"upper_body_tone": 0.29, "lower_body_tone": 0.29}}}
_scaled = lambda recipe, k: [(name, w * k, *rest) for name, w, *rest in recipe]


def weight_at(x):
    """The body at MakeHuman's weight x (-1 to 1) less the average one, as a recipe."""
    if x == 0:
        return []
    end, cup = ("maxweight", _MORE_CUP) if x > 0 else ("minweight", _LESS_CUP)
    plain = [(_MACRO % f"averagemuscle-{end}", abs(x)), *_scaled(_AVERAGE, abs(x))]
    if x > 0:
        plain = [*((*item, "female") for item in plain),
                 *((name, w * x * HEAVY, "male") for name, w in _HEAVY + _AVERAGE)]
    return [*plain, *((name, w * abs(x) * WEIGHT_BREASTS, "female") for name, w in cup)]


def size_of(group):
    """The group's clothing size, from the last letter of its name; m if it has none."""
    last = Path(group).name.rsplit("_", 1)[-1]
    return last if last in SIZES else "m"


def body_sliders(size="m"):
    mid, half = SIZES[size]
    return {
        "weight": (weight_at(mid + half) + _scaled(weight_at(mid), -1),
                   weight_at(mid - half) + _scaled(weight_at(mid), -1)),
        "upper_body_tone": ([*((name, w, "female") for name, w in _MUSCLE),
                             *((name, w * 0.8, "male") for name, w in _MUSCLE), *STRONG],
                            [(_MACRO % "minmuscle-averageweight", 1.0), *_AVERAGE]),
        "lower_body_tone": ([(_MACRO % "maxmuscle-averageweight", 1.0), *_AVERAGE],
                            [(_MACRO % "minmuscle-averageweight", 1.0), *_AVERAGE]),
        "breasts": (_scaled(_MORE_CUP, BREASTS_RANGE), _scaled(_LESS_CUP, BREASTS_RANGE)),
        "belly": ([("stomach-pregnant-incr", 0.5)], [("stomach-pregnant-decr", 1.0)]),
        "hips": ([("measure-hips-circ-incr", 1.0), ("buttocks-volume-incr", 0.5)],
                 [("measure-hips-circ-decr", 1.0), ("buttocks-volume-decr", 0.5)]),
        "thighs": ([("measure-thigh-circ-incr", 1.0)], [("measure-thigh-circ-decr", 1.0)]),
    }


BODY_SLIDERS = body_sliders()
ONLY = {"breasts": "female"}      # sliders that only the groups of one sex have
# the tone sliders split the body at the waist: the upper one moves these bones' regions
UPPER = {"Spine": 1.0, "Hips": 0.0, "UpperLeg": 0.0}
# kilograms per cubic metre of what a slider adds or takes away (docs/formats/sliders.md, Physics)
DENSITY = {"weight": 900, "belly": 900, "hips": 900, "thighs": 900, "breasts": 940,
           "upper_body_tone": 1060, "lower_body_tone": 1060, "upper_body_tone_minus": 900, "lower_body_tone_minus": 900}
SWING = "skeleton/soft_bones.yaml"    # how the soft bones swing, read by the engine (NpcSoft)
SOFT = ("LeftBreast", "RightBreast", "LeftButtock", "RightButtock")   # end bones that move with the sliders
ARMS = {"LeftUpperArm": "LeftHand", "RightUpperArm": "RightHand"}    # arms move as far as their hand's skin
NOSE_WIDTH = 0.7      # at 1.0, the nose's sides move out by this share of their distance from its middle


# ---- starter sliders ---------------------------------------------------------------------------

def smooth_normals(verts, faces):
    welded, wpos = weld(verts)
    return face_normals_to_vertex(wpos, welded[faces])[welded]


def smooth_field(values, verts, faces, rounds=12):
    """A per-vertex value averaged with its neighbours, over the welded mesh."""
    welded, wpos = weld(verts)
    f = welded[faces]
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    edges = np.concatenate([edges, edges[:, ::-1]])
    v = np.zeros(len(wpos))
    np.maximum.at(v, welded, values)
    deg = np.bincount(edges[:, 0], minlength=len(wpos)).clip(1)
    for _ in range(rounds):
        v = 0.5 * v + 0.5 * np.bincount(edges[:, 0], v[edges[:, 1]], minlength=len(wpos)) / deg
    return v[welded]


def bone_factor(ref, table):
    out = np.zeros(len(ref.names))
    for b, name in enumerate(ref.names):
        for a in ref.ancestors(b):
            key = ref.names[a].removeprefix("Left").removeprefix("Right")
            if key in table:
                out[b] = table[key]
                break
    return out


def eye_vertices(ref):
    eyes = [ref.bone(e) for e in hg.EYES if ref.bone(e) is not None]
    dense = rigmod.dense_weights(ref.joints, ref.weights, len(ref.names))
    return dense[:, eyes].sum(1) > 0.5 if eyes else np.zeros(len(ref.verts), bool)


def cmd_targets(args):
    """Pack the targets the sliders use, from a folder of MakeHuman *.target.gz files (looked for
    in its subfolders too), into TARGETS."""
    import gzip
    recipes = [CHEST, *(half for halves in BODY_SLIDERS.values() for half in halves)]
    wanted = {name.format(sex=sex) for recipe in recipes for name, *_ in recipe for sex in ("female", "male")}
    found, out = {p.name.removesuffix(".target.gz"): p for p in Path(args.folder).rglob("*.target.gz")}, {}
    if missing := sorted(wanted - set(found)):
        raise SystemExit(f"{args.folder} lacks {', '.join(missing)}: give MPFB's data/targets folder")
    for name in sorted(wanted):
        rows = [line.split() for line in gzip.open(found[name], "rt") if line.strip() and not line.startswith("#")]
        a = np.array(rows, float).reshape(-1, 4)
        out[name + ".index"] = a[:, 0].astype(np.uint16)
        out[name + ".move"] = (a[:, 1:4] * 0.1).astype(np.float32)          # decimetres to metres
    np.savez_compressed(TARGETS, **out)
    print(f"wrote {TARGETS.name}: {len(wanted)} targets, {TARGETS.stat().st_size / 1024:.0f} KB")


def group_sex(group):
    name = Path(group).name
    for word, sex in (("female", "female"), ("woman", "female"), ("male", "male"), ("man", "male")):
        if word in name:
            return sex
    raise SystemExit(f"the group's name, {name}, does not say whether its body sliders are MakeHuman's female or male ones: give --sex")


def smooth_chest(verts, faces, t):
    """The base mesh with its chest averaged with its neighbours, where the cup targets move it."""
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    edges = np.concatenate([edges, edges[:, ::-1]])
    near = sp.coo_matrix((np.ones(len(edges)), edges.T), shape=(len(verts),) * 2).tocsr()
    near = sp.diags(1 / np.asarray(near.sum(1)).ravel().clip(1)) @ near
    share = np.zeros(len(verts))
    cup = _CUP % ("max", "max")
    share[t[cup + ".index"].astype(int)] = np.linalg.norm(t[cup + ".move"], axis=1)
    share = np.clip(share / share.max() * 2.5, 0, 1)
    for _ in range(6):
        share = 0.5 * share + 0.5 * (near @ share)
    share[BODY_POINTS:] = 0
    for _ in range(SMOOTH_CHEST):
        verts = verts + share[:, None] * 0.5 * (near @ verts - verts)
    return verts


def apply(recipe, verts, t, sex):
    """The base mesh moved by a recipe."""
    verts = verts.copy()
    for target, share, *only in recipe:                      # a third item: only on that sex's bodies
        if not only or only[0] == sex:
            key = target.format(sex=sex)
            verts[t[key + ".index"].astype(int)] += share * t[key + ".move"]
    return verts


def base_faces():
    faces = np.load(mhclo.BASEMESH)["faces"].astype(int)
    return faces[(faces < BODY_POINTS).all(1)]


def first_form(group, ref):
    """The base mesh in the shape of the group's body that is nearest its reference body, put on
    the group's skeleton: (form, its vertices there)."""
    best = None
    for path in sorted((Path(group) / "bodies").glob("*/makehuman.glb")):
        f = load_cooked(path)
        on = rigmod.conform(replace(f, verts=f.verts.copy(), normals=f.normals.copy()), ref)[0].verts
        far = np.quantile(cKDTree(on[:BODY_POINTS]).query(ref.verts[~eye_vertices(ref)])[0], 0.9)
        if best is None or far < best[0]:
            best = (far, f, on, path)
    if best is None:
        raise SystemExit(f"{group} has no body with a makehuman.glb: the body sliders come from MakeHuman's base mesh. "
                         f"Import the group's first body again with ./run mpfb (Apply Modifiers off).")
    far, f, on, path = best
    print(f"  base mesh of {path.parent.name}: 90% of the reference body within {far * 1000:.1f} mm of it")
    return f, on


def body_keys(group, ref, sex):
    """The body sliders on the reference body: [(name, deltas)], each slider's key and its LESS key."""
    t = np.load(TARGETS)
    form, on = first_form(group, ref)
    faces = base_faces()
    names, deltas = [], []
    for slider, halves in body_sliders(size_of(group)).items():
        if ONLY.get(slider, sex) != sex:
            continue
        for half, recipe in zip(("", LESS), halves):
            moved = apply(recipe, form.verts, t, sex)
            if sex == "male" and slider + half == "upper_body_tone":
                moved = smooth_chest(moved, faces, t)
            moved = rigmod.conform(replace(form, verts=moved, normals=form.normals.copy()), ref)[0].verts
            names.append(slider + half)
            deltas.append(moved - on)
    moved, dist = carry(on, faces, np.stack(deltas, 1), ref.verts, ref.faces)
    print(f"  carried onto the reference body: nearest point median {np.median(dist) * 1000:.1f} mm, "
          f"95% {np.quantile(dist, 0.95) * 1000:.1f} mm")
    moved[eye_vertices(ref)] = 0
    dense = rigmod.dense_weights(ref.joints, ref.weights, len(ref.names))
    upper = smooth_field(dense @ bone_factor(ref, UPPER), ref.verts, ref.faces, rounds=6)
    out = []
    for q, name in enumerate(names):
        d = moved[:, q]
        if name.startswith("upper_body_tone"):
            d = d * upper[:, None]
        elif name.startswith("lower_body_tone"):
            d = d * (1 - upper)[:, None]
        out.append((name, d))
    return out


def nose_key(ref):
    """The nose's sides move out from its middle line, most at the nostrils."""
    head = ref.rest[ref.bone("Head")]
    inv = np.linalg.inv(head)
    p = ref.verts @ inv[:3, :3].T + inv[:3, 3]                     # Head frame: X left, Y up, Z forward
    eyes = np.array([(inv @ np.r_[ref.pos(e), 1])[:3] for e in hg.EYES])
    mid = eyes.mean(0)
    face = ~eye_vertices(ref)
    near = face & (np.abs(p[:, 0] - mid[0]) < 0.02) & (p[:, 1] < mid[1] - 0.015) & (p[:, 1] > mid[1] - 0.07)
    tip = p[near][np.argmax(p[near][:, 2])]
    d = p - tip
    g = np.exp(-(d[:, 0] / 0.022) ** 2 - ((d[:, 1] + 0.004) / 0.018) ** 2 - ((d[:, 2] + 0.012) / 0.016) ** 2)
    g[~face | (d[:, 2] < -0.04)] = 0
    local = np.zeros_like(p)
    local[:, 0] = (p[:, 0] - tip[0]) * NOSE_WIDTH * g
    return local @ head[:3, :3].T, tip


def cmd_seed(args):
    group = Path(args.group)
    out = group / SLIDERS
    if out.exists() and not args.force:
        raise SystemExit(f"{out} exists: edit it in Blender, or pass --force to start over (its sliders are lost)")
    ref = hg.load_group_skeleton(group)
    sex = args.sex or group_sex(group)
    body = body_keys(group, ref, sex)
    nose, tip = nose_key(ref)
    write_glb(out, ref, name="sliders", extras={"sliders_of": str(group), "density": DENSITY, "eased": EASED.get(sex, {})},
              morphs=[*((n, d, None) for n, d in body), ("nose_width", nose, None)])
    prov_path = group / "skeleton" / "provenance.yaml"
    prov = yaml.safe_load(prov_path.read_text()) if prov_path.exists() else {}
    prov.pop("changes", None)
    hg.write_provenance(out.parent, prov, "the group's reference body, untextured, with its sliders as shape keys, "
                        "made by tools/importers/sliders.py: the body sliders from MakeHuman's targets (CC0) on the "
                        "base mesh in the shape of the group's first body; nose_width")
    print(f"Wrote {out}: the reference body ({len(ref.verts)} vertices) with sliders")
    for n, d in body:
        print(f"  {n}: up to {np.linalg.norm(d, axis=1).max() * 1000:.1f} mm")
    print(f"  nose_width: up to {np.linalg.norm(nose, axis=1).max() * 1000:.1f} mm out; nose tip found "
          f"{tip[2] * 100:.1f} cm in front of the Head bone")


# ---- refresh -----------------------------------------------------------------------------------

def load_sliders(group):
    """The group's shape keys and the mesh they are on: the sliders (sliders/mesh.glb) and the face
    expressions (expressions/mesh.glb, tools/importers/expressions.py). Both are the group's
    reference body, so their keys are carried together. (mesh or None, [(name, dp, dn)])"""
    mesh, keys = None, []
    for rel in (SLIDERS, EXPRESSIONS):
        path = Path(group) / rel
        if not path.exists():
            continue
        c = load_cooked(path)
        if mesh is None:
            mesh = c
        elif len(c.verts) != len(mesh.verts) or np.abs(c.verts - mesh.verts).max() > 1e-5:
            raise SystemExit(f"{path} is not on the same mesh as the group's other shape keys: "
                             f"rebuild it from the group's reference body")
        keys += load_morphs(path)
    return mesh, keys


def graft(c, ref, side):
    """Bones of the group's skeleton the piece lacks, placed relative to their parent as in the
    group. Returns the names added."""
    allowed = set(ref.subtree(ref.bone("Neck"))) if side > 0 else set(range(len(ref.names)))
    added = []
    grew = True
    while grew:
        grew = False
        for b in sorted(allowed):
            name, p = ref.names[b], ref.parents[b]
            if c.bone(name) is not None or p < 0 or c.bone(ref.names[p]) is None:
                continue
            cp = c.bone(ref.names[p])
            rest = c.rest[cp] @ np.linalg.inv(ref.rest[p]) @ ref.rest[b]
            c.names = list(c.names) + [name]
            c.parents = np.r_[c.parents, cp]
            c.rest = np.concatenate([c.rest, rest[None]])
            added.append(name)
            grew = True
    return added


def clear_eyes(c, dp):
    """A shape key's movement with no vertex pushed into an eyeball: a vertex that would end up
    nearer an eye's centre than the eyeball's surface plus EYE_CLEAR (or than it was, if nearer
    at rest) is moved back out along the line from the centre. So a closing lid slides over the
    eye instead of through it."""
    dense = rigmod.dense_weights(c.joints, c.weights, len(c.names))
    out = dp.copy()
    for eye in hg.EYES:
        b = c.bone(eye)
        if b is None or not (dense[:, b] > 0.5).any():
            continue
        ball = dense[:, b] > 0.5
        centre = c.rest[b][:3, 3]
        radius = np.median(np.linalg.norm(c.verts[ball] - centre, axis=1))
        r0 = np.linalg.norm(c.verts - centre, axis=1)
        p = c.verts + out
        r = np.linalg.norm(p - centre, axis=1)
        allowed = np.minimum(r0, radius + EYE_CLEAR)
        push = ~ball & (r0 < radius + 0.015) & (r < allowed)
        p[push] = centre + (p[push] - centre) * (allowed[push] / np.maximum(r[push], 1e-9))[:, None]
        out[push] = p[push] - c.verts[push]
    return out


def similarity(src, dst, scale=True):
    """Scale s, rotation r and offset t with dst ~ s r src + t (Umeyama). scale=False: s = 1."""
    ms, md = src.mean(0), dst.mean(0)
    a, b = src - ms, dst - md
    u, d, vt = np.linalg.svd(b.T @ a)
    e = np.eye(3)
    if np.linalg.det(u @ vt) < 0:
        e[2, 2] = -1
    r = u @ e @ vt
    s = np.trace(np.diag(d) @ e) / (a ** 2).sum() if scale else 1.0
    return s, r, md - s * r @ ms


def face_points(c):
    """The eye bones and the nose tip, in c's frame: where a face is."""
    head = c.rest[c.bone("Head")]
    _, tip = nose_key(c)
    return np.array([c.pos("LeftEye"), c.pos("RightEye"), head[:3, :3] @ tip + head[:3, 3]])


def smooth_vectors(verts, faces, field, rounds):
    """Per-vertex vectors (n, ...) averaged with their neighbours over the welded mesh."""
    welded, wpos = weld(verts)
    f = welded[faces]
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    edges = np.concatenate([edges, edges[:, ::-1]])
    first = np.zeros(len(wpos), int)
    first[welded] = np.arange(len(welded))
    v = field[first].reshape(len(wpos), -1)
    deg = np.bincount(edges[:, 0], minlength=len(wpos)).clip(1)[:, None]
    a = sp.coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), (len(wpos), len(wpos))).tocsr()
    for _ in range(rounds):
        v = 0.5 * v + 0.5 * (a @ v) / deg
    return v[welded].reshape(field.shape)


def follow_jaw(verts, moved, dist, jaw, near):
    """Vertices away from the carried surface (dist > INSIDE) where `near` is set (inside the
    mouth: teeth, gums, tongue) move rigidly with the chin, by their Jaw weight: each key's rigid
    motion is the one that best fits its movement of the skin that follows the jaw fully. Others
    away from it do not move."""
    inside = (dist > INSIDE) & near
    skin = (dist <= INSIDE) & (jaw > 0.95) & near
    for q in range(moved.shape[1]):
        a = verts[skin]
        _, r, t = similarity(a, a + moved[skin, q], scale=False)
        p = verts[inside]
        moved[inside, q] = jaw[inside, None] * (p @ r.T + t - p)
    return inside.sum(), skin.sum()


def jaw_share(c):
    """Per vertex, its weight on the Jaw bone, or None if nothing in c follows the jaw (a scan
    whose lips are one surface)."""
    j = c.bone("Jaw")
    if j is None:
        return None
    w = rigmod.dense_weights(c.joints, c.weights, len(c.names))[:, j]
    return w if w.max() > 0.5 else None


def carry(fit, faces, deltas, tv, tf, src_jaw=None, tgt_jaw=None):
    """Movement carried from a template fitted onto a surface: each target vertex (tv, tf) takes
    the deltas (template vertices, keys, 3) at the nearest point of the fitted template (fit, faces)
    that faces the same way. With src_jaw and tgt_jaw (per vertex, how much it follows the jaw, 0
    to 1), a target vertex on the lower lip takes only from the template's lower lip, and one on
    the upper lip only from its upper lip, so the lips part. Returns (target vertices, keys, 3) and
    the distance to the point taken."""
    sp, sn, sfi = rigmod.surface_samples(fit, faces, 400_000, seed=5)
    bary = trimesh.triangles.points_to_barycentric(fit[faces[sfi]], sp)
    tn = smooth_normals(tv, tf)
    d, j = cKDTree(sp).query(tv, k=32, workers=-1)
    ok = np.einsum("nj,nkj->nk", tn, sn[j]) > 0.3
    if src_jaw is not None and tgt_jaw is not None:
        sj = np.einsum("nk,nk->n", bary, src_jaw[faces[sfi]])[j]
        ok &= ~((tgt_jaw[:, None] > JAW_LOWER) & (sj < JAW_UPPER)) & ~((tgt_jaw[:, None] < JAW_UPPER) & (sj > JAW_LOWER))
    pick = np.where(ok.any(1), np.argmax(ok, 1), 0)
    chosen = j[np.arange(len(tv)), pick]
    dist = d[np.arange(len(tv)), pick]
    moved = np.einsum("nk,nkqc->nqc", bary[chosen], deltas[faces[sfi[chosen]]])
    return moved, dist


def transfer(c, side, sl, keys, seam_h, log=print):
    """The group mesh's shape keys carried onto piece c: [(name, position deltas, normal deltas)].
    seam_h: the group's seam height in the Neck frame (a piece's extras.seam_height)."""
    to_slider = sl.rest[sl.bone("Neck")] @ np.linalg.inv(c.rest[c.bone("Neck")])
    if side > 0:                     # a head: placed by its eyes and nose, so the faces' features meet
        sc, r, t = similarity(face_points(c), face_points(sl))
        to_slider = np.eye(4)
        to_slider[:3, :3], to_slider[:3, 3] = sc * r, t
        log(f"    placed on the group mesh by eyes and nose: scale {sc:.3f}")
    tv = c.verts @ to_slider[:3, :3].T + to_slider[:3, 3]
    tf = c.faces

    # the group mesh on the piece's side of the seam, without eyeballs, welded for the wrap
    h = hg.to_neck(sl, sl.verts)[:, 1]
    keep = (side * (h - seam_h) > -REACH) & ~eye_vertices(sl)
    welded, wpos = weld(sl.verts)
    faces = welded[sl.faces][keep[sl.faces].all(1)]
    used = np.unique(faces)
    sub_faces = np.searchsorted(used, faces)
    first = np.zeros(len(wpos), int)
    first[welded] = np.arange(len(welded))
    deltas = np.stack([d[first[used]] for _, d, _ in keys], 1)          # (used, keys, 3)
    sl_jaw, c_jaw = jaw_share(sl), jaw_share(c)

    fit = wrapmod.wrap(wpos[used], sub_faces, trimesh.Trimesh(tv, tf, process=False),
                       stiffness=(40, 15, 6, 3), steps=3, max_dist=(0.05, 0.01), log=log)
    moved, dist = carry(fit, sub_faces, deltas, tv, tf,
                        None if sl_jaw is None else sl_jaw[first[used]], c_jaw)
    if side > 0:
        moved = smooth_vectors(tv, tf, moved, SMOOTH)
    log(f"    group mesh on the piece: nearest point median {np.median(dist) * 1000:.1f} mm, "
        f"95% {np.quantile(dist, 0.95) * 1000:.1f} mm" + ("" if c_jaw is None or sl_jaw is None else "; lips kept apart"))

    inside = side * (hg.to_neck(c, c.verts)[:, 1] - seam_h)
    fade = hg.smoothstep((inside - hg.BAND[side]) / FADE)
    fade[eye_vertices(c)] = 0                                             # eyeballs turn with their bones only
    back = np.linalg.inv(to_slider)[:3, :3]
    welded_c, wpos_c = weld(c.verts)
    base_n = face_normals_to_vertex(wpos_c, welded_c[c.faces])
    out = []
    for q, (name, _, _) in enumerate(keys):
        dp = clear_eyes(c, (moved[:, q] @ back.T) * fade[:, None])
        size = np.linalg.norm(dp, axis=1).max()
        if size < TINY:
            log(f"    {name}: does not move this piece")
            continue
        moved_pos = np.zeros_like(wpos_c)
        moved_pos[welded_c] = c.verts + dp
        dn = (face_normals_to_vertex(moved_pos, welded_c[c.faces]) - base_n)[welded_c]
        dn[fade == 0] = 0
        out.append((name, dp, dn))
        log(f"    {name}: up to {size * 1000:.1f} mm")
    return out


def load_tangents(path):
    """The skinned primitives' own tangents, in load order, or None."""
    g = Gltf(path)
    out = []
    for node in g.nodes:
        if "mesh" in node and node.get("skin") == 0:
            for p in g.json["meshes"][node["mesh"]]["primitives"]:
                a = p["attributes"]
                if "TEXCOORD_0" in a and "JOINTS_0" in a:
                    if "TANGENT" not in a:
                        return None
                    out.append(g.accessor(a["TANGENT"]))
    return np.concatenate(out) if out else None


def bone_moves(c, morphs):
    """How far each soft-tissue bone (SOFT) moves with each shape key, in metres in the model's rest
    frame: the mean of its skin's movement, by weight (the extras' `bone_moves`, {key: {bone: [x, y, z]}}).
    The game moves the bone and its bind poses by it, so the skin stays and the pivot follows.
    An upper arm moves as far as the skin of its hand does: broader shoulders carry the arm out."""
    dense = rigmod.dense_weights(c.joints, c.weights, len(c.names))
    out = {}
    for name, d, *_ in morphs:
        for bone, skin in {**{b: b for b in SOFT}, **ARMS}.items():
            b = c.bone(skin)
            if b is None or (w := dense[:, b]).sum() == 0:
                continue
            m = (w[:, None] * d).sum(0) / w.sum()
            if np.linalg.norm(m) > TINY:
                out.setdefault(name, {})[bone] = [round(float(x), 5) for x in m]
    return out


def refresh_piece(path, side, group, ref=None, sliders=None, log=print):
    """Bring one head (side +1) or body (-1) up to date with the group. Rewrites its mesh.glb."""
    group = Path(group)
    ref = ref if ref is not None else hg.load_group_skeleton(group)
    sl, keys = sliders if sliders is not None else load_sliders(group)
    c = load_cooked(path)
    extras = load_extras(path)
    added = graft(c, ref, side)
    log(f"  {Path(path).parent.name}: " + (f"added bones {', '.join(added)}" if added else "no new bones"))
    morphs = []
    if sl is not None and keys:
        morphs = transfer(c, side, sl, keys, float(extras["seam_height"]), log)
    about = load_extras(group / SLIDERS) if (group / SLIDERS).exists() else {}
    density = about.get("density", {})
    extras.pop("eased", None)
    if side < 0 and about.get("eased"):
        extras["eased"] = about["eased"]
    mid, half = SIZES[size_of(group)]            # _l rests with three times its lighter half more on it than _m
    gained = ("weight" + LESS if mid > 0 else "weight", -abs(mid) / half) if mid and side < 0 else None
    shapes = physics.physics(c, morphs, density, gained)
    extras.pop("physics", None)
    if shapes:
        extras["physics"] = shapes
        log("    physics: " + physics.summary(shapes))
    extras.pop("bone_moves", None)
    if moves := bone_moves(c, morphs):
        extras["bone_moves"] = moves
        log("    bones that follow the sliders: " + ", ".join(sorted({b for m in moves.values() for b in m})))
    bones = c.subtree(c.bone("Neck")) if side > 0 else None
    write_glb(path, c, bones=bones, name="head" if side > 0 else "body", extras=extras, morphs=morphs,
              tangents=load_tangents(path))


def cmd_refresh(args):
    group = Path(args.group)
    ref = hg.load_group_skeleton(group)
    sliders = load_sliders(group)
    print(f"Refreshing {group}: skeleton {len(ref.names)} bones; sliders: "
          + (", ".join(k for k, _, _ in sliders[1]) if sliders[1] else "none"))
    for folder, side in (("heads", 1), ("bodies", -1)):
        for path in sorted((group / folder).glob("*/mesh.glb")):
            if args.only and f"{folder}/{path.parent.name}" != args.only:
                continue
            refresh_piece(path, side, group, ref, sliders)
    import garment                                          # what is worn moves with the body
    if not args.only or args.only.startswith("bodies/"):
        garment.refresh(group.name, args.only and args.only.split("/")[1])
    print("  done; check the seams with ./run human_group check NAME")


def relabel(path, old, new):
    """Replace a group's path in a GLB's JSON (the extras that say whose skeleton or clips it holds)."""
    import struct
    b = Path(path).read_bytes()
    n = struct.unpack_from("<I", b, 12)[0]
    js = b[20:20 + n]
    if old.encode() not in js:
        return
    js = js.rstrip(b" ").replace(old.encode(), new.encode())
    js += b" " * (-len(js) % 4)
    out = b[:12] + struct.pack("<I", len(js)) + b[16:20] + js + b[20 + n:]
    Path(path).write_bytes(out[:8] + struct.pack("<I", len(out)) + out[12:])


def shift_bones(path, moves):
    """Move end bones of a GLB's skeleton, in its rest pose, by {bone: metres}, and leave every other
    byte as it is: the bone's node and its inverse bind matrix change. Returns the bones it has."""
    import struct
    g = Gltf(path)
    b = bytearray(Path(path).read_bytes())
    n = struct.unpack_from("<I", b, 12)[0]
    js, data = json.loads(b[20:20 + n]), b[20 + n:]               # data: the binary chunk, with its 8-byte header
    found = []
    for skin in js.get("skins", []):
        acc = js["accessors"][skin["inverseBindMatrices"]]
        view = js["bufferViews"][acc["bufferView"]]
        start = 8 + view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        for k, node in enumerate(skin["joints"]):
            name = js["nodes"][node]["name"]
            if name not in moves or name in found:
                continue
            if js["nodes"][node].get("children"):
                raise SystemExit(f"{path}: {name} has bones below it, so it cannot be moved alone")
            d = np.asarray(moves[name], float)
            parent = next(i for i, x in enumerate(js["nodes"]) if node in x.get("children", []))
            js["nodes"][node]["translation"] = [float(x) for x in np.asarray(js["nodes"][node].get("translation", [0, 0, 0]))
                                                + np.linalg.inv(g.world(parent)[:3, :3]) @ d]
            at = start + k * view.get("byteStride", 64)
            m = np.frombuffer(bytes(data[at:at + 64]), "<f4").reshape(4, 4).T.copy()
            m[:3, 3] -= m[:3, :3] @ d
            data[at:at + 64] = m.T.astype("<f4").tobytes()
            found.append(name)
    if found:
        out = json.dumps(js, separators=(",", ":"), ensure_ascii=False).encode()
        out += b" " * (-len(out) % 4)
        head = b[:8] + struct.pack("<I", 20 + len(out) + len(data)) + struct.pack("<I", len(out)) + b[16:20]
        Path(path).write_bytes(head + out + data)
    return found


def soft_moves(src, key, k):
    """How far the soft bones' skin moves at k times src's shape key: {bone: metres}."""
    keys = [(n, d) for n, d, _ in load_morphs(src / SLIDERS) if n == key]
    return {b: k * np.array(m) for b, m in bone_moves(load_cooked(src / SLIDERS), keys).get(key, {}).items() if b in SOFT}


def cmd_size(args):
    import shutil
    kept = None
    src = Path(args.group)
    if size_of(src) != "m" or not src.name.endswith("_m"):
        raise SystemExit(f"{src.name}: give a group whose name ends in _m, such as female_medium_humanoid_m")
    dst = src.parent / (src.name[:-1] + args.size)
    if dst.exists():
        if not args.force:
            raise SystemExit(f"{dst} exists: pass --force to make it again")
        swing = dst / SWING                                  # each size swings in its own way
        kept = swing.read_text() if swing.exists() else None
        shutil.rmtree(dst)
    mid = SIZES[args.size][0]
    key, k = ("weight" if mid > 0 else "weight" + LESS), abs(mid) / SIZES["m"][1]
    print(f"Making {dst.name} from {src.name}: every body and garment moved by {k:g} of its {key}")
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(SLIDERS.split("/")[0]))
    if kept is not None:
        (dst / SWING).write_text(kept)
    for f in dst.rglob("*.glb"):
        relabel(f, str(src), str(dst))
    move_group(src, dst, key, k, weight_at(mid),
               f"then, for the clothing size {args.size}, moved by {k:g} of its {key} key "
               f"(MakeHuman's weight {mid:+g}; ./run sliders size {args.size} from {src.name})")
    moves = soft_moves(src, key, k)
    for f in sorted(dst.rglob("*.glb")):                     # the soft bones stay amid their skin
        shift_bones(f, moves)
    cmd_seed(argparse.Namespace(group=str(dst), force=True, sex=None))
    about = src / "sliders" / "README.md"
    if about.exists():
        (dst / "sliders" / "README.md").write_text(about.read_text().replace(f"Sliders of {src.name}", f"Sliders of {dst.name}"))
    cmd_refresh(argparse.Namespace(group=str(dst), only=None))


def cmd_bake(args):
    group = Path(args.group)
    if group_sex(group) != "male":
        raise SystemExit(f"{group.name}: only a man's group has a chest to bake")
    if any((group / "garments").glob("*/mesh.glb")):
        raise SystemExit(f"{group.name} has garments, which hang on the body as it was: move them away first and import them again after")
    about = load_extras(group / hg.SKELETON)
    if about.get("chest"):
        raise SystemExit(f"{group.name}'s chest is baked in already")
    ref, t, faces = hg.load_group_skeleton(group), np.load(TARGETS), base_faces()
    form, on = first_form(group, ref)
    firm = lambda verts: smooth_chest(apply(CHEST, verts, t, "male"), faces, t)
    moved = rigmod.conform(replace(form, verts=firm(form.verts), normals=form.normals.copy()), ref)[0].verts
    d = carry(on, faces, np.stack([moved - on], 1), ref.verts, ref.faces)[0][:, 0]
    d[eye_vertices(ref)] = 0
    for path in sorted((group / "bodies").glob("*/mesh.glb")):
        c, extras = load_cooked(path), load_extras(path)
        for _, dp, _ in transfer(c, -1, ref, [("chest", d, None)], float(extras["seam_height"])):
            c.verts = c.verts + dp
        c.normals = smooth_normals(c.verts, c.faces)
        write_glb(path, c, name="body", extras=extras, tangents=load_tangents(path))
    for path in sorted((group / "bodies").glob(f"*/{mhclo.FORM}")):
        f = load_cooked(path)
        f.verts = firm(f.verts)
        write_glb(path, f, name="makehuman")
    if (group / EXPRESSIONS).exists():
        e = load_cooked(group / EXPRESSIONS)
        e.verts = ref.verts + d
        write_glb(group / EXPRESSIONS, e, name="expressions", extras=load_extras(group / EXPRESSIONS),
                  morphs=load_morphs(group / EXPRESSIONS))
    ref.verts = ref.verts + d
    write_glb(group / hg.SKELETON, ref, name="reference body", extras={**about, "chest": True})
    print(f"Baked {group.name}'s chest: up to {np.linalg.norm(d, axis=1).max() * 1000:.1f} mm")
    cmd_seed(argparse.Namespace(group=str(group), force=True, sex=None))
    cmd_refresh(argparse.Namespace(group=str(group), only=None))


def move_group(src, dst, key, k, recipe, note):
    """Move the rest shape of dst (src itself, or a fresh copy of it) by k times src's shape key:
    the reference body, the expressions, every body, its base mesh (by the recipe) and every
    garment. Seed and refresh the group afterwards: its sliders start from the new shape."""
    import garment
    # the reference body, and the expressions on it, which must stay on the same mesh
    sl = load_cooked(src / SLIDERS)
    d = k * dict((n, dp) for n, dp, _ in load_morphs(src / SLIDERS))[key]
    ref = hg.load_group_skeleton(dst)
    dense = rigmod.dense_weights(ref.joints, ref.weights, len(ref.names))
    head = [b for b in ref.subtree(ref.bone("Neck"))]
    d = d * (1 - dense[:, head].sum(1).clip(0, 1))[:, None]       # the face keeps its shape, as heads do
    ref.verts = ref.verts + d
    write_glb(dst / hg.SKELETON, ref, name="reference body", extras=load_extras(dst / hg.SKELETON))
    if (dst / EXPRESSIONS).exists():
        e = load_cooked(dst / EXPRESSIONS)
        e.verts = sl.verts + d
        write_glb(dst / EXPRESSIONS, e, name="expressions", extras=load_extras(dst / EXPRESSIONS),
                  morphs=load_morphs(dst / EXPRESSIONS))

    # the base mesh each body's sliders are made on, and new garments hang on
    t, sex = np.load(TARGETS), group_sex(dst)
    for path in sorted((dst / "bodies").glob(f"*/{mhclo.FORM}")):
        f = load_cooked(path)
        for target, share, *only in recipe:
            if not only or only[0] == sex:
                f.verts[t[target.format(sex=sex) + ".index"].astype(int)] += share * t[target.format(sex=sex) + ".move"]
        write_glb(path, f, name="makehuman")

    def move(path, name):
        c, keys = load_cooked(path), {n: (dp, dn) for n, dp, dn in load_morphs(path)}
        if key not in keys:
            print(f"  {path.parent.name}: has no {key} key; left as it is")
            return None
        dp, dn = keys[key]
        c.verts = c.verts + k * dp
        if dn is not None:
            nn = c.normals + k * dn
            c.normals = nn / np.linalg.norm(nn, axis=1, keepdims=True).clip(1e-9)
        return c
    for path in sorted((dst / "bodies").glob("*/mesh.glb")):
        if (c := move(path, "body")) is not None:
            write_glb(path, c, name="body", extras=load_extras(path), tangents=load_tangents(path))
    for path in sorted((dst / "garments").glob("*/mesh.glb")):
        if (c := move(path, "garment")) is not None:
            garment.write(path, c, [], load_extras(path))

    for prov in [dst / "skeleton" / "provenance.yaml", *dst.glob("bodies/*/provenance.yaml"), *dst.glob("garments/*/provenance.yaml")]:
        entry = yaml.safe_load(prov.read_text()) or {}
        entry["changes"] = (str(entry.get("changes", "")).rstrip(". ") + "; " if entry.get("changes") else "") + note
        prov.write_text(yaml.safe_dump(entry, sort_keys=False, allow_unicode=True, width=110))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_seed = sub.add_parser("seed", help="write the group's slider mesh with the starter sliders")
    p_seed.add_argument("--force", action="store_true")
    p_seed.add_argument("--sex", choices=("female", "male"), help="whose MakeHuman targets make the body sliders (default: from the group's name)")
    p_size = sub.add_parser("size", help="make the group's other clothing size from its _m group")
    p_size.add_argument("size", choices=("s", "l"))
    p_size.add_argument("--force", action="store_true")
    p_bake = sub.add_parser("bake", help="make the chest a man's group rests with, before its garments are imported")
    p_tg = sub.add_parser("targets", help="pack MakeHuman's targets that the body sliders use")
    p_tg.add_argument("folder")
    p_ref = sub.add_parser("refresh", help="add new group bones and carry the sliders onto every head and body")
    p_ref.add_argument("--only", help="one piece, such as heads/carla")
    for p in (p_seed, p_ref, p_size, p_bake):
        p.add_argument("--group", default=str(hg.GROUP))
    args = ap.parse_args(argv)
    {"seed": cmd_seed, "refresh": cmd_refresh, "targets": cmd_targets, "size": cmd_size, "bake": cmd_bake}[args.cmd](args)


if __name__ == "__main__":
    main()
