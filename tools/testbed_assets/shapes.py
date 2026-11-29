"""Primitive geometry. Each function returns (positions, normals, uvs, indices).

Units are metres, Y is up (glTF convention). UVs are in metres divided by
`uv_scale`, so a texture covers `uv_scale` metres regardless of object size.
"""

import numpy as np


def merge(*parts):
    pos, nrm, uv, idx, base = [], [], [], [], 0
    for p, n, u, i in parts:
        pos.append(p); nrm.append(n); uv.append(u); idx.append(i + base)
        base += len(p)
    return np.concatenate(pos), np.concatenate(nrm), np.concatenate(uv), np.concatenate(idx)


def box(size, center=(0, 0, 0), uv_scale=1.0):
    sx, sy, sz = (s / 2 for s in size)
    c = np.array(center, dtype=np.float64)
    # (normal, u axis, v axis) per face; the face plane sits at normal * half size.
    faces = [
        ((1, 0, 0), (0, 0, -1), (0, -1, 0)),
        ((-1, 0, 0), (0, 0, 1), (0, -1, 0)),
        ((0, 1, 0), (1, 0, 0), (0, 0, 1)),
        ((0, -1, 0), (1, 0, 0), (0, 0, -1)),
        ((0, 0, 1), (1, 0, 0), (0, -1, 0)),
        ((0, 0, -1), (-1, 0, 0), (0, -1, 0)),
    ]
    half = np.array([sx, sy, sz])
    pos, nrm, uv, idx = [], [], [], []
    for k, (n, u, v) in enumerate(faces):
        n, u, v = (np.array(a, dtype=np.float64) for a in (n, u, v))
        fc = n * half
        hu, hv = np.abs(u) @ half, np.abs(v) @ half
        corners = [fc - u * hu - v * hv, fc + u * hu - v * hv, fc + u * hu + v * hv, fc - u * hu + v * hv]
        for p in corners:
            pos.append(p + c)
            nrm.append(n)
            uv.append(((p + c) @ u / uv_scale, (p + c) @ v / uv_scale))
        b = 4 * k
        idx += [b, b + 2, b + 1, b, b + 3, b + 2]
    return np.array(pos), np.array(nrm), np.array(uv), np.array(idx)


def frustum(r_top, r_bottom, y_top, y_bottom, segments=32, uv_scale=1.0):
    """Open cone section around the Y axis, outward normals."""
    pos, nrm, uv, idx = [], [], [], []
    h = y_top - y_bottom
    slope = (r_bottom - r_top) / h
    for i in range(segments + 1):
        a = 2 * np.pi * i / segments
        ca, sa = np.cos(a), np.sin(a)
        n = np.array([ca, slope, sa]); n /= np.linalg.norm(n)
        for r, y in ((r_top, y_top), (r_bottom, y_bottom)):
            pos.append((r * ca, y, r * sa))
            nrm.append(n)
            uv.append((a * max(r_top, r_bottom) / uv_scale, -y / uv_scale))
    for i in range(segments):
        a, b, c, d = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
        idx += [a, c, b, b, c, d]
    return np.array(pos), np.array(nrm), np.array(uv), np.array(idx)


def cylinder(radius, y_top, y_bottom, segments=16, uv_scale=1.0):
    side = frustum(radius, radius, y_top, y_bottom, segments, uv_scale)
    return merge(side, disc(radius, y_top, up=True, segments=segments), disc(radius, y_bottom, up=False, segments=segments))


def disc(radius, y, up=True, segments=16):
    pos, nrm, uv, idx = [(0, y, 0)], [(0, 1 if up else -1, 0)], [(0.5, 0.5)], []
    for i in range(segments + 1):
        a = 2 * np.pi * i / segments
        pos.append((radius * np.cos(a), y, radius * np.sin(a)))
        nrm.append((0, 1 if up else -1, 0))
        uv.append((0.5 + 0.5 * np.cos(a), 0.5 + 0.5 * np.sin(a)))
    for i in range(1, segments + 1):
        idx += [0, i + 1, i] if up else [0, i, i + 1]
    return np.array(pos), np.array(nrm), np.array(uv), np.array(idx)


def sphere(radius, center=(0, 0, 0), rings=12, segments=24):
    pos, nrm, uv, idx = [], [], [], []
    c = np.array(center)
    for r in range(rings + 1):
        phi = np.pi * r / rings
        for s in range(segments + 1):
            th = 2 * np.pi * s / segments
            n = np.array([np.sin(phi) * np.cos(th), np.cos(phi), np.sin(phi) * np.sin(th)])
            pos.append(c + radius * n); nrm.append(n); uv.append((s / segments, r / rings))
    w = segments + 1
    for r in range(rings):
        for s in range(segments):
            a, b = r * w + s, (r + 1) * w + s
            idx += [a, a + 1, b, b, a + 1, b + 1]
    return np.array(pos), np.array(nrm), np.array(uv), np.array(idx)
