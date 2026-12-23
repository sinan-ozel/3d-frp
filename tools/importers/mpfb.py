"""Turn a character made with MPFB (MakeHuman for Blender) into a group, or into one more head and
body for a group made this way. The clicks in Blender, step by step: docs/mpfb.md.

  ./run mpfb SOURCE.glb --pack mods/my_people --group elf --name lyra
             [--only head|body|skin] [--overwrite] [--credit "Boxer Briefs by WojackOWL, CC-BY-4.0, https://..."]
             [--eyes-to-seam M] [--animations-from packs/core/groups/male_medium_humanoid_m]

SOURCE.glb is Blender's glTF export, best with Apply Modifiers off, of an MPFB human with the rig
"Mixamo (unity extensions)"; "Default" works too, and is changed to it. What the tool writes:

  <pack>/pack.yaml                             if the pack is new
  <pack>/groups/<group>/reference, skeleton    the neck contract and skeleton, from this character
                       /sliders                the sliders: MakeHuman's targets for weight, tone and shape, and nose_width
                       /expressions            the 51 ARKit face shapes MakeHuman has for its mesh
                       /animations             the core group's clips, converted to this skeleton
                       /heads, faces           the head with its eyes, lashes, teeth and hair
                       /bodies, skins          the body with what it wears, and what MakeHuman clothes
                                               hang on (makehuman.glb, tools/importers/mhclo.py)
  <pack>/npc/<name>.yaml                       an NPC to place in a room

If the group exists already, only the head, the body and the NPC file are added to it: a person of
another shape joins the same group, and takes its skeleton, sliders, face shapes and animations.
A head or body whose --name the group already has is not touched, unless --overwrite is given.

--only skin adds one more skin for a body the group has: SOURCE is that person exported again, wearing
the same clothes, with another skin. Nothing but skins/<name> is written.

MakeHuman's base mesh, its sliders, rigs and system assets are CC0, and so is what is made from
them. Clothes and other assets by other authors can have other licences: name each with --credit.
"""

import argparse
import datetime
import shutil
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import yaml
from scipy.spatial import cKDTree

import animations
import human_group as hg
import mhclo
import mpfb_rig
import packcheck
import rig as rigmod
import sliders as sl
import textures
from character import components, load_character, submesh, weld, write_glb
from gltfio import Gltf

RIG = "Mixamo (unity extensions)"
FACEUNITS = Path(__file__).with_name("mpfb_faceunits.npz")
FACEUNIT_SCALE = 1e-5                    # mpfb_faceunits.SCALE
CHIN_TO_SEAM = 0.043                     # metres the seam sits below the chin, along the neck, or
THROAT_TO_SEAM = 0.014                   # below the bottom of the mouth cavity, whichever is lower
NECK_TILT = 10.0                         # degrees a neck leans forward, as the scanned heads' necks do
SAME_BODY = 0.001                        # metres: two exports have the same body if their skins are this near
SAME_UV = 5e-4                           # a texel of a 2048 texture: the neck's cut may move a point by less
SIZES = (0.75, 1.33)                     # a person joining a group may be scaled by this much
ANIMATIONS = "packs/core/groups/male_medium_humanoid_m"
PACK_YAML = "version: 0.1.0\ndepends: [core@0.1]\n"


# ---- reading the export ------------------------------------------------------------------------

def check_export(path):
    """Stop with what to click if the file was exported or rigged another way."""
    if not Path(path).is_file():
        raise SystemExit(f"{path}: no such file")
    g = Gltf(path)
    skins = g.json.get("skins", [])
    if not skins:
        raise SystemExit(f"{path}: no rig. In the MPFB tab: Rigging > Standard rig, Rig '{RIG}', Add standard rig. "
                         f"Then export again, with everything selected.")
    if len(skins) > 1:
        raise SystemExit(f"{path}: {len(skins)} rigs. Export one character at a time (Include > Selected Objects).")
    bones = {g.nodes[j].get("name", "").replace("mixamorig:", "") for j in skins[0]["joints"]}
    if not mpfb_rig.NEEDED <= bones:
        mpfb_rig.check(bones, path)
    meshes = [(n.get("name", "?"), n) for n in g.nodes if "mesh" in n]
    loose = [name for name, n in meshes if "skin" not in n]
    if loose:
        raise SystemExit(f"{path}: not attached to the rig: {', '.join(loose)}. MPFB attaches only what is loaded after "
                         f"the rig: unequip these in Apply assets and load them again (or delete them, if they are not "
                         f"part of the character).")
    for name, n in meshes:
        for p in g.json["meshes"][n["mesh"]]["primitives"]:
            if "material" not in p:
                raise SystemExit(f"{path}: '{name}' has no material. Load a skin: Apply assets > Skins library.")
            m = g.json["materials"][p["material"]]
            if "baseColorTexture" not in m.get("pbrMetallicRoughness", {}):
                raise SystemExit(f"{path}: the material '{m.get('name')}' has no texture. In Apply assets > Library "
                                 f"Settings set Skin type, Clothes type and Eyes type to 'MakeSkin (PBR)', then load it again.")


def read(path):
    """The character in the file, on the rig RIG whichever it was exported with."""
    c = load_character(path, "mixamo")
    return c if mpfb_rig.NEEDED <= set(c.names) else mpfb_rig.rerig(c, path)


def drop_helpers(c, path):
    """c without the shapes MPFB keeps around the body to fit clothes to. They are in the file if it
    was exported with Apply Modifiers off, which also leaves the shape keys in."""
    if not any(p.get("targets") for m in Gltf(path).json["meshes"] for p in m["primitives"]):
        return c
    face = cKDTree(c.uv).query(np.load(FACEUNITS)["uv"])
    if (face[0] > 1e-4).mean() > 0.02:
        return c                                                       # not the base mesh: load() says so
    body = np.bincount(c.face_part, np.isin(c.faces, face[1]).any(1)).argmax()
    spot, places = weld(c.verts)
    mine = c.face_part == body
    piece = components(len(places), spot[c.faces[mine]])[spot]
    keep = np.bincount(piece[face[1]]).argmax()
    gone = mine & (piece[c.faces[:, 0]] != keep)
    print(f"{path}: exported with Apply Modifiers off: {gone.sum()} triangles of MPFB's helper shapes dropped. If "
          f"this person wears clothes, the skin MPFB hides under them is still there, and may show through.")
    return submesh(c, ~gone)[0]


def load(path):
    """The character, and which of its parts are the base mesh, on the head, or worn on the body."""
    c = drop_helpers(read(path), path)
    # MPFB puts the head's joint in the middle of the skull, so its neck bone leans 20 degrees forward
    # and a seam square to it would cut through the ears. Put the joint at the skull's base, as in
    # the core groups; the mesh does not move.
    n, h = c.pos("Neck"), c.bone("Head")
    c.rest[h][2, 3] = n[2] + np.tan(np.radians(NECK_TILT)) * (c.rest[h][1, 3] - n[1])
    hg.canonicalize(c)
    dense = rigmod.dense_weights(c.joints, c.weights, len(c.names))
    neck, foot = c.subtree(c.bone("Neck")), [c.bone("LeftFoot"), c.bone("RightFoot"), c.bone("LeftToes"), c.bone("RightToes")]
    base, head, worn = [], [], []
    ys = [c.verts[np.unique(c.faces[c.face_part == i])][:, 1] for i in range(len(c.parts))]
    tops, heights = [y.max() for y in ys], [np.ptp(y) for y in ys]
    eyes = np.linalg.norm(c.pos("LeftEye") - c.pos("RightEye"))             # a head's size
    for i in range(len(c.parts)):
        w = dense[np.unique(c.faces[c.face_part == i])]
        if w[:, neck].sum(1).max() > 0.9 and w[:, foot].sum(1).max() > 0.9:
            base.append(i)
        elif w[:, neck].sum(1).mean() > 0.5 or tops[i] > c.pos("LeftEye")[1]:      # long hair hangs on the chest
            head.append(i)
            if heights[i] > 1.5 * eyes:
                c.parts[i] = replace(c.parts[i], role="hair")
        else:
            worn.append(i)
    if len(base) != 1:
        raise SystemExit(f"{path}: expected one body mesh that reaches from head to feet, found {len(base)}. Keep MPFB's "
                         f"base mesh, without a proxy from the Topologies library, and the skin type 'MakeSkin (PBR)'.")
    units = np.load(FACEUNITS)
    v = np.unique(c.faces[c.face_part == base[0]])
    off, _ = cKDTree(c.uv[v]).query(units["uv"])
    if (off > 1e-4).mean() > 0.02:
        raise SystemExit(f"{path}: the body mesh is not MPFB's base mesh ({(off > 1e-4).mean():.0%} of its face is missing). "
                         f"Do not edit or subdivide the mesh, and use no proxy from the Topologies library.")
    # the inside of the mouth as a part of its own
    off, _ = cKDTree(units["mouth"]).query(c.uv)
    body = c.face_part == base[0]
    c.parts = list(c.parts) + [replace(c.parts[base[0]], name="mouth", role="inner")]
    c.face_part = np.where(body & (off[c.faces] < 1e-4).all(1), len(c.parts) - 1, c.face_part)
    base.append(len(c.parts) - 1)
    show = lambda ids: ", ".join(c.parts[i].name for i in ids) or "nothing"
    print(f"{path}: {np.ptp(c.verts[v][:, 1]):.2f} m tall, {len(c.names)} bones\n"
          f"  on the head: {show(head)}\n  on the body: {show(worn)}")
    return c, base, head, worn


# ---- the face ----------------------------------------------------------------------------------

def face_shapes(c, base, head):
    """MakeHuman's own ARKit shapes on this character: the base mesh's vertices by their texture
    coordinates, lashes and brows with the skin next to them, teeth and tongue with the jaw.
    Returns (names, movement (vertices, shapes, 3), how much each vertex follows the jaw)."""
    units = np.load(FACEUNITS)
    names = [str(n) for n in units["names"]]
    moved = np.zeros((len(c.verts), len(names), 3))
    skin = np.unique(c.faces[np.isin(c.face_part, base)])
    off, near = cKDTree(units["uv"]).query(c.uv[skin])
    hit = off < 1e-4
    moved[skin[hit]] = units["deltas"][near[hit]] * FACEUNIT_SCALE
    opening = np.linalg.norm(moved[:, names.index("jawOpen")], axis=1)
    jaw = opening / opening.max()
    dense = rigmod.dense_weights(c.joints, c.weights, len(c.names))
    eyes = dense[:, [c.bone(e) for e in hg.EYES]].sum(1) > 0.5
    face = skin[hit]
    tree = cKDTree(c.verts[face])
    apart = np.linalg.norm(c.pos("LeftEye") - c.pos("RightEye"))
    for i in head:
        v = np.unique(c.faces[c.face_part == i])
        if eyes[v].any() or c.parts[i].role == "hair":
            continue                                             # eyeballs turn with their bones only; hair stays still
        # in the mouth: around the middle line, as low as the mouth, no bigger than a set of teeth
        p = c.verts[v]
        inner = abs(p[:, 0].mean()) < 0.01 and np.ptp(p, axis=0).max() < 1.8 * apart and \
            c.pos("LeftEye")[1] - p[:, 1].max() > 0.35 * apart
        if inner:
            w = dense[v][:, c.bone("Jaw")]          # lower teeth and gums; a tongue has none: it all goes
            pieces = w / w.max() if w.max() > 0.1 else np.ones(len(v))
            jaw[v] = pieces
            chin = (jaw > 0.95) & np.isin(np.arange(len(jaw)), face)
            for q in range(len(names)):
                _, r, t = sl.similarity(c.verts[chin], c.verts[chin] + moved[chin, q], scale=False)
                moved[v, q] = pieces[:, None] * (c.verts[v] @ r.T + t - c.verts[v])
        else:                                                    # lashes and brows
            d, k = tree.query(c.verts[v], k=4)
            w = 1 / (d + 1e-5)
            w /= w.sum(1, keepdims=True)
            moved[v] = np.einsum("nk,nkqc->nqc", w, moved[face[k]])
            jaw[v] = 0
    return names, moved, jaw


def follow_jaw(c, jaw):
    """MPFB's rigs move the jaw with shapes, not the Jaw bone. Give the bone the weights that fit:
    the lips then count as two surfaces when shapes are carried to other heads."""
    dense = rigmod.dense_weights(c.joints, c.weights, len(c.names))
    j, h = c.bone("Jaw"), c.bone("Head")
    dense[:, h] += dense[:, j]
    dense[:, j] = 0
    give = np.minimum(dense[:, h], jaw)
    dense[:, h] -= give
    dense[:, j] += give
    c.joints, c.weights = rigmod.top4(dense)


def seed_expressions(group, ref_c, names, moved, prov):
    ref = hg.load_group_skeleton(group)
    if len(ref.verts) != len(ref_c.verts):
        raise SystemExit("the reference body changed while writing the group's skeleton")
    morphs = [(n, sl.clear_eyes(ref, moved[:, q]), None) for q, n in enumerate(names)]
    out = Path(group) / sl.EXPRESSIONS
    write_glb(out, ref, name="expressions", extras={"expressions_of": str(group)}, morphs=morphs)
    hg.write_provenance(out.parent, prov, "the group's reference body, untextured, with MakeHuman's ARKit face units "
                        "('Faceunits 01' by Mika Suominen, CC0) as shape keys, added by tools/importers/mpfb.py",
                        filename="mesh.glb")
    print(f"  face shapes: {len(names)}, from MakeHuman's own")


# ---- the group ---------------------------------------------------------------------------------

def select(c, parts):
    """c with only the given parts, as a copy."""
    out, _ = submesh(c, np.isin(c.face_part, parts))
    out.rest, out.names = c.rest.copy(), list(c.names)
    return out


def chin_below_eyes(c, base, jaw):
    """Metres down the neck's axis from the eye line to the underside of the chin, and to the
    bottom of the mouth cavity."""
    down = hg.eye_height(c) - hg.to_neck(c, c.verts)[:, 1]
    skin = np.unique(c.faces[c.face_part == base[0]])
    throat = np.unique(c.faces[c.face_part == base[1]])
    return float(np.quantile(down[skin[jaw[skin] > 0.95]], 0.98)), float(down[throat].max())


def seam_below_eyes(c, base, jaw):
    """Where a new group's neck seam goes: under the chin, and under the mouth cavity with room for
    the contract's rings."""
    chin, throat = chin_below_eyes(c, base, jaw)
    return max(chin + CHIN_TO_SEAM, throat + THROAT_TO_SEAM)


def fit_to_group(c, base, jaw, moved, group):
    """A person joining a group is scaled so the chin sits as far above the group's neck seam as a
    new group's would; the body's proportions are then the group skeleton's (rig.conform)."""
    chin, throat = chin_below_eyes(c, base, jaw)
    seam = hg.Contract.load(group).eyes_to_seam
    s = min((seam - CHIN_TO_SEAM) / chin, (seam - THROAT_TO_SEAM) / throat)
    if not SIZES[0] < s < SIZES[1]:
        raise SystemExit(f"this person's head is too different in size from the group's ({1 / s:.2f} times as big). Set Height "
                         f"and Age in Blender nearer to the group's first character, or make a group for this one.")
    c.verts, c.rest = c.verts * s, c.rest.copy()
    c.rest[:, :3, 3] *= s
    moved *= s
    print(f"  scaled by {s:.3f} to the group's head size")
    return s


def clothes_form(path, c, scale, group):
    """What MakeHuman clothes hang on, for a person that load() and fit_to_group() prepared."""
    raw = read(path)
    k = hg.Contract.load(group)
    c = replace(c, rest=c.rest.copy(), names=list(c.names))
    hg.place_neck(c, float(k.heights[k.seam]), k.eyes_to_seam)         # as human_group.piece does for a body
    return mhclo.form(raw, c, scale, {p.source for p in c.parts})


def bare_skin(c, base, group):
    """The skin of a person that fit_to_group() prepared, below the neck, on the group's skeleton.
    Leaves c on that skeleton."""
    k = hg.Contract.load(group)
    hg.place_neck(c, float(k.heights[k.seam]), k.eyes_to_seam)
    c, _ = rigmod.conform(c, hg.load_group_skeleton(group))
    skin = np.unique(c.faces[c.face_part == base[0]])
    return c, c.verts[skin[hg.to_neck(c, c.verts[skin])[:, 1] < -0.05]]


def convert_animations(source, group):
    clips = sorted((source / "animations").glob("*.glb"))
    if not clips:
        print(f"  no animations: {source}/animations has none")
        return
    print(f"  converting {len(clips)} animations from {source} ...", flush=True)
    for f in clips:
        animations.convert(f, "standard", group, animated_only=True)
    prov = source / "animations" / "provenance.yaml"
    if prov.exists():
        data = yaml.safe_load(prov.read_text()) or {}
        for entry in data.values():
            entry["changes"] = f"{entry.get('changes', '')}; then converted from {source} to this group's skeleton"
        (group / "animations" / "provenance.yaml").write_text(
            yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))


def same_layout(a, b):
    """Two meshes have the same triangles and UVs, so either one's texture fits the other."""
    def parts(path):
        g = Gltf(path)
        return [np.asarray(x) for m in g.json["meshes"] for p in m["primitives"]
                for x in (g.accessor(p["indices"]), g.accessor(p["attributes"]["TEXCOORD_0"]))]
    a, b = parts(a), parts(b)
    return len(a) == len(b) and all(x.shape == y.shape and np.allclose(x, y, rtol=0, atol=SAME_UV) for x, y in zip(a, b))


def add_skin(made, group, name):
    """Copy the skin of the group folder MADE into GROUP, if a body there has its layout. The bodies' names."""
    fits = [f.parent.name for f in sorted((group / "bodies").glob("*/mesh.glb"))
            if same_layout(made / "bodies" / name / "mesh.glb", f)]
    if not fits:
        raise SystemExit(f"this skin fits none of the bodies in {group}: nothing was written. Export the same person, "
                         f"with the same shape, clothes and export settings, and only the skin changed; or add this "
                         f"one as a new body, with --only body")
    prov = yaml.safe_load((made / "skins/provenance.yaml").read_text())
    for suffix in ("", ".normal"):
        file = f"{name}{suffix}.png"
        if (made / "skins" / file).exists():
            shutil.copyfile(made / "skins" / file, group / "skins" / file)
            entry = prov[file]
            hg.write_provenance(group / "skins", entry, entry["changes"], file)
        else:
            (group / "skins" / file).unlink(missing_ok=True)
    return fits


def provenance(source, credits):
    prov = {"source": "https://static.makehumancommunity.org/mpfb.html", "file": Path(source).name,
            "title": "Character made with MPFB from MakeHuman's base mesh and assets", "author": "MakeHuman Community",
            "licence": "CC0-1.0", "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "fetched": datetime.date.today().isoformat()}
    if credits:
        prov["licence"] = "CC0-1.0, except the assets under credits"
        prov["credits"] = list(credits)
    return prov


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--pack", required=True, help="the pack's folder, such as mods/my_people or packs/local")
    ap.add_argument("--group", required=True, help="the group's name, new in every pack")
    ap.add_argument("--name", required=True, help="a short lowercase name for this head, body and NPC")
    ap.add_argument("--only", choices=("head", "body", "skin"),
                    help="with a group that exists: add just the head, the body, or another skin for a body it has")
    ap.add_argument("--overwrite", action="store_true", help="replace the head and body of this name, if the group has them already")
    ap.add_argument("--credit", action="append", default=[], help="an asset that is not CC0: title, author, licence, address")
    ap.add_argument("--eyes-to-seam", type=float, help="new group: metres from the eye line down to the neck seam (default: just under the chin)")
    ap.add_argument("--jaw-lift-side", type=float, help=f"new group: metres the seam rises from under the chin to under the ears (default {hg.JAW_LIFT_SIDE})")
    ap.add_argument("--jaw-lift-back", type=float, help=f"new group: metres it rises to the back of the neck (default {hg.JAW_LIFT_BACK})")
    ap.add_argument("--sex", choices=("female", "male"), help="new group: whose MakeHuman targets make its body sliders "
                    "(default: from the group's name, such as female_medium_humanoid_m)")
    ap.add_argument("--animations-from", default=ANIMATIONS, help="new group: the group folder whose clips are converted")
    args = ap.parse_args(argv)
    for what, value in (("--group", args.group), ("--name", args.name)):
        if not value.replace("_", "").isalnum() or value != value.lower():
            raise SystemExit(f"{what} {value}: use lowercase letters, digits and underscores")
    pack = Path(args.pack)
    group = pack / "groups" / args.group
    hg.use_group(group)
    if pack.resolve() not in [p.resolve() for p in packcheck.pack_folders(packcheck.ROOT)] and \
            pack.resolve().parent.name not in ("packs", "mods"):
        raise SystemExit(f"--pack {pack}: a pack is a folder in packs/ or mods/, such as mods/my_people")
    new = not (group / "skeleton").is_dir()
    if new:
        for p in packcheck.pack_folders(packcheck.ROOT):
            g = p / "groups" / args.group
            if p.resolve() != pack.resolve() and any((g / d).is_dir() for d in packcheck.DEFINES):
                raise SystemExit(f"the pack {p.relative_to(packcheck.ROOT)} already defines a group '{args.group}': give yours another name")
        if args.only:
            raise SystemExit(f"{group} does not exist yet: the first character of a group gives both head and body")
    elif (group / "expressions/provenance.yaml").exists() and "mpfb.py" not in (group / "expressions/provenance.yaml").read_text():
        print(f"note: {group} was not made from an MPFB character; this one is fitted to it as any rigged source is")

    if not args.overwrite:
        sides = {"head": ("heads", "faces"), "body": ("bodies", "skins"), "skin": (None, "skins")}
        there = [p for side, folders in sides.items() if args.only == side or (not args.only and side != "skin")
                 for p in (folders[0] and group / folders[0] / args.name, group / folders[1] / f"{args.name}.png")
                 if p and p.exists()]
        if there:
            raise SystemExit(f"{group} already has {', '.join(str(p.relative_to(group)) for p in there)}. To add another "
                             f"give a new --name; to replace this one add --overwrite.")

    check_export(args.source)
    c, base, on_head, worn = load(args.source)
    prov = provenance(args.source, args.credit)
    names, moved, jaw = face_shapes(c, base, on_head)
    follow_jaw(c, jaw)

    pack.mkdir(parents=True, exist_ok=True)
    if not (pack / "pack.yaml").exists():
        (pack / "pack.yaml").write_text(PACK_YAML)
    scale = 1.0
    if new:
        print(f"New group {group}")
        short = [i for i in on_head if c.parts[i].role != "hair"]
        ref = select(c, [*base, *short])
        used = np.unique(c.faces[np.isin(c.face_part, [*base, *short])])
        seam = args.eyes_to_seam or seam_below_eyes(c, base, jaw)
        hg.cmd_contract(SimpleNamespace(source=args.source, group=str(group), eyes_to_seam=seam,
                                        jaw_lift_side=args.jaw_lift_side, jaw_lift_back=args.jaw_lift_back), ref, prov)
        seed_expressions(group, ref, names, moved[used], prov)
        convert_animations(Path(args.animations_from), group)
    else:
        scale = fit_to_group(c, base, jaw, moved, group)

    ok = True
    for side, what, parts in ((1, "head", [*base, *on_head]), (-1, "body", [*base, *worn])):
        if args.only and what != {"skin": "body"}.get(args.only, args.only):
            continue
        part_c = select(c, parts)
        # merge textures of what this side uses only: the head's share of the skin, or the body's
        h = hg.to_neck(part_c, part_c.verts)[:, 1]
        cut = hg.eye_height(part_c) - hg.Contract.load(group).eyes_to_seam
        keep = (h > cut - 0.08) if side > 0 else (h < cut + 0.08)
        part_c = textures.merge(textures.drop_clear(submesh(part_c, keep[part_c.faces].any(1) | hg.hair_faces(part_c))[0]))
        options = SimpleNamespace(source=args.source, bonemap="mixamo", group=str(group), out=None, name=args.name,
                                  scale=None, head_only=False, size=4096)
        if args.only != "skin":
            ok &= hg.piece(options, side, part_c, prov)
            if side < 0:
                mhclo.save_form(group / "bodies" / args.name, clothes_form(args.source, c, scale, group))
                import garment                                  # garments made for this body follow its new mesh
                garment.refresh(args.group, args.name)
            continue
        with tempfile.TemporaryDirectory() as tmp:
            options.out = tmp
            hg.piece(options, side, part_c, prov)
            fits = add_skin(Path(tmp), group, args.name)
        print(f"wrote {group}/skins/{args.name}.png, for the body {', '.join(fits)}")

    if new and (group / "bodies" / args.name / mhclo.FORM).exists():
        # the body sliders are MakeHuman's targets on this body's base mesh, which now exists
        try:
            sl.cmd_seed(SimpleNamespace(group=str(group), force=False, sex=args.sex))
            sl.cmd_refresh(SimpleNamespace(group=str(group), only=None))
        except SystemExit as e:
            print(f"  note: no sliders yet: {e}\n  Add --sex female (or male) and run this again, or run "
                  f"./run sliders seed --group {group} --sex female, then ./run sliders refresh --group {group}")
    elif new:
        print(f"  note: no sliders: the body has no {mhclo.FORM}. Export again with Data > Mesh > Apply Modifiers off.")

    npc = pack / "npc" / f"{args.name}.yaml"
    if all((group / d / args.name).is_dir() for d in ("heads", "bodies")) and not npc.exists() and not args.overwrite:
        npc.parent.mkdir(exist_ok=True)
        npc.write_text(f"group: {args.group}\nbody: {args.name}\nskin: {args.name}\nhead: {args.name}\nface: {args.name}\n"
                       "# face_animation: talk_test    # without the first #, they speak a test line and the lips move\n")
        print(f"wrote {npc}")
    errors = packcheck.check()
    for e in errors:
        print("ERROR " + e)
    ok = ok and not errors
    if ok and args.only == "skin":
        print(f"passed. In the file of an NPC with that body, write  skin: {args.name}")
        return
    print(f"passed. Place it in a room with  npc: {pack.name}/npc/{args.name}" if ok else "FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
