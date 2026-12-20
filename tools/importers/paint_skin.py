"""Paints tight clothes into a skin, so that the person wears them without a mesh (docs/mpfb.md).

  ./run paint_skin GROUP/skins/young_human.png --body GROUP/bodies/young_human CLOTHES.mhclo ...
                   [--colour "#5d6470"] [--out other.png] [--smooth-chest]

Only the outline of the clothes is used: what they cover becomes plain cloth in one colour, with a
hem. Nothing of the skin under it is left in the picture. It works on every skin of the body, whatever
its complexion. Painting again covers what was painted before only where the new clothes reach.

The body's mesh keeps its anatomy. --smooth-chest rounds off the nipples in the body's mesh.glb, as a
bra would; no other point moves, and garments made for the body still fit. Once per body is enough.
"""

import argparse
import json
import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import scipy.sparse as sp
import yaml
from PIL import Image, ImageColor
from scipy import ndimage
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

import garment
import sliders as sl
from character import load_cooked, load_morphs, weld
from gltfio import Gltf
from uv_transfer import rasterize

OUT = 0.06               # metres: cloth this far straight out of the skin still covers it
STEP = 0.002             # metres: how finely the way out is looked along
NEAR = 0.004             # metres: how near that line the cloth must pass
SMOOTH = 0.007           # metres: evens the outline
TIP = 0.045              # metres: how far round the tip of each breast --smooth-chest reaches
FLAT = 0.03              # metres: rounder the smaller it is
HEM = 0.008              # metres
PAINTED = "; painted on by tools/importers/paint_skin.py, in the outline of: "
WEAVE = 0.035            # how much the cloth's brightness varies


def covered_texels(body, cloth, size):
    """(a mask of the texels that the body uses, a mask of those under the cloth), SIZE pixels square."""
    uv = np.c_[body.uv[:, 0], 1 - body.uv[:, 1]]
    y, x, f, b = rasterize(SimpleNamespace(faces=body.faces, visual=SimpleNamespace(uv=uv)), size)
    normals = sl.smooth_normals(body.verts, body.faces)
    p = (body.verts[body.faces[f]] * b[..., None]).sum(1)
    n = (normals[body.faces[f]] * b[..., None]).sum(1)
    n /= np.linalg.norm(n, axis=1, keepdims=True).clip(1e-9)
    samples, facing = garment.cloth_samples(cloth.verts, cloth.faces)
    tree = cKDTree(samples)
    under = np.zeros(len(p), bool)
    for step in np.arange(-STEP * 3, OUT, STEP):             # from just inside the skin, outwards
        left = np.flatnonzero(~under)
        far, hit = tree.query(p[left] + step * n[left], distance_upper_bound=NEAR)
        ok = np.isfinite(far)
        ok[ok] = (facing[hit[ok]] * n[left][ok]).sum(1) > 0
        under[left[ok]] = True
    hidden = garment.covered_skin(body, [], cloth, [])[0]      # folds of the body that the cloth spans
    under |= hidden[f]
    used, mask = np.zeros((size, size), bool), np.zeros((size, size), bool)
    used[y, x] = True
    mask[y[under], x[under]] = True
    return used, mask


def paint(image, body, cloth, colour):
    """IMAGE, an RGB picture, with CLOTH painted on."""
    size = max(image.size)
    used, mask = covered_texels(body, cloth, size)
    # outside the body's patches, go by the nearest one: their edges are no hem
    near = ndimage.distance_transform_edt(~used, return_distances=False, return_indices=True)
    e = body.verts[body.faces]
    t = body.uv[body.faces] * size
    cross = lambda a, b: np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum()
    per_metre = np.sqrt(cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) / np.linalg.norm(np.cross(e[:, 1] - e[:, 0], e[:, 2] - e[:, 0]), axis=1).sum())
    soft = ndimage.gaussian_filter(mask[tuple(near)].astype(float), SMOOTH * per_metre)
    inside = soft > 0.5
    soft = ((soft - 0.5) * 8 + 0.5).clip(0, 1)
    deep = ndimage.distance_transform_edt(inside) / per_metre
    shade = 1 + WEAVE * ndimage.gaussian_filter(np.random.default_rng(5).standard_normal((size, size)), 0.8) * 2
    shade *= np.where(deep < HEM, 0.82, 1.0) * np.where(np.abs(deep - HEM) < 0.0012, 0.8, 1.0)
    cloth_rgb = np.array(ImageColor.getrgb(colour), float) * shade[..., None]
    fit = lambda a: np.asarray(Image.fromarray(a).resize(image.size, Image.BILINEAR))
    alpha = fit((soft * 255).astype(np.uint8))[..., None] / 255
    cloth_rgb = fit(cloth_rgb.clip(0, 255).astype(np.uint8))
    return Image.fromarray((np.asarray(image) * (1 - alpha) + cloth_rgb * alpha).round().astype(np.uint8))


def smooth_chest(path):
    """Round off the tips of the breasts in the body at PATH, the same way in the shape of each slider."""
    g, c = Gltf(path), load_cooked(path)
    welded, places = weld(c.verts)
    chest = np.flatnonzero(np.abs(places[:, 1] / places[:, 1].max() - 0.79) < 0.1)     # of the height up to the neck
    inner = np.zeros(len(places), bool)
    for side in (1, -1):
        half = chest[(places[chest, 0] * side > 0.03) & (places[chest, 0] * side < 0.16)]
        tip = places[half[places[half, 2].argmax()]]
        inner |= np.linalg.norm(places - tip, axis=1) < TIP
    f = welded[c.faces]
    area, rows, cols, pull = np.zeros(len(places)), [], [], []
    for k in range(3):                                       # each corner pulls the edge across from it by its cotangent
        o, p, q = f[:, k], f[:, (k + 1) % 3], f[:, (k + 2) % 3]
        u, w = places[p] - places[o], places[q] - places[o]
        twice = np.linalg.norm(np.cross(u, w), axis=1).clip(1e-12)
        np.add.at(area, o, twice / 6)
        rows += [p, q]
        cols += [q, p]
        pull += [((u * w).sum(1) / twice / 2).clip(0.01)] * 2
    a = sp.coo_matrix((np.concatenate(pull), (np.concatenate(rows), np.concatenate(cols))), (len(places),) * 2).tocsr()
    lap = sp.diags(np.asarray(a.sum(1)).ravel()) - a
    bend = (lap @ sp.diags(1 / area) @ lap + lap / FLAT ** 2).tocsr()[inner]      # a stretched, springy sheet
    solve = splu(bend[:, inner].tocsc()).solve
    blob = bytearray(g.blobs[0])

    def put(index, values):
        acc = g.json["accessors"][index]
        view = g.json["bufferViews"][acc["bufferView"]]
        at = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        data = values.astype("<f4")
        blob[at:at + data.nbytes] = data.tobytes()
        if "min" in acc:
            acc["min"], acc["max"] = data.min(0).tolist(), data.max(0).tolist()

    def evened(values):                                      # one value per vertex in, the same out
        v = np.zeros((len(places), 3))
        v[welded] = values
        v[inner] = solve(-(bend[:, ~inner] @ v[~inner]))
        return np.where(inner[welded][:, None], v[welded], values)

    prim = g.json["meshes"][0]["primitives"][0]
    old_n, verts = g.accessor(prim["attributes"]["NORMAL"]), evened(c.verts)
    edge = np.zeros(len(places), bool)
    edge[f[inner[f].any(1)]] = True                          # normals change one ring further out
    normals = np.where(edge[welded][:, None], sl.smooth_normals(verts, c.faces), old_n)
    put(prim["attributes"]["POSITION"], verts)
    put(prim["attributes"]["NORMAL"], normals)
    for target, (_, d, dn) in zip(prim.get("targets", []), load_morphs(path)):
        d = evened(d)
        put(target["POSITION"], d)
        put(target["NORMAL"], np.where(edge[welded][:, None], sl.smooth_normals(verts + d, c.faces) - normals, dn))
    text = json.dumps(g.json, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    Path(path).write_bytes(struct.pack("<4sIIII", b"glTF", 2, 28 + len(text) + len(blob), len(text), 0x4E4F534A) + text
                           + struct.pack("<II", len(blob), 0x004E4942) + blob)
    print(f"smoothed {inner.sum()} points of {path}, the farthest by {np.linalg.norm(verts - c.verts, axis=1).max() * 1000:.1f} mm")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("skin")
    ap.add_argument("clothes", nargs="+")
    ap.add_argument("--body", required=True)
    ap.add_argument("--colour", default="#5d6470")
    ap.add_argument("--out", help="default: the skin itself")
    ap.add_argument("--smooth-chest", action="store_true")
    args = ap.parse_args()
    body = Path(args.body)
    group = body.parent.parent
    cloth, _ = garment.load_download(args.clothes, group, body / "mesh.glb")
    out = Path(args.out or args.skin)
    paint(Image.open(args.skin).convert("RGB"), load_cooked(body / "mesh.glb"), cloth, args.colour).save(out, optimize=True)
    credits = out.parent / "provenance.yaml"
    if credits.exists() and out.name in (about := yaml.safe_load(credits.read_text(encoding="utf-8"))):
        about[out.name]["changes"] = about[out.name]["changes"].split(PAINTED)[0] + PAINTED + ", ".join(Path(c).stem for c in args.clothes)
        owed = []
        for c in args.clothes:
            by = Path(c).parent / "credits.yaml"
            by = yaml.safe_load(by.read_text(encoding="utf-8")) if by.exists() else {}
            if not by.get("licence", "CC0").startswith("CC0"):
                owed.append(f"{by['title']} (outline of the painted underwear) by {by['author']}, {by['licence']}, {by['source']}")
        kept = [c for c in about[out.name].get("credits", []) if "(outline of the painted underwear)" not in c] + owed
        about[out.name].pop("credits", None)
        if kept:
            about[out.name]["credits"] = kept
            about[out.name]["licence"] = "CC0-1.0, except the assets under credits"
        credits.write_text(yaml.safe_dump(about, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"wrote {out}")
    if args.smooth_chest:
        smooth_chest(body / "mesh.glb")


if __name__ == "__main__":
    main()
