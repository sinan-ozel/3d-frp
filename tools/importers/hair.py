"""Hair from MakeHuman's community (.mhclo) on the heads of one or more groups (docs/formats/hair.md).

  ./run hair SOURCE.mhclo GROUP... --name ponytail [--look brown_ponytail] [--label "Brown Ponytail"]

SOURCE is a hair downloaded with ./run makehuman get, with its other files and credits.yaml next to it.
GROUP is a group's folder, such as packs/core/groups/female_medium_humanoid_m; give several (a shell
pattern will do) to fit the hair to each group's own head. The hair hangs on the base mesh of the
group's body that has makehuman.glb (tools/importers/mhclo.py), so it fits the heads made with MPFB
from that body's export. Written, for each group:

  <group>/hair/<name>/mesh.glb             the hair on the group's skeleton
                     /textures/<look>.png  RGBA: the see-through parts of the hair cards are cut out
                     /<look>.yaml          label and texture: more looks are written by hand
                     /provenance.yaml

What the hair is weighted to: the head, and where it hangs below it, chains of its own that swing
(tools/importers/hair_swing.py).

SOURCE may instead be a rigged hair from Sketchfab (.glb) that has a bone named Head and chains of
bones under it, with --head naming the group's head to fit it to:

  ./run hair downloaded/hair/pigtails.glb GROUP... --name pigtails --head young_human

Its cap, the part weighted to the head alone, is scaled and moved onto the skull of that head; its
chains keep their own weights and are renamed Hair_<where>_a, _b, ...; chains in front of the face
are put on the head, since nothing stops them swinging into it. Its pictures become one.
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

sys.path.insert(0, str(Path(__file__).parent))
import human_group as hg  # noqa: E402
import mhclo  # noqa: E402
import packcheck  # noqa: E402
import hair_swing  # noqa: E402
import rig as rigmod  # noqa: E402
from character import Character, Part, load_character, load_cooked, write_glb  # noqa: E402
from gltfio import Gltf  # noqa: E402
from garment import LICENCES, TEX  # noqa: E402

from packcheck import HAIR_FILES  # noqa: E402  names a look cannot have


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


def tint(im, colour):
    """IM's brightness times COLOUR (hex): for hair drawn in white or grey strands, to be coloured."""
    rgb = np.asarray(im.convert("RGB"), float)
    grey = rgb.mean(2, keepdims=True) / max(float(np.quantile(rgb.mean(2), 0.99)), 1.0)
    out = np.clip(grey * np.array([int(colour[i:i + 2], 16) for i in (0, 2, 4)]), 0, 255).astype(np.uint8)
    return Image.fromarray(np.dstack([out, np.asarray(im.getchannel("A"))]) if im.mode == "RGBA" else out)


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
    return c, clothes, body


SKULL = 0.05        # metres above the head's joint: the skull, above the ears, that a rigged hair's cap fits
GAP = 0.008         # metres between the skull and the outside of the cap
FRONT = 60.0        # degrees from the face: a chain starting nearer the front stays on the head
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


def chains_of(src, head):
    """[(bones from the head down)] of SRC: each child of the head and its only children after it."""
    out = []
    for first in np.flatnonzero(src.parents == head):
        chain = [int(first)]
        while len(kids := np.flatnonzero(src.parents == chain[-1])) == 1:
            chain.append(int(kids[0]))
        if len(chain) >= 2:
            out.append(chain)
    return out


def fit_rigged(source, group, head_name):
    """A rigged hair on the group's skeleton, its cap on the skull of the group's head HEAD_NAME.
    Returns (character, [(place, bone names incl. the tip)])."""
    src = load_character(source, "standard")
    sh = src.bone("Head")
    if sh is None:
        raise SystemExit(f"{source}: no bone named Head, to fit the hair by")
    head_file = Path(group) / "heads" / head_name / "mesh.glb"
    if not head_file.exists():
        raise SystemExit(f"{head_file}: no such head")
    ref = hg.load_group_skeleton(group)
    on_head = sorted(src.ancestors(sh))
    dense = rigmod.dense_weights(src.joints, src.weights, len(src.names))
    cap = src.verts[dense[:, on_head].sum(1) > 0.99]
    skull = load_cooked(head_file).verts
    skull = skull[skull[:, 1] > ref.pos("Head")[1] + SKULL]
    (cat, csize), (sat, ssize) = extent(cap), extent(skull)
    sx, sz = (ssize + 2 * GAP) / csize
    scale = np.array([sx, (sx + sz) / 2, sz])         # skulls are longer than caps: stretched front to back a little
    place = lambda p: (p - cat) * scale + sat + [0, GAP, 0]

    names, parents, rest = list(ref.names), list(ref.parents), list(ref.rest)
    to = np.full(len(src.names), ref.bone("Head"))   # every bone not in a chain that swings: the head
    made = []
    for chain in chains_of(src, sh):
        root = src.rest[chain[0]][:3, 3] - cat
        angle = np.degrees(np.arctan2(root[0], root[2]))
        if hair_swing.gap(angle, 0) < FRONT:
            continue
        where = min(hair_swing.PLACES, key=lambda p: hair_swing.gap(angle, hair_swing.PLACES[p]))
        if any(p == where for p, _ in made):
            raise SystemExit(f"{source}: two chains hang at the {where}; the tool names one chain for each place")
        points = place(np.array([src.rest[b][:3, 3] for b in chain]))
        bones = []
        for i, b in enumerate(chain):
            names.append(f"Hair_{where}_{string.ascii_lowercase[i]}")
            parents.append(len(names) - 2 if i else ref.bone("Head"))
            nxt = points[i + 1] if i + 1 < len(points) else 2 * points[i] - points[i - 1]
            rest.append(hair_swing.frame(points[i], nxt))
            to[b] = len(names) - 1
            bones.append(names[-1])
        made.append((where, bones))
    nb = len(names)
    mapped = np.zeros((len(src.verts), nb))
    for b in range(len(src.names)):
        mapped[:, to[b]] += dense[:, b]
    joints, weights = rigmod.top4(mapped)
    normals = src.normals / scale
    normals /= np.linalg.norm(normals, axis=1, keepdims=True).clip(1e-12)
    c = Character(names, np.array(parents), np.array(rest), place(src.verts), normals, src.uv, src.faces,
                  src.face_part, joints, weights, src.parts)
    return c, made


def atlas(c):
    """One picture from the pictures of C's parts: each cropped to what its UVs use, stacked from the top.
    C's UVs are moved onto it; its parts become one."""
    images = list(dict.fromkeys(p.image for p in c.parts))
    if None in images:
        raise SystemExit("a part of the hair has no picture")
    pieces, top = [], 0
    for path in images:
        im = Image.open(path).convert("RGBA")
        verts = np.unique(c.faces[np.isin(c.face_part, [k for k, p in enumerate(c.parts) if p.image == path])])
        uv = c.uv[verts]
        if uv.min() < -1e-3 or uv.max() > 1 + 1e-3:
            raise SystemExit("the hair's UVs repeat the picture: they cannot be put on one picture")
        size = np.array(im.size)
        lo = np.clip(np.floor(uv.min(0) * size).astype(int) - PAD, 0, size)
        hi = np.clip(np.ceil(uv.max(0) * size).astype(int) + PAD, 0, size)
        pieces.append((im.crop((*lo, *hi)), verts, size, lo, top))
        top += hi[1] - lo[1]
    width = max(p[0].width for p in pieces)
    out = Image.new("RGBA", (width, top), (0, 0, 0, 0))
    uv = c.uv.copy()
    for crop, verts, size, lo, y in pieces:
        out.paste(crop, (0, y))
        uv[verts] = (c.uv[verts] * size - lo + [0, y]) / [width, top]
    c.uv = uv
    c.face_part = np.zeros(len(c.faces), int)
    c.parts = [Part(name="hair", alpha=True, double_sided=True)]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("groups", nargs="+", metavar="GROUP")
    ap.add_argument("--name", required=True, help="the hair's name, such as ponytail")
    ap.add_argument("--look", help="its first look, such as brown_ponytail (default: the hair's name)")
    ap.add_argument("--label", help='what players see (default: made from the look)')
    ap.add_argument("--tint", metavar="HEX", help="colour the hair, such as 5a3a22 for brown: for hair drawn in white or grey")
    ap.add_argument("--head", help="for a rigged .glb: the group's head whose skull the hair is fitted to, such as young_human")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    look = args.look or args.name
    for what, value in (("--name", args.name), ("--look", look)):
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
            raise SystemExit(f"{out} exists. Give a new --name, or add --overwrite. Another look needs no command.")
        if rigged:
            c, made = fit_rigged(source, group, args.head)
            picture = atlas(c)
            extras = {"head": args.head}
            changes = (f"a rigged hair; its cap scaled and moved onto the skull of heads/{args.head}; "
                       f"put on the group's skeleton, its chains at the sides and back renamed to swing, "
                       f"the rest weighted to the head; its pictures cropped and put into one")
        else:
            c, clothes, body = fit(source, group)
            c, made = hair_swing.add_chains(c)
            picture = texture(clothes, source.parent)
            extras = {"body": body.name}
            changes = (f"a MakeHuman hair, hung on the base mesh of bodies/{body.name} by tools/importers/mhclo.py; "
                       f"put on the group's skeleton, weighted to the head, and below it to chains of its own that swing")
        material = {"name": "hair", "doubleSided": True, "pbrMetallicRoughness": {
            "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.6}}
        out.mkdir(parents=True, exist_ok=True)
        write_glb(out / "mesh.glb", c, name="hair", material=material, extras=extras)
        save_picture(tint(picture, args.tint) if args.tint else picture, out / "textures" / f"{look}.png")
        label = args.label or look.replace("_", " ").title()
        (out / f"{look}.yaml").write_text(yaml.safe_dump({"label": label, "texture": f"{look}.png"}, sort_keys=False))
        hg.write_provenance(out, {"title": credits["title"], "source": credits["source"], "file": source.name,
                                  "author": credits["author"], "licence": credits["licence"],
                                  "fetched": datetime.date.today().isoformat()},
                            f"{changes}; texture at most {TEX} pixels wide")
        ys = c.verts[:, 1]
        print(f"{out}: {len(c.faces)} triangles, from {ys.max():.2f} m down to {ys.min():.2f} m; "
              + ("; ".join(f"chain {p}, {len(b) - 1} bones" for p, b in made) or "short: no chain"))
    errors = packcheck.check()
    for e in errors:
        print("ERROR " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
