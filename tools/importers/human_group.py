"""Build a character group (female_medium_humanoid_m, male_medium_humanoid_m) around its neck contract (docs/formats/neck_contract.md).

  ./run human_group contract SOURCE --bonemap B --group G  measure the contract from SOURCE's neck
  ./run human_group head SOURCE --bonemap B --name NAME  recover SOURCE's head, fitted to the contract
  ./run human_group body SOURCE --bonemap B --name NAME  recover SOURCE's body, fitted to the contract
  ./run human_group check NAME                           check heads/NAME and bodies/NAME against it, and a body
                                                         against the body contract (docs/formats/body_contract.md)

head, body and check take --out FOLDER to write to (or check) a group folder other than GROUP, such as
packs/local/groups/female_medium_humanoid_m: a local pack that extends the group and is never committed. A source
whose licence or rig cannot be redistributed (Character Creator, a licence other than CC0, CC-BY or
CC-BY-SA, no license.txt) is converted only into a local pack. Character Creator: ./run charactercreator.

GROUP defaults to packs/core/groups/female_medium_humanoid_m (the others: its S and L sizes, and packs/core/groups/male_medium_humanoid_*). Agents: docs/agents/recover_head.md.

The contract is a short tube around the neck, in the Neck bone's frame: RINGS rings of ANGLES
points each, SPACING apart, the middle ring being the seam. A head is the source above the seam;
a body the part below. Each piece keeps its own mesh, UVs and texture, except next to the seam:
there a band is rebuilt from rays (see "the band"), passing through the contract's rings and
ending in its seam points, weighted fully to Neck, with the contract's normals. Then both sides
of the seam have the same position and the same slope, whatever head sits on whatever body.

Bone rests are made canonical for every character: each bone's Y axis points at its main child,
Z towards the front, the eye bones world-aligned. So the Neck frame means the same thing on every
skeleton, whichever rig it came from.
"""

import argparse
import datetime
import re
from pathlib import Path

import numpy as np
import yaml
from PIL import Image, ImageDraw
from scipy.ndimage import binary_dilation

import packcheck
import rig as rigmod
import wrap as wrapmod
from character import Character, Part, components, load_character, load_morphs, submesh, weld, write_glb, FORWARD
from gltfio import Gltf, GlbWriter

Image.MAX_IMAGE_PIXELS = None
GROUP = Path("packs/core/groups/female_medium_humanoid_m")
ANGLES = 32                  # points per ring
RINGS = 5                    # rings in the contract; the middle one is the seam
SPACING = 0.005              # metres between rings
COVERED = 0.015             # `check`: a ring point this far outside the contract is hair or a collar, not skin
SEAM_TILT = 0.0             # degrees the seam frame is turned about X (the jaw lift shapes the seam instead)
JAW_LIFT_SIDE = 0.045       # metres the seam rises from under the chin to under the ears (the default for
                            # `contract`: a group's own is its contract's, use_group)
OFF_CENTRE = 0.01            # metres a rig's neck may sit off the contract's middle before it is centred
JAW_LIFT_BACK = 0.025       # metres it rises from under the chin to the back of the neck
EYES_TO_SEAM = 0.12         # metres from the eye line down to the seam, along the neck (default for `contract`)
# The band: the piece's neck next to the seam, rebuilt from rays (`band`).
BAND = {1: 0.025, -1: 0.04}  # metres from the seam it reaches, into the head (+1) and into the body (-1)
BAND_ROW = 0.0025            # metres between its rows beyond the contract's rings
COLUMNS = 2 * ANGLES         # points around it: the contract's, and one half-way between each two
STRIP_TEX = (512, 0.0005)    # its texture strip: texels around the neck, metres per texel row
SCRAP = 0.005                # loose pieces at the cut with fewer than this share of the faces are dropped
TEX = 2048
EYES = ("LeftEye", "RightEye")

# Pass/fail limits for `check` (also in docs/agents/recover_head.md).
LIMIT_RING_MEDIAN = 0.0015   # metres, piece surface to the contract's rings on its side
LIMIT_RING_MAX = 0.004
LIMIT_CREASE = 12.0          # degrees, surface normal next to the seam against the contract's normal
LIMIT_FLIPPED = 0            # band or zipper triangles facing into the neck

# Body contract (docs/formats/body_contract.md). A draft: change these as the bodies are worked on,
# and the doc's table with them. Metres unless named otherwise.
BODY_ZONES = (               # a vertex's zone is that of its most weighted bone; the first pattern that matches
    ("hands", ("Hand", "Thumb", "Index", "Middle", "Ring", "Little")),
    ("feet", ("Foot", "Toes")),
    ("arms", ("UpperArm", "LowerArm")),
    ("legs", ("UpperLeg", "LowerLeg", "Buttock")),
    ("torso", ("",)),
)
BODY_LIMITS = {              # zone: (furthest outside the reference body, furthest inside it), at the 99th percentile
    "torso": (0.004, 0.025),
    "arms": (0.004, 0.02),
    "hands": (0.006, 0.01),
    "legs": (0.004, 0.025),
    "feet": (0.004, 0.015),
}
BODY_QUANTILE = 0.99         # share of a zone's points held to its limits; the rest are reported only
BODY_JOINTS = 0.01           # a body's bone rests against the group skeleton's
BODY_WEIGHTS = 0.95          # share of points whose main bone is the reference body's main bone there
BODY_WEIGHTS_CLEAR = 0.6     # ...counting only points where the reference's main bone has at least this weight
BODY_STEP = 0.005            # metres between the levels searched for the chest, waist and hips


# ---- skeleton conventions ----------------------------------------------------------------------

def canonicalize(c):
    """Rewrite bone rest rotations: Y towards the main child, Z to the front. Eyes world-aligned."""
    rest = c.rest.copy()
    for i, name in enumerate(c.names):
        p = c.rest[i][:3, 3]
        child = wrapmod.CHILD.get(name)
        if name in EYES:
            r = np.eye(3)
        elif child and c.pos(child) is not None and np.linalg.norm(c.pos(child) - p) > 1e-6:
            y = c.pos(child) - p
            y /= np.linalg.norm(y)
            z = FORWARD if abs(y @ FORWARD) < 0.9 else np.array([0.0, 1.0, 0.0])
            x = np.cross(y, z)
            x /= np.linalg.norm(x)
            r = np.c_[x, y, np.cross(x, y)]
        else:
            r = None
        if r is not None:
            rest[i][:3, :3] = r
    for i in range(len(c.names)):                       # leaves and extras: the parent's rotation
        if np.allclose(rest[i][:3, :3], c.rest[i][:3, :3]) and c.names[i] not in EYES and c.parents[i] >= 0 \
                and wrapmod.CHILD.get(c.names[i]) is None:
            rest[i][:3, :3] = rest[c.parents[i]][:3, :3]
    c.rest = rest
    return c


def load_source(path, bonemap):
    """A rigged source, or with bonemap None an unrigged one (skeleton found later)."""
    if bonemap is None:
        return load_unrigged(path)
    c = canonicalize(load_character(path, bonemap))
    missing = [b for b in ("Neck", "Head") if c.bone(b) is None]
    if missing:
        raise SystemExit(f"{path}: no bones {missing} after renaming with bone map '{bonemap}'")
    return c


def load_unrigged(path):
    """Every mesh of an unrigged glTF (textured, or flat-coloured), in metres, Y up, as a Character with two bones,
    Neck and Head, still to be placed (place_neck_unrigged). Everything weighs on Neck."""
    g = Gltf(path)
    rewound = 0
    verts, normals, uvs, faces, face_part, parts = [], [], [], [], [], []
    base = 0
    for i, node in enumerate(g.nodes):
        if "mesh" not in node:
            continue
        m = g.world(i)
        lin = np.linalg.inv(m[:3, :3]).T
        for p in g.json["meshes"][node["mesh"]]["primitives"]:
            a = p["attributes"]
            mat = g.json["materials"][p["material"]] if "material" in p else {}
            pbr = mat.get("pbrMetallicRoughness", {})
            sg = mat.get("extensions", {}).get("KHR_materials_pbrSpecularGlossiness", {})
            tex = pbr.get("baseColorTexture") or sg.get("diffuseTexture")
            factor = pbr.get("baseColorFactor") or sg.get("diffuseFactor") or [1.0, 1.0, 1.0, 1.0]
            if factor[3] < 0.1:                                 # see-through (a cornea over the eye)
                continue
            if "TEXCOORD_0" not in a and tex is not None:     # a texture with no coordinates for it
                continue
            v = g.accessor(a["POSITION"]).astype(float)
            n = g.accessor(a["NORMAL"]).astype(float) if "NORMAL" in a else np.zeros_like(v)
            f = g.accessor(p["indices"]).reshape(-1, 3).astype(int) if "indices" in p else np.arange(len(v)).reshape(-1, 3)
            part = Part(name=f"part{len(parts)}", source=node.get("name") or g.json["meshes"][node["mesh"]].get("name", ""))
            uv = g.accessor(a["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in a else np.zeros((len(v), 2))
            if tex is not None:
                part.image = g.image_path(g.json["textures"][tex["index"]]["source"])
                tt = tex.get("extensions", {}).get("KHR_texture_transform", {})
                uv = texture_transform(uv, tt)
                nt = mat.get("normalTexture")
                # only a normal map on the colour's UVs, transformed the same way
                if nt and nt.get("texCoord", 0) == 0 and nt.get("extensions", {}).get("KHR_texture_transform", {}) == tt:
                    part.normal_image = g.image_path(g.json["textures"][nt["index"]]["source"])
            else:                                               # a flat colour (shorts): a tile in the texture later
                part.color = tuple(float(x) for x in factor[:3])
            n = n @ lin.T
            if np.linalg.det(m[:3, :3]) < 0:
                f = f[:, ::-1]
            # Scans marked double-sided often have triangles wound either way; wind each one to
            # agree with its vertices' normals, so none is culled as a back face.
            fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]) @ m[:3, :3].T
            flip = np.sum(fn * n[f].sum(1), 1) < 0
            f = np.where(flip[:, None], f[:, ::-1], f)
            rewound += int(flip.sum())
            verts.append(v @ m[:3, :3].T + m[:3, 3])
            normals.append(n / np.linalg.norm(n, axis=1, keepdims=True).clip(1e-12))
            uvs.append(uv)
            faces.append(f + base)
            face_part.append(np.full(len(f), len(parts)))
            parts.append(part)
            base += len(v)
    if not verts:
        raise SystemExit(f"{path}: no meshes")
    if rewound:
        print(f"  rewound {rewound} triangles that faced against their normals")
    v = np.concatenate(verts)
    if v[:, 1].max() - v[:, 1].min() > 3:                   # centimetre sources
        v *= 0.01
    n = len(v)
    rest = np.array([np.eye(4), np.eye(4)])
    return Character(["Neck", "Head"], np.array([-1, 0]), rest, v, np.concatenate(normals), np.concatenate(uvs),
                     np.concatenate(faces), np.concatenate(face_part), np.zeros((n, 4), int),
                     np.c_[np.ones(n), np.zeros((n, 3))], parts)


def texture_transform(uv, t):
    """Apply a KHR_texture_transform (offset, rotation, scale) to texture coordinates. Some
    scans store their UVs shrunk and scale them back up with it."""
    if not t:
        return uv
    if t.get("texCoord", 0) != 0:
        raise SystemExit("a colour texture on a second UV set (KHR_texture_transform texCoord) is not supported")
    r = t.get("rotation", 0.0)
    rot = np.array([[np.cos(r), np.sin(r)], [-np.sin(r), np.cos(r)]])
    return (uv * t.get("scale", [1.0, 1.0])) @ rot.T + t.get("offset", [0.0, 0.0])


def find_narrowest(c, head_only=False):
    """Where the neck is thinnest between the shoulders and the jaw, with world Y up: rays from
    inside, so skin counts, not hair or a collar. Returns (mean radius, height, centre)."""
    v = c.verts
    floor, top = v[:, 1].min(), v[:, 1].max()
    height = top - floor
    faces = surface_faces(c)
    lo, hi = (0.02, 0.6) if head_only else (0.78, 0.92)
    upper = v[v[:, 1] > floor + (0.0 if head_only else 0.75) * height]
    guess = np.array([np.median(upper[:, 0]), 0.0, np.median(upper[:, 2])])
    best = None
    for y in np.arange(floor + lo * height, floor + hi * height, 0.0025):
        s = v[(np.abs(v[:, 1] - y) < 0.004) & (np.abs(v[:, 0] - guess[0]) < 0.1)]
        if len(s) < 8:
            continue
        start = np.array([(s[:, 0].min() + s[:, 0].max()) / 2, 0.0, (s[:, 2].min() + s[:, 2].max()) / 2])
        local = v - start - [0, y, 0]
        try:
            centre = neck_centre(local, faces, 0.0)
            hits = measure(local, faces, np.zeros(1), centre)[0]
        except SystemExit:
            continue
        r = np.linalg.norm((hits - centre)[:, [0, 2]], axis=1)
        if r.min() < 0.025 or r.max() > 1.8 * r.min():          # not a clean, roundish tube: jaw, collar, arms
            continue
        radius = r.mean()
        if best is None or radius < best[0]:
            best = (radius, y, start + centre + [0, y, 0])
    if best is None:
        raise SystemExit("could not find the neck: rays from the body's axis miss the surface at every height")
    return best


def upright(y_axis, forward):
    z = forward - (forward @ y_axis) * y_axis
    z /= np.linalg.norm(z)
    return np.c_[np.cross(y_axis, z), y_axis, z]


def place_neck_unrigged(c, k, facing_deg=0.0, scale=None, head_only=False, pitch=0.0):
    """Set the Neck and Head bones of an unrigged person (or head) from its shape.

    The thinnest part of the neck is found (find_narrowest) and the seam is placed the
    contract's distance along the neck from it, as on the contract's source. The source is
    scaled so the top of the head stands as far above that thinnest point as on the contract's
    source, unless scale is given. The front is +Z turned by facing_deg around the vertical.

    The neck leans forward as far as the contract source's did (neck_tilt), plus pitch: so a
    head scanned looking straight ahead still looks straight ahead on any body. Returns a
    description for the log."""
    pre = (0.32 if head_only else 1.7) / np.ptp(c.verts[:, 1])   # a typical size first, as the search is in metres
    c.verts = c.verts * pre
    radius, y, narrow = find_narrowest(c, head_only)
    top = c.verts[:, 1].max()
    s = scale / pre if scale else k.head_above_narrowest / (top - y)
    height = top - c.verts[:, 1].min()
    c.verts = narrow + (c.verts - narrow) * s
    if not head_only:                                       # feet on the floor
        floor = c.verts[:, 1].min()
        c.verts[:, 1] -= floor
        narrow = narrow - [0.0, floor, 0.0]
    a = np.radians(facing_deg)
    forward = np.array([np.sin(a), 0.0, np.cos(a)])
    t = np.radians(k.neck_tilt + pitch)
    y_axis = np.cos(t) * np.array([0.0, 1.0, 0.0]) + np.sin(t) * forward
    r = upright(y_axis, forward)
    centre = neck_centre((c.verts - narrow) @ r, surface_faces(c), 0.0)
    mid = narrow + r @ centre                               # the neck's centre at its thinnest
    neck = np.eye(4)
    neck[:3, :3] = r
    c.rest = np.array([neck, neck.copy()])
    seam_centre = mid + k.narrowest_to_seam * y_axis
    # the Neck bone sits where it sits on the contract's source, relative to the neck's centre
    neck[:3, 3] = seam_centre - seam_frame(c)[:3, :3] @ (k.centre + [0, k.heights[k.seam], 0])
    head = neck.copy()
    head[:3, 3] = seam_centre + 0.02 * y_axis                # about where rigs put the Head bone
    c.rest = np.array([neck, head])
    return (f"thinnest neck {radius * s * 100:.1f} cm radius after scaling by {s * pre:.4g}"
            + ("" if head_only else f" (a whole person {height * s:.2f} m tall)")
            + f"; neck leaning {k.neck_tilt + pitch:.0f} degrees forward (the contract's {k.neck_tilt:.0f}"
            + (f", {pitch:+.0f} from --pitch)" if pitch else ")"))


# ---- the group's skeleton ----------------------------------------------------------------------

SKELETON = "skeleton/mesh.glb"
REQUIRED = ["Hips", "Spine", "Chest", "Neck", "Head"] + [f"{s}{b}" for s in ("Left", "Right") for b in (
    "UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot")]


def load_group_skeleton(group):
    """The group's skeleton, with the reference body it is weighted on (docs/formats/group_skeleton.md)."""
    path = Path(group) / SKELETON
    if not path.exists():
        raise SystemExit(f"{path}: no group skeleton; run `human_group contract` first")
    return load_character(path, "standard")


def save_group_skeleton(c, group):
    missing = [b for b in REQUIRED if c.bone(b) is None]
    if missing:
        raise SystemExit(f"the contract's source lacks the humanoid bones {missing}: it cannot give the group a skeleton")
    out = Path(group) / SKELETON
    kept = keep_added_bones(c, out)
    if kept:
        print(f"  kept the bones added to the old skeleton: {', '.join(kept)} (their weights on the reference body are not kept)")
    write_glb(out, c, name="reference body", extras={"skeleton_of": str(group)})
    return out


def keep_added_bones(c, out):
    """Bones in the existing skeleton file that the source lacks (end bones added by hand, such as
    a ponytail or a tail): kept, placed relative to their parent as they were. Returns their names."""
    if not Path(out).exists():
        return []
    old = load_character(out, "standard")
    kept = []
    grew = True
    while grew:
        grew = False
        for b, name in enumerate(old.names):
            p = old.parents[b]
            if c.bone(name) is not None or p < 0 or c.bone(old.names[p]) is None:
                continue
            cp = c.bone(old.names[p])
            rest = c.rest[cp] @ np.linalg.inv(old.rest[p]) @ old.rest[b]
            c.names = list(c.names) + [name]
            c.parents = np.r_[c.parents, cp]
            c.rest = np.concatenate([c.rest, rest[None]])
            kept.append(name)
            grew = True
    return kept


def head_skeleton(c, ref):
    """A head takes the group's bones. Neck and Head sit relative to its seam as in the group's
    skeleton; face bones the head has (Jaw, eyes, lids) stay where its face has them; the rest of
    the group's bones are placed as in the group's skeleton, relative to the Neck."""
    rel = c.rest[c.bone("Neck")] @ np.linalg.inv(ref.rest[ref.bone("Neck")])
    rest = np.array([rel @ m for m in ref.rest])
    for i, name in enumerate(ref.names):
        if name not in ("Neck", "Head") and c.bone(name) is not None:
            rest[i] = c.rest[c.bone(name)]
    dense = rigmod.dense_weights(rigmod.group_bone(c, ref)[c.joints], c.weights, len(ref.names))
    c.joints, c.weights = rigmod.top4(dense)
    c.names, c.parents, c.rest = list(ref.names), ref.parents.copy(), rest


def seam_frame(c):
    """The Neck bone's frame turned about its X axis by SEAM_TILT (0 in both groups: the
    jaw lift below does the shaping)."""
    a = np.radians(SEAM_TILT)
    tilt = np.eye(4)
    tilt[1:3, 1:3] = [[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]
    return c.rest[c.bone("Neck")] @ tilt


def jaw_lift(x, z):
    """How much higher the seam runs at each angle around the neck than at the front: it follows
    the jawline, lowest under the chin, JAW_LIFT_SIDE higher under the ears, JAW_LIFT_BACK at the
    back of the neck. Angle around the Neck bone's axis, 0 at the front."""
    th = np.arctan2(x, z)
    c1 = JAW_LIFT_BACK / 2
    return c1 * (1 - np.cos(th)) + (JAW_LIFT_SIDE - c1) * np.sin(th) ** 2


def use_lifts(side, back):
    """Every seam-frame position from here on follows a jaw lift of SIDE and BACK metres."""
    global JAW_LIFT_SIDE, JAW_LIFT_BACK
    JAW_LIFT_SIDE, JAW_LIFT_BACK = float(side), float(back)


def use_group(group):
    """Takes the jaw lift from GROUP's neck contract, if it has one: each group's seam follows its own jaw."""
    f = Path(group) / "reference/neck/mesh.glb"
    if f.exists():
        x = Gltf(f).json["nodes"][0]["extras"]
        use_lifts(x.get("jaw_lift_side", JAW_LIFT_SIDE), x.get("jaw_lift_back", JAW_LIFT_BACK))


def to_neck(c, points):
    """World positions -> the seam frame: the seam frame's coordinates with the jaw lift taken
    off the height, so the seam and every ring are level (y = constant) in it."""
    inv = np.linalg.inv(seam_frame(c))
    p = points @ inv[:3, :3].T + inv[:3, 3]
    p[:, 1] -= jaw_lift(p[:, 0], p[:, 2])
    return p


def unlift(points):
    """Seam-frame positions -> the rigid seam frame (jaw lift put back), for normals and lengths."""
    p = np.array(points, float, copy=True)
    p[..., 1] += jaw_lift(p[..., 0], p[..., 2])
    return p


def from_neck(c, points):
    m = seam_frame(c)
    p = unlift(points)
    return p @ m[:3, :3].T + m[:3, 3]


def reassign(c, allowed, to):
    """Move all weight on bones outside `allowed` to bone `to`; keep the four largest."""
    n, nb = len(c.verts), len(c.names)
    dense = np.zeros((n, nb))
    for k in range(4):
        np.add.at(dense, (np.arange(n), c.joints[:, k]), c.weights[:, k])
    out = np.setdiff1d(np.arange(nb), list(allowed))
    dense[:, to] += dense[:, out].sum(1)
    dense[:, out] = 0
    if nb < 4:                                              # fewer bones than influences
        dense = np.c_[dense, np.zeros((n, 4 - nb))]
    j = np.argsort(-dense, 1)[:, :4]
    w = np.take_along_axis(dense, j, 1)
    j = np.where(j < nb, j, 0)
    c.joints, c.weights = j, w / w.sum(1, keepdims=True).clip(1e-9)


def eye_faces(c):
    eye = [c.bone(e) for e in EYES if c.bone(e) is not None]
    w_eye = np.where(np.isin(c.joints, eye), c.weights, 0).sum(1)
    return w_eye[c.faces].min(1) > 0.99


# ---- the contract ------------------------------------------------------------------------------

class Contract:
    """points: (RINGS, ANGLES, 3) in the seam frame (seam_frame), lowest ring first. Angle 0 is
    the front (+Z), increasing towards +X. Also how to find the seam on an unrigged source:
    narrowest_to_seam, along the neck from its thinnest point, and head_above_narrowest, the
    height of the top of the head above that point, for its size; and neck_tilt, the degrees its
    Neck bone leans forward from vertical, which unrigged sources are given."""

    def __init__(self, points, seam, eyes_to_seam, narrowest_to_seam, head_above_narrowest, centre, neck_tilt):
        self.points, self.seam, self.eyes_to_seam = points, seam, eyes_to_seam
        self.neck_tilt = neck_tilt
        self.narrowest_to_seam, self.head_above_narrowest = narrowest_to_seam, head_above_narrowest
        self.heights = points[:, :, 1].mean(1)
        self.centre = np.asarray(centre, float) * [1, 0, 1]      # the rays' origin: angles are measured around it
        self.normals = tube_normals(unlift(points))             # in the rigid seam frame

    @property
    def seam_points(self):
        return self.points[self.seam]

    def ring(self, r):
        """Ring r with COLUMNS points: the contract's, and the midpoint of the straight edge between
        each two. Both sides of the seam build exactly these, so their edges meet."""
        p = self.points[r]
        out = np.empty((COLUMNS, 3))
        out[0::2], out[1::2] = p, (p + np.roll(p, -1, 0)) / 2
        return out

    def ring_normals(self, r):
        n = self.normals[r]
        out = np.empty((COLUMNS, 3))
        out[0::2], out[1::2] = n, n + np.roll(n, -1, 0)
        return out / np.linalg.norm(out, axis=1, keepdims=True)

    @classmethod
    def load(cls, group):
        g = Gltf(Path(group) / "reference/neck/mesh.glb")
        x = g.json["nodes"][0]["extras"]
        if abs(x.get("tilt", 0) - SEAM_TILT) > 1e-6 or x["spacing"] != SPACING:
            raise SystemExit("the neck contract was built with other settings (tilt, spacing): rebuild it and every piece")
        use_lifts(x.get("jaw_lift_side", JAW_LIFT_SIDE), x.get("jaw_lift_back", JAW_LIFT_BACK))
        if "neck_tilt" not in x:
            raise SystemExit("the neck contract is older than this tool (no neck_tilt): rebuild it and every piece")
        p = g.accessor(g.json["meshes"][0]["primitives"][0]["attributes"]["POSITION"]).astype(float)
        return cls(p.reshape(x["rings"], x["angles"], 3), x["seam"], x["eyes_to_seam"],
                   x["narrowest_to_seam"], x["head_above_narrowest"], x["centre"], x["neck_tilt"])

    def save(self, group):
        n_r, n_a = self.points.shape[:2]
        faces = []
        for r in range(n_r - 1):
            for a in range(n_a):
                i, j = r * n_a + a, r * n_a + (a + 1) % n_a
                faces += [(i, j + n_a, j), (i, i + n_a, j + n_a)]
        w = GlbWriter()
        mesh = w.add("meshes", {"name": "neck", "primitives": [w.primitive(
            self.points.reshape(-1, 3), np.array(faces), self.normals.reshape(-1, 3))]})
        w.json["scenes"][0]["nodes"].append(w.add("nodes", {"name": "neck", "mesh": mesh, "extras": {
            "rings": n_r, "angles": n_a, "seam": self.seam, "spacing": SPACING, "tilt": SEAM_TILT,
            "jaw_lift_side": JAW_LIFT_SIDE, "jaw_lift_back": JAW_LIFT_BACK,
            "eyes_to_seam": round(self.eyes_to_seam, 5), "narrowest_to_seam": round(self.narrowest_to_seam, 5),
            "head_above_narrowest": round(self.head_above_narrowest, 5), "neck_tilt": round(float(self.neck_tilt), 2),
            "centre": [round(float(v), 6) for v in self.centre],
            "frame": "seam frame: the Neck bone's canonical rest (Y to Head, Z forward) turned by tilt degrees about X; "
                     "heights measured above the jaw lift at each angle (docs/formats/neck_contract.md)"}}))
        out = Path(group) / "reference/neck/mesh.glb"
        out.parent.mkdir(parents=True, exist_ok=True)
        w.save(out)
        return out


def tube_normals(p):
    """Outward normals of a tube sampled as (rings, angles, 3)."""
    around = np.roll(p, -1, 1) - np.roll(p, 1, 1)
    up = np.gradient(p, axis=0)
    n = np.cross(up, around)
    radial = p - p.mean(1, keepdims=True)
    n *= np.sign(np.sum(n * radial, -1, keepdims=True))
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def angles():
    return 2 * np.pi * np.arange(ANGLES) / ANGLES


def first_hits(tris, origins, dirs):
    """The first triangle each ray hits (Moller-Trumbore): (distance or inf, triangle index,
    barycentric u, v)."""
    e1, e2 = tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    out = np.full(len(origins), np.inf)
    idx = np.zeros(len(origins), int)
    bu, bv = np.zeros(len(origins)), np.zeros(len(origins))
    for s in range(0, len(origins), 64):
        o, d = origins[s:s + 64, None], dirs[s:s + 64, None]
        p = np.cross(d, e2[None])
        det = np.sum(e1[None] * p, -1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
        tv = o - tris[None, :, 0]
        u = np.sum(tv * p, -1) * inv
        q = np.cross(tv, e1[None])
        v = np.sum(d * q, -1) * inv
        t = np.sum(e2[None] * q, -1) * inv
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6)
        t = np.where(hit, t, np.inf)
        best = t.argmin(1)
        rows = np.arange(len(best))
        out[s:s + 64], idx[s:s + 64] = t[rows, best], best
        bu[s:s + 64], bv[s:s + 64] = u[rows, best], v[rows, best]
    return out, idx, bu, bv


def cast(local, faces, heights, centre, angs):
    """Rays from the neck's axis outwards, one per height and angle (angle 0 the front, towards
    +X): the first surface each meets, so skin before hair or a collar. Returns the hit points
    (heights, angles, 3), and per ray the index into faces of the triangle hit and its
    barycentric u, v."""
    lf = local[faces]
    near = (np.linalg.norm((lf - centre)[:, :, [0, 2]], axis=-1) < 0.15).any(1)
    lo, hi = lf[:, :, 1].min(1), lf[:, :, 1].max(1)
    dirs = np.stack([np.sin(angs), np.zeros_like(angs), np.cos(angs)], -1)
    pts = np.zeros((len(heights), len(angs), 3))
    tri = np.zeros((len(heights), len(angs)), int)
    bu, bv = np.zeros_like(tri, float), np.zeros_like(tri, float)
    for i, h in enumerate(heights):
        idx = np.nonzero(near & (lo <= h + 1e-6) & (hi >= h - 1e-6))[0]      # the triangles at this height
        origin = centre * [1, 0, 1] + [0, h, 0]
        t, k, u, v = first_hits(lf[idx], np.tile(origin, (len(angs), 1)), dirs) if len(idx) else (
            np.full(len(angs), np.inf), np.zeros(len(angs), int), 0, 0)
        if not np.isfinite(t).all():
            raise SystemExit(f"rays from the neck axis miss the surface {(~np.isfinite(t)).sum()} times at "
                             f"{h * 100:.1f} cm: the neck is open or too short there")
        pts[i], tri[i], bu[i], bv[i] = origin + dirs * t[:, None], idx[k], u, v
    return pts, tri, bu, bv


def at_hits(values, faces, tri, u, v):
    """Per-vertex values interpolated at ray hits."""
    corners = values[faces[tri]]                              # (..., 3, d)
    return (1 - u - v)[..., None] * corners[..., 0, :] + u[..., None] * corners[..., 1, :] + v[..., None] * corners[..., 2, :]


def measure(local, faces, heights, centre, uv=None):
    """The neck surface at the contract's angles: (heights, ANGLES, 3), and with uv given, the
    texture coordinates there too."""
    pts, tri, u, v = cast(local, faces, heights, centre, angles())
    return pts if uv is None else (pts, at_hits(uv, faces, tri, u, v))


def neck_centre(local, faces, height):
    """Centre of the neck's cross-section at a height: measured twice, from the bone axis and
    then from the centre found."""
    c = np.zeros(3)
    for _ in range(2):
        c = measure(local, faces, np.array([height]), c)[0].mean(0) * [1, 0, 1]
    return c


def surface_faces(c):
    """The faces whose surface the neck is measured on."""
    return c.faces[outer_faces(c)]


def outer_faces(c):
    """Not eyeballs, nor parts with a role: a mouth cavity that reaches down the throat, hair."""
    return ~eye_faces(c) & ~np.array([bool(p.role) for p in c.parts] or [False])[c.face_part]


def hair_faces(c):
    return np.array([p.role == "hair" for p in c.parts] or [False])[c.face_part]


def eye_height(c):
    """The eye line's height in the Neck frame."""
    if c.bone("LeftEye") is None or c.bone("RightEye") is None:
        raise SystemExit("the source has no LeftEye and RightEye bones: the seam is placed from the eyes")
    return float(to_neck(c, np.array([(c.pos("LeftEye") + c.pos("RightEye")) / 2]))[0, 1])


def place_neck(c, seam_h, eyes_to_seam):
    """Rigs put the Neck bone in different places on the neck; the eyes are where they are. Move
    the Neck bone along its own axis so that the point eyes_to_seam below the eye line sits at
    seam_h in the Neck frame. Returns how far it moved (metres, + is up)."""
    n = c.bone("Neck")
    shift = (eye_height(c) - eyes_to_seam) - seam_h
    c.rest[n][:3, 3] += shift * seam_frame(c)[:3, 1]
    return shift


def centre_neck(c, k):
    """Rigs also differ in how far forward in the neck they put the bone, and the head would sit too
    far back or forward on the group's neck. If the neck's middle at the seam is more than OFF_CENTRE
    from where the contract has it, move the bone across by the difference. Returns how far."""
    seam_h = float(k.heights[k.seam])
    moved = np.zeros(3)
    for _ in range(3):                                      # the cut follows the bone: measure again
        d = neck_centre(to_neck(c, c.verts), surface_faces(c), seam_h) - k.centre
        if not moved.any() and np.linalg.norm(d) < OFF_CENTRE:
            return 0.0
        step = seam_frame(c)[:3, :3] @ d
        c.rest[c.bone("Neck")][:3, 3] += step
        moved += step
        place_neck(c, seam_h, k.eyes_to_seam)
    return float(np.linalg.norm(moved))


def cmd_contract(args, c=None, prov=None):
    """c, prov: the source already loaded, and its provenance (tools/importers/mpfb.py)."""
    if getattr(args, "jaw_lift_side", None) is not None or getattr(args, "jaw_lift_back", None) is not None:
        use_lifts(args.jaw_lift_side if args.jaw_lift_side is not None else JAW_LIFT_SIDE,
                  args.jaw_lift_back if args.jaw_lift_back is not None else JAW_LIFT_BACK)
    c = c or load_source(args.source, args.bonemap)
    prov = prov or provenance(args.source)
    seam_h = eye_height(c) - args.eyes_to_seam
    local = to_neck(c, c.verts)
    heights = seam_h + SPACING * (np.arange(RINGS) - RINGS // 2)
    faces = surface_faces(c)
    centre = neck_centre(local, faces, seam_h)
    pts = measure(local, faces, heights, centre)
    # Each column of rings is made straight: radius a linear function of height, fitted to what
    # was measured. A shirt collar or a fold of the source's skin then leaves no bump that every
    # head and body would copy; the seam keeps its measured shape around the neck.
    rad = np.linalg.norm((pts - centre)[..., [0, 2]], axis=-1)              # (rings, angles)
    dh = heights - seam_h
    slope = ((rad - rad.mean(0)) * dh[:, None]).sum(0) / (dh ** 2).sum()
    fitted = rad.mean(0) + slope * dh[:, None]
    a = angles()
    pts = centre * [1, 0, 1] + np.stack([np.sin(a)[None] * fitted, np.broadcast_to(heights[:, None], fitted.shape),
                                         np.cos(a)[None] * fitted], -1)
    print(f"  rings straightened per column: up to {np.abs(fitted - rad).max() * 1000:.1f} mm moved "
          f"(median {np.median(np.abs(fitted - rad)) * 1000:.1f} mm)")
    # how an unrigged source finds its seam: from the neck's thinnest point, measured here
    _, narrow_y, narrow = find_narrowest(c)
    m = seam_frame(c)
    seam_world = m[:3, :3] @ (centre + [0, seam_h, 0]) + m[:3, 3]     # on the neck's axis, without the lift
    neck_y = c.rest[c.bone("Neck")][:3, 1]
    tilt = np.degrees(np.arctan2(neck_y[2], neck_y[1]))         # forward (+Z) from vertical
    k = Contract(pts, RINGS // 2, args.eyes_to_seam, float((seam_world - narrow) @ neck_y),
                 float(c.verts[:, 1].max() - narrow_y), centre, tilt)
    out = k.save(args.group)
    skel = save_group_skeleton(c, args.group)
    r = np.linalg.norm((pts[RINGS // 2] - centre)[:, [0, 2]], axis=1)
    print(f"Neck contract from {args.source}")
    print(f"  seam {args.eyes_to_seam * 100:.1f} cm below the eyes, following the jaw (rising {JAW_LIFT_SIDE * 100:.1f} cm to under the ears, "
          f"{JAW_LIFT_BACK * 100:.1f} cm to the back); "
          f"{RINGS} rings {SPACING * 100:.2f} cm apart, {ANGLES} points each")
    ring_r = lambda a: np.round(np.linalg.norm((pts[:, a] - centre)[:, [0, 2]], axis=1) * 100, 1)
    print(f"  seam radius {r.min() * 100:.1f} to {r.max() * 100:.1f} cm; radius by ring, lowest first: front "
          f"{ring_r(0)}, side {ring_r(ANGLES // 4)}, back {ring_r(ANGLES // 2)} cm")
    print(f"  seam centre {k.narrowest_to_seam * 100:.1f} cm along the neck from its thinnest point; top of the head "
          f"{k.head_above_narrowest * 100:.1f} cm above that; the neck leans {tilt:.1f} degrees forward")
    print(f"  wrote {out}")
    write_provenance(out.parent, prov, "measured from the source's neck surface in its Neck bone frame")
    print(f"  group skeleton: {len(c.names)} bones, with the source's body and weights; wrote {skel}")
    write_provenance(skel.parent, prov, "the source's skeleton (standard names, canonical rests) "
                     "and its body with skin weights, untextured: the group's skeleton and weights")


# ---- cutting -----------------------------------------------------------------------------------

def mix_weights(joints, weights, share):
    """Skin weights between vertices: joints, weights (..., corners, 4), share (..., corners), the
    part each corner has. Returns the four strongest, (..., 4) each, adding up to 1."""
    j = np.asarray(joints).reshape(*np.shape(share)[:-1], -1)
    w = (np.asarray(weights, float) * np.asarray(share, float)[..., None]).reshape(j.shape)
    same = j[..., :, None] == j[..., None, :]
    total = (same * w[..., None, :]).sum(-1)                     # a bone several corners have counts once
    total[np.tril(same, -1).any(-1)] = 0
    top = np.argsort(-total, -1, kind="stable")[..., :4]
    w = np.take_along_axis(total, top, -1)
    return np.where(w > 0, np.take_along_axis(j, top, -1), 0), w / w.sum(-1, keepdims=True)


def cut(c, local, height):
    """Split faces along the plane y = height in the Neck frame. Returns (new character, its
    neck-frame positions, face is above the plane). New vertices take the weights of the edge they
    are on, so the cut edge bends with the skin around it."""
    d = local[:, 1] - height
    d[np.abs(d) < 1e-7] = 1e-7
    above = d > 0
    verts, loc, normals, uv = list(c.verts), list(local), list(c.normals), list(c.uv)
    joints, weights = list(c.joints), list(c.weights)
    cache = {}

    def edge_vertex(a, b):
        key = (min(a, b), max(a, b))
        if key not in cache:
            t = d[a] / (d[a] - d[b])
            verts.append(c.verts[a] + t * (c.verts[b] - c.verts[a]))
            p = local[a] + t * (local[b] - local[a])
            p[1] = height
            loc.append(p)
            n = c.normals[a] + t * (c.normals[b] - c.normals[a])
            normals.append(n / max(np.linalg.norm(n), 1e-12))
            uv.append(c.uv[a] + t * (c.uv[b] - c.uv[a]))
            jj, ww = mix_weights(c.joints[[a, b]], c.weights[[a, b]], [1 - t, t])
            joints.append(jj)
            weights.append(ww)
            cache[key] = len(verts) - 1
        return cache[key]

    faces, labels, parts = [], [], []
    for fi, f in enumerate(c.faces):
        s = above[f]
        if s.all() or not s.any():
            faces.append(f); labels.append(bool(s[0])); parts.append(c.face_part[fi])
            continue
        lone = int(np.nonzero(s != (s.sum() >= 2))[0][0])
        p, q, r = f[lone], f[(lone + 1) % 3], f[(lone + 2) % 3]
        e1, e2 = edge_vertex(p, q), edge_vertex(p, r)
        for tri, lab in (((p, e1, e2), bool(s[lone])), ((e1, q, r), not s[lone]), ((e1, r, e2), not s[lone])):
            faces.append(np.array(tri)); labels.append(lab); parts.append(c.face_part[fi])
    out = Character(c.names, c.parents, c.rest, np.array(verts), np.array(normals), np.array(uv),
                    np.array(faces), np.array(parts), np.array(joints), np.array(weights), c.parts)
    return out, np.array(loc), np.array(labels)


# ---- the band ----------------------------------------------------------------------------------
#
# Next to the seam, a piece's own mesh is thrown away and rebuilt as a clean grid: the band. Its
# rows nearest the seam are the contract's rings; its far row lies on the source's surface, where
# the source's own mesh is cut and zipped on. In between, each column follows the source's shape,
# moved by as much as its last contract row was moved, fading out to nothing at the far row. Scan
# scraps, doubled layers and folds near the cut do not survive, and a neck thicker or thinner than
# the contract's is taken up over the whole band. The band's texture is a strip of its own,
# sampled from the source along the same rays, so it is never smeared across a scan's atlas.

def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def linear_to_srgb(lin):
    lin = np.asarray(lin, float)
    return np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055)


def band_heights(k, side):
    """The band's rows, from the seam into the piece: the contract's rings on this side, then a
    row every BAND_ROW out to BAND[side]. Returns (heights, how many are the contract's)."""
    seam_h = k.heights[k.seam]
    rings = [k.seam + side * i for i in range(RINGS // 2 + 1)]
    h = list(k.heights[rings])
    d = abs(h[-1] - seam_h) + BAND_ROW
    while d < BAND[side] - 1e-9:
        h.append(seam_h + side * d)
        d += BAND_ROW
    h.append(seam_h + side * BAND[side])
    return np.array(h), len(rings)


def band(c, local, faces, k, side):
    """The band's grid (see above): positions (rows, COLUMNS, 3) and normals in the seam frame,
    the source's own surface there, the heights, the hits on the far row and how far the
    columns were moved at the contract's last ring."""
    heights, n_k = band_heights(k, side)
    angs = 2 * np.pi * np.arange(COLUMNS) / COLUMNS
    src, tri, u, v = cast(local, faces, heights, k.centre, angs)
    pos = src.copy()
    for i in range(n_k):
        pos[i] = k.ring(k.seam + side * i)
    rad = lambda p: np.linalg.norm((p - k.centre)[..., [0, 2]], axis=-1)
    moved = rad(pos[n_k - 1]) - rad(src[n_k - 1])
    seam_h = k.heights[k.seam]
    start = abs(heights[n_k - 1] - seam_h)
    dirs = np.stack([np.sin(angs), np.zeros_like(angs), np.cos(angs)], -1)
    for i in range(n_k, len(heights)):
        w = 1 - smoothstep((abs(heights[i] - seam_h) - start) / (BAND[side] - start))
        pos[i] = src[i] + dirs * (moved * w)[:, None]
    normals = tube_normals(unlift(pos))
    normals[0] = k.ring_normals(k.seam)
    top = at_hits(c.normals @ seam_frame(c)[:3, :3], faces, tri[-1], u[-1], v[-1])
    normals[-1] = top / np.linalg.norm(top, axis=1, keepdims=True)
    return {"pos": pos, "normals": normals, "src": src, "heights": heights, "n_k": n_k,
            "hit": (tri[-1], u[-1], v[-1]), "moved": moved}


_images = {}


def sample(path, uv):
    """Bilinear samples of an image at texture coordinates, RGB 0-1."""
    if path not in _images:
        _images.clear()
        _images[path] = np.asarray(Image.open(path).convert("RGB"))
    img = _images[path]
    h, w = img.shape[:2]
    x = np.clip(uv[:, 0] * w - 0.5, 0, w - 1)
    y = np.clip(uv[:, 1] * h - 0.5, 0, h - 1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    top = img[y0, x0] * (1 - fx) + img[y0, x1] * fx
    bottom = img[y1, x0] * (1 - fx) + img[y1, x1] * fx
    return (top * (1 - fy) + bottom * fy) / 255


def band_strip(c, local, faces, face_part, k, side):
    """The band's texture: per texel, the source's colour where a ray at that texel's height and
    angle meets the surface. (rows from the seam out, STRIP_TEX[0] around, 3), RGB 0-1."""
    seam_h = k.heights[k.seam]
    rows = max(int(np.ceil(BAND[side] / STRIP_TEX[1])), 2)
    hs = seam_h + side * (np.arange(rows) + 0.5) / rows * BAND[side]
    angs = 2 * np.pi * (np.arange(STRIP_TEX[0]) + 0.5) / STRIP_TEX[0]
    _, tri, u, v = cast(local, faces, hs, k.centre, angs)
    tri, u, v = tri.ravel(), u.ravel(), v.ravel()
    uv = at_hits(c.uv, faces, tri, u, v)
    part = face_part[tri]
    rgb = np.full((len(tri), 3), 0.5)
    for pi in np.unique(part):
        m = part == pi
        p = c.parts[pi]
        if p.image is not None:
            rgb[m] = sample(p.image, uv[m])
        elif p.color is not None:
            rgb[m] = linear_to_srgb(p.color)
    return rgb.reshape(rows, STRIP_TEX[0], 3)


def drop_scraps(c, local, cut_h):
    """Drop the small loose pieces the cut leaves: scraps of scan that reach the cut but are not
    joined to the rest. Pieces away from the cut (eyes, teeth) are kept."""
    wv, wpos = weld(local)
    comp = components(len(wpos), wv[c.faces])
    face_comp = comp[wv[c.faces[:, 0]]]
    counts = np.bincount(face_comp, minlength=comp.max() + 1)
    touches = np.zeros(len(counts), bool)
    touches[np.unique(comp[np.abs(wpos[:, 1] - cut_h) < 1e-6])] = True
    drop = touches & (counts < SCRAP * len(c.faces))
    drop[np.unique(face_comp[hair_faces(c)])] = False
    if drop.any():
        print(f"  dropped {drop.sum()} loose scrap(s) at the cut ({counts[drop].sum()} triangles)")
    c, used = submesh(c, ~drop[face_comp])
    return c, local[used]


def zip_ring(c, local, cut_h, centre, ring, ring_n, ring_uv, ring_j, ring_w):
    """Join the piece's cut edge (at height cut_h in the seam frame) to a ring of points at the
    same height with a zipper of new triangles. The ring's points take texture coordinates
    ring_uv (where the source had them), or, where that lies in another UV island than the face
    they join, the island's own UVs extended to them, so the texture runs on without a break.
    ring_n: normals in the rigid seam frame; ring_j, ring_w: skin weights. The cut edge used is
    the one nearest the ring that goes round the neck (not hair or a collar further out).
    Returns (character, seam-frame positions, mask of the ring's vertices, old index of each
    vertex or -1)."""
    n = len(ring)
    island = components(len(c.verts), c.faces)               # UV islands (and separate pieces)
    face_island = island[c.faces[:, 0]]
    wv, wpos = weld(local)
    wf = wv[c.faces]
    und = np.sort(np.concatenate([wf[:, [0, 1]], wf[:, [1, 2]], wf[:, [2, 0]]]), 1)
    uniq, count = np.unique(und, axis=0, return_counts=True)
    single = {tuple(e) for e in uniq[count == 1]}
    on_cut = np.abs(wpos[:, 1] - cut_h) < 1e-6
    nxt, edge_face = {}, {}
    for fi, f in enumerate(wf):
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            if (min(a, b), max(a, b)) in single and on_cut[a] and on_cut[b]:
                nxt.setdefault(a, []).append(b)
                edge_face[(a, b)] = fi
    rel = wpos - centre
    theta = np.arctan2(rel[:, 0], rel[:, 2])
    turn_of = lambda path: np.angle(np.exp(1j * np.diff(theta[path]))).sum()
    off_ring = lambda path: np.median(np.linalg.norm(wpos[path][:, None, [0, 2]] - ring[None, :, [0, 2]], axis=-1).min(1))
    # Walk the cut edge: closed loops, and open chains where the scan has a crack or a vertex
    # where more than two boundary edges meet.
    incoming = {b for ways in nxt.values() for b in ways}
    seen, paths = set(), []
    for start in [a for a in nxt if a not in incoming] + list(nxt):
        if start in seen:
            continue
        path = [start]
        seen.add(start)
        while True:
            ways = [b for b in nxt.get(path[-1], []) if b not in seen]
            if not ways:
                break
            path.append(ways[0])
            seen.add(path[-1])
        closed = len(path) > 2 and start in nxt.get(path[-1], [])
        paths.append((path, closed))
    loops = [(p, turn_of(p + [p[0]])) for p, closed in paths if closed]
    loops = [(p, t) for p, t in loops if abs(abs(t) - 2 * np.pi) < 0.5]
    if loops:
        loop, turn = min(loops, key=lambda lt: off_ring(lt[0]))      # the skin's, not hair's further out
        gaps = 0
    else:
        # No closed loop: join the open chains on the ring that run round the neck, in order of angle.
        chains = [(p, turn_of(p)) for p, closed in paths if not closed and len(p) > 1 and off_ring(p) < 0.005]
        direction = np.sign(sum(t for _, t in chains)) or 1.0
        chains = [(p, t) for p, t in chains if t * direction > 0.05]
        if sum(abs(t) for _, t in chains) < 1.8 * np.pi:
            raise SystemExit("no boundary loop goes round the neck at the band's far edge: the neck is not a clean tube there")
        chains.sort(key=lambda pt: (theta[pt[0][0]] * direction) % (2 * np.pi))
        loop = [v for p, _ in chains for v in p]
        turn = direction * 2 * np.pi
        gaps = len(chains)
        print(f"  the cut edge is in {gaps} pieces (a crack in the scan): bridged")
    faces_of = []
    for i in range(len(loop)):
        a, b = loop[i], loop[(i + 1) % len(loop)]
        faces_of.append(edge_face.get((a, b), edge_face.get((b, a))))
    for i in range(len(faces_of)):                            # across a crack: the face before it
        if faces_of[i] is None:
            faces_of[i] = faces_of[i - 1] if faces_of[i - 1] is not None else next(f for f in faces_of if f is not None)
    if turn < 0:                                              # walk with increasing angle
        loop = loop[::-1]
        faces_of = [faces_of[(len(loop) - 2 - i) % len(loop)] for i in range(len(loop))]
    m = len(loop)
    copy, any_copy = {}, {}
    for fi, f in enumerate(c.faces):
        for v in f:
            copy[(wv[v], face_island[fi])] = v
            any_copy[wv[v]] = v
    copy_of = lambda w, isl: copy.get((w, isl), any_copy[w])     # across a crack, any copy will do
    near_cut = np.abs(local[:, 1] - cut_h) < 0.03
    island_verts = {i: np.nonzero((island == i) & near_cut)[0] for i in np.unique(face_island[faces_of])}
    rr = ring - centre
    ring_theta = np.arctan2(rr[:, 0], rr[:, 2])
    tb = np.unwrap(theta[loop])
    s0 = int(np.argmin(np.abs(np.angle(np.exp(1j * (ring_theta - tb[0]))))))
    ts = tb[0] + np.angle(np.exp(1j * (ring_theta[s0] - tb[0]))) + 2 * np.pi * np.arange(n + 1) / n
    tb = np.r_[tb, tb[0] + 2 * np.pi]
    loc, normals, uv = list(local), list(c.normals), list(c.uv)
    joints, weights = list(c.joints), list(c.weights)
    neck_rot = seam_frame(c)[:3, :3]
    new_v = {}
    from_source = []

    def ring_vertex(j, fi):
        key = (j % n, face_island[fi])
        if key not in new_v:
            q = ring[j % n]
            mine = island_verts[face_island[fi]]
            d = np.linalg.norm(local[mine] - q, axis=1)
            near = mine[np.argsort(d)[:12]]
            p = local[near] - local[near].mean(0)
            a, *_ = np.linalg.lstsq(np.c_[p, np.ones(len(p))], c.uv[near], rcond=1e-3)
            extended = np.r_[q - local[near].mean(0), 1] @ a     # a linear map position -> UV, fitted nearby
            source = ring_uv[j % n]
            same_island = np.linalg.norm(source - extended) < 0.01
            loc.append(q)
            normals.append(neck_rot @ ring_n[j % n])
            uv.append(source if same_island else extended)
            from_source.append(same_island)
            joints.append(ring_j[j % n])
            weights.append(ring_w[j % n])
            new_v[key] = len(loc) - 1
        return new_v[key]

    new_faces = []
    i = j = 0
    while i < m or j < n:
        fi = faces_of[i % m]
        bi = copy_of(loop[i % m], face_island[fi])
        if j == n or (i < m and tb[i + 1] <= ts[j + 1]):
            bn = copy_of(loop[(i + 1) % m], face_island[fi])
            tri = [ring_vertex(s0 + j, fi), bi, bn]
            i += 1
        else:
            tri = [ring_vertex(s0 + j, fi), bi, ring_vertex(s0 + j + 1, fi)]
            j += 1
        if turn > 0:                                          # the face beyond runs b_i -> b_i+1: run it back
            tri = [tri[0], tri[2], tri[1]]
        new_faces.append(tri)
    loc = np.array(loc)
    n_old = len(c.verts)
    out = Character(c.names, c.parents, c.rest, from_neck(c, loc), np.array(normals), np.array(uv),
                    np.r_[c.faces, np.array(new_faces)], np.r_[c.face_part, np.full(len(new_faces), c.face_part[faces_of[0]])],
                    np.array(joints), np.array(weights), c.parts)
    print(f"  band joined to the source's cut edge with {len(new_faces)} triangles; {np.mean(from_source):.0%} of "
          f"its far points take the source's UVs, the rest their island's, extended")
    return out, loc, np.arange(len(loc)) >= n_old, np.r_[np.arange(n_old), -np.ones(len(loc) - n_old, int)]


LOCAL = re.compile(r"(^|/)(packs|mods)/local(/|$)|(^|/)games/[^/]+/packs/local(/|$)")


def is_local(folder):
    """A folder in a local pack (packs/local, mods/local, games/*/packs/local), which git ignores."""
    return bool(LOCAL.search(Path(folder).resolve().as_posix()))


def local_only_reason(source, bonemap):
    """Why SOURCE may only go into a local pack, or None."""
    if bonemap:
        from character import load_bonemap
        if reason := load_bonemap(bonemap).get("local_only"):
            return f"its rig is from {reason}, whose licence forbids redistributing it"
    names = " ".join(n.get("name", "") for n in Gltf(source).nodes)
    if "CC_Base_" in names:
        return "its bones are named CC_Base_*: it was made with Reallusion Character Creator, whose licence forbids redistributing it"
    return None


def piece(args, side, c=None, prov=None):
    """Recover one side of SOURCE (side +1: head, -1: body), fitted to the contract. c, prov: the
    source already loaded, and its provenance (tools/importers/mpfb.py)."""
    group = Path(args.group)
    out_group = Path(args.out or args.group)
    local_pack = is_local(out_group)
    if not local_pack and (reason := local_only_reason(args.source, args.bonemap)):
        raise SystemExit(f"{args.source}: {reason}. Convert it into a local pack instead, which is never "
                         f"committed: --out packs/local/groups/{group.name} (or ./run charactercreator)")
    k = Contract.load(group)
    c = c or load_source(args.source, args.bonemap)
    if args.bonemap and len({p.image for i, p in enumerate(c.parts) if p.image is not None and (c.face_part == i).any()}) > 1:
        import textures                                     # a piece has one texture
        c = textures.merge(textures.drop_clear(c))
    what = "head" if side > 0 else "body"
    print(f"Recovering the {what} of {args.source}")
    seam_h = float(k.heights[k.seam])
    rigged = args.bonemap is not None
    ref = load_group_skeleton(group)
    if rigged and args.scale:                       # a rig exported at the wrong size
        c.verts = c.verts * args.scale
        c.rest = c.rest.copy()
        c.rest[:, :3, 3] *= args.scale
        print(f"  scaled by {args.scale:g}: {np.ptp(c.verts[:, 1]):.2f} m tall")
    if rigged:
        moved_neck = place_neck(c, seam_h, k.eyes_to_seam)
        print(f"  seam {k.eyes_to_seam * 100:.1f} cm below the eyes; Neck bone moved {moved_neck * 100:+.1f} cm along "
              f"the neck to put it {seam_h * 100:.1f} cm above Neck, as in the contract")
        if side > 0 and (aside := centre_neck(c, k)):
            print(f"  Neck bone moved {aside * 100:.1f} cm across the neck: this rig has it elsewhere in the neck than the group's")
    else:
        print(f"  unrigged: {place_neck_unrigged(c, k, args.facing, args.scale, args.head_only, args.pitch)}")
        if side < 0 and args.head_only:
            raise SystemExit("a body cannot come from a head-only source")
    if side < 0:                        # every body takes the group's skeleton, in its rest pose
        if rigged:
            c, moved = rigmod.conform(c, ref, along=True)
            print(f"  put on the group's skeleton: joints moved up to {moved * 100:.1f} cm")
        else:
            print("  no rig: the group's reference body is fitted onto it for the skeleton and weights")
            c = rigmod.rig(c, ref, log=lambda s: print(s))
            rigged = True
    else:
        head_skeleton(c, ref)
    local = to_neck(c, c.verts)
    if side > 0:                                            # only the head and neck matter
        c, used = submesh(c, (local[c.faces][:, :, 1] > seam_h - 0.06).any(1) | hair_faces(c))
        local = local[used]

    # the band, measured on the source before it is cut
    surface = outer_faces(c)
    faces, face_part = c.faces[surface], c.face_part[surface]
    b = band(c, local, faces, k, side)
    n_k = b["n_k"]
    gap = np.linalg.norm(b["pos"][:n_k] - b["src"][:n_k], axis=-1)
    print(f"  the source's neck stands {np.median(gap) * 1000:.1f} mm (median), up to {gap.max() * 1000:.1f} mm, off "
          f"the contract's rings; taken up over the {BAND[side] * 100:.1f} cm band ({len(b['heights'])} rows, {COLUMNS} around)")
    strip = band_strip(c, local, faces, face_part, k, side)
    tri, u, v = b["hit"]
    top_uv = at_hits(c.uv, faces, tri, u, v)
    top_j, top_w = mix_weights(c.joints[faces[tri]], c.weights[faces[tri]], np.c_[1 - u - v, u, v].clip(0, 1))

    # the source beyond the band, zipped to its far row
    top_h = float(b["heights"][-1])
    c, local, above = cut(c, local, top_h)
    c, used = submesh(c, above | hair_faces(c) if side > 0 else ~above & ~hair_faces(c))
    local = local[used]
    c, local = drop_scraps(c, local, top_h)
    c, local, ring_mask, _ = zip_ring(c, local, top_h, k.centre, b["pos"][-1], b["normals"][-1], top_uv, top_j, top_w)
    zipper = ring_mask[c.faces].any(1)

    # the band's own mesh: rows x (COLUMNS + 1), the first column repeated at the end for the strip's wrap
    pos = np.concatenate([b["pos"], b["pos"][:, :1]], 1)
    nrm = np.concatenate([b["normals"], b["normals"][:, :1]], 1)
    rows, cols = pos.shape[:2]
    reach = np.abs(b["heights"] - seam_h) / BAND[side]
    band_uv = np.stack(np.broadcast_arrays(np.arange(cols)[None, :] / COLUMNS, reach[:, None]), -1).reshape(-1, 2)
    nb = len(c.names)
    dense = np.zeros((rows, cols, nb + 4))
    top = np.zeros((cols, nb + 4))
    tj, tw = np.r_[top_j, top_j[:1]], np.r_[top_w, top_w[:1]]
    for q in range(4):
        np.add.at(top, (np.arange(cols), tj[:, q]), tw[:, q])
    t = smoothstep(reach)[:, None, None]
    neck_only = np.zeros(nb + 4)
    neck_only[c.bone("Neck")] = 1
    dense = (1 - t) * neck_only + t * top[None]
    bj = np.argsort(-dense, -1)[..., :4]
    bw = np.take_along_axis(dense, bj, -1)
    bj, bw = np.where(bj < nb, bj, 0).reshape(-1, 4), (bw / bw.sum(-1, keepdims=True)).reshape(-1, 4)
    g = np.arange(rows * cols).reshape(rows, cols)
    quads = np.stack([g[:-1, :-1], g[:-1, 1:], g[1:, 1:], g[1:, :-1]], -1).reshape(-1, 4)
    bf = np.r_[quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]]
    flat = unlift(pos.reshape(-1, 3))
    fn = np.cross(flat[bf[:, 1]] - flat[bf[:, 0]], flat[bf[:, 2]] - flat[bf[:, 0]])
    out = flat[bf].mean(1) - k.centre
    out[:, 1] = 0
    if np.median(np.sum(fn * out, 1)) < 0:                       # face outwards
        bf = bf[:, ::-1]
    neck_rot = seam_frame(c)[:3, :3]
    main = int(np.bincount(c.face_part, weights=np.array([p.image is not None for p in c.parts])[c.face_part]).argmax())
    n0 = len(c.verts)
    c = Character(c.names, c.parents, c.rest, np.r_[c.verts, from_neck(c, pos.reshape(-1, 3))],
                  np.r_[c.normals, nrm.reshape(-1, 3) @ neck_rot.T], np.r_[c.uv, band_uv],
                  np.r_[c.faces, bf + n0], np.r_[c.face_part, np.full(len(bf), main)],
                  np.r_[c.joints, bj], np.r_[c.weights, bw], c.parts)
    local = np.r_[local, pos.reshape(-1, 3)]
    band_v = np.arange(n0, len(c.verts))
    seam_mask = np.zeros(len(c.verts), bool)
    seam_mask[band_v[:cols]] = True
    report_seam(local, seam_mask, k)

    if not rigged:      # an unrigged head turns on Head above the neck
        far, near = c.bone("Head"), c.bone("Neck")
        t = 1 - smoothstep((local[:, 1] - seam_h - 0.02) / 0.04)
        c.joints = np.tile([near, far, 0, 0], (len(local), 1))
        c.weights = np.c_[t, 1 - t, np.zeros((len(local), 2))]
    c.joints[seam_mask] = [c.bone("Neck"), 0, 0, 0]
    c.weights[seam_mask] = [1.0, 0, 0, 0]
    subtree = c.subtree(c.bone("Neck"))
    if side > 0:
        reassign(c, subtree, c.bone("Neck"))
        bones = subtree
    else:
        reassign(c, [bi for bi in range(len(c.names)) if bi not in subtree or bi == c.bone("Neck")], c.bone("Neck"))
        bones = None
    folder, tex_folder = ("heads", "faces") if side > 0 else ("bodies", "skins")
    source_faces = np.r_[~zipper, np.zeros(len(bf), bool)]
    files = crop_textures(c, out_group / tex_folder, args.name, args.size, source_faces,
                          strips=[(strip, band_v, band_uv, BAND[side])])
    strip_v = c.uv[band_v][[0, -1], 1]                           # the strip's rows in the texture: seam, far edge
    prov = prov or provenance(args.source, local_pack)
    for f in files:
        write_provenance(out_group / tex_folder, prov, f"cropped from the source texture to the {what}'s UVs, "
                         f"with a strip for the neck band sampled from it", f)
    out = out_group / folder / args.name / "mesh.glb"
    write_glb(out, c, bones=bones, name=what,      # the engine finds the seam with these
              extras={"seam_tilt": SEAM_TILT, "seam_height": round(seam_h, 6),
                      "jaw_lift_side": JAW_LIFT_SIDE, "jaw_lift_back": JAW_LIFT_BACK,
                      "neck_strip": [round(float(v), 6) for v in strip_v]})
    write_provenance(out.parent, prov, f"the source's {what}, cut {BAND[side] * 100:.1f} cm from the group's neck seam; "
                     f"the neck in between rebuilt as a band from the neck contract's rings to the source's surface")
    print(f"  wrote {out_group}/{folder}/{args.name}/mesh.glb ({len(c.verts)} vertices) and {tex_folder}/{', '.join(files)}")
    import sliders                                          # the group's sliders and any end bones it gained
    sliders.refresh_piece(out, side, group, ref)
    return check_piece(out, k, side)


def report_seam(local, seam_mask, k):
    pos = local[seam_mask]
    ring = k.ring(k.seam)
    d = np.linalg.norm(pos[:, None] - ring[None], axis=-1)
    print(f"  seam: {len(pos)} vertices on {len(np.unique(d.argmin(1)))} of {COLUMNS} seam points, "
          f"furthest {d.min(1).max() * 1e6:.2f} um off")


def crop_textures(c, folder, name, size, source_faces, strips=()):
    """Crop the source's textures to the piece's UVs and move the UVs to match. Texels outside the
    source's own UV islands (atlas background, often black) are filled from the nearest island
    texels, so the zipper's triangles and mip-maps never pick up the background.

    Below the crop come blocks of their own: each strip (RGB rows, its vertices, their UVs in
    the strip, its length along the neck in metres), stretched to the crop's width; then a tile
    for each flat-coloured part (shorts). Normal maps are flat there."""
    textured = np.array([p.image is not None for p in c.parts])
    if not textured.any():
        return []
    part = c.parts[int(np.bincount(c.face_part, weights=textured[c.face_part]).argmax())]
    flat = [i for i, p in enumerate(c.parts) if p.image is None and p.color is not None
            and (c.face_part == i).any()]
    own = np.zeros(len(c.verts), bool)                        # vertices placed in a block, not the crop
    for i in flat:
        own[np.unique(c.faces[c.face_part == i])] = True
    for _, verts, _, _ in strips:
        own[verts] = True
    source_faces = source_faces & ~np.isin(c.face_part, flat) & ~own[c.faces].all(1)
    img = Image.open(part.image)
    W, H = img.size
    used = c.uv[~own] if (~own).any() else c.uv
    lo, hi = used.min(0).clip(0, 1), used.max(0).clip(0, 1)
    pad = 8
    box = (max(int(lo[0] * W) - pad, 0), max(int(lo[1] * H) - pad, 0),
           min(int(np.ceil(hi[0] * W)) + pad, W), min(int(np.ceil(hi[1] * H)) + pad, H))
    bw, bh = box[2] - box[0], box[3] - box[1]
    scale = min(1.0, size / max(bw, bh))
    out_size = (max(int(round(bw * scale)), 1), max(int(round(bh * scale)), 1))
    w0, h0 = out_size
    c.uv = (c.uv * [W, H] - [box[0], box[1]]) / [bw, bh]
    mask = Image.new("L", out_size, 0)
    draw = ImageDraw.Draw(mask)
    for tri in c.uv[c.faces[source_faces]] * out_size:
        draw.polygon([tuple(p) for p in tri], fill=255)
    inside = np.asarray(mask) > 0
    inside = binary_dilation(inside, iterations=1)            # texels the triangles only partly cover

    # the blocks below the crop: (colour rows, placement of their vertices)
    edge = 32                                                 # rows repeated round each strip: mip-maps reach this far
    blocks, y = [], h0
    for rgb, verts, luv, length in strips:
        rows = max(8, int(round(w0 * length / 0.38)))         # about square texels round a 38 cm neck
        im = Image.fromarray((rgb.clip(0, 1) * 255 + 0.5).astype(np.uint8)).resize((w0, rows), Image.LANCZOS)
        a = np.pad(np.asarray(im, np.float32) / 255, ((edge, edge), (0, 0), (0, 0)), mode="edge")
        blocks.append((a, verts, luv, y + edge, rows))
        y += rows + 2 * edge
    tile = 16
    if flat:
        a = np.empty((tile, w0, 3), np.float32)
        a[:] = 0.5
        for j, i in enumerate(flat):
            a[:, j * tile:(j + 1) * tile] = linear_to_srgb(c.parts[i].color)   # glTF factors are linear
        blocks.append((a, None, None, y, tile))
        y += tile
    total = y
    c.uv[:, 1] *= h0 / total
    for _, verts, luv, y0, rows in blocks:
        if verts is not None:
            c.uv[verts] = np.c_[luv[:, 0], (y0 + luv[:, 1] * rows) / total]
    for j, i in enumerate(flat):
        c.uv[np.unique(c.faces[c.face_part == i])] = [(j + 0.5) * tile / w0, (total - tile / 2) / total]

    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for src, suffix in ((part.image, ""), (part.normal_image, ".normal")):
        if src is None:
            (folder / f"{name}{suffix}.png").unlink(missing_ok=True)      # none from this source: drop an old one
            continue
        im = Image.open(src)
        cutout = part.alpha and not suffix and im.mode == "RGBA"         # hair, eyebrows: holes in the mesh
        im = im.convert("RGBA" if cutout else "RGB").crop(box).resize(out_size, Image.LANCZOS)
        a = [fill(np.asarray(im, np.float32) / 255, inside)]
        for block, *_ in blocks:
            block = np.broadcast_to(np.float32([0.5, 0.5, 1.0]), block.shape) if suffix else block
            a.append(np.concatenate([block, np.ones_like(block[..., :1])], -1) if cutout else block)
        a = np.concatenate(a)
        Image.fromarray((a.clip(0, 1) * 255 + 0.5).astype(np.uint8)).save(folder / f"{name}{suffix}.png")
        files.append(f"{name}{suffix}.png")
    return files


def fill(img, filled):
    """Fill every empty texel from the nearest filled ones (push-pull over a pyramid)."""
    if filled.all() or not filled.any():
        return img
    h, w = filled.shape
    m = filled.astype(np.float32)[..., None]
    ph, pw = h + h % 2, w + w % 2
    acc = np.zeros((ph, pw, img.shape[2]), np.float32)
    cnt = np.zeros((ph, pw, 1), np.float32)
    acc[:h, :w], cnt[:h, :w] = img * m, m
    acc = acc.reshape(ph // 2, 2, pw // 2, 2, -1).sum((1, 3))
    cnt = cnt.reshape(ph // 2, 2, pw // 2, 2, 1).sum((1, 3))
    small = np.where(cnt > 0, acc / np.maximum(cnt, 1e-9), 0)
    if min(small.shape[:2]) > 1:
        small = fill(small, cnt[..., 0] > 0)
    up = np.repeat(np.repeat(small, 2, 0), 2, 1)[:h, :w]
    return np.where(filled[..., None], img, up)


# ---- checks ------------------------------------------------------------------------------------

def check_piece(path, k, side):
    """Seam points exact, the surface on the rings, no crease at the seam, no flipped triangles."""
    c = load_character(path, "standard")
    local = to_neck(c, c.verts)
    what = "head" if side > 0 else "body"
    seam_h = k.heights[k.seam]
    seam = np.abs(local[:, 1] - seam_h) < 1e-5
    problems = []
    d = np.linalg.norm(local[seam][:, None] - k.ring(k.seam)[None], axis=-1)
    covered = np.unique(d.argmin(1))
    if d.min(1).max() > 1e-5 or len(covered) != COLUMNS:
        problems.append(f"seam: {len(covered)} of {COLUMNS} points, furthest {d.min(1).max() * 1000:.3f} mm off")
    # every seam point is a boundary vertex, and the boundary there forms one loop of COLUMNS edges
    wv, wpos = weld(local)
    wf = wv[c.faces]
    e = np.sort(np.concatenate([wf[:, [0, 1]], wf[:, [1, 2]], wf[:, [2, 0]]]), 1)
    uniq, count = np.unique(e, axis=0, return_counts=True)
    wseam = np.abs(wpos[:, 1] - seam_h) < 1e-5
    loop = uniq[(count == 1) & wseam[uniq].all(1)]
    if len(loop) != COLUMNS:
        problems.append(f"seam edge: {len(loop)} boundary edges along the seam, want {COLUMNS}")
    directed = np.concatenate([wf[:, [0, 1]], wf[:, [1, 2]], wf[:, [2, 0]]])
    du, dc = np.unique(directed, axis=0, return_counts=True)
    turned = du[dc > 1]
    wseam_all = np.abs(wpos[:, 1] - seam_h) < 1e-5
    turned = turned[wseam_all[turned].any(1)]                    # only the triangles this tool made
    if len(turned):
        problems.append(f"winding: {len(turned)} edges near the seam shared by triangles facing opposite ways")
    rings = range(k.seam, len(k.heights)) if side > 0 else range(k.seam, -1, -1)
    rings = list(rings)[1:]
    faces = c.faces[~eye_faces(c)]
    got = measure(local, faces, k.heights[rings], k.centre)
    radius = lambda p: np.linalg.norm((p - k.centre)[..., [0, 2]], axis=-1)
    hidden = radius(got) - radius(k.points[rings]) > COVERED          # hair or a collar over the neck
    full = np.where(hidden, 0.0, np.linalg.norm(got - k.points[rings], axis=-1))
    err = full[~hidden]
    if hidden.mean() > 0.25:
        problems.append(f"rings: {hidden.mean():.0%} of the ring points are covered (hair or a collar), more than 25%")
    if np.median(err) > LIMIT_RING_MEDIAN or err.max() > LIMIT_RING_MAX:
        r, a = np.unravel_index(full.argmax(), full.shape)
        problems.append(f"rings: median {np.median(err) * 1000:.2f} mm, max {err.max() * 1000:.2f} mm "
                        f"(limits {LIMIT_RING_MEDIAN * 1000}, {LIMIT_RING_MAX * 1000}); worst "
                        f"{abs(rings[r] - k.seam) * SPACING * 100:.1f} cm from the seam, {360 * a / ANGLES:.0f} degrees "
                        f"round from the front towards the left")
    # crease: the shading normals of the first row of vertices next to the seam, against the
    # contract's normal at their angle
    up = unlift(wpos)                                            # real shape, for directions
    fn = np.cross(up[wf[:, 1]] - up[wf[:, 0]], up[wf[:, 2]] - up[wf[:, 0]])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True).clip(1e-15)
    row = np.zeros(len(local), bool)
    row[c.faces[seam[c.faces].any(1)].ravel()] = True
    row &= ~seam
    vn = c.normals[row] @ seam_frame(c)[:3, :3]
    rel = local[row] - k.centre
    fa = (np.arctan2(rel[:, 0], rel[:, 2]) % (2 * np.pi)) / (2 * np.pi) * ANGLES
    a0, t = np.floor(fa).astype(int) % ANGLES, (fa - np.floor(fa))[:, None]
    ref = k.normals[k.seam][a0] * (1 - t) + k.normals[k.seam][(a0 + 1) % ANGLES] * t
    ref /= np.linalg.norm(ref, axis=1, keepdims=True)
    crease = np.degrees(np.arccos(np.clip(np.sum(vn * ref, 1), -1, 1)))
    if np.median(crease) > LIMIT_CREASE:
        problems.append(f"crease at the seam: median {np.median(crease):.1f} degrees (limit {LIMIT_CREASE})")
    # flipped: faces on the rebuilt seam edge whose normal points into the neck
    band = wseam[wf].any(1)
    radial = wpos[wf].mean(1) - k.centre
    radial[:, 1] = 0
    inward = band & (np.sum(fn * radial, 1) < -0.5 * np.linalg.norm(radial, axis=1))
    print(f"  check {what}: seam {len(covered)}/{COLUMNS} points exact; rings median {np.median(err) * 1000:.2f} mm, "
          f"max {err.max() * 1000:.2f} mm ({hidden.sum()} covered by hair or a collar); crease median {np.median(crease):.1f}, 95% {np.quantile(crease, 0.95):.1f} degrees; "
          f"{inward.sum()} inward-facing triangles on the seam edge")
    if inward.sum() > LIMIT_FLIPPED:
        problems.append(f"{inward.sum()} inward-facing triangles near the seam")
    # sliders: no shape key moves the neck band, so the seam holds at any slider value (CH-11)
    near = side * (local[:, 1] - seam_h) < BAND[side] - 1e-4
    for key, dp, dn in load_morphs(path):
        if np.abs(dp[near]).max(initial=0) > 1e-7 or np.abs(dn[near]).max(initial=0) > 1e-6:
            problems.append(f"slider {key} moves the neck band by up to {np.linalg.norm(dp[near], axis=1).max() * 1000:.3f} mm")
    for p in problems:
        print(f"  FAIL {what}: {p}")
    return not problems


# ---- body contract (docs/formats/body_contract.md) --------------------------------------------

def reference_body(group):
    """The group's reference body: the one its garments are fitted to (they must agree), or, with no
    garments, its only body."""
    group = Path(group)
    named = set()
    for glb in sorted(group.glob("garments/*/mesh.glb")):
        g = Gltf(glb)
        named |= {n["extras"]["body"] for n in g.nodes if "body" in (n.get("extras") or {})}
    if len(named) > 1:
        raise SystemExit(f"{group}: garments are fitted to different bodies {sorted(named)}; the contract needs one")
    if named:
        return named.pop()
    bodies = sorted(p.parent.name for p in group.glob("bodies/*/mesh.glb"))
    if len(bodies) != 1:
        raise SystemExit(f"{group}: no garments name a body, and it has {len(bodies)} bodies: no reference body")
    return bodies[0]


def body_zones(c):
    """Each vertex's zone index (into BODY_ZONES), by its most weighted bone."""
    main = c.joints[np.arange(len(c.joints)), c.weights.argmax(1)]
    of_bone = np.array([next(z for z, (_, pats) in enumerate(BODY_ZONES) if any(p in n for p in pats))
                        for n in c.names])
    return of_bone[main]


def closest_on_triangles(p, a, b, c):
    """Closest points on triangles (a, b, c) to points p, all (n, 3); and their barycentrics (n, 3)."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = np.sum(ab * ap, 1), np.sum(ac * ap, 1)
    bp = p - b
    d3, d4 = np.sum(ab * bp, 1), np.sum(ac * bp, 1)
    cp = p - c
    d5, d6 = np.sum(ab * cp, 1), np.sum(ac * cp, 1)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    denom = (va + vb + vc)
    denom = np.where(np.abs(denom) < 1e-20, 1e-20, denom)
    v, w = vb / denom, vc / denom
    bary = np.stack([1 - v - w, v, w], 1)                        # inside the face
    def edge(mask, i, j, t):
        t = np.clip(np.nan_to_num(t), 0, 1)
        e = np.zeros((mask.sum(), 3))
        e[:, i], e[:, j] = 1 - t[mask], t[mask]
        bary[mask] = e
    with np.errstate(divide="ignore", invalid="ignore"):
        m = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
        edge(m, 0, 1, d1 / (d1 - d3))
        m = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
        edge(m, 0, 2, d2 / (d2 - d6))
        m = (va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0)
        edge(m, 1, 2, (d4 - d3) / ((d4 - d3) + (d5 - d6)))
    for i, m in enumerate([(d1 <= 0) & (d2 <= 0), (d3 >= 0) & (d4 <= d3), (d6 >= 0) & (d5 <= d6)]):
        bary[m] = np.eye(3)[i]
    return bary[:, :1] * a + bary[:, 1:2] * b + bary[:, 2:] * c, bary


def signed_distance(points, verts, normals, faces, near=8):
    """Each point's distance to the surface (verts, faces), positive outside it by the surface's
    shading normal; and the index of the nearest surface vertex."""
    from scipy.spatial import cKDTree
    tree = cKDTree(verts)
    _, nv = tree.query(points, near)
    incident = [[] for _ in range(len(verts))]
    for f, tri in enumerate(faces):
        for v in tri:
            incident[v].append(f)
    width = max(len(x) for x in incident)
    inc = np.full((len(verts), width), -1)
    for v, x in enumerate(incident):
        inc[v, :len(x)] = x
    cand = inc[nv].reshape(len(points), -1)                       # faces around the nearest vertices
    best = np.full(len(points), np.inf)
    sign = np.zeros(len(points))
    for col in range(cand.shape[1]):
        f = cand[:, col]
        ok = f >= 0
        tri = faces[f[ok]]
        q, bary = closest_on_triangles(points[ok], verts[tri[:, 0]], verts[tri[:, 1]], verts[tri[:, 2]])
        d = np.linalg.norm(points[ok] - q, axis=1)
        n = np.einsum("nk,nkd->nd", bary, normals[tri])
        s = np.sign(np.sum((points[ok] - q) * n, 1))
        idx = np.flatnonzero(ok)
        better = d < best[idx]
        best[idx[better]], sign[idx[better]] = d[better], s[better]
    return best * np.where(sign == 0, 1, sign), nv[:, 0]


def with_morphs(c, morphs, on):
    """Vertices and normals with the named shape keys fully on."""
    v, n = c.verts.copy(), c.normals.copy()
    for key, dp, dn in morphs:
        if key in on:
            v += dp
            n += dn
    return v, n / np.linalg.norm(n, axis=1, keepdims=True).clip(1e-12)


def girths(c, verts):
    """Chest, waist and hips like a tape measure: the convex perimeter of the trunk's cross-section,
    the largest within 6 cm of the breast bones, the smallest between hips and chest, the
    largest from 12 cm below the legs' joints to 5 cm above the hips."""
    from scipy.spatial import ConvexHull
    zone = body_zones(c)
    trunk = c.faces[np.isin(zone[c.faces], [i for i, (z, _) in enumerate(BODY_ZONES) if z in ("torso", "legs")]).all(1)]
    y = lambda b: c.pos(b)[1]

    def around(h):
        e = np.concatenate([trunk[:, [0, 1]], trunk[:, [1, 2]], trunk[:, [2, 0]]])
        a, b = verts[e[:, 0]], verts[e[:, 1]]
        cross = (a[:, 1] - h) * (b[:, 1] - h) < 0
        t = (h - a[cross, 1]) / (b[cross, 1] - a[cross, 1])
        pts = (a[cross] + t[:, None] * (b[cross] - a[cross]))[:, [0, 2]]
        return ConvexHull(pts).area if len(pts) >= 3 else 0.0

    def search(lo, hi, pick):
        levels = np.arange(lo, hi, BODY_STEP)
        g = np.array([around(h) for h in levels])
        i = pick(g)
        return float(g[i]), float(levels[i])
    legs = (y("LeftUpperLeg") + y("RightUpperLeg")) / 2
    breasts = (y("LeftBreast") + y("RightBreast")) / 2
    return {"chest": search(breasts - 0.06, breasts + 0.06, np.argmax),
            "waist": search(y("Hips"), y("Chest"), np.argmin),
            "hips": search(legs - 0.12, y("Hips") + 0.05, np.argmax)}


def size_band(group, name):
    """The girth band of this clothing size: from half-way to the next smaller size's reference body
    to half-way to the next larger one's. At the ends, as far beyond as half the step in."""
    group = Path(group)
    m = re.match(r"(.+_)([sml])$", group.name)
    if not m:
        return None
    ref = {}
    for s in "sml":
        g = group.parent / (m[1] + s)
        if g.exists():
            body = reference_body(g)
            c = load_character(g / "bodies" / body / "mesh.glb", "standard")
            ref[s] = {k: v[0] for k, v in girths(c, c.verts).items()}
    here = m[2]
    if here not in ref or len(ref) < 2:
        return None
    sizes = [s for s in "sml" if s in ref]
    i = sizes.index(here)
    band = {}
    for k in ref[here]:
        lo = (ref[sizes[i - 1]][k] + ref[here][k]) / 2 if i > 0 else None
        hi = (ref[sizes[i + 1]][k] + ref[here][k]) / 2 if i + 1 < len(sizes) else None
        lo = lo if lo is not None else ref[here][k] - (hi - ref[here][k])
        hi = hi if hi is not None else ref[here][k] + (ref[here][k] - lo)
        band[k] = (min(lo, hi), max(lo, hi))
    return band


def check_body(path, group, k):
    """The body against the group's reference body: skeleton, sliders, weights, shape, girths."""
    problems = []
    group = Path(group)
    ref_name = reference_body(group)
    c = load_character(path, "standard")
    skel = load_group_skeleton(group)
    missing = [b for b in skel.names if c.bone(b) is None]
    if missing:
        problems.append(f"skeleton: lacks the group's bones {missing}")
    off = {b: float(np.linalg.norm(c.pos(b) - skel.pos(b))) for b in skel.names if c.bone(b) is not None}
    worst = max(off, key=off.get)
    if off[worst] > BODY_JOINTS:
        problems.append(f"skeleton: {worst} sits {off[worst] * 100:.1f} cm from the group's (limit {BODY_JOINTS * 100:.0f})")
    print(f"  body contract, reference body {ref_name}: bones furthest {off[worst] * 1000:.1f} mm off ({worst})")
    band = size_band(group, path.parent.name)
    g = girths(c, c.verts)
    print("  girths: " + ", ".join(f"{n} {v * 100:.1f} cm at {h:.2f} m" + (f" (size {band[n][0] * 100:.1f} to {band[n][1] * 100:.1f})" if band else "")
                                   for n, (v, h) in g.items()))
    if band:
        for n, (v, _) in g.items():
            if not band[n][0] <= v <= band[n][1]:
                problems.append(f"girth: {n} {v * 100:.1f} cm, outside this size's {band[n][0] * 100:.1f} to {band[n][1] * 100:.1f}")
    else:
        print("  girths: no other clothing size of this group to set a band; not checked")
    ref_path = group / "bodies" / ref_name / "mesh.glb"
    if path.resolve() == ref_path.resolve():
        print("  this is the reference body: shape and sliders not compared")
    else:
        r = load_character(ref_path, "standard")
        rm, cm = load_morphs(ref_path), load_morphs(path)
        keys = [key for key, _, _ in rm]
        lacking = sorted(set(keys) - {key for key, _, _ in cm})
        if lacking:
            problems.append(f"sliders: lacks the reference body's shape keys {lacking}")
        # weights: the main bone at each point agrees with the reference's at the nearest point
        _, nearest = signed_distance(c.verts, r.verts, r.normals, r.faces)
        r_main = r.joints[np.arange(len(r.joints)), r.weights.argmax(1)]
        c_main = c.joints[np.arange(len(c.joints)), c.weights.argmax(1)]
        clear = r.weights.max(1)[nearest] >= BODY_WEIGHTS_CLEAR
        same = np.array([r.names[a] == c.names[b] for a, b in zip(r_main[nearest], c_main)])[clear]
        print(f"  weights: main bone agrees with the reference at {same.mean():.1%} of {clear.sum()} points")
        if same.mean() < BODY_WEIGHTS:
            problems.append(f"weights: main bone agrees at {same.mean():.1%} of points (limit {BODY_WEIGHTS:.0%})")
        # shape, at rest and at the sliders' ends: each alone, then all at 1 and all at -1
        plus = [key for key in keys if not key.endswith("_minus")]
        states = [("rest", set())] + [(key, {key}) for key in keys if key not in lacking]
        states += [("all at 1", set(plus) - set(lacking)), ("all at -1", set(keys) - set(plus) - set(lacking))]
        seam_h = k.heights[k.seam]
        c_zone, r_zone = body_zones(c), body_zones(r)
        c_free = to_neck(c, c.verts)[:, 1] < seam_h - BAND[-1]          # the neck band is the neck contract's
        r_free = to_neck(r, r.verts)[:, 1] < seam_h - BAND[-1]
        worst = {}
        for label, on in states:
            cv, cn = with_morphs(c, cm, on)
            rv, rn = with_morphs(r, rm, on)
            out_c, _ = signed_distance(cv, rv, rn, r.faces)              # >0: the body is outside the reference
            out_r, _ = signed_distance(rv, cv, cn, c.faces)              # >0: the reference is outside the body
            for z, (zone, _) in enumerate(BODY_ZONES):
                a = out_c[(c_zone == z) & c_free]
                b = out_r[(r_zone == z) & r_free]
                if not len(a):
                    continue
                outside = np.quantile(a, BODY_QUANTILE)
                inside = max(np.quantile(-a, BODY_QUANTILE), np.quantile(b, BODY_QUANTILE) if len(b) else 0)
                w = worst.setdefault(zone, [0, "", 0, "", 0, 0])
                if outside > w[0]:
                    w[0], w[1] = outside, label
                if inside > w[2]:
                    w[2], w[3] = inside, label
                w[4], w[5] = max(w[4], a.max()), max(w[5], max(-a.min(), b.max() if len(b) else 0))
        for zone, (o, ol, i, il, omax, imax) in worst.items():
            lo, li = BODY_LIMITS[zone]
            print(f"  shape {zone}: outside {o * 1000:.1f} mm ({ol}), inside {i * 1000:.1f} mm ({il}); "
                  f"furthest {omax * 1000:.1f} out, {imax * 1000:.1f} in")
            if o > lo:
                problems.append(f"shape: {zone} {o * 1000:.1f} mm outside the reference body at {ol} (limit {lo * 1000:.0f})")
            if i > li:
                problems.append(f"shape: {zone} {i * 1000:.1f} mm inside the reference body at {il} (limit {li * 1000:.0f})")
    for p in problems:
        print(f"  FAIL body contract: {p}")
    return not problems


def cmd_check(args):
    group = Path(args.group)
    k = Contract.load(group)
    errors = packcheck.check()
    for e in errors:
        print("FAIL " + e)
    ok = not errors
    found = False
    for folder, side in (("heads", 1), ("bodies", -1)):
        path = Path(args.out or group) / folder / args.name / "mesh.glb"
        if path.exists():
            found = True
            ok &= check_piece(path, k, side)
            if side < 0:
                ok &= check_body(path, group, k)
    if not found:
        print(f"FAIL no heads/{args.name} or bodies/{args.name} in {args.out or group}")
        ok = False
    print("passed" if ok else "FAILED")
    raise SystemExit(0 if ok else 1)


# ---- provenance --------------------------------------------------------------------------------

def provenance(source, local=False):
    """The source's licence.txt as provenance. Only CC0, CC-BY and CC-BY-SA go into a committed pack;
    a local pack (never committed) takes anything, marked as local only."""
    lic = Path(source).parent / "license.txt"
    if not lic.exists():
        if not local:
            raise SystemExit(f"no license.txt next to {source}")
        return {"source": str(source), "licence": "unknown", "local_only": True,
                "fetched": datetime.date.today().isoformat()}
    text = lic.read_text()
    field = lambda key: (re.search(rf"\*\s*{key}:\s*(.+)", text) or [None, ""])[1].strip()
    licence = re.sub(r"\s*\(.*\)$", "", field("license type"))
    if licence not in ("CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0") and not local:
        raise SystemExit(f"{source}: licence '{licence}' cannot go in a committed pack; "
                         f"convert it into a local pack with --out packs/local/groups/<group>")
    credit = re.search(r"This work is based on (.+)", text)
    return {"source": field("source"), "title": field("title"),
            "author": re.sub(r"\s*\(.*\)$", "", field("author")),
            "author_url": (re.search(r"\((https?://[^)]+)\)", field("author")) or [None, None])[1],
            "licence": licence,
            "licence_url": (re.search(r"\((https?://[^)]+)\)", field("license type")) or [None, None])[1],
            "attribution": ("This work is based on " + credit[1].strip()) if credit else f"{field('title')} by {field('author')}",
            "fetched": datetime.date.today().isoformat(),
            **({"local_only": True} if local else {})}


def write_provenance(folder, prov, changes, filename=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    entry = dict(prov, changes=changes)
    path = folder / "provenance.yaml"
    if filename:
        data = yaml.safe_load(path.read_text()) if path.exists() else {}
        data = data or {}
        data[filename] = entry
    else:
        data = entry
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_con = sub.add_parser("contract", help="measure the neck contract from a source")
    p_con.add_argument("source")
    p_con.add_argument("--bonemap", required=True)
    p_con.add_argument("--eyes-to-seam", type=float, default=EYES_TO_SEAM,
                       help="metres from the eye line down to the seam; pick the middle of the bare neck")
    p_con.add_argument("--jaw-lift-side", type=float, help=f"metres the seam rises from under the chin to under the ears (default {JAW_LIFT_SIDE})")
    p_con.add_argument("--jaw-lift-back", type=float, help=f"metres it rises from under the chin to the back of the neck (default {JAW_LIFT_BACK})")
    pieces = []
    for name in ("head", "body"):
        p = sub.add_parser(name, help=f"recover a source's {name}, fitted to the contract")
        p.add_argument("source")
        p.add_argument("--bonemap", help="the rig's bone map; leave out for an unrigged head (the neck is found from the shape)")
        p.add_argument("--facing", type=float, default=0.0, help="unrigged only: degrees the person faces, turned from +Z")
        p.add_argument("--scale", type=float, help="scale the source by this: for an unrigged one instead of by its head size, for a rigged one exported at the wrong size")
        p.add_argument("--head-only", action="store_true", help="unrigged only: the source is a head (and neck), not a whole person")
        p.add_argument("--pitch", type=float, default=0.0, help="unrigged only: degrees the head is bowed (+) or raised (-) in the source, against looking straight ahead")
        p.add_argument("--name", required=True)
        p.add_argument("--size", type=int, default=4096 if name == "head" else TEX, help="largest texture side, pixels")
        p.add_argument("--out", help="group folder to write to, if not GROUP: a pack that extends it, such as packs/local/groups/female_medium_humanoid_m")
        pieces.append(p)
    p_chk = sub.add_parser("check", help="check heads/NAME and bodies/NAME against the contract")
    p_chk.add_argument("name")
    p_chk.add_argument("--out", help="the group folder the piece is in, if not GROUP")
    p_con.add_argument("--group", required=True, help="the group folder; its neck and skeleton are replaced")
    for p in [p_chk, *pieces]:
        p.add_argument("--group", default=str(GROUP))
    args = ap.parse_args(argv)
    use_group(args.group)
    if args.cmd == "contract":
        cmd_contract(args)
    elif args.cmd == "check":
        cmd_check(args)
    else:
        ok = piece(args, 1 if args.cmd == "head" else -1)
        raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
