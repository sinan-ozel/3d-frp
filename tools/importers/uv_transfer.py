"""Re-bake textures from one mesh's UV layout onto another's.

Use it to bring a skin, face or body texture made for one character (a Skyrim CBBE or UNP body,
a MakeHuman body, a Sketchfab model) onto a group's reference mesh. Both meshes must have roughly
the same shape; they are aligned first (bounding box, then rigid ICP), and every texel of the
target takes its value from the nearest point on the source surface.

  ./run uv_transfer SOURCE_MESH TARGET_MESH [maps] [options]

Maps (repeatable), paths relative to the repository:
  --color IN OUT            colour, alpha kept
  --normal IN OUT           tangent-space normal map (OpenGL, green up)
  --normal-model IN OUT     model-space normal map, as on vanilla Skyrim bodies (_msn)
Output normal maps are tangent space, OpenGL convention, which Godot expects.

Meshes: glTF, GLB, OBJ or PLY. A Skyrim NIF needs converting first: in NifSkope,
File > Export > Export .OBJ (see docs/asset_sources.md).
"""

import argparse

import numpy as np
import trimesh
from scipy.spatial import cKDTree

from meshio import (dilate, face_tangents, load_mesh, load_texture, orthonormal_frame,
                    sample, save_texture, uv_of)


def rotation(spec):
    """'x:-90,y:180' -> 3x3 matrix, applied left to right."""
    r = np.eye(3)
    for part in filter(None, (spec or "").split(",")):
        axis, deg = part.split(":")
        a = np.radians(float(deg))
        c, s = np.cos(a), np.sin(a)
        m = {"x": [[1, 0, 0], [0, c, -s], [0, s, c]],
             "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
             "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis.strip().lower()]
        r = np.array(m) @ r
    return r


def axes_matrix(spec):
    """'x,-z,y' -> matrix taking decoded (r, g, b) to object (x, y, z)."""
    m = np.zeros((3, 3))
    for channel, ax in enumerate(spec.split(",")):
        ax = ax.strip().lower()
        sign = -1.0 if ax.startswith("-") else 1.0
        m["xyz".index(ax[-1]), channel] = sign
    return m


def align(src_pts, tgt_pts, mode, iterations=30):
    """Similarity transform (scale, R, t) taking source points onto target points."""
    lo_s, hi_s = src_pts.min(0), src_pts.max(0)
    lo_t, hi_t = tgt_pts.min(0), tgt_pts.max(0)
    scale, rot, trans = 1.0, np.eye(3), np.zeros(3)
    if mode in ("bbox", "icp"):
        scale = (hi_t[1] - lo_t[1]) / max(hi_s[1] - lo_s[1], 1e-12)     # match heights (Y up)
        trans = (lo_t + hi_t) / 2 - scale * (lo_s + hi_s) / 2
    if mode == "icp":
        tree = cKDTree(tgt_pts)
        for _ in range(iterations):
            moved = scale * src_pts @ rot.T + trans
            d, idx = tree.query(moved, workers=-1)
            keep = d <= np.quantile(d, 0.9)                             # trim outliers
            a, b = moved[keep], tgt_pts[idx[keep]]
            ca, cb = a.mean(0), b.mean(0)
            u, _, vt = np.linalg.svd((a - ca).T @ (b - cb))
            dr = vt.T @ u.T
            if np.linalg.det(dr) < 0:
                vt[-1] *= -1
                dr = vt.T @ u.T
            rot, trans = dr @ rot, dr @ (trans - ca) + cb
    return scale, rot, trans


def rasterize(mesh, size):
    """Every texel centre covered by the mesh's UV triangles: (pixel ys, xs, face, barycentrics)."""
    uv = uv_of(mesh)[mesh.faces]
    px = np.stack([uv[..., 0] * size - 0.5, (1 - uv[..., 1]) * size - 0.5], -1)   # pixel coords
    lo = np.floor(px.min(1)).astype(int)
    hi = np.ceil(px.max(1)).astype(int)
    extent = (hi - lo).max(1) + 1
    out_y, out_x, out_f, out_b = [], [], [], []
    k = 1
    while k <= size * 2:
        sel = np.nonzero((extent <= k) & (extent > k // 2) | ((k == 1) & (extent <= 1)))[0]
        if len(sel):
            gy, gx = np.mgrid[0:k, 0:k]
            gy, gx = gy.ravel(), gx.ravel()
            chunk = max(1, 4_000_000 // (k * k))
            for s in range(0, len(sel), chunk):
                f = sel[s:s + chunk]
                x = lo[f, 0][:, None] + gx[None]
                y = lo[f, 1][:, None] + gy[None]
                a, b, c = px[f, 0][:, None], px[f, 1][:, None], px[f, 2][:, None]
                v0, v1 = b - a, c - a
                den = v0[..., 0] * v1[..., 1] - v1[..., 0] * v0[..., 1]
                den = np.where(np.abs(den) < 1e-12, 1e-12, den)
                dx, dy = x - a[..., 0], y - a[..., 1]
                w1 = (dx * v1[..., 1] - v1[..., 0] * dy) / den
                w2 = (v0[..., 0] * dy - dx * v0[..., 1]) / den
                w0 = 1 - w1 - w2
                inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6) & (x >= 0) & (y >= 0) & (x < size) & (y < size)
                ti, pi = np.nonzero(inside)
                out_y.append(y[ti, pi]); out_x.append(x[ti, pi]); out_f.append(f[ti])
                out_b.append(np.stack([w0[ti, pi], w1[ti, pi], w2[ti, pi]], -1))
        k *= 2
    return np.concatenate(out_y), np.concatenate(out_x), np.concatenate(out_f), np.concatenate(out_b)


def surface_samples(mesh, count, seed=0):
    """Random points on the surface with their face, barycentrics and UV."""
    pts, faces = trimesh.sample.sample_surface(mesh, count, seed=seed)
    bary = trimesh.triangles.points_to_barycentric(mesh.triangles[faces], pts)
    uv = np.einsum("nk,nkj->nj", bary, uv_of(mesh)[mesh.faces[faces]])
    return pts, faces, bary, uv


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source_mesh")
    ap.add_argument("target_mesh")
    ap.add_argument("--color", nargs=2, action="append", default=[], metavar=("IN", "OUT"))
    ap.add_argument("--normal", nargs=2, action="append", default=[], metavar=("IN", "OUT"))
    ap.add_argument("--normal-model", nargs=2, action="append", default=[], metavar=("IN", "OUT"))
    ap.add_argument("--source-name", help="pick the source mesh whose name contains this")
    ap.add_argument("--target-name", help="pick the target mesh whose name contains this")
    ap.add_argument("--source-rotate", default="", help="rotate the source first, e.g. x:-90,y:180 for Z-up meshes facing +Y")
    ap.add_argument("--align", choices=["icp", "bbox", "none"], default="icp")
    ap.add_argument("--source-green-down", action="store_true", help="source tangent normal map is DirectX style")
    ap.add_argument("--model-axes", default="x,y,z", help="object axes of a model-space map's R,G,B, e.g. x,-z,y")
    ap.add_argument("--size", type=int, default=2048, help="output texture size in pixels (square)")
    ap.add_argument("--samples", type=int, default=3_000_000, help="points sampled on the source surface")
    ap.add_argument("--pad", type=int, default=8, help="texels of padding grown around UV islands")
    args = ap.parse_args(argv)
    if not (args.color or args.normal or args.normal_model):
        ap.error("give at least one of --color, --normal, --normal-model")

    print("Loading meshes")
    src = load_mesh(args.source_mesh, args.source_name)
    tgt = load_mesh(args.target_mesh, args.target_name)
    pre = rotation(args.source_rotate)
    src.vertices = src.vertices @ pre.T

    scale, rot, trans = align(trimesh.sample.sample_surface(src, 20000, seed=1)[0], trimesh.sample.sample_surface(tgt, 60000, seed=2)[0], args.align)
    src.vertices = scale * src.vertices @ rot.T + trans
    rot_total = rot @ pre                       # for direction vectors (scale does not matter)
    print(f"  aligned: scale {scale:.5g}, source now spans {np.round(src.bounds, 3).tolist()}, "
          f"target {np.round(tgt.bounds, 3).tolist()}")

    print(f"Sampling {args.samples:,} source points, rasterizing target at {args.size}px")
    s_pts, s_faces, s_bary, s_uv = surface_samples(src, args.samples)
    tree = cKDTree(s_pts)
    ys, xs, t_faces, t_bary = rasterize(tgt, args.size)
    t_pts = np.einsum("nk,nkj->nj", t_bary, tgt.vertices[tgt.faces[t_faces]])
    dist, nearest = tree.query(t_pts, workers=-1)
    height = tgt.bounds[1, 1] - tgt.bounds[0, 1]
    print(f"  {len(ys):,} texels covered; distance to source surface: median {np.median(dist):.4f} m, "
          f"95% {np.quantile(dist, 0.95):.4f} m, max {dist.max():.4f} m (target height {height:.3f} m)")

    filled = np.zeros((args.size, args.size), bool)
    filled[ys, xs] = True

    def write(values, out, background):
        img = np.empty((args.size, args.size, values.shape[1]), np.float32)
        img[:] = background
        img[ys, xs] = values
        img, ok = dilate(img, filled, args.pad)
        save_texture(out, img)
        print(f"  wrote {out}")

    for path_in, path_out in args.color:
        tex = load_texture(path_in)
        vals = sample(tex, s_uv)[nearest]
        write(vals, path_out, vals.mean(0))

    if args.normal or args.normal_model:
        t_vn = np.einsum("nk,nkj->nj", t_bary, tgt.vertex_normals[tgt.faces[t_faces]])
        tt, tb = face_tangents(tgt)
        tn, tt, tb = orthonormal_frame(t_vn, tt[t_faces], tb[t_faces])

        def to_target(n_obj):
            n = np.stack([np.sum(n_obj * tt, 1), np.sum(n_obj * tb, 1), np.sum(n_obj * tn, 1)], 1)
            n /= np.linalg.norm(n, axis=1, keepdims=True).clip(1e-12)
            return n * 0.5 + 0.5

        if args.normal:
            s_vn = np.einsum("nk,nkj->nj", s_bary, src.vertex_normals[src.faces[s_faces]])
            st, sb = face_tangents(src)
            sn, st, sb = orthonormal_frame(s_vn, st[s_faces], sb[s_faces])
        for path_in, path_out in args.normal:
            n = sample(load_texture(path_in)[..., :3], s_uv) * 2 - 1
            if args.source_green_down:
                n[:, 1] = -n[:, 1]
            n_obj = n[:, :1] * st + n[:, 1:2] * sb + n[:, 2:3] * sn      # already in aligned space
            write(to_target(n_obj[nearest]), path_out, np.array([0.5, 0.5, 1.0]))
        for path_in, path_out in args.normal_model:
            n = sample(load_texture(path_in)[..., :3], s_uv) * 2 - 1
            n_obj = (n @ axes_matrix(args.model_axes).T) @ rot_total.T
            write(to_target(n_obj[nearest]), path_out, np.array([0.5, 0.5, 1.0]))


if __name__ == "__main__":
    main()
