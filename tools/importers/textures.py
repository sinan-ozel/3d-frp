"""Several textures into one: a piece of a group has a single texture (its face or skin), while a
source such as an MPFB character has one for each of its meshes (skin, eyes, hair, underwear)."""

import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_dilation

import human_group as hg
from character import Part, submesh

PAD = 8                      # texels kept around each part's crop, filled from its edge
KEEP = 256                   # a part's longer side is never shrunk below this
DENSITY = 2.0                # a part may be this many times as sharp as the main one (texels per metre)
CLEAR = 0.1                  # alpha under this is see-through


def is_normal_map(path):
    """Some sources put a grey height map where a normal map belongs: a normal map is mostly blue."""
    a = np.asarray(Image.open(path).convert("RGB").resize((32, 32)), float).reshape(-1, 3).mean(0)
    return a[2] > 180 and abs(a[0] - 128) < 40 and abs(a[1] - 128) < 40


def drop_clear(c):
    """c without the triangles whose texture is see-through all over (a cornea over the eye)."""
    gone = np.zeros(len(c.faces), bool)
    for i, p in enumerate(c.parts):
        mine = np.flatnonzero(c.face_part == i)
        if p.image is None or not p.alpha or not len(mine):
            continue
        im = Image.open(p.image)
        if im.mode != "RGBA":
            continue
        alpha = np.asarray(im)[..., 3] / 255
        h, w = alpha.shape
        corners = c.uv[c.faces[mine]]
        spots = np.concatenate([corners, corners.mean(1, keepdims=True), (corners + np.roll(corners, 1, 1)) / 2], 1) % 1.0
        a = alpha[(spots[..., 1] * h).astype(int).clip(0, h - 1), (spots[..., 0] * w).astype(int).clip(0, w - 1)]
        gone[mine[(a < CLEAR).all(1)]] = True
    return submesh(c, ~gone)[0] if gone.any() else c


def merge(c):
    """c with its textured parts on one new texture (and one normal map, if any part has one). Each
    part's texture is cropped to what it uses; parts much sharper than the main one are shrunk.
    Flat-coloured parts are left as they are."""
    parts = [i for i, p in enumerate(c.parts) if p.image is not None and (c.face_part == i).any()]
    if len(parts) < 2:
        return c
    uv, crops = c.uv.copy(), []
    main = max(parts, key=lambda i: (c.face_part == i).sum())
    density = {}
    for i in parts:
        f = c.faces[c.face_part == i]
        verts = np.unique(f)
        uv[verts] -= np.floor(uv[verts].min(0) + 1e-6)
        if uv[verts].max() > 1.001:
            print(f"  note: the texture of '{c.parts[i].name}' repeats; only its first tile is used")
            uv[verts] = uv[verts].clip(0, 1)
        im = Image.open(c.parts[i].image)
        p, t = c.verts[f], uv[f] * im.size
        cross = lambda a, b: a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
        area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum()
        texels = np.abs(cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])).sum()
        density[i] = np.sqrt(texels / max(area, 1e-9))
    for i in parts:
        p = c.parts[i]
        f = c.faces[c.face_part == i]
        verts = np.unique(f)
        im = Image.open(p.image)
        size = np.array(im.size)
        lo, hi = np.floor(uv[verts].min(0) * size).astype(int), np.ceil(uv[verts].max(0) * size).astype(int)
        hi = np.maximum(hi, lo + 1)
        shrink = min(1.0, DENSITY * density[main] / density[i])
        shrink = max(shrink, min(1.0, KEEP / (hi - lo).max()))
        inner = np.maximum(np.round((hi - lo) * shrink).astype(int), 1)
        box = tuple(int(v) for v in (*lo, *hi))
        cut = p.alpha and im.mode == "RGBA"
        rgba = np.asarray(im.convert("RGBA").crop(box).resize(tuple(inner), Image.LANCZOS), np.float32) / 255
        mask = Image.new("L", tuple(inner), 0)
        draw = ImageDraw.Draw(mask)
        for tri in (uv[f] * size - lo) / (hi - lo) * inner:
            draw.polygon([tuple(q) for q in tri], fill=255)
        used = binary_dilation(np.asarray(mask) > 0)
        solid = used & (rgba[..., 3] > 0.3) if cut else used          # see-through texels are often black
        rgb = hg.fill(rgba[..., :3], solid)
        alpha = rgba[..., 3:] if cut else np.ones_like(rgba[..., :1])
        tile = np.pad(np.concatenate([rgb, alpha], -1), ((PAD, PAD), (PAD, PAD), (0, 0)), mode="edge")
        normal = None
        if p.normal_image is not None and is_normal_map(p.normal_image):
            nm = Image.open(p.normal_image).convert("RGB").resize(tuple(size)).crop(box).resize(tuple(inner), Image.LANCZOS)
            normal = np.pad(np.asarray(nm, np.float32) / 255, ((PAD, PAD), (PAD, PAD), (0, 0)), mode="edge")
        uv[verts] = (uv[verts] * size - lo) / (hi - lo) * inner + PAD            # texels within the tile
        crops.append((i, verts, tile, normal))
    # shelves: tallest first, in rows as wide as the widest part or a square of them all
    crops.sort(key=lambda x: -x[2].shape[0])
    width = max(max(t.shape[1] for _, _, t, _ in crops), int(np.sqrt(sum(t.shape[0] * t.shape[1] for _, _, t, _ in crops)) * 1.1))
    x = y = row = 0
    places = []
    for _, _, t, _ in crops:
        if x + t.shape[1] > width:
            x, y, row = 0, y + row, 0
        places.append((x, y))
        x, row = x + t.shape[1], max(row, t.shape[0])
    height = y + row
    sheet = np.zeros((height, width, 4), np.float32)
    sheet[..., 3] = 1
    normals = np.tile(np.float32([0.5, 0.5, 1.0]), (height, width, 1)) if any(n is not None for *_, n in crops) else None
    for (i, verts, t, n), (x, y) in zip(crops, places):
        sheet[y:y + t.shape[0], x:x + t.shape[1]] = t
        if n is not None:
            normals[y:y + t.shape[0], x:x + t.shape[1]] = n
        uv[verts] = (uv[verts] + [x, y]) / [width, height]
    folder = Path(tempfile.mkdtemp(prefix="atlas_"))
    holes = bool((sheet[..., 3] < 0.99).any())
    image = (sheet.clip(0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(image if holes else image[..., :3]).save(folder / "colour.png")
    if normals is not None:
        Image.fromarray((normals.clip(0, 1) * 255 + 0.5).astype(np.uint8)).save(folder / "normal.png")
    c.uv = uv
    sheet_part = Part(name=c.parts[main].name, image=folder / "colour.png",
                      normal_image=folder / "normal.png" if normals is not None else None, alpha=holes)
    merged, roles = np.isin(c.face_part, parts), ["", "inner", "hair"]       # still told apart, on one image
    role = np.array([roles.index(p.role) for p in c.parts])[c.face_part]
    first = len(c.parts)
    c.parts = list(c.parts) + [replace(sheet_part, name=r or sheet_part.name, role=r) for r in roles]
    c.face_part = np.where(merged, first + role, c.face_part)
    print(f"  {len(parts)} textures merged into one, {width} x {height}")
    return c
