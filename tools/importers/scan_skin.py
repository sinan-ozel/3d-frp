"""A skin for a group's body from a whole scanned person, clothes and all (docs/formats/body_contract.md).

  ./run scan_skin SOURCE.glb --group GROUP --name NAME [--body young_human] [--facing DEGREES]

A scanned person's body cannot join the group as it is: the body contract allows it 4 mm outside the
reference body, and a scan in its own clothes, shape and pose is far from that. What does come across
is how they look. The group's body keeps its mesh, skeleton, weights and sliders, and gets a new
skin (GROUP/skins/NAME.png), to wear with `skin: NAME` in an NPC file:

- the trunk and legs (shirt, shorts, belly, knees) take the scan's colours. Both bodies are measured
  as tools/importers/takeoff.py measures them, and each point of ours looks up the scan at the same
  height (matched at the feet, the waist, the bust and the neck) and the same direction from the middle;
- the arms, hands, neck and the strip of the neck band keep the body's own skin, tinted to the colour
  of the scan's bare skin. Arms hang in too many ways to be found reliably.

Clothes painted into a skin do not move as cloth: only tight clothes (a tank top, shorts) look right.
A scan's long hair lying on the back is painted there too: use scans with short hair, or hair in front.
SOURCE needs a license.txt next to it (CC0, CC-BY or CC-BY-SA), as for heads.
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import trimesh
import yaml
from PIL import Image
from scipy.ndimage import distance_transform_edt, median_filter
from scipy.spatial import cKDTree

import human_group as hg
import rig as rigmod
import takeoff as tk
import textures
from character import load_cooked
from meshio import sample

TRUNK_BONES = ("Hips", "Spine", "Chest", "UpperChest", "Breast", "UpperLeg", "LowerLeg", "Foot", "Toes", "Butt")
HAND = 21            # directions round the body (of takeoff.ANGLES) an outline is evened over: wider than a hand
HAIR_SPREAD = 0.06   # the least spread of the hair's colour counted on (RGB, 0-1)
NAPE = 0.1           # metres below the neck where hair may lie on the scan's back
NOT_TRUNK = ("Shoulder", "Arm", "Hand", "Neck", "Head", "Thumb", "Index", "Middle", "Ring", "Little")


def rasterize(uv, faces, w, h):
    """Texel centres covered by each UV triangle of a w x h texture: (ys, xs, face, barycentrics)."""
    px = np.stack([uv[:, 0] * w - 0.5, uv[:, 1] * h - 0.5], -1)[faces]
    lo = np.floor(px.min(1)).astype(int)
    hi = np.ceil(px.max(1)).astype(int)
    out = [[], [], [], []]
    for f in range(len(faces)):
        xs, ys = np.meshgrid(np.arange(max(lo[f, 0], 0), min(hi[f, 0] + 1, w)), np.arange(max(lo[f, 1], 0), min(hi[f, 1] + 1, h)))
        if not xs.size:
            continue
        p = np.c_[xs.ravel(), ys.ravel()].astype(float)
        a, b, c = px[f]
        m = np.array([[b[0] - a[0], c[0] - a[0]], [b[1] - a[1], c[1] - a[1]]])
        if abs(np.linalg.det(m)) < 1e-12:
            continue
        st = np.linalg.solve(m, (p - a).T).T
        bary = np.c_[1 - st.sum(1), st]
        ok = (bary >= -1e-6).all(1)
        out[0].append(ys.ravel()[ok]); out[1].append(xs.ravel()[ok])
        out[2].append(np.full(ok.sum(), f)); out[3].append(bary[ok])
    return tuple(np.concatenate(o) for o in out)


def trunk_share(body):
    """Per vertex: how much of its weight is on the trunk and legs (not arms, neck or head)."""
    dense = rigmod.dense_weights(body.joints, body.weights, len(body.names))
    keep = np.array([not any(k in n for k in NOT_TRUNK) for n in body.names])
    return dense[:, keep].sum(1)


def skin_like(col):
    s = col.sum(1).clip(1e-3)
    r, g, b = (col / s[:, None]).T
    return (col.mean(1) > 0.2) & (r > g) & (g > b) & (r > 0.36) & (r < 0.52)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--group", required=True, help="the group's folder, such as packs/core/groups/male_medium_humanoid_m")
    ap.add_argument("--name", required=True)
    ap.add_argument("--body", help="the body and skin to start from (default: the group's only body)")
    ap.add_argument("--facing", type=float, default=0.0, help="degrees the person is turned from facing +Z")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    group, source = Path(args.group), Path(args.source)
    bodies = sorted(p.name for p in (group / "bodies").iterdir() if (p / "mesh.glb").exists())
    ref = args.body or (bodies[0] if len(bodies) == 1 else None)
    if ref not in bodies:
        raise SystemExit(f"{group} has the bodies {', '.join(bodies)}: pick one with --body")
    out = group / "skins" / f"{args.name}.png"
    if out.exists() and not args.overwrite:
        raise SystemExit(f"{out} exists: give another --name, or --overwrite")
    prov = hg.provenance(source, local=hg.is_local(group))

    body = load_cooked(group / "bodies" / ref / "mesh.glb")
    base = np.asarray(Image.open(group / "skins" / f"{ref}.png").convert("RGB"), np.float32) / 255
    h, w = base.shape[:2]

    scan = textures.merge(textures.drop_clear(hg.load_unrigged(source)))
    used = np.bincount(scan.face_part, minlength=len(scan.parts))
    image_of = scan.parts[int(np.argmax(used))].image
    scan_img = np.asarray(Image.open(image_of).convert("RGB"), np.float32) / 255
    a = np.radians(-args.facing)
    scan.verts = scan.verts @ np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]).T

    # both bodies measured alike (takeoff.py)
    ours = tk.surface(body)
    of, oaxis, owidth, otrunk, opit = tk.measure(ours)
    om = tk.marks(of, ours, otrunk, owidth, opit, top=body.verts[:, 1].max() - 0.01)
    mesh = trimesh.Trimesh(scan.verts, scan.faces, process=False)
    pts, fi = trimesh.sample.sample_surface(mesh, tk.SAMPLES, seed=7)
    bary = trimesh.triangles.points_to_barycentric(mesh.triangles[fi], pts)
    uv = np.einsum("nk,nkj->nj", bary, scan.uv[scan.faces[fi]])
    pcol = sample(scan_img, np.c_[uv[:, 0], 1 - uv[:, 1]])
    s = (om[3] + 0.25) / np.ptp(pts[:, 1])
    for _ in range(2):
        f0, _, wd, tr, pit = tk.measure(pts * s)
        s *= om[3] / tk.marks(f0, pts * s, tr, wd, pit)[3]
    pts = pts * s + np.array([np.median(ours[:, 0]) - s * np.median(pts[:, 0]), of - s * pts[:, 1].min(),
                              np.median(ours[:, 2]) - s * np.median(pts[:, 2])])
    tf, taxis, twidth, ttrunk, tpit = tk.measure(pts)
    tm = tk.marks(tf, pts, ttrunk, twidth, tpit)
    print(f"  the scan: waist, bust, neck at {', '.join(f'{m:.2f}' for m in tm[1:])} m; "
          f"the body at {', '.join(f'{m:.2f}' for m in om[1:])} m (scaled {s:.3f})")
    # hands resting on the hips stand out of the outline: the outline, evened round the body, is under them
    rt = median_filter(tk.radii(pts, ttrunk, tf, taxis), size=(5, HAND), mode="wrap")
    tree = cKDTree(pts[ttrunk])
    tcol = pcol[ttrunk]

    # each texel of the body's trunk and legs: the scan's colour at the same height and direction
    ys, xs, face, bc = rasterize(body.uv, body.faces, w, h)
    q = np.einsum("nk,nkj->nj", bc, body.verts[body.faces[face]])
    share = np.einsum("nk,nk->n", bc, trunk_share(body)[body.faces[face]])
    hh = q[:, 1] - of
    ht = np.interp(hh, om, tm)
    ko, kt = hh / tk.SLICE, ht / tk.SLICE
    co = np.c_[np.interp(ko, np.arange(len(oaxis)), oaxis[:, 0]), np.interp(ko, np.arange(len(oaxis)), oaxis[:, 1])]
    ct = np.c_[np.interp(kt, np.arange(len(taxis)), taxis[:, 0]), np.interp(kt, np.arange(len(taxis)), taxis[:, 1])]
    d = q[:, [0, 2]] - co
    ang = np.arctan2(d[:, 0], d[:, 1])
    r = tk.at(rt, kt, ang)
    look = np.c_[ct[:, 0] + r * np.sin(ang), tf + ht, ct[:, 1] + r * np.cos(ang)]
    dist, j = tree.query(look, workers=-1)
    col = tcol[j]
    blend = np.clip((share - 0.5) / 0.4, 0, 1) * np.clip((0.03 - dist) / 0.02, 0, 1)
    # next to the neck the scan has hair over the nape: only its skin is taken there
    blend *= np.where(hh > om[3] - NAPE, skin_like(col), 1.0)
    bare = skin_like(col) & (blend > 0.9)
    if bare.sum() < 200:
        raise SystemExit("too little bare skin found on the scan's trunk and legs to tint the arms by")
    tint = np.median(col[bare], 0) / np.median(base[ys[bare], xs[bare]], 0).clip(1e-3)
    print(f"  {(blend > 0.9).mean():.0%} of the body's texels from the scan; the rest the body's own skin, tinted by "
          f"{np.round(tint, 2).tolist()}")
    # a band round the body that is almost all cloth, with spots of skin: those are the scan's hands
    ring = np.clip((hh / 0.02).astype(int), 0, None)
    taken = blend > 0.5
    skinny = skin_like(col)
    frac = np.bincount(ring[taken], skinny[taken], minlength=ring.max() + 1) / np.maximum(np.bincount(ring[taken], minlength=ring.max() + 1), 1)
    hands = taken & skinny & (frac[ring] < 0.2)
    # long hair lying on the back, from the shoulder blades up: the colour of the hair on the crown
    crown = pcol[pts[:, 1] > tf + tm[3] + 0.12]
    hair = np.zeros(len(col), bool)
    if len(crown) > 100:
        mean, cov = crown.mean(0), np.cov(crown.T) + np.eye(3) * HAIR_SPREAD ** 2
        md = np.sqrt(np.einsum("ni,ij,nj->n", col - mean, np.linalg.inv(cov), col - mean))
        upper_back = taken & (np.cos(ang) < -0.2) & (hh > om[2] - 0.08) & ~skinny
        hair = upper_back & (md < 4)
        if hair.sum() > 0.2 * max(upper_back.sum(), 1):
            # much of it is hair: the whole upper back, where it is not skin, is the cloth of the front
            front = taken & (np.cos(ang) > 0.5) & ~skinny
            for r in np.unique(ring[upper_back]):
                here = front & (ring == r)
                if here.sum() > 20:
                    col[upper_back & (ring == r)] = np.median(col[here], 0)
            hair = np.zeros(len(col), bool)
            print(f"  hair lies on the scan's back: {upper_back.sum()} texels there take the cloth of the front")
    bad = hands | hair
    if bad.any():
        good = np.zeros((h, w), bool)
        good[ys[taken & ~bad], xs[taken & ~bad]] = True
        grid = np.zeros((h, w, 3), np.float32)
        grid[ys, xs] = col
        _, (iy, ix) = distance_transform_edt(~good, return_indices=True)
        col[bad] = grid[iy[ys[bad], xs[bad]], ix[ys[bad], xs[bad]]]
        print(f"  {hands.sum()} texels of hands on the clothes and {hair.sum()} of hair on the back painted over")
    img = (base * tint).clip(0, 1)
    img[ys, xs] = blend[:, None] * col + (1 - blend[:, None]) * img[ys, xs]
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((img * 255).round().astype(np.uint8)).save(out, optimize=True)
    pfile = group / "skins" / "provenance.yaml"
    entries = yaml.safe_load(pfile.read_text()) if pfile.exists() else {}
    entries[out.name] = {**prov, "changes": f"the trunk and legs of the scanned person, clothes and all, painted onto the UVs "
                                             f"of bodies/{ref} by tools/importers/scan_skin.py; the rest is skins/{ref}.png, "
                                             f"tinted to the scan's bare skin"}
    pfile.write_text(yaml.safe_dump(entries, sort_keys=False, allow_unicode=True, width=80))
    print(f"wrote {out}; wear it with skin: {args.name}")


if __name__ == "__main__":
    main()
