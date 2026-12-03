"""Shared helpers: load a textured mesh, sample textures, encode normals.

UV convention inside these tools: trimesh's, origin bottom-left (it flips glTF's V on load),
so a texture row is (1 - v) * height for glTF and OBJ alike.
"""

import numpy as np
import trimesh
from PIL import Image


def load_mesh(path, name=None):
    """One mesh with UVs from a glTF/GLB/OBJ/PLY file, scene transforms applied.

    name: substring of the mesh or node name to pick; default is the largest mesh with UVs.
    Skinned meshes load in their bind pose.
    """
    scene = trimesh.load(path, force="scene", process=False)
    candidates = []
    for node in scene.graph.nodes_geometry:
        transform, geom_name = scene.graph[node]
        geom = scene.geometry[geom_name]
        uv = getattr(geom.visual, "uv", None)
        if not isinstance(geom, trimesh.Trimesh) or uv is None or len(uv) != len(geom.vertices):
            continue
        if name and name.lower() not in f"{node} {geom_name}".lower():
            continue
        mesh = geom.copy()
        mesh.apply_transform(transform)
        candidates.append((len(mesh.faces), f"{node}/{geom_name}", mesh))
    if not candidates:
        raise SystemExit(f"{path}: no mesh with UVs" + (f" matching '{name}'" if name else ""))
    candidates.sort(key=lambda c: -c[0])
    faces, label, mesh = candidates[0]
    print(f"  {path}: using '{label}' ({faces} triangles)"
          + (f"; others: {', '.join(c[1] for c in candidates[1:6])}" if len(candidates) > 1 else ""))
    return mesh


def uv_of(mesh):
    return np.asarray(mesh.visual.uv, dtype=np.float64)


def load_texture(path):
    """RGB(A) float array in [0, 1]. Reads PNG, JPG, TGA and DDS (BC1-BC7) through Pillow."""
    img = Image.open(path)
    img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    return np.asarray(img, dtype=np.float32) / 255.0


def save_texture(path, rgb):
    mode = "RGBA" if rgb.shape[2] == 4 else "RGB"
    Image.fromarray(np.clip(rgb * 255 + 0.5, 0, 255).astype(np.uint8), mode).save(path, optimize=True)


def sample(tex, uv):
    """Bilinear sample at UVs (bottom-left origin), wrapping."""
    h, w = tex.shape[:2]
    x = (uv[:, 0] % 1.0) * w - 0.5
    y = (1.0 - uv[:, 1] % 1.0) * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    x0, x1 = x0 % w, (x0 + 1) % w
    y0, y1 = y0 % h, (y0 + 1) % h
    return (tex[y0, x0] * (1 - fx) * (1 - fy) + tex[y0, x1] * fx * (1 - fy)
            + tex[y1, x0] * (1 - fx) * fy + tex[y1, x1] * fx * fy)


def face_tangents(mesh):
    """Per-face tangent (direction of +u) and bitangent (+v) in object space."""
    uv = uv_of(mesh)[mesh.faces]
    p = mesh.vertices[mesh.faces]
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    d1, d2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    det = np.where(np.abs(det) < 1e-12, 1e-12, det)[:, None]
    t = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det
    b = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / det
    return t, b


def orthonormal_frame(n, t, b):
    """Gram-Schmidt: unit normal, tangent and bitangent with the handedness of b."""
    n = n / np.linalg.norm(n, axis=1, keepdims=True).clip(1e-12)
    t = t - n * np.sum(n * t, axis=1, keepdims=True)
    t = t / np.linalg.norm(t, axis=1, keepdims=True).clip(1e-12)
    sign = np.sign(np.sum(np.cross(n, t) * b, axis=1, keepdims=True))
    sign[sign == 0] = 1
    return n, t, np.cross(n, t) * sign


def dilate(img, filled, steps):
    """Grow filled texels into empty ones, so mip-mapping does not bleed background into seams."""
    img, filled = img.copy(), filled.copy()
    for _ in range(steps):
        acc = np.zeros_like(img)
        cnt = np.zeros(filled.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            m = np.roll(filled, (dy, dx), (0, 1))
            acc += np.roll(img, (dy, dx), (0, 1)) * m[..., None]
            cnt += m
        grow = ~filled & (cnt > 0)
        img[grow] = acc[grow] / cnt[grow][:, None]
        filled = filled | grow
    return img, filled
