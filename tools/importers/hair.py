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
"""

import argparse
import datetime
import re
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
from character import write_glb  # noqa: E402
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("groups", nargs="+", metavar="GROUP")
    ap.add_argument("--name", required=True, help="the hair's name, such as ponytail")
    ap.add_argument("--look", help="its first look, such as brown_ponytail (default: the hair's name)")
    ap.add_argument("--label", help='what players see (default: made from the look)')
    ap.add_argument("--tint", metavar="HEX", help="colour the hair, such as 5a3a22 for brown: for hair drawn in white or grey")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    look = args.look or args.name
    for what, value in (("--name", args.name), ("--look", look)):
        if not re.fullmatch(r"[a-z0-9_]+", value):
            raise SystemExit(f"{what} {value}: use lowercase letters, digits and underscores")
    if look in HAIR_FILES:
        raise SystemExit(f"--look {look}: that name is taken by a file every hair has")
    source = Path(args.source)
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
        c, clothes, body = fit(source, group)
        c, made = hair_swing.add_chains(c)
        material = {"name": "hair", "doubleSided": True, "pbrMetallicRoughness": {
            "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.6}}
        out.mkdir(parents=True, exist_ok=True)
        write_glb(out / "mesh.glb", c, name="hair", material=material, extras={"body": body.name})
        picture = texture(clothes, source.parent)
        save_picture(tint(picture, args.tint) if args.tint else picture, out / "textures" / f"{look}.png")
        label = args.label or look.replace("_", " ").title()
        (out / f"{look}.yaml").write_text(yaml.safe_dump({"label": label, "texture": f"{look}.png"}, sort_keys=False))
        hg.write_provenance(out, {"title": credits["title"], "source": credits["source"], "file": source.name,
                                  "author": credits["author"], "licence": credits["licence"],
                                  "fetched": datetime.date.today().isoformat()},
                            f"a MakeHuman hair, hung on the base mesh of bodies/{body.name} by tools/importers/mhclo.py; "
                            f"put on the group's skeleton, weighted to the head, and below it to chains of its own that swing; "
                            f"texture at most {TEX} pixels wide")
        ys = c.verts[:, 1]
        print(f"{out}: {len(c.faces)} triangles, from {ys.max():.2f} m down to {ys.min():.2f} m; "
              + ("; ".join(f"chain {p}, {len(b) - 1} bones" for p, b in made) or "short: no chain"))
    errors = packcheck.check()
    for e in errors:
        print("ERROR " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
