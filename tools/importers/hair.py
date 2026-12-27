"""Hair from MakeHuman's community (.mhclo) on the heads of one or more groups (docs/formats/hair.md).

  ./run hair SOURCE.mhclo GROUP... --name ponytail --length 4 --hair-texture straight [--label "Ponytail"]
                                   [--look two_tone_ponytail]
  ./run hair neutral PICTURE.png OUT.png
  ./run hair fibre <group>/hair/<name> ...      strands, ragged ends and a roughness map (hair_fibre.py)
  ./run hair keys HEAD <group>/hair/<name> ...  the sliders' shape keys, from the group's head HEAD

SOURCE is a hair downloaded with ./run makehuman get, with its other files and credits.yaml next to it.
GROUP is a group's folder, such as packs/core/groups/female_medium_humanoid_m; give several (a shell
pattern will do) to fit the hair to each group's own head. The hair hangs on the base mesh of the
group's body that has makehuman.glb (tools/importers/mhclo.py), so it fits the heads made with MPFB
from that body's export. Written, for each group:

  <group>/hair/<name>/mesh.glb               the hair on the group's skeleton
                     /textures/neutral.png   RGBA, grey: what the NPC's hair_colour multiplies; the
                                             see-through parts of the hair cards are cut out; with
                                             fibre drawn in (tools/importers/hair_fibre.py)
                              /neutral.roughness.png  the shine, broken up strand by strand
                              /neutral.normal.png     the strands raised
                     /hair.yaml              label, length and hair_texture
                     /provenance.yaml

The picture is made neutral (neutral()): grey, its middle #CCCCCC, so that every hair shows a colour of
the palette (<pack>/hair_colours/) alike. --look also keeps the picture as it came, a look worn without
a colour, for hair whose colours one tint cannot give. `./run hair neutral` makes any picture neutral.

What the hair is weighted to: the head, and where it hangs below it, chains of its own that swing
(tools/importers/hair_swing.py).

SOURCE may instead be a whole person from Sketchfab (.glb, unrigged) whose hair is meshes of its own,
named by --parts (a pattern of their node names), with --head naming the group's head to fit it to:

  ./run hair downloaded/for-face-work/angelica/model.glb GROUP --parts Hair_Hair_0 --head young_human ...

The person's face is found and laid on the head's as tools/importers/dehair.py lays it (eyes, nose,
mouth), the hair moved with it, kept off the skull, weighted to the head and below it to chains of its
own that swing.

SOURCE may instead be a rigged hair from Sketchfab (.glb) that has a bone named Head and chains of
bones under it, with --head naming the group's head to fit it to:

  ./run hair downloaded/hair/pigtails.glb GROUP... --name pigtails --head young_human

Its cap, the part weighted to the head alone, is scaled and moved onto the skull of that head; its
chains keep their own weights and are renamed Hair_<where>_a, _b, ...; chains in front of the face
are put on the head, since nothing stops them swinging into it; braids in front of the shoulders swing.
Where the artist named the bones that swing (..._physics_...), only runs with such bones are chains.
Hairs made on one head (the same bones) can be placed as one of them is, with --fit-like: for a bun or
ponytail, whose cap is a poor guide. Its pictures become one.
"""

import argparse
import datetime
import re
import string
import sys
from pathlib import Path

import numpy as np
import yaml
from PIL import Image
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).parent))
import human_group as hg  # noqa: E402
import mhclo  # noqa: E402
import packcheck  # noqa: E402
import hair_swing  # noqa: E402
import hair_fibre  # noqa: E402
import rig as rigmod  # noqa: E402
from character import Character, Part, load_character, load_cooked, load_extras, load_morphs, write_glb  # noqa: E402
from gltfio import Gltf  # noqa: E402
from garment import LICENCES, TEX  # noqa: E402

from packcheck import HAIR_FILES, HAIR_TEXTURES, LENGTHS  # noqa: E402


def body_with_form(group):
    found = sorted(p.parent for p in (Path(group) / "bodies").glob(f"*/{mhclo.FORM}"))
    if not found:
        raise SystemExit(f"{group}: no body has {mhclo.FORM}, so MakeHuman hair cannot be hung on it")
    return found[0]


def colour_of(material):
    """diffuseColor of an .mhmat, as 0-255 RGB."""
    for line in open(material, encoding="utf-8", errors="replace"):
        t = line.split()
        if len(t) == 4 and t[0].lower() == "diffusecolor":
            return np.clip(np.array([float(x) for x in t[1:]]) * 255, 0, 255)
    return np.array([90.0, 60.0, 40.0])


def texture(clothes, folder):
    """The hair's RGBA picture: the .mhmat's diffuse texture, or for hair that gives only a colour and a
    grey alpha map (made for Blender's Cycles), that colour, see-through where the map is dark."""
    diffuse, _ = mhclo.read_material(clothes["material"]) if clothes.get("material") else (None, None)
    if diffuse is not None:
        im = Image.open(diffuse)
        return im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
    grey = [f for f in sorted(folder.iterdir()) if f.suffix.lower() == ".png" and "alpha" in f.name.lower()]
    if not grey or not clothes.get("material"):
        raise SystemExit(f"{folder}: no texture, and no alpha map with a colour, to make the hair's picture from")
    im = Image.open(grey[0])
    if im.mode == "RGBA" and im.getchannel("A").getextrema()[0] < 255:
        return im                                  # the texture the .mhmat names by another name: see-through already
    a = np.asarray(im.convert("L"))
    rgb = np.broadcast_to(colour_of(clothes["material"]), (*a.shape, 3))
    return Image.fromarray(np.dstack([rgb, a]).astype(np.uint8), "RGBA")


# The neutral picture's brightness (sRGB) by rank among the hair's opaque pixels: the darkest, the 5th
# percentile, the middle, the 95th and the brightest. The same on every hair, so a colour looks alike on all.
RANKS = (0.0, 0.05, 0.5, 0.95, 1.0)
GREYS = (0.30, 0.45, 0.80, 1.0, 1.0)
MIDDLE = "cccccc"                                  # GREYS at the middle, for docs and READMEs


def neutral(im):
    """IM in grey, the see-through kept: each pixel's brightness goes by its rank among the opaque pixels'
    (RANKS to GREYS), so strands keep their order of dark and light, and every hair has the same middle
    and spread. A picture of one flat colour becomes the middle grey."""
    im = im.convert("RGBA")
    a = np.asarray(im, float) / 255
    grey = a[..., :3] @ [0.2126, 0.7152, 0.0722]
    seen = np.sort(grey[a[..., 3] > 0.5]) if (a[..., 3] > 0.5).any() else np.sort(grey.ravel())
    rank = (np.searchsorted(seen, grey, "left") + np.searchsorted(seen, grey, "right")) / (2 * len(seen))
    out = np.round(np.interp(rank, RANKS, GREYS) * 255).astype(np.uint8)
    return Image.fromarray(np.dstack([out, out, out, np.asarray(im.getchannel("A"))]), "RGBA")


def save_picture(im, out):
    if max(im.size) > TEX:
        im = im.resize([max(1, round(s * TEX / max(im.size))) for s in im.size], Image.LANCZOS)
    if im.mode == "RGBA" and im.getchannel("A").getextrema()[0] == 255:
        im = im.convert("RGB")
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, optimize=True)


def fit(source, group):
    """The hair on the group's skeleton, from the base mesh of the group's body."""
    body = body_with_form(group)
    c, clothes, _ = mhclo.dress(source, body)
    c = rigmod.conform(c, hg.load_group_skeleton(group))[0]
    head = c.bone("Head")
    # the face's bones (jaw, eyes, brows) would make hair move with expressions: the head carries it
    face = set(c.subtree(head)) - {head}
    hg.reassign(c, sorted(set(range(len(c.names))) - face), head)
    # nor shoulders and arms: lifting one arm would drag the hair on that side; the neck carries it
    arms = {b for s in ("LeftShoulder", "RightShoulder") if c.bone(s) is not None for b in c.subtree(c.bone(s))}
    hg.reassign(c, sorted(set(range(len(c.names))) - arms), c.bone("Neck"))
    return c, clothes, body


SKULL = 0.05        # metres above the head's joint: the skull, above the ears, that a rigged hair's cap fits
GAP = 0.003         # metres between the skin and the hair nearest it
FRONT = 60.0        # degrees from the face: a chain this near the front, above the base of the skull, stays on the head
DIRECTIONS = 2000   # ways out from the skull's middle that the hair is kept off it in
SMOOTH = 10.0       # degrees: how far round the head one way's push reaches
ROUNDS = 4          # passes of off_skull
NECK_BAND = 0.03    # metres up from the head's lowest point: its neck band, under the body's neck, kept off for nothing
KEYS_NEAR = 4       # points of the head each hair point takes a slider's movement from
TINY = 1e-4         # metres: a slider moving the hair less than this is left off it
PAD = 2             # pixels kept round what the UVs use, when pictures are cropped


def glb_credits(source):
    """Title, source, author and licence of a Sketchfab download, from the file's asset.extras."""
    x = Gltf(source).json.get("asset", {}).get("extras") or {}
    if not x.get("license") or not x.get("author"):
        raise SystemExit(f"{source}: the file names no author or licence (asset.extras), so it cannot be credited")
    plain = lambda s: re.sub(r"\s*\(.*\)$", "", s).strip()
    return {"title": x.get("title", source.stem), "source": x.get("source", ""),
            "author": plain(x["author"]), "licence": plain(x["license"])}


def extent(v):
    """(centre x, top, centre z), and (width, depth) of the points V."""
    lo, hi = v.min(0), v.max(0)
    return np.array([(lo[0] + hi[0]) / 2, hi[1], (lo[2] + hi[2]) / 2]), np.array([hi[0] - lo[0], hi[2] - lo[2]])


def head_of(src, source):
    """The bone the hair's head is: one named head, or else the only bone under the root."""
    for i, n in enumerate(src.names):
        if n.lower() == "head":
            return i
    roots = np.flatnonzero(src.parents < 0)
    kids = np.flatnonzero(src.parents == roots[0]) if len(roots) == 1 else []
    if len(kids) != 1:
        raise SystemExit(f"{source}: no bone named head, and no single bone under the root to take for it")
    return int(kids[0])


def chains_of(src, head):
    """[(bones from the top down)] under HEAD: runs of bones each with one child, two or more long, that
    start under the head or under a bone with several children (such as a hairAll that holds them)."""
    below = set(src.subtree(head)) - {head}
    kids = {b: np.flatnonzero(src.parents == b) for b in below | {head}}
    out = []
    for first in sorted(below):
        p = src.parents[first]
        if p != head and len(kids[p]) == 1:
            continue                                  # inside a run, not its start
        chain = [int(first)]
        while len(kids[chain[-1]]) == 1:
            chain.append(int(kids[chain[-1]][0]))
        if len(chain) >= 2:
            out.append(chain)
    # where the artist named the bones that swing (hair01_physics_15_20_25), only those are chains: the
    # rest, such as headUpper and foreHead with their end bones, mark the head they made the hair on
    marked = [ch for ch in out if any("physics" in src.names[b].lower() for b in ch)]
    return marked if any("physics" in n.lower() for n in src.names) else out


def cap_fit(source, group, head_name):
    """How to move SOURCE's points onto the skull of the group's head: a function of points, and the
    point it scales about (the cap's top, in the middle). The cap is what the hair's bones outside its
    chains carry alone."""
    src = load_character(source, "standard")
    head = head_of(src, source)
    chained = {b for ch in chains_of(src, head) for b in ch}
    dense = rigmod.dense_weights(src.joints, src.weights, len(src.names))
    still = [b for b in range(len(src.names)) if b not in chained]
    cap = src.verts[dense[:, still].sum(1) > 0.99]
    head_file = Path(group) / "heads" / head_name / "mesh.glb"
    if not head_file.exists():
        raise SystemExit(f"{head_file}: no such head")
    skull = load_cooked(head_file).verts
    skull = skull[skull[:, 1] > hg.load_group_skeleton(group).pos("Head")[1] + SKULL]
    (cat, csize), (sat, ssize) = extent(cap), extent(skull)
    sx, sz = (ssize + 2 * GAP) / csize
    scale = np.array([sx, (sx + sz) / 2, sz])         # skulls are longer than caps: stretched front to back a little
    return (lambda p: (p - cat) * scale + sat + [0, GAP, 0]), cat, scale, src


def off_skull(head_file, head_y, hair):
    """A function that moves points out from the skull of the head in HEAD_FILE as far as HAIR (placed
    points) must go for none of it to be nearer the skin than GAP. How far a point is out is measured
    from the skin under it (the nearest point and its normal), so an ear does not push out the hair
    above it. Each direction from the skull's middle moves all the hair that way out together, so the
    hair's layers keep their order; a cap made for another head hugs its skull, and ours would show
    through it. ROUNDS passes catch what smoothing between directions left too near."""
    h = load_cooked(head_file)
    tree = cKDTree(h.verts)
    normals = h.normals / np.linalg.norm(h.normals, axis=1, keepdims=True).clip(1e-12)
    top = h.verts[h.verts[:, 1] > head_y + SKULL]
    centre = np.array([(top[:, 0].min() + top[:, 0].max()) / 2, head_y + SKULL, (top[:, 2].min() + top[:, 2].max()) / 2])
    k = np.arange(DIRECTIONS) + 0.5
    down, round_ = np.arccos(1 - 2 * k / DIRECTIONS), np.pi * (1 + 5 ** 0.5) * k
    dirs = np.stack([np.cos(round_) * np.sin(down), np.cos(down), np.sin(round_) * np.sin(down)], 1)
    close = dirs @ dirs.T > np.cos(np.radians(SMOOTH))

    def way(p):
        d = p - centre
        r = np.linalg.norm(d, axis=1).clip(1e-9)
        return d / r[:, None], r

    low = h.verts[:, 1].min() + NECK_BAND

    def out(p):                                        # metres out from the skin, inside it below 0; nothing
        _, at = tree.query(p)                          # to push for over the neck band, which the body covers
        o = np.einsum("ij,ij->i", p - h.verts[at], normals[at])
        return np.where(h.verts[at, 1] > low, o, np.inf)

    def push_by(need):
        def push(p):
            u, _ = way(p)
            w = np.clip(u @ dirs.T - np.cos(np.radians(SMOOTH / 2)), 0, None)
            w[np.arange(len(p)), np.argmax(u @ dirs.T, 1)] += 1e-6
            return p + u * ((w * need).sum(1) / w.sum(1))[:, None]
        return push

    total = np.zeros(DIRECTIONS)
    for _ in range(ROUNDS):
        now = push_by(total)(hair)
        need = np.zeros(DIRECTIONS)
        np.maximum.at(need, np.argmax(way(now)[0] @ dirs.T, 1), GAP - out(now))
        if need.max() < GAP / 10:
            break
        need = np.array([need[c].max() for c in close])                 # the most any neighbour needs,
        total += (close * need).sum(1) / close.sum(1)                   # then their mean: no steps between ways
    return push_by(total)


def slider_names(group):
    """The names of the group's sliders' shape keys (sliders/mesh.glb), the _minus ones included."""
    g = Gltf(Path(group) / "sliders" / "mesh.glb")
    return {n for m in g.json["meshes"] for n in (m.get("extras") or {}).get("targetNames", [])}


def slider_keys(c, group, head_name):
    """The group's sliders as shape keys on the hair C, fitted to heads/HEAD_NAME: each point moves as
    the skin nearest it does (KEYS_NEAR points of the head, by distance), so a wider face or skull does
    not come through the hair, and a narrower one leaves no gap. [(name, position deltas, None)]"""
    head_file = Path(group) / "heads" / head_name / "mesh.glb"
    if not head_file.exists():
        raise SystemExit(f"{head_file}: no such head")
    h = load_cooked(head_file)
    dist, at = cKDTree(h.verts).query(c.verts, KEYS_NEAR)
    w = 1 / dist.clip(1e-4)
    w /= w.sum(1, keepdims=True)
    wanted = slider_names(group)
    out = []
    for name, dp, _ in load_morphs(head_file):
        if name in wanted:
            moved = (dp[at] * w[..., None]).sum(1)
            if np.abs(moved).max() >= TINY:
                out.append((name, moved, None))
    return out


HAIR_MATERIAL = {"name": "hair", "doubleSided": True, "pbrMetallicRoughness": {
    "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.6}}


def own_tangents(path):
    """The tangents in a hair's mesh.glb (its fibre normal map is drawn along them), or None."""
    g = Gltf(path)
    out = [g.accessor(p["attributes"]["TANGENT"]) for node in g.nodes if "mesh" in node and node.get("skin") == 0
           for p in g.json["meshes"][node["mesh"]]["primitives"] if "TANGENT" in p["attributes"]]
    return np.concatenate(out) if out else None


def cmd_keys(argv):
    """./run hair keys HEAD <group>/hair/<name>...: give hairs imported before the sliders' shape keys,
    from the group's head HEAD, keeping everything else."""
    if len(argv) < 2:
        raise SystemExit("usage: ./run hair keys HEAD <group>/hair/<name> ...")
    head = argv[0]
    for folder in map(Path, argv[1:]):
        path = folder / "mesh.glb"
        group = folder.parent.parent
        c, extras = load_cooked(path), load_extras(path)
        morphs = slider_keys(c, group, head)
        write_glb(path, c, name="hair", material=HAIR_MATERIAL, extras={**extras, "keys_from": head},
                  morphs=morphs, tangents=own_tangents(path))
        print(f"{folder}: {len(morphs)} slider keys from heads/{head}")


def same_frame(a, b, source, like):
    """Whether two rigged hairs were made on one head: their bones outside the chains, by name, in one place."""
    common = [n for n in a.names if n in b.names and not n.startswith("_")]
    size = np.ptp(a.verts, 0).max()
    off = max((np.linalg.norm(a.pos(n) - b.pos(n)) for n in common), default=np.inf)
    if not common or off > 0.01 * size:
        raise SystemExit(f"{source} and --fit-like {like} were not made on the same head: their bones differ")


def fit_rigged(source, group, head_name, like=None):
    """A rigged hair on the group's skeleton, its cap on the skull of the group's head HEAD_NAME, or
    placed as the hair LIKE is, when both were made on one head (a bun or ponytail makes a poor cap to
    fit by). Returns (character, [(place, bone names incl. the tip)])."""
    place, cat, scale, src = cap_fit(source, group, head_name)
    if like:
        place, cat, scale, other = cap_fit(like, group, head_name)
        same_frame(src, other, source, like)
    head = head_of(src, source)
    ref = hg.load_group_skeleton(group)
    push = off_skull(Path(group) / "heads" / head_name / "mesh.glb", ref.pos("Head")[1], place(src.verts))
    affine = place
    place = lambda p: push(affine(p))
    dense = rigmod.dense_weights(src.joints, src.weights, len(src.names))
    names, parents, rest = list(ref.names), list(ref.parents), list(ref.rest)
    to = np.full(len(src.names), ref.bone("Head"))   # every bone not in a chain that swings: the head
    made = []
    for chain in chains_of(src, head):
        pts = np.array([src.rest[b][:3, 3] for b in chain])
        mid = pts.mean(0) - cat
        angle = np.degrees(np.arctan2(mid[0], mid[2]))
        if hair_swing.gap(angle, 0) < FRONT and place(pts)[:, 1].mean() > ref.pos("Head")[1]:   # strands over the face
            continue
        where = min(hair_swing.PLACES, key=lambda p: hair_swing.gap(angle, hair_swing.PLACES[p]))
        taken = sum(1 for p, _ in made if p.rstrip("0123456789") == where)
        where = f"{where}{taken + 1}" if taken else where
        points = place(pts)
        bones = []
        for i, b in enumerate(chain):
            names.append(f"Hair_{where}_{string.ascii_lowercase[i]}")
            parents.append(len(names) - 2 if i else ref.bone("Head"))
            nxt = points[i + 1] if i + 1 < len(points) else 2 * points[i] - points[i - 1]
            rest.append(hair_swing.frame(points[i], nxt))
            to[b] = len(names) - 1
            bones.append(names[-1])
        made.append((where, bones))
    mapped = np.zeros((len(src.verts), len(names)))
    for b in range(len(src.names)):
        mapped[:, to[b]] += dense[:, b]
    joints, weights = rigmod.top4(mapped)
    normals = src.normals / scale
    normals /= np.linalg.norm(normals, axis=1, keepdims=True).clip(1e-12)
    c = Character(names, np.array(parents), np.array(rest), place(src.verts), normals, src.uv, src.faces,
                  src.face_part, joints, weights, src.parts)
    return c, made


def fit_parts(source, group, head_name, pattern, facing=0.0):
    """The meshes of SOURCE (unrigged) whose node names match PATTERN, placed on the group's head
    HEAD_NAME by the face of the person they were made on, on the group's skeleton. Returns (character, chains)."""
    import dehair
    matrix = dehair.placement(group, head_name, source, facing)
    src = hg.load_unrigged(source)
    keep = np.array([bool(re.fullmatch(pattern, p.source)) for p in src.parts])
    if not keep.any():
        raise SystemExit(f"{source}: no mesh named like {pattern}; it has " + ", ".join(p.source for p in src.parts))
    from character import submesh
    src, _ = submesh(src, keep[src.face_part])
    used = np.unique(src.face_part)                    # only the hair's parts, numbered again
    src.parts = [src.parts[i] for i in used]
    src.face_part = np.searchsorted(used, src.face_part)
    ref = hg.load_group_skeleton(group)
    v = src.verts @ matrix[:3, :3].T + matrix[:3, 3]
    v = off_skull(Path(group) / "heads" / head_name / "mesh.glb", ref.pos("Head")[1], v)(v)
    n = src.normals @ np.linalg.inv(matrix[:3, :3])
    n /= np.linalg.norm(n, axis=1, keepdims=True).clip(1e-12)
    count = len(v)
    joints = np.zeros((count, 4), int)
    joints[:, 0] = ref.bone("Head")
    weights = np.c_[np.ones(count), np.zeros((count, 3))]
    c = Character(list(ref.names), np.array(ref.parents), np.array(ref.rest), v, n, src.uv, src.faces,
                  src.face_part, joints, weights, src.parts)
    return hair_swing.add_chains(c)


def flat_colours(source):
    """{mesh node name: sRGB 0-255} of the parts of SOURCE that have a colour and no picture."""
    g = Gltf(source)
    out = {}
    for node in g.nodes:
        if "mesh" not in node:
            continue
        for p in g.json["meshes"][node["mesh"]]["primitives"]:
            m = g.json["materials"][p["material"]] if "material" in p else {}
            pbr = m.get("pbrMetallicRoughness", {})
            if "baseColorTexture" not in pbr:
                lin = np.array(pbr.get("baseColorFactor", [0.5, 0.5, 0.5, 1])[:3])
                out[node.get("name") or g.json["meshes"][node["mesh"]].get("name")] = \
                    np.clip(np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055) * 255, 0, 255)
    return out


def atlas(c, source):
    """One picture from the pictures of C's parts: each cropped to what its UVs use (repeated, where they
    go past its edge), stacked from the top; a part with a colour and no picture gets a patch of it.
    C's UVs are moved onto it; its parts become one."""
    flats = flat_colours(source)
    keys = list(dict.fromkeys(str(p.image) if p.image else f"colour:{p.source}" for p in c.parts))
    pieces, top = [], 0
    for key in keys:
        verts = np.unique(c.faces[np.isin(c.face_part, [k for k, p in enumerate(c.parts)
                                                         if (str(p.image) if p.image else f"colour:{p.source}") == key])])
        if key.startswith("colour:"):
            rgb = flats.get(key[7:], np.array([128, 128, 128]))
            im = Image.new("RGBA", (8, 8), (*[int(x) for x in rgb], 255))
            pieces.append((im, verts, None, None, top))
            top += 8
            continue
        im = Image.open(key).convert("RGBA")
        size = np.array(im.size)
        uv = c.uv[verts] * size
        lo = np.floor(uv.min(0)).astype(int) - PAD
        hi = np.ceil(uv.max(0)).astype(int) + PAD
        tiles = np.floor_divide(lo, size)
        reps = np.floor_divide(hi - 1, size) - tiles + 1
        if (reps > 1).any():                          # the UVs go past the edge: the picture repeats
            big = Image.new("RGBA", tuple(size * reps))
            for i in range(reps[0]):
                for j in range(reps[1]):
                    big.paste(im, (int(i * size[0]), int(j * size[1])))
            im, lo, hi, uv = big, lo - tiles * size, hi - tiles * size, uv - tiles * size   # in the repeated picture
        else:
            lo, hi = np.clip(lo, 0, size), np.clip(hi, 0, size)
        pieces.append((im.crop((*lo, *hi)), verts, uv, lo, top))
        top += hi[1] - lo[1]
    width = max(p[0].width for p in pieces)
    out = Image.new("RGBA", (width, top), (0, 0, 0, 0))
    new = c.uv.copy()
    for crop, verts, uv, lo, y in pieces:
        out.paste(crop, (0, y))
        new[verts] = ([4, y + 4] if uv is None else uv - lo + [0, y]) / np.array([width, top])
    c.uv = new
    c.face_part = np.zeros(len(c.faces), int)
    c.parts = [Part(name="hair", alpha=True, double_sided=True)]
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["neutral"]:
        if len(argv) != 3:
            raise SystemExit("usage: ./run hair neutral PICTURE.png OUT.png")
        save_picture(neutral(Image.open(argv[1])), Path(argv[2]))
        return
    if argv[:1] == ["keys"]:
        cmd_keys(argv[1:])
        return
    if argv[:1] == ["fibre"]:
        if len(argv) < 2:
            raise SystemExit("usage: ./run hair fibre <group>/hair/<name> ...")
        hair_fibre.main(argv[1:])
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("groups", nargs="+", metavar="GROUP")
    ap.add_argument("--name", required=True, help="the hair's name, such as ponytail")
    ap.add_argument("--length", type=int, required=True, choices=range(len(LENGTHS)),
                    help="its length let down: " + ", ".join(f"{i} {n}" for i, n in enumerate(LENGTHS)))
    ap.add_argument("--hair-texture", required=True, choices=HAIR_TEXTURES)
    ap.add_argument("--label", help="what players see, without a colour (default: made from --name)")
    ap.add_argument("--look", help="also keep the picture as it came, a look worn without a colour, such as two_tone_ponytail")
    ap.add_argument("--head", help="the group's head the hair is fitted to, such as young_human: a rigged .glb's skull, and "
                                   "the head the sliders' shape keys are taken from (for any hair; without it, a MakeHuman hair has none)")
    ap.add_argument("--fit-like", metavar="GLB", help="for a rigged .glb: place it as this other rigged hair, made on the same head, is placed; for a bun or ponytail, whose cap is a poor guide")
    ap.add_argument("--parts", metavar="PATTERN", help="for an unrigged .glb of a whole person: its hair's meshes, by node name (a regular expression)")
    ap.add_argument("--facing", type=float, default=0.0, help="with --parts: degrees the person is turned from facing +Z")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    look = args.look
    for what, value in (("--name", args.name), ("--look", look or "x")):
        if not re.fullmatch(r"[a-z0-9_]+", value):
            raise SystemExit(f"{what} {value}: use lowercase letters, digits and underscores")
    if look in HAIR_FILES:
        raise SystemExit(f"--look {look}: that name is taken by a file every hair has")
    source = Path(args.source)
    rigged = source.suffix.lower() == ".glb"
    if rigged:
        if not source.is_file() or not args.head:
            raise SystemExit(f"{source}: give a rigged .glb that exists, and --head, the head to fit it to")
        credits = glb_credits(source)
    else:
        credits_file = source.parent / "credits.yaml"
        if not source.is_file() or not credits_file.exists():
            raise SystemExit(f"{source}: give an .mhclo file downloaded with ./run makehuman get, with its credits.yaml")
        credits = yaml.safe_load(credits_file.read_text(encoding="utf-8"))
    for group in map(Path, args.groups):
        if credits["licence"] not in LICENCES and not hg.is_local(group):
            raise SystemExit(f"{source}: licence {credits['licence']}, which a shared pack cannot take")
        out = group / "hair" / args.name
        if (out / "mesh.glb").exists() and not args.overwrite:
            raise SystemExit(f"{out} exists. Give a new --name, or add --overwrite. A colour needs no command.")
        if rigged and args.parts:
            c, made = fit_parts(source, group, args.head, args.parts, args.facing)
            picture = atlas(c, source)
            extras = {"head": args.head}
            changes = (f"the meshes {args.parts} of an unrigged person, placed on heads/{args.head} by the person's "
                       f"eyes, nose and mouth and kept off its skull; weighted to the head, and below it to chains "
                       f"of its own that swing; its pictures cropped and put into one")
        elif rigged:
            c, made = fit_rigged(source, group, args.head, args.fit_like)
            picture = atlas(c, source)
            extras = {"head": args.head}
            fitted = (f"placed as {Path(args.fit_like).name}, made on the same head, fits the skull of heads/{args.head}"
                      if args.fit_like else f"its cap scaled and moved onto the skull of heads/{args.head}")
            changes = (f"a rigged hair; {fitted}; "
                       f"put on the group's skeleton, its chains at the sides and back renamed to swing, "
                       f"the rest weighted to the head; its pictures cropped and put into one")
        else:
            c, clothes, body = fit(source, group)
            c, made = hair_swing.add_chains(c)
            picture = texture(clothes, source.parent)
            extras = {"body": body.name}
            changes = (f"a MakeHuman hair, hung on the base mesh of bodies/{body.name} by tools/importers/mhclo.py; "
                       f"put on the group's skeleton, weighted to the head, and below it to chains of its own that swing")
        morphs = []
        if args.head:
            morphs = slider_keys(c, group, args.head)
            extras["keys_from"] = args.head
        out.mkdir(parents=True, exist_ok=True)
        write_glb(out / "mesh.glb", c, name="hair", material=HAIR_MATERIAL, extras=extras, morphs=morphs)
        save_picture(neutral(picture), out / "textures" / "neutral.png")
        if args.hair_texture != "curly":                    # curls are left to the picture
            hair_fibre.save(*hair_fibre.fibre(Image.open(out / "textures" / "neutral.png"), c), out)
        if look:
            save_picture(picture, out / "textures" / f"{look}.png")
            (out / f"{look}.yaml").write_text(yaml.safe_dump({"label": look.replace("_", " ").title(),
                                                               "texture": f"{look}.png"}, sort_keys=False))
        (out / "hair.yaml").write_text(
            f"label: {args.label or args.name.replace('_', ' ').title()}\n"
            f"length: {{number: {args.length}, name: {LENGTHS[args.length]}}}\n"
            f"hair_texture: {args.hair_texture}\n")
        hg.write_provenance(out, {"title": credits["title"], "source": credits["source"], "file": source.name,
                                  "author": credits["author"], "licence": credits["licence"],
                                  "fetched": datetime.date.today().isoformat()},
                            f"{changes}; texture made neutral grey, at most {TEX} pixels wide, with fibre drawn in")
        ys = c.verts[:, 1]
        print(f"{out}: {len(c.faces)} triangles, from {ys.max():.2f} m down to {ys.min():.2f} m; "
              + ("; ".join(f"chain {p}, {len(b) - 1} bones" for p, b in made) or "short: no chain"))
    errors = packcheck.check()
    for e in errors:
        print("ERROR " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
