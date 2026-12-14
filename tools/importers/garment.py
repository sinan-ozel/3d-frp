"""Turn something an MPFB character wears into a garment of its group (docs/formats/garments.md).

  ./run garment SOURCE.glb --pack packs/core --group female_humanoid --name jeans
                --slots legs,thighs,waist --look blue_jeans --label "Blue Jeans"
                --author "Who made it" --licence CC0-1.0 [--part jeans_mesh] [--shorten 0.1] [--overwrite]

SOURCE.glb is Blender's glTF export of a person whose body the group already has, wearing the
garment. The body in the file is only used to find which of the group's bodies it is. Written:

  <pack>/groups/<group>/garments/<name>/mesh.glb           the garment, on the group's skeleton, with
                                                           the body's sliders, and which skin it covers
                                       /textures/<look>.png, .normal.png
                                       /garment.yaml       its slots
                                       /<look>.yaml        label and texture: more looks are written by hand
                                       /provenance.yaml

--part picks the mesh to take by (part of) its name in Blender, if the person wears more than one
thing; give it several times to make one garment of several meshes.

How the skin is hidden: a skin vertex is covered if the garment lies just over it, at every slider
at 0 and at 1. Triangles whose corners are all covered, and at least MARGIN from any bare skin (more
where the cloth is loose, so nobody sees the hole), are listed in the mesh's extras, and the engine leaves them out. The covered skin that stays, under the
garment's edges, is listed too, with how far the engine moves it inwards: TUCK, or as much as keeps
it under the cloth at every slider.
"""

import argparse
import base64
import datetime
import sys
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph
import yaml
from PIL import Image
from scipy.spatial import cKDTree

import human_group as hg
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
SAME_BODY = 0.001        # metres: the body in the export is the group's if it is this near
TEX = 2048               # largest texture side
LICENCES = ("CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0")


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


def covered_skin(body, body_keys, garment, garment_keys):
    """Which of the body's triangles the garment hides, and which of its vertices stay under the
    garment's edge. Returns (hidden per triangle, metres to tuck per vertex, offsets at each slider's ends)."""
    states = [(body.verts, garment.verts)]
    ours = {n: d for n, d, _ in garment_keys}
    for name, d, _ in body_keys:
        states.append((body.verts + d, garment.verts + ours.get(name, 0)))
    welded, places = weld(body.verts)
    off = []
    for bv, gv in states:
        off.append(offsets(bv, sl.smooth_normals(bv, body.faces), gv, garment.faces))
    covered = ~np.isnan(off).any(0)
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


def fit(c, body_name, body_path, log=print):
    """The garment's sliders, taken from the skin under it, and the skin it hides: (morphs, extras)."""
    body, keys = load_cooked(body_path), load_morphs(body_path)
    morphs = []
    if keys:
        moved, _ = sl.carry(body.verts, body.faces, np.stack([d for _, d, _ in keys], 1), c.verts, c.faces)
        moved = sl.smooth_vectors(c.verts, c.faces, moved, 2)
        welded, places = weld(c.verts)
        base = face_normals_to_vertex(places, welded[c.faces])
        for q, (name, _, _) in enumerate(keys):
            size = np.linalg.norm(moved[:, q], axis=1).max()
            if size < sl.TINY:
                continue
            at = np.zeros_like(places)
            at[welded] = c.verts + moved[:, q]
            morphs.append((name, moved[:, q], (face_normals_to_vertex(at, welded[c.faces]) - base)[welded]))
            log(f"  {name}: up to {size * 1000:.1f} mm, with the skin under it")
    hidden, tuck, off = covered_skin(body, keys, c, morphs)
    log(f"  hides {hidden.sum()} of the {len(body.faces)} triangles of bodies/{body_name}; "
        f"{(tuck > 0).sum()} vertices stay under its edges")
    for label, o in zip(["as it is", *(f"{n} at 1" for n, _, _ in keys)], off):
        through = lambda mask: int((o[mask] < 0).sum())
        all_covered = ~np.isnan(o)
        log(f"    {label}: skin through the cloth at {through(all_covered)} vertices before, "
            f"{int((o + tuck < 0)[tuck > 0].sum())} after")
    return morphs, {"body": body_name, "body_triangles": len(body.faces), "body_vertices": len(body.verts),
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
        body = load_extras(path).get("body")
        if body not in there or only_body not in (None, body):
            continue
        log(f"  garment {path.parent.name}")
        c = load_cooked(path)
        write(path, c, *fit(c, body, there[body], log))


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
    k = hg.Contract.load(group)                              # as human_group.piece does for a body
    hg.place_neck(c, float(k.heights[k.seam]), k.eyes_to_seam)
    c, _ = rigmod.conform(c, hg.load_group_skeleton(group))
    skin = np.unique(c.faces[c.face_part == base[0]])
    below = hg.to_neck(c, c.verts[skin])[:, 1] < -0.05
    return mpfb.select(c, chosen), c.verts[skin[below]]


def shorten(c, by):
    """The garment without its lowest BY metres: cut level, in the rest pose."""
    low, top = c.verts[:, 1].min(), c.verts[:, 1].max()
    if not 0 < by < top - low:
        raise SystemExit(f"--shorten {by}: the garment is {top - low:.2f} m high; give metres, such as 0.1")
    c, _, above = hg.cut(c, c.verts.copy(), low + by)
    return submesh(c, above)[0]


def find_body(skin, there, group):
    """Which of the group's bodies the person in the export has."""
    far = {n: float(np.quantile(cKDTree(load_cooked(f).verts).query(skin)[0], 0.9)) for n, f in there.items()}
    best = min(far, key=far.get) if far else None
    if best is None or far[best] > SAME_BODY:
        near = f" (the nearest, {best}, is {far[best] * 1000:.0f} mm off)" if best else ""
        raise SystemExit(f"the person in this export has none of the bodies of {group.name}{near}. A garment is made for one "
                         f"body: dress the person one of them was exported from, with the same shape.")
    return best


def save_texture(part, uv, folder, name):
    """The part's texture and normal map, as they are, at most TEX wide. Returns the files written."""
    files = []
    for src, suffix in ((part.image, ""), (part.normal_image, ".normal")):
        out = folder / f"{name}{suffix}.png"
        if src is None or (suffix and not textures.is_normal_map(src)):
            out.unlink(missing_ok=True)
            continue
        im = Image.open(src)
        if max(im.size) > TEX:
            im = im.resize([max(1, round(s * TEX / max(im.size))) for s in im.size], Image.LANCZOS)
        holes = False
        if not suffix and im.mode == "RGBA":                 # see-through only where the mesh uses it
            a = np.asarray(im)[..., 3]
            spots = ((uv % 1.0) * [a.shape[1], a.shape[0]]).astype(int).clip(0, [a.shape[1] - 1, a.shape[0] - 1])
            holes = bool((a[spots[:, 1], spots[:, 0]] < 128).any())
        folder.mkdir(parents=True, exist_ok=True)
        im.convert("RGBA" if holes else "RGB").save(out, optimize=True)
        files.append(out.name)
    return files


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--pack", required=True, help="the pack's folder, such as mods/my_clothes")
    ap.add_argument("--group", required=True, help="the group's name; any pack may define it")
    ap.add_argument("--name", required=True, help="the garment's name, such as jeans")
    ap.add_argument("--slots", required=True, help="the slots it occupies, such as legs,thighs,waist")
    ap.add_argument("--look", help="the name of its first look, such as blue_jeans (default: the garment's name)")
    ap.add_argument("--label", help='what players see, such as "Blue Jeans" (default: made from the look)')
    ap.add_argument("--part", action="append", default=[], help="the mesh to take, by part of its name in Blender")
    ap.add_argument("--shorten", type=float, metavar="METRES", help="cut this much off the bottom, such as 0.1 for a top that reaches over the hips")
    ap.add_argument("--author", required=True, help="who made the garment")
    ap.add_argument("--licence", required=True, help=f"its licence: {', '.join(LICENCES)}")
    ap.add_argument("--overwrite", action="store_true", help="replace the mesh, slots and this look of a garment that exists")
    args = ap.parse_args(argv)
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

    c, skin = load_worn(args.source, group, args.part)
    there = bodies(folders)
    body = find_body(skin, there, group)
    if args.shorten is not None:
        c = shorten(c, args.shorten)
    used = [c.parts[i] for i in np.unique(c.face_part)]
    if any(p.image is None for p in used):
        raise SystemExit(f"{', '.join(p.source for p in used if p.image is None)} has no texture")
    title = ", ".join(p.source for p in used)
    if len(used) > 1:
        c = textures.merge(c)
        used = [c.parts[i] for i in np.unique(c.face_part)]
    keep = set(range(len(c.names))) - set(c.subtree(c.bone("Neck"))) | {c.bone("Neck")}
    hg.reassign(c, sorted(keep), c.bone("Neck"))              # a garment hangs on the body's bones, not the head's
    print(f"{args.name}: {title}, {len(c.faces)} triangles, on bodies/{body}")
    write(out / "mesh.glb", c, *fit(c, body, there[body]))
    files = save_texture(used[0], c.uv, out / "textures", look)
    (out / "garment.yaml").write_text(f"slots: [{', '.join(slots)}]\n")
    label = args.label or look.replace("_", " ").capitalize()
    (out / f"{look}.yaml").write_text(yaml.safe_dump({"label": label, "texture": f"{look}.png"}, sort_keys=False, allow_unicode=True))
    hg.write_provenance(out, {"title": title, "file": Path(args.source).name, "author": args.author, "licence": args.licence,
                              "fetched": datetime.date.today().isoformat()},
                        f"taken from a character made with MPFB; put on the group's skeleton, with the sliders of bodies/{body}; "
                        f"textures at most {TEX} pixels wide" + (f"; {args.shorten:g} m cut off the bottom" if args.shorten else ""))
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
