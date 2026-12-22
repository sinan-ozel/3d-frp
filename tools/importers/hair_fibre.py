"""Fibre for a hair's neutral picture: strands and clumps drawn along the way the hair runs, ragged
see-through ends, and a roughness map, so the hair reads as hair and not as a smooth painted shell
(docs/formats/hair.md, Fibre).

  ./run hair fibre <group>/hair/<name> ...

For each hair, from textures/neutral.png and mesh.glb:

- The way the strands run, at each pixel of the picture: from the picture itself where it has strands
  (the direction it changes least, a structure tensor), and where it is flat, from the mesh: away from
  the crown, as hair falls from it.
- The fibre: noise smeared along that way (line integral convolution), fine strands STRAND wide and
  clumps CLUMP wide, in metres on the head: the picture is enlarged first if its pixels are too coarse
  for them, up to TEX. The grey picture is darkened and lightened by it and made neutral again, so its
  middle and spread stay those of every hair (hair.neutral).
  Curly hair (hair_texture: curly) is left alone: its picture draws its own curls, and straight fibre
  over them only blurs them.
- Ragged ends: where a card's edge is cut sharp, the fibre eats into it, so cards end in strands.
- Beside it, at half the picture's size: textures/neutral.roughness.png, the shine broken up strand by
  strand (the engine dulls all hair to 0.8 first), and textures/neutral.normal.png, the strands raised, so dark hair,
  whose picture hardly shows, catches the light strand by strand.

The picture is marked as done (a PNG text field), and a picture already done is left alone: run it on
the plain picture, as `./run hair` writes it.
"""

import hashlib
import sys
from pathlib import Path

import numpy as np
from PIL import Image, PngImagePlugin
from scipy import ndimage
from scipy.interpolate import griddata

sys.path.insert(0, str(Path(__file__).parent))
from character import load_cooked  # noqa: E402

STRAND = 0.0010          # metres: the width of the fine strands drawn
CLUMP = 0.0035           # metres: the width of the clumps
ALONG = 24               # strands are this many times longer than wide
MIN_PX = 1.6             # pixels: the fine strands are at least this wide, or the picture is enlarged
TEX = 2048               # the widest picture written
GRAIN = 0.16             # how much the fibre darkens and lightens the grey where the picture is plain, before
                         # it is made neutral again; where the picture has strands of its own, less
RAGGED = 0.5             # how far a card's cut edge is eaten into by the fibre
ROUGH = (0.92, 0.08)     # roughness map: middle and spread, times the engine's 0.8 for hair
BUMP = 10                # degrees: how far the normal map tilts at one spread of the fine strands
MARK = "fibre"


def done(path):
    return Image.open(path).info.get(MARK) is not None


def texel_size(c, w, h):
    """Metres on the hair per pixel of a W x H picture: the median over its triangles."""
    v, uv, f = c.verts, c.uv * [w, h], c.faces
    a3 = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1)
    e1, e2 = uv[f[:, 1]] - uv[f[:, 0]], uv[f[:, 2]] - uv[f[:, 0]]
    a2 = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    ok = (a2 > 1e-6) & (a3 > 1e-12)
    return float(np.sqrt(np.median(a3[ok] / a2[ok])))


def mesh_way(c, w, h, rows, cols):
    """At the pixels (ROWS, COLS) of a W x H picture: the doubled angle of the way away from the crown,
    as a unit vector (cos 2a, sin 2a) in picture axes (x to the right, y down)."""
    v, uv, f = c.verts, c.uv * [w, h], c.faces
    top = v[:, 1] > np.quantile(v[:, 1], 0.95)
    crown = np.array([v[top, 0].mean(), v[:, 1].max(), v[top, 2].mean()])
    dist = np.linalg.norm(v - crown, axis=1)
    p0, e1, e2 = uv[f[:, 0]], uv[f[:, 1]] - uv[f[:, 0]], uv[f[:, 2]] - uv[f[:, 0]]
    d1, d2 = dist[f[:, 1]] - dist[f[:, 0]], dist[f[:, 2]] - dist[f[:, 0]]
    det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    ok = np.abs(det) > 1e-9
    gx = np.where(ok, (d1 * e2[:, 1] - d2 * e1[:, 1]) / np.where(ok, det, 1), 0)
    gy = np.where(ok, (e1[:, 0] * d2 - e2[:, 0] * d1) / np.where(ok, det, 1), 0)
    ang = np.arctan2(gy, gx)
    dbl = np.stack([np.cos(2 * ang), np.sin(2 * ang)], 1) * np.abs(det)[:, None]
    per = np.zeros((len(v), 2))
    for k in range(3):
        np.add.at(per, f[:, k], dbl)
    per /= np.linalg.norm(per, axis=1, keepdims=True).clip(1e-12)
    out = griddata(uv, per, (cols, rows), method="linear")
    gap = np.isnan(out[:, 0])
    if gap.any():
        out[gap] = griddata(uv, per, (cols[gap], rows[gap]), method="nearest")
    return out / np.linalg.norm(out, axis=1, keepdims=True).clip(1e-12)


def picture_way(grey, sigma):
    """Per pixel: the doubled angle of the way the picture changes least, and how sure (0 to 1)."""
    gx = ndimage.sobel(ndimage.gaussian_filter(grey, 1.0), 1)
    gy = ndimage.sobel(ndimage.gaussian_filter(grey, 1.0), 0)
    jxx, jyy, jxy = (ndimage.gaussian_filter(x, sigma) for x in (gx * gx, gy * gy, gx * gy))
    # the strands run across the strongest change: its doubled angle, turned half a turn
    c2, s2 = -(jxx - jyy), -2 * jxy
    size = np.hypot(c2, s2)
    sure = size / (jxx + jyy + 1e-9)
    return np.stack([c2, s2], -1) / size[..., None].clip(1e-12), sure


def lic(noise, way, rows, cols, length):
    """NOISE smeared along WAY (unit vectors in picture axes, one per masked pixel) over LENGTH pixels
    each side, at the masked pixels (ROWS, COLS)."""
    h, w = noise.shape
    fx, fy = np.zeros((h, w)), np.zeros((h, w))
    fx[rows, cols], fy[rows, cols] = way[:, 0], way[:, 1]
    acc, n = noise[rows, cols].copy(), 1
    for sign in (1, -1):
        px, py = cols.astype(float), rows.astype(float)
        dx, dy = sign * way[:, 0], sign * way[:, 1]
        for _ in range(int(round(length))):
            px, py = (px + dx) % w, (py + dy) % h
            sx = ndimage.map_coordinates(fx, [py, px], order=1, mode="grid-wrap")
            sy = ndimage.map_coordinates(fy, [py, px], order=1, mode="grid-wrap")
            flip = np.where(sx * dx + sy * dy < 0, -1, 1)
            norm = np.hypot(sx, sy)
            keep = norm > 1e-6
            dx = np.where(keep, flip * sx / norm.clip(1e-6), dx)
            dy = np.where(keep, flip * sy / norm.clip(1e-6), dy)
            acc += ndimage.map_coordinates(noise, [py, px], order=1, mode="grid-wrap")
            n += 1
    out = acc / n
    return (out - out.mean()) / max(out.std(), 1e-9)


def fibre(im, c, seed=0, log=print):
    """(picture with fibre, roughness map, normal map) for the neutral RGBA picture IM of the hair C."""
    from hair import neutral
    im = im.convert("RGBA")
    w, h = im.size
    m_px = texel_size(c, w, h)
    scale = min(max(1.0, MIN_PX * m_px / STRAND), TEX / max(w, h))
    if scale > 1.01:
        w, h = round(w * scale), round(h * scale)
        im = im.resize((w, h), Image.LANCZOS)
        m_px /= scale
    a = np.asarray(im, float) / 255
    grey, alpha = a[..., 0], a[..., 3]
    rows, cols = np.nonzero(ndimage.binary_dilation(alpha > 0.02, iterations=3))
    fine_px, clump_px = STRAND / m_px, CLUMP / m_px
    pic, sure = picture_way(grey, max(2.0, 1.5 * fine_px))
    mesh = mesh_way(c, w, h, rows, cols)
    trust = np.clip((sure[rows, cols] - 0.15) / 0.25, 0, 1)[:, None]
    dbl = trust * pic[rows, cols] + (1 - trust) * mesh
    ang = 0.5 * np.arctan2(dbl[:, 1], dbl[:, 0])
    rng = np.random.default_rng(seed)
    way = np.stack([np.cos(ang), np.sin(ang)], 1)
    fine = lic(ndimage.gaussian_filter(rng.standard_normal((h, w)), 0.5 * fine_px), way, rows, cols, ALONG * fine_px / 2)
    clump = lic(ndimage.gaussian_filter(rng.standard_normal((h, w)), 0.5 * clump_px), way, rows, cols,
                min(ALONG * clump_px / 2, 40))
    grain = np.zeros((h, w))
    grain[rows, cols] = 0.6 * fine + 0.4 * clump
    grain = np.clip(grain / max(grain[rows, cols].std(), 1e-9), -2, 2)   # no outliers: they make dark specks
    # the picture's own detail: where it has strands, the fibre adds little
    own = np.sqrt(ndimage.gaussian_filter((grey - ndimage.gaussian_filter(grey, 1.5 * fine_px)) ** 2, 3 * fine_px))
    plain = np.clip(1 - own / 0.06, 0.25, 1)
    out = a.copy()
    out[..., :3] = (grey * (1 + GRAIN * plain * grain))[..., None]
    fine_map = np.zeros((h, w))
    fine_map[rows, cols] = fine
    reach = max(2, int(round(2 * fine_px)))
    cut = (ndimage.binary_dilation(alpha > 0.9, iterations=reach) & ndimage.binary_dilation(alpha < 0.1, iterations=reach))
    out[..., 3] = np.where(cut, np.clip(alpha - RAGGED * np.clip(fine_map, 0, None), 0, 1), alpha)
    picture = neutral(Image.fromarray(np.round(np.clip(out, 0, 1) * 255).astype(np.uint8), "RGBA"))   # no wrap past white
    half = (max(1, w // 2), max(1, h // 2))
    rough = np.clip(ROUGH[0] + ROUGH[1] * grain, 0, 1)
    rough[alpha <= 0.02] = ROUGH[0]
    rough_im = Image.fromarray(np.round(rough * 255).astype(np.uint8), "L").resize(half, Image.LANCZOS)
    height = ndimage.zoom(ndimage.gaussian_filter(fine_map / max(fine.std(), 1e-9), 0.5), (half[1] / h, half[0] / w), order=1)
    hy, hx = np.gradient(height)
    tilt = np.tan(np.radians(BUMP)) / max(np.hypot(hx, hy).std(), 1e-9)
    n = np.dstack([-hx * tilt, hy * tilt, np.ones_like(hx)])              # OpenGL: green up the picture
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    normal_im = Image.fromarray(np.round((n * 0.5 + 0.5) * 255).astype(np.uint8), "RGB")
    log(f"  {w}x{h} (x{scale:.2f}), {m_px * 1000:.2f} mm a pixel; strands {fine_px:.1f} px, clumps {clump_px:.1f} px; "
        f"{(trust > 0.5).mean():.0%} of it runs as the picture's strands, the rest away from the crown")
    return picture, rough_im, normal_im


def save(picture, rough, normal, folder):
    meta = PngImagePlugin.PngInfo()
    meta.add_text(MARK, f"STRAND {STRAND} CLUMP {CLUMP} GRAIN {GRAIN} RAGGED {RAGGED} BUMP {BUMP}")
    picture.save(folder / "textures" / "neutral.png", optimize=True, pnginfo=meta)
    rough.save(folder / "textures" / "neutral.roughness.png", optimize=True)
    normal.save(folder / "textures" / "neutral.normal.png", optimize=True)


def curly(folder):
    return "hair_texture: curly" in (folder / "hair.yaml").read_text()


def main(folders):
    made = {}                                   # the same picture in several groups is worked once
    for folder in map(Path, folders):
        pic = folder / "textures" / "neutral.png"
        if not pic.is_file() or not (folder / "mesh.glb").is_file():
            print(f"{folder}: no textures/neutral.png and mesh.glb: not a hair")
            continue
        if done(pic):
            print(f"{folder}: has its fibre already")
            continue
        if curly(folder):
            print(f"{folder}: curly: its picture keeps its own curls")
            continue
        key = hashlib.md5(pic.read_bytes()).hexdigest()
        print(f"{folder}:")
        if key not in made:
            made[key] = fibre(Image.open(pic), load_cooked(folder / "mesh.glb"))
        else:
            print("  the same picture as a hair before: its fibre again")
        save(*made[key], folder)


if __name__ == "__main__":
    main(sys.argv[1:])
