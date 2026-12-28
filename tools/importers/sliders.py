"""A group's sliders, and refreshing its heads and bodies from the group (docs/formats/sliders.md).

  ./run sliders seed [--group G] [--force]    write <group>/sliders/mesh.glb with the group's sliders
  ./run sliders body [--group G]              draw the body sliders again, keeping the face sliders
  ./run sliders refresh [--group G] [--only heads/young_human]
  ./run sliders size s|l [--group G] [--force]   make the group's other clothing size, from a group
                                              whose name ends in _m (female_medium_humanoid_s)
  ./run sliders bake [--group G]              once, for a man's group without garments: give it the
                                              chest it rests with (CHEST)
  ./run sliders shape heads/NAME slider=value...   bake face slider values into a head's rest shape
                                              (shape_head), then refresh it
  ./run sliders targets FOLDER               once: pack MakeHuman's targets (*.target.gz) into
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
from PIL import Image
from scipy.spatial import cKDTree

import human_group as hg
import mhclo
import physics
import rig as rigmod
import wrap as wrapmod
from gltfio import Gltf
from character import components, face_normals_to_vertex, load_cooked, load_extras, load_morphs, weld, write_glb

SLIDERS = "sliders/mesh.glb"
EXPRESSIONS = "expressions/mesh.glb"
FADE = 0.02            # metres beyond the neck band over which a slider fades in
TINY = 1e-4            # metres: a slider moving a piece less than this is left off it
REACH = 0.01           # metres past the seam the slider mesh is taken, on the piece's side, for the wrap
INSIDE = 0.003        # metres from the carried surface beyond which a vertex is inside the mouth
SMOOTH = 3            # rounds of neighbour averaging of a head's carried movement (lips that are one surface)
EYE_CLEAR = 0.001     # metres a shape key keeps the skin above an eyeball's surface
EYE_SHARE = 0.45      # an eyeball's vertex: on its eye bone by more than this
LIP_LEFT_OPEN = 0.0001  # metres the lips are left apart at rest by close_lips
LIP_CLOSE_FADE = 0.004  # metres from a lip's edge over which close_lips' movement fades
LIP_CLOSED = 0.00005   # metres: a gap narrower than this is closed
LIP_CLOSE_HALF = 0.0125 # metres out from the middle that close_lips closes, to nothing at this
EYE_RING = 0.003      # metres beyond an eyeball's surface the skin is taken for how far the eye moves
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
        "breast_lift": ([("breast-trans-up", 1.0)], [("breast-trans-down", 1.0)]),
        "breast_closeness": ([("breast-dist-decr", 1.0)], [("breast-dist-incr", 1.0)]),
    }


BODY_SLIDERS = body_sliders()
ONLY = {"breasts": "female", "breast_lift": "female", "breast_closeness": "female"}   # sliders that only the groups of one sex have
# the tone sliders split the body at the waist: the upper one moves these bones' regions
UPPER = {"Spine": 1.0, "Hips": 0.0, "UpperLeg": 0.0}
# kilograms per cubic metre of what a slider adds or takes away (docs/formats/sliders.md, Physics)
DENSITY = {"weight": 900, "belly": 900, "hips": 900, "thighs": 900, "breasts": 940,
           "upper_body_tone": 1060, "lower_body_tone": 1060, "upper_body_tone_minus": 900, "lower_body_tone_minus": 900}
SWING = "skeleton/soft_bones.yaml"    # how the soft bones swing, read by the engine (NpcSoft)
SOFT = ("LeftBreast", "RightBreast", "LeftButtock", "RightButtock")   # end bones that move with the sliders
ARMS = {"LeftUpperArm": "LeftHand", "RightUpperArm": "RightHand"}    # arms move as far as their hand's skin
NOSE_WIDTH = 0.7      # at 1.0, the nose's sides move out by this share of their distance from its middle
NOSE_NARROW = 0.35    # at -1.0, in by this share
NOSE_LONG = 0.015     # metres the nose's tip and nostrils go down at nose_length 1 (and up at -1)
MOUTH_WIDE = 0.25     # at mouth_width 1, the lips move out by this share of their distance from the mouth's middle
MOUTH_NARROW = 0.18   # at -1, in by this share
MOUTH_LIFT = 0.006    # metres a corner of the mouth goes up at mouth_corner 1 (down at -1)
MOUTH_LIP_TOP, MOUTH_LIP_BOTTOM = 0.009, 0.012   # metres above and below the mouth's line to the lips' outer edges
LIP_FULL, LIP_THIN = 0.006, 0.0065      # metres the upper lip's outer edge moves out at 1, and in at -1
LOWER_FULL, LOWER_THIN = 0.009, 0.011   # and the lower lip's: portraits' lower lips vary more, and young_human's is full
# The eyes, each round its own centre (the eye bone), in the eye's frame: outward (from the nose) and up.
# The lids' shapes go along the eye from its inner corner (-1) to its outer one (+1), the corners staying.
EYE_HALF = 0.013      # metres from an eye's centre to its corners
LID_UP, LID_DOWN = 0.0025, -0.005    # metres above and below the eye's centre to the lids' edges, the middle
LID_FOLD = 0.009      # metres above the eye's centre to the upper lid's fold: lid_mask is full up to it
LID_MASK_SIZE = 1024  # pixels: the side of a head's lids.png
LIDS = "lids.png"     # a head's lid mask (lid_mask), next to its mesh.glb
EYE_APART = 0.005     # metres each eye (lids, socket, eyeball) moves out at eye_distance 1, and in at -1
EYE_WIDE = 0.15       # at eye_width 1, the eye's skin moves out from its centre by this share; in at -1
EYE_OPEN = (0.003, 0.0015)     # metres the upper lid goes up and the lower down, the middle, at eye_height 1
EYE_SHUT = 0.8        # eye_height -1 closes the lids by this share of how far 1 opens them
EYE_TILT = 12.0       # degrees the eye turns at eye_tilt 1, its outer corner up (for elves); down at -1
LID_TILT = 0.0025     # metres a lid's outer half goes up, and its inner half down, at its tilt 1 (most)
LID_CURVE = (0.002, 0.0035)   # metres the lower lid's middle goes down at lower_lid_curve 1, and up at -1:
                              # -1 is about flat, past it upside down; with lower_lid_tilt, an S
CHIN_BELOW = 0.07     # metres the chin's lowest point is below the nose tip; under it the chin's keys fade out
CHIN_LONG, CHIN_SHORT = 0.013, 0.02   # metres the chin goes down at chin_length 1, and up at -1
CHIN_WIDE = 0.4       # at chin_width 1, the chin moves out from the middle by this share (in at -1, CHIN_NARROW)
CHIN_NARROW = 0.3
CHIN_POINT = 0.006    # metres the chin's middle goes down, and its sides up by a little more than half, at chin_point 1
JAW_WIDE, JAW_NARROW = 0.008, 0.012   # metres the jaw's side, at its angle, moves out at jaw_width 1, and in at -1
JAW_DROP = 0.014      # metres the jaw's angle goes down at jaw_height -1 (up at 1)
FACE_WIDE, FACE_NARROW = 0.10, 0.10   # at face_width 1, the face moves out from its middle by this share; in at -1
CHEEK_WIDE, CHEEK_NARROW = 0.010, 0.012   # metres a side of the face, at the cheekbone, moves out at cheek_width 1; in at -1
TEMPLE_WIDE, TEMPLE_NARROW = 0.008, 0.010   # metres a side of the face, at the temple, moves out at temple_width 1; in at -1
BROW_UP = 0.010       # metres a brow's part (inner end, middle, outer end) goes up at 1, down at -1
BROW_APART = 0.004    # metres each brow's inner end moves out at brow_distance 1, in at -1
NOSE_JUT = 0.005      # metres the nose's tip goes forward at nose_jut 1 (back at -1), the bridge less, the lip not
MOUTH_DEPTH = 0.004   # metres both lips go forward at mouth_depth 1 (back at -1)
BROW_JUT = 0.004      # metres a brow's ridge goes forward at brow_jut 1 (back at -1)
SHAPE_EYES = 0.024    # metres round each eye that shape_head's face_width leaves where it is
SHAPE_RELAX = 40      # rounds of relaxing the skin under the jaw after shape_head
SHAPE_RELAX_TOP, SHAPE_RELAX_LOW = 0.045, 0.115   # metres below the nose tip it is relaxed between (fading 15 mm)
EYE_CARRY = ("eye_distance_left", "eye_distance_left_minus", "eye_distance_right", "eye_distance_right_minus",
             "face_width", "face_width_minus")
                      # keys that carry the eyeballs: their bones move too
EYE_SLIDERS = ("eye_width", "eye_height", "eye_distance", "eye_tilt", "upper_lid_tilt", "lower_lid_tilt", "lower_lid_curve")
FACE_SLIDERS = ("nose_width", "nose_length",
                *(f"{k}_{s}" for k in ("mouth_width", "mouth_corner", "upper_lip") for s in ("left", "right")), "lower_lip",
                *(f"{k}_{s}" for k in EYE_SLIDERS for s in ("left", "right")), "chin_length", "chin_width",
                "chin_point", *(f"{k}_{s}" for k in ("jaw_width", "jaw_height", "cheek_width", "temple_width") for s in ("left", "right")),
                *(f"brow_{k}_{s}" for k in ("inner", "middle", "outer") for s in ("left", "right")), "brow_distance",
                "face_width", "nose_jut", "mouth_depth", "brow_jut")
DEPTH_SLIDERS = ("nose_jut", "mouth_depth", "brow_jut")
                      # face sliders that move the skin only forward and back: a photo from the front cannot
                      # measure them, so tools/face_photo/fit.py leaves them alone (at 0) and an NPC file sets them
FACE_KEYS = tuple(k for s in FACE_SLIDERS for k in (s, s + LESS))
RETIRED = ("mouth_width", *EYE_SLIDERS)   # face sliders now one a side: dropped from a slider mesh that has them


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
    return dense[:, eyes].sum(1) > EYE_SHARE if eyes else np.zeros(len(ref.verts), bool)


def rigid_eyes(c):
    """Puts every vertex of an eyeball wholly on its eye bone. MPFB's rig gives the eyeballs half to Head
    and half to the eye bone, so they turned half as far as the eye bone and bent as they turned.
    Returns how many vertices were moved over."""
    n = 0
    for eye in hg.EYES:
        b = c.bone(eye)
        if b is None:
            continue
        on = np.where(c.joints == b, c.weights, 0).sum(1) > EYE_SHARE / 2
        part = on & (np.where(c.joints == b, c.weights, 0).sum(1) < 0.999)
        c.joints[on] = [b, 0, 0, 0]
        c.weights[on] = [1.0, 0, 0, 0]
        n += int(part.sum())
    return n


def close_lips(c):
    """Closes the lips at rest (close_lips_once, again until they are closed). Returns the widest gap
    there was (metres); a closed mouth is left as it is."""
    first = 0.0
    for _ in range(8):
        gap = close_lips_once(c)
        first = first or gap
        if gap < LIP_CLOSED:
            break
    return first


def close_lips_once(c):
    """Closes the lips at rest. MPFB's head rests with its lips a little apart in the middle (1.4 mm), and
    its own colour shows the gap as a dark line between them. Across the mouth, the gap between the upper
    lip's lowest front edge (on Head) and the lower lip's highest (on Jaw) is measured, and each lip's skin
    moves half of it towards the other, most at the edge, fading over LIP_CLOSE_FADE. Returns the widest gap
    closed (metres); a closed mouth is left as it is."""
    jb, hb_i = c.bone("Jaw"), c.bone("Head")
    if jb is None or hb_i is None:
        return 0.0
    hb = c.rest[hb_i]
    loc = (c.verts - hb[:3, 3]) @ hb[:3, :3]
    jaw = rigmod.dense_weights(c.joints, c.weights, len(c.names))[:, jb]
    tip = loc[np.argmax(np.where(np.abs(loc[:, 0]) < 0.003, loc[:, 2], -9))]
    near = (loc[:, 1] < tip[1] - 0.015) & (loc[:, 1] > tip[1] - 0.045) & (loc[:, 2] > tip[2] - 0.03)
    xs = np.arange(0, LIP_CLOSE_HALF + 1e-6, 0.0025)        # the middle of the mouth: near its corners the lips meet
    gap, up_y, low_y = np.zeros(len(xs)), np.zeros(len(xs)), np.zeros(len(xs))
    for k, x in enumerate(xs):
        s = near & (np.abs(np.abs(loc[:, 0]) - x) < 0.0015)
        if not s.any():
            continue
        front = s & (loc[:, 2] > loc[s, 2].max() - 0.008)
        u, low = front & (jaw < 0.5), front & (jaw >= 0.5)
        if u.any() and low.any():
            up_y[k], low_y[k] = loc[u, 1].min(), loc[low, 1].max()
            gap[k] = max(up_y[k] - low_y[k] - LIP_LEFT_OPEN, 0) if k < len(xs) - 1 else 0.0
    gap = np.minimum.accumulate(gap)        # never wider out than in the middle: towards the corners the
    if gap.max() < LIP_CLOSED:              # lips curve back, and a column there can measure a false gap
        return 0.0
    ax = np.abs(loc[:, 0])
    g = np.interp(ax, xs, gap, right=0.0)
    edge_u, edge_l = np.interp(ax, xs, up_y), np.interp(ax, xs, low_y)
    zone = near & (loc[:, 2] > tip[2] - 0.03)
    fall_u = np.exp(-(np.maximum(loc[:, 1] - edge_u, 0) / LIP_CLOSE_FADE) ** 2) * (jaw < 0.5) * zone
    fall_l = np.exp(-(np.maximum(edge_l - loc[:, 1], 0) / LIP_CLOSE_FADE) ** 2) * (jaw >= 0.5) * zone
    dy = (-fall_u + fall_l) * g / 2
    c.verts = c.verts + np.outer(dy, hb[:3, 1])
    return float(gap.max())


def lid_mask(c, size=LID_MASK_SIZE):
    """Where a head's lids are shaded (docs/formats/sliders.md, The lids), in its texture's UVs: 1 over each
    upper lid, from its edge up into the fold under the brow, half as much in a thin band under the
    lower lid, fading out past the eye's corners. A size x size greyscale picture (0 to 1), or None."""
    from dehair import rasterize            # here: dehair imports this module's neighbours
    hb_i = c.bone("Head")
    eyes = [c.bone(e) for e in hg.EYES]
    if hb_i is None or None in eyes:
        return None
    hb = c.rest[hb_i]
    loc = (c.verts - hb[:3, 3]) @ hb[:3, :3]
    w = np.zeros(len(loc))
    welded, wpos = weld(c.verts)                   # the skin: the largest part, not the eyes, lashes or brows
    comp = components(len(wpos), welded[c.faces])
    skin = comp[welded] == np.bincount(comp).argmax()
    for e in eyes:
        cen = (c.rest[e][:3, 3] - hb[:3, 3]) @ hb[:3, :3]
        side = np.sign(cen[0]) or 1.0
        a, b = side * (loc[:, 0] - cen[0]) - 0.0015, loc[:, 1] - cen[1]        # a little towards the outer corner
        across = np.exp(-(np.maximum(np.abs(a) - EYE_HALF * 0.85, 0) / 0.005) ** 2)
        front = smoothstep((loc[:, 2] - (cen[2] - 0.004)) / 0.006)
        upper = smoothstep((b - LID_UP) / 0.002) * np.exp(-(np.maximum(b - LID_FOLD, 0) / 0.004) ** 2)
        lower = 0.5 * smoothstep((LID_DOWN - b) / 0.0015) * np.exp(-(np.maximum(LID_DOWN - 0.002 - b, 0) / 0.003) ** 2)
        w = np.maximum(w, (upper + lower) * across * front * skin)
    keep = (w[c.faces] > 0.001).any(1)
    faces = c.faces[keep]
    ys, xs, tf, tb = rasterize(c.uv, faces, size, size)
    out = np.zeros((size, size))
    ok = (ys >= 0) & (ys < size) & (xs >= 0) & (xs < size)
    out[ys[ok], xs[ok]] = np.einsum("nk,nk->n", tb[ok], w[faces[tf[ok]]])
    return out.clip(0, 1)


def eye_moves(c, dp):
    """How far each eye moves with a shape key's movement dp: the mean movement of the skin round it
    (the lids' edges, within EYE_RING of the eyeball, in front of its centre). {eye bone: (3,)}."""
    dense = rigmod.dense_weights(c.joints, c.weights, len(c.names))
    out = {}
    for eye in hg.EYES:
        b = c.bone(eye)
        if b is None or not (ball := dense[:, b] > EYE_SHARE).any():
            continue
        centre = c.rest[b][:3, 3]
        radius = np.median(np.linalg.norm(c.verts[ball] - centre, axis=1))
        to = c.verts - centre
        ring = ~ball & (np.linalg.norm(to, axis=1) < radius + EYE_RING) & (to @ c.rest[c.bone("Head")][:3, 2] > 0)
        if ring.any():
            out[eye] = dp[ring].mean(0)
    return out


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


def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def eye_keys(p, c, face):
    """One eye's sliders' movements in the Head frame (X left, Y up, Z forward), for points p: {slider: (more,
    less)}, its keys at 1 and at -1. c: the eye's centre. The eye moves round its own centre, in its frame:
    a outward from the nose, b up. Along the eye, u goes from the inner corner (-1) to the outer (+1); a
    lid's shapes are (1 - u^2), its middle, and u (1 - u^2), its two halves the opposite ways, both nothing
    at the corners."""
    side = np.sign(c[0]) or 1.0                       # +1 the left eye (X left): outward is +X
    a, b = side * (p[:, 0] - c[0]), p[:, 1] - c[1]
    front = smoothstep((p[:, 2] - (c[2] - 0.004)) / 0.006) * face
    u = a / EYE_HALF
    bowl = np.clip(1 - u * u, 0, None)
    skew = np.where(np.abs(u) < 1, u * (1 - u * u), 0) * (3 * np.sqrt(3) / 2)   # most 1, at u = 1/sqrt(3)
    # the socket and the skin round it, out to the brow and the cheek, fading before the nose's middle
    socket = np.exp(-(a / 0.022) ** 4 - (b / 0.018) ** 4) * front
    # the lids: the skin round the opening, the upper lid up to its fold, the lower down to the cheek
    mid_b = (LID_UP + LID_DOWN) / 2
    upper = (b > mid_b) * np.exp(-(np.maximum(b - LID_UP, 0) / 0.007) ** 2) * front
    lower = (b <= mid_b) * np.exp(-(np.maximum(LID_DOWN - b, 0) / 0.006) ** 2) * front
    lids = np.exp(-(a / 0.018) ** 4 - (b / 0.012) ** 4) * front
    out = lambda da, db: np.c_[side * da, db, np.zeros(len(p))]

    def turned(th):
        return out(((np.cos(th) - 1) * a - np.sin(th) * b) * socket, (np.sin(th) * a + (np.cos(th) - 1) * b) * socket)
    opened = out(0 * a, (EYE_OPEN[0] * upper - EYE_OPEN[1] * lower) * bowl)
    return {
        "eye_distance": (out(EYE_APART * socket, 0 * a), out(-EYE_APART * socket, 0 * a)),
        "eye_width": (out(EYE_WIDE * a * lids, 0 * a), out(-EYE_WIDE * a * lids, 0 * a)),
        "eye_height": (opened, -EYE_SHUT * opened),
        "eye_tilt": (turned(np.radians(EYE_TILT)), turned(-np.radians(EYE_TILT))),
        "upper_lid_tilt": (out(0 * a, LID_TILT * skew * upper), out(0 * a, -LID_TILT * skew * upper)),
        "lower_lid_tilt": (out(0 * a, LID_TILT * skew * lower), out(0 * a, -LID_TILT * skew * lower)),
        "lower_lid_curve": (out(0 * a, -LID_CURVE[0] * bowl * lower), out(0 * a, LID_CURVE[1] * bowl * lower)),
    }


def mouth_keys(p, tip, m_y, m_z, jaw, face):
    """The mouth's sliders' movements in the Head frame: {slider: (more, less)}. Each half of the mouth
    (left, +X; right) on its own: its corner out from the middle or in (mouth_width), up or down
    (mouth_corner); its half of the upper lip fuller or thinner (upper_lip: the lip's top edge up or down,
    the mouth's line staying); and the lower lip, all of it, fuller or thinner (lower_lip)."""
    x = p[:, 0] - tip[0]
    band = np.exp(-((p[:, 1] - m_y) / 0.013) ** 2) * np.exp(-(np.minimum(p[:, 2] - (m_z - 0.012), 0) / 0.012) ** 2) \
        * np.exp(-(x / 0.04) ** 4) * face
    near = (np.abs(p[:, 1] - m_y) < 0.003) & (p[:, 2] > m_z - 0.012) & (face > 0)
    corner = np.quantile(np.abs(x[near]), 0.98) if near.any() else 0.024     # the mouth's half width
    zero = np.zeros(len(p))
    # the lips: above the mouth's line the upper lip, up to under the nose; below it the lower, down to the chin
    lips = np.exp(-((p[:, 1] - m_y) / 0.02) ** 2) * np.exp(-(np.minimum(p[:, 2] - (m_z - 0.012), 0) / 0.012) ** 2) \
        * np.exp(-(x / 0.04) ** 4) * face                          # as band, but as tall as both lips
    above = np.clip((p[:, 1] - m_y) / MOUTH_LIP_TOP, 0, None)            # the line itself stays: smoothstep below
    upper_w = np.where(above <= 1, smoothstep(above), np.exp(-((above - 1) / 0.6) ** 2)) * (jaw < 0.5) * lips
    below = np.clip((m_y - p[:, 1]) / MOUTH_LIP_BOTTOM, 0, None)
    lower_w = np.where(below <= 1, smoothstep(below), np.exp(-((below - 1) / 0.6) ** 2)) * (jaw >= 0.5) * lips
    lower_w *= np.exp(-(x / corner) ** 4)
    keys = {"lower_lip": (np.c_[zero, -LOWER_FULL * lower_w, zero], np.c_[zero, LOWER_THIN * lower_w, zero])}
    for name, s in (("left", 1.0), ("right", -1.0)):
        half = smoothstep(s * x / 0.004 + 0.5)                       # this side of the middle line
        stretch = np.c_[x * band * half, zero, zero]
        at_corner = smoothstep(s * x / corner) ** 2 * np.exp(-(np.maximum(s * x - corner, 0) / 0.012) ** 2) * band * half
        up_half = upper_w * half * np.exp(-(x / corner) ** 4)
        keys[f"mouth_width_{name}"] = (stretch * MOUTH_WIDE, -stretch * MOUTH_NARROW)
        keys[f"mouth_corner_{name}"] = (np.c_[zero, MOUTH_LIFT * at_corner, zero], np.c_[zero, -MOUTH_LIFT * at_corner, zero])
        keys[f"upper_lip_{name}"] = (np.c_[zero, LIP_FULL * up_half, zero], np.c_[zero, -LIP_THIN * up_half, zero])
    return keys, corner


def chin_keys(p, tip, m_y, face):
    """The chin sliders' movements in the Head frame: {slider: (more, less)}: the chin, below the lower lip,
    down (chin_length) or out from the middle (chin_width), the lip staying and the jaw's sides following
    less towards the ears."""
    below = smoothstep(((m_y - 0.004) - p[:, 1]) / 0.045)       # 0 at the mouth, 1 from the chin's front down: spread, not creased
    across = np.exp(-((p[:, 0] - tip[0]) / 0.03) ** 4)
    front = smoothstep((p[:, 2] - (tip[2] - 0.12)) / 0.04)      # the chin and under it, not the neck behind the jaw
    under = np.exp(-(np.minimum(p[:, 1] - tip[1] + CHIN_BELOW, 0) / 0.02) ** 2)   # fading out down the neck's front
    front = front * under
    w = below * across * front * face
    down = np.c_[np.zeros(len(p)), -CHIN_LONG * w, np.zeros(len(p))]
    wide = np.c_[(p[:, 0] - tip[0]) * w, np.zeros(len(p)), np.zeros(len(p))]
    # chin_point: the middle down, the sides (a chin's width out) up: a pointed chin, or at -1 a square one
    x = p[:, 0] - tip[0]
    point = np.exp(-(x / 0.022) ** 2) - 0.6 * np.exp(-((np.abs(x) - 0.04) / 0.015) ** 2)
    sharp = np.c_[np.zeros(len(p)), -CHIN_POINT * point * below * front * face, np.zeros(len(p))]
    return {"chin_length": (down, -down * CHIN_SHORT / CHIN_LONG), "chin_width": (wide * CHIN_WIDE, -wide * CHIN_NARROW), "chin_point": (sharp, -sharp)}


def jaw_keys(p, tip, face):
    """jaw_width_left and _right in the Head frame: {slider: (more, less)}: the jaw's side out from the
    middle (in at -1), most at its angle, from below the cheekbone down to the jaw's underside; the
    middle (the chin's own sliders), the ear and the neck behind the jaw staying."""
    d = p - tip
    out = smoothstep((np.abs(d[:, 0]) - 0.028) / 0.03)                     # 0 inside the mouth's corners, 1 at the jaw's angle
    high = smoothstep((-0.005 - d[:, 1]) / 0.02)                           # 0 at the nose tip's height, 1 from the mouth down
    low = np.exp(-(np.minimum(d[:, 1] + 0.05, 0) / 0.025) ** 2)            # fading out under the jaw, down the neck
    back = smoothstep((d[:, 2] + 0.135) / 0.035)                           # the jaw back to below the ear; not the neck behind
    w = out * high * low * back * face
    keys = {}
    for name, s in (("left", 1.0), ("right", -1.0)):
        half = smoothstep(s * d[:, 0] / 0.004 + 0.5) * w
        move = np.c_[s * half, np.zeros(len(p)), np.zeros(len(p))]
        keys[f"jaw_width_{name}"] = (move * JAW_WIDE, -move * JAW_NARROW)
        # jaw_height: the jaw's angle, its lower edge out at the side, up (down at -1): where the jaw turns
        lower = smoothstep((-0.03 - d[:, 1]) / 0.03) * smoothstep(s * d[:, 0] / 0.004 + 0.5)
        lift = np.c_[np.zeros(len(p)), out * lower * low * back * face, np.zeros(len(p))]
        keys[f"jaw_height_{name}"] = (lift * JAW_DROP, -lift * JAW_DROP)
    return keys


def cheek_keys(p, tip, face):
    """cheek_width_left and _right in the Head frame: {slider: (more, less)}: a side of the face out from the
    middle (in at -1), most at the cheekbone, fading up the temple and down to the jaw (jaw_width); the
    eyes, the nose and the ears behind stay."""
    d = p - tip
    out = smoothstep((np.abs(d[:, 0]) - 0.035) / 0.03)                    # 0 inside the eyes' outer corners, 1 at the side
    level = np.exp(-((d[:, 1] - 0.02) / 0.035) ** 2)                       # the cheekbone, below the eyes
    back = smoothstep((d[:, 2] + 0.16) / 0.06)                             # 0 behind the ears, 1 from the cheeks forward
    w = out * level * back * face
    keys = {}
    for name, s in (("left", 1.0), ("right", -1.0)):
        move = np.c_[s * w * (s * d[:, 0] > 0), np.zeros(len(p)), np.zeros(len(p))]
        keys[f"cheek_width_{name}"] = (move * CHEEK_WIDE, -move * CHEEK_NARROW)
    return keys


def temple_keys(p, tip, eyes, face):
    """temple_width_left and _right in the Head frame: {slider: (more, less)}: a side of the face out from
    the middle (in at -1), most at the temple, at the brows' height, outside the eye's outer corner; fading
    down to the cheekbone (cheek_width) and up the forehead. The eyes, their lids and the ears behind stay."""
    d = p - tip
    keys = {}
    for c in eyes:
        side, s = ("left", 1.0) if c[0] > 0 else ("right", -1.0)
        out = smoothstep((s * p[:, 0] - (abs(c[0]) + 0.014)) / 0.02)        # 0 inside the eye's outer corner
        level = np.exp(-((p[:, 1] - (c[1] + 0.018)) / 0.025) ** 2)          # the brow's height
        back = smoothstep((d[:, 2] + 0.15) / 0.05)                         # 0 in front of the ears and behind
        w = out * level * back * face
        move = np.c_[s * w, np.zeros(len(p)), np.zeros(len(p))]
        keys[f"temple_width_{side}"] = (move * TEMPLE_WIDE, -move * TEMPLE_NARROW)
    return keys


def face_width_keys(p, tip, face):
    """face_width in the Head frame: {slider: (more, less)}: the face wider from its middle (narrower at
    -1), from the brows down to the jaw, the ears' fronts with it; the upper forehead and the skull
    behind stay. The eyes ride along on their bones (EYE_CARRY)."""
    d = p - tip
    front = smoothstep((d[:, 2] + 0.16) / 0.06)                            # 0 behind the ears, 1 from the cheeks forward
    below = 1 - smoothstep((d[:, 1] - 0.06) / 0.03)                        # 1 up to the brows, 0 on the upper forehead
    head = smoothstep((d[:, 1] + 0.12) / 0.03) * (np.abs(d[:, 0]) < 0.1)  # the head: fading out down the neck, not the hands
    w = front * below * head * face
    move = np.c_[d[:, 0] * w, np.zeros(len(p)), np.zeros(len(p))]
    return {"face_width": (move * FACE_WIDE, -move * FACE_NARROW)}


def brow_keys(p, c, face):
    """One brow's sliders in the Head frame, round the eye centre c: {slider: (more, less)}. Along the brow,
    u goes from its inner end (-1) to its outer (+1); its inner end, middle and outer end each go up (down
    at -1), the three together the whole brow; brow_distance (both brows' halves of it) the inner end out
    from the nose, the middle line staying. The skin from the lid's fold up the forehead, and the brow's
    cards on it."""
    side = np.sign(c[0]) or 1.0
    a, b = side * (p[:, 0] - c[0]) - 0.004, p[:, 1] - c[1]               # from the brow's middle, outward
    u = np.clip(a / 0.02, -1, 1)
    ends = np.exp(-(np.maximum(np.abs(a) - 0.02, 0) / 0.012) ** 2)
    rise = smoothstep((b - 0.004) / 0.007) * np.exp(-(np.maximum(b - 0.018, 0) / 0.015) ** 2)
    front = smoothstep((p[:, 2] - (c[2] - 0.015)) / 0.01) * face
    mine = smoothstep(side * p[:, 0] / 0.008)                              # this side of the middle line
    w = rise * front * ends * mine
    inner, outer = smoothstep(-u), smoothstep(u)
    zero = np.zeros(len(p))
    up = lambda g: np.c_[zero, BROW_UP * g * w, zero]
    keys = {f"brow_{k}": (up(g), -up(g)) for k, g in (("inner", inner), ("middle", 1 - inner - outer), ("outer", outer))}
    apart = np.c_[side * BROW_APART * smoothstep(-a / 0.02 + 0.5) * w, zero, zero]
    return keys, apart, w


def face_keys(ref):
    """The face sliders (FACE_SLIDERS), drawn on the reference: the nose wider or narrower, longer or
    shorter (its tip and nostrils down or up, the bridge following, the lip staying); each half of the
    mouth, each eye and the chin (mouth_keys, eye_keys, chin_keys). [(name, deltas)], the nose tip, and
    the mouth's middle (below and behind the tip) and half width."""
    head = ref.rest[ref.bone("Head")]
    inv = np.linalg.inv(head)
    p = ref.verts @ inv[:3, :3].T + inv[:3, 3]                     # Head frame: X left, Y up, Z forward
    eyes = np.array([(inv @ np.r_[ref.pos(e), 1])[:3] for e in hg.EYES])
    mid = eyes.mean(0)
    face = ~eye_vertices(ref)
    wide, tip = nose_key(ref)
    to_head = lambda local: local @ head[:3, :3].T
    d = p - tip
    # the nose: across it as nose_key; down from the eyes to the tip more and more, and the nostrils below
    # the tip with it, fading out before the lip
    side = np.exp(-(d[:, 0] / 0.02) ** 2) * np.exp(-(np.minimum(d[:, 2] + 0.012, 0) / 0.012) ** 2)
    along = np.where(d[:, 1] >= 0, np.clip((mid[1] - p[:, 1]) / max(mid[1] - tip[1], 1e-3), 0, 1) ** 1.5,
                     np.exp(-(d[:, 1] / 0.011) ** 2))
    g = np.where(face, side * along, 0.0)
    down = np.zeros_like(p)
    down[:, 1] = -NOSE_LONG * g
    narrow = np.zeros_like(p)
    gw = np.linalg.norm(wide, axis=1) > 0
    narrow[gw] = -(wide @ inv[:3, :3].T)[gw] * (NOSE_NARROW / NOSE_WIDTH)
    # the mouth: its middle is where the lower lip (on Jaw) meets the upper, at the front, under the nose
    dense = rigmod.dense_weights(ref.joints, ref.weights, len(ref.names))
    jaw = dense[:, ref.bone("Jaw")] if ref.bone("Jaw") is not None else np.zeros(len(p))
    strip = face & (np.abs(p[:, 0] - tip[0]) < 0.004) & (p[:, 1] < tip[1] - 0.01) & (p[:, 1] > tip[1] - 0.06) \
        & (p[:, 2] > tip[2] - 0.035)
    up_lip, low_lip = strip & (jaw < 0.5), strip & (jaw >= 0.5)
    m_y = (p[up_lip, 1].min() + p[low_lip, 1].max()) / 2 if up_lip.any() and low_lip.any() else tip[1] - 0.03
    m_z = p[strip & (np.abs(p[:, 1] - m_y) < 0.006), 2].max() if strip.any() else tip[2] - 0.015
    f = face.astype(float)
    pairs = {"nose_width": (wide @ inv[:3, :3].T, narrow), "nose_length": (down, -down)}
    # the depth sliders (DEPTH_SLIDERS): only forward and back, over the regions the nose's, the lips' and the
    # brows' keys move
    zero = np.zeros(len(p))
    jut = np.c_[zero, zero, NOSE_JUT * g]
    pairs["nose_jut"] = (jut, -jut)
    mouth, corner = mouth_keys(p, tip, m_y, m_z, jaw, f)
    pairs.update(mouth)
    x = p[:, 0] - tip[0]
    lips = np.exp(-((p[:, 1] - m_y) / 0.02) ** 2) * np.exp(-(np.minimum(p[:, 2] - (m_z - 0.012), 0) / 0.012) ** 2) \
        * np.exp(-(x / 0.04) ** 4) * f                             # both lips, as mouth_keys' lips
    forward = np.c_[zero, zero, MOUTH_DEPTH * lips]
    pairs["mouth_depth"] = (forward, -forward)
    pairs.update(chin_keys(p, tip, m_y, f))
    pairs.update(jaw_keys(p, tip, f))
    pairs.update(cheek_keys(p, tip, f))
    pairs.update(temple_keys(p, tip, eyes, f))
    pairs.update(face_width_keys(p, tip, f))
    apart, ridge = 0, 0
    for c in eyes:
        side = "left" if c[0] > 0 else "right"
        pairs.update({f"{k}_{side}": v for k, v in eye_keys(p, c, f).items()})
        brows, out, w = brow_keys(p, c, f)
        pairs.update({f"{k}_{side}": v for k, v in brows.items()})
        apart, ridge = apart + out, ridge + w
    pairs["brow_distance"] = (apart, -apart)
    ridge = np.c_[zero, zero, BROW_JUT * np.minimum(ridge, 1)]          # both brows' ridges, the middle between them too
    pairs["brow_jut"] = (ridge, -ridge)
    keys = []
    for s in FACE_SLIDERS:
        more, less = pairs[s]
        keys += [(s, to_head(more)), (s + LESS, to_head(less))]
    return keys, tip, (m_y - tip[1], m_z - tip[2], corner)


def cmd_face(args):
    """Draw the face sliders (FACE_KEYS) again on the group's slider mesh, keeping its other keys."""
    group = Path(args.group)
    out = group / SLIDERS
    ref = hg.load_group_skeleton(group)
    keys, tip, (my, mz, corner) = face_keys(ref)
    kept = [(n, d, dn) for n, d, dn in load_morphs(out) if n not in FACE_KEYS and n.removesuffix(LESS) not in RETIRED]
    write_glb(out, ref, name="sliders", extras=load_extras(out), morphs=[*kept, *((n, d, None) for n, d in keys)])
    for n, d in keys:
        print(f"  {n}: up to {np.linalg.norm(d, axis=1).max() * 1000:.1f} mm")
    print(f"Wrote {out}: kept {len(kept)} keys, drew {len(keys)}; the mouth's middle {-my * 100:.1f} cm under the nose "
          f"tip and {-mz * 100:.1f} cm behind it, {corner * 200:.1f} cm wide. Then: ./run sliders refresh --group {group}")


def cmd_body(args):
    """Draw the body sliders (BODY_SLIDERS) again on the group's slider mesh, keeping its other keys:
    a body slider added to body_sliders reaches a group without losing its face sliders."""
    group = Path(args.group)
    out = group / SLIDERS
    ref = hg.load_group_skeleton(group)
    body = body_keys(group, ref, group_sex(group))
    drawn = {n for n, _ in body}
    kept = [(n, d, dn) for n, d, dn in load_morphs(out) if n not in drawn]
    write_glb(out, ref, name="sliders", extras=load_extras(out), morphs=[*((n, d, None) for n, d in body), *kept])
    for n, d in body:
        print(f"  {n}: up to {np.linalg.norm(d, axis=1).max() * 1000:.1f} mm")
    print(f"Wrote {out}: drew {len(body)} body keys, kept {len(kept)}. Then: ./run sliders refresh --group {group}")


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
              morphs=[*((n, d, None) for n, d in body), *((n, d, None) for n, d in face_keys(ref)[0])])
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


def clear_eyes(c, dp, carry=False):
    """A shape key's movement with no vertex pushed into an eyeball: a vertex that would end up
    nearer an eye's centre than the eyeball's surface plus EYE_CLEAR (or than it was, if nearer
    at rest) is moved back out along the line from the centre. So a closing lid slides over the
    eye instead of through it. carry: the key moves the eyes too (EYE_CARRY), by eye_moves."""
    dense = rigmod.dense_weights(c.joints, c.weights, len(c.names))
    out = dp.copy()
    moves = eye_moves(c, dp) if carry else {}
    for eye in hg.EYES:
        b = c.bone(eye)
        if b is None or not (dense[:, b] > EYE_SHARE).any():
            continue
        ball = dense[:, b] > EYE_SHARE
        centre = c.rest[b][:3, 3]
        radius = np.median(np.linalg.norm(c.verts[ball] - centre, axis=1))
        r0 = np.linalg.norm(c.verts - centre, axis=1)
        centre = centre + moves.get(eye, 0)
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
        dp = clear_eyes(c, (moved[:, q] @ back.T) * fade[:, None], carry=name in EYE_CARRY)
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
        if name in EYE_CARRY:
            for bone, m in eye_moves(c, d).items():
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
    if side > 0 and (n := rigid_eyes(c)):
        log(f"    eyeballs put wholly on their eye bones ({n} vertices were partly on Head)")
    if side > 0 and (gap := close_lips(c)):
        log(f"    lips closed at rest (they were up to {gap * 1000:.1f} mm apart)")
    if side > 0 and (mask := lid_mask(c)) is not None:
        Image.fromarray((mask * 255).round().astype(np.uint8), "L").save(Path(path).parent / LIDS)
        log(f"    the lids' mask: {LIDS}, {np.mean(mask > 0.5) * 100:.2f}% of the texture")
    own = {n: (d, dn) for n, d, dn in load_morphs(path)} if extras.get("own_expressions") else {}
    morphs = []
    if sl is not None and keys:
        morphs = transfer(c, side, sl, keys, float(extras["seam_height"]), log)
    if own and (group / EXPRESSIONS).exists():                # a head with expressions of its own keeps them
        names = {n for n, _, _ in load_morphs(group / EXPRESSIONS)}
        kept = [n for n, _, _ in morphs if n in names and n in own]
        morphs = [(n, *own[n]) if n in kept else (n, d, dn) for n, d, dn in morphs]
        log(f"    kept its own {len(kept)} expression keys (extras.own_expressions)")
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


def shape_head(path, values, group, log=print):
    """Bake face slider values into a head's rest shape, from its own keys, then refresh it: the head
    rests as it looked at those values, and its sliders reach as far again from there. face_width moves
    the face round the eyes but not the eyes (their bones are the group's): the eyes keep their place
    and their lids. The skin under the jaw, where a shorter, narrower chin meets the neck, is relaxed
    (Taubin: smoothed without shrinking), fading out before the neck's band, so the seam stays. The values are
    added to the head's extras.shaped."""
    c, extras = load_cooked(path), load_extras(path)
    morphs = {n: d for n, d, _ in load_morphs(path)}
    hb = c.rest[c.bone("Head")]
    to_head = lambda v: (v - hb[:3, 3]) @ hb[:3, :3]
    p = to_head(c.verts)
    eyes = np.array([to_head(c.pos(e)) for e in hg.EYES])
    r = np.linalg.norm(p[:, None, :2] - eyes[None, :, :2], axis=2).min(1)
    keep_eyes = np.exp(-(r / SHAPE_EYES) ** 4) * (p[:, 2] > eyes[:, 2].mean() - 0.03)
    d = np.zeros_like(c.verts)
    for s, v in values.items():
        if s not in FACE_SLIDERS:
            raise SystemExit(f"{s}: not a face slider")
        k = s if v > 0 else s + LESS
        if v == 0:
            continue
        if k not in morphs:
            raise SystemExit(f"{Path(path).parent.name} has no {k} key: refresh it first")
        dk = morphs[k] * abs(v)
        d += dk * (1 - keep_eyes)[:, None] if s == "face_width" else dk
    d[eye_vertices(c)] = 0
    verts = c.verts + d
    tip = nose_key(c)[1]
    zone = smoothstep((tip[1] - SHAPE_RELAX_TOP - p[:, 1]) / 0.015) * smoothstep((p[:, 1] - (tip[1] - SHAPE_RELAX_LOW)) / 0.015) \
        * smoothstep((p[:, 2] + 0.03) / 0.03)
    zone *= smoothstep((hg.to_neck(c, c.verts)[:, 1] - float(extras["seam_height"]) - hg.BAND[1]) / FADE)   # not the seam
    zone[eye_vertices(c)] = 0
    for _ in range(SHAPE_RELAX):
        for lam in (0.5, -0.53):
            avg = 2 * smooth_vectors(verts, c.faces, verts, 1) - verts
            verts = verts + lam * (avg - verts) * zone[:, None]
    log(f"  {Path(path).parent.name}: shaped by {values}: up to {np.linalg.norm(verts - c.verts, axis=1).max() * 1000:.1f} mm")
    c.verts = verts
    c.normals = smooth_normals(c.verts, c.faces)
    shaped = dict(extras.get("shaped", {}))
    for s, v in values.items():
        shaped[s] = round(shaped.get(s, 0) + v, 3)
    extras["shaped"] = shaped
    write_glb(path, c, bones=c.subtree(c.bone("Neck")), name="head", extras=extras, tangents=load_tangents(path))
    refresh_piece(path, 1, group, log=log)


def cmd_shape(args):
    group = Path(args.group)
    values = {}
    for a in args.values:
        k, _, v = a.partition("=")
        values[k] = float(v)
    shape_head(group / args.head / "mesh.glb", values, group)
    print(f"  done; check the seams with ./run human_group check {Path(args.head).name}")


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
            if "seam_height" not in load_extras(path):          # no seam, no sliders: the skull (skull_head.py)
                print(f"  {path.parent.name}: no neck seam, left as it is")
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
    p_face = sub.add_parser("face", help="draw the face sliders (nose and mouth) again, keeping the other sliders")
    p_body = sub.add_parser("body", help="draw the body sliders again, keeping the other sliders")
    p_ref = sub.add_parser("refresh", help="add new group bones and carry the sliders onto every head and body")
    p_ref.add_argument("--only", help="one piece, such as heads/young_human")
    p_shape = sub.add_parser("shape", help="bake face slider values into a head's rest shape (shape_head)")
    p_shape.add_argument("head", help="such as heads/young_human")
    p_shape.add_argument("values", nargs="+", help="slider=value, such as face_width=-1")
    for p in (p_seed, p_ref, p_size, p_bake, p_face, p_body, p_shape):
        p.add_argument("--group", default=str(hg.GROUP))
    args = ap.parse_args(argv)
    if getattr(args, "group", None):
        hg.use_group(args.group)
    {"seed": cmd_seed, "face": cmd_face, "body": cmd_body, "refresh": cmd_refresh, "targets": cmd_targets, "size": cmd_size, "bake": cmd_bake,
     "shape": cmd_shape}[args.cmd](args)


if __name__ == "__main__":
    main()
