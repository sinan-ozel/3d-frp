"""The collision shapes and masses of a head or body, and how its sliders change them
(docs/formats/sliders.md, Physics). tools/importers/sliders.py writes them into the piece's
mesh.glb extras when it carries the sliders onto it.

Each bone that carries skin gets one convex shape: up to POINTS points of the skin it moves most,
chosen at rest and at each slider's end, so the hull fits at any value. Fingers count as the
hand, toes as the foot, eyes and jaw as the head. Its mass is its volume times a density, and each
slider adds the volume it adds times the density of what it adds (fat, muscle).

Volume: the mesh is closed but for the neck, where the head and body meet, so the volume inside it
is the sum over its triangles of the cones from one point at the neck's opening, which is exact for
head and body together. That volume is shared out among the bones by the cones from each bone's
axis to its triangles.

Written into the extras as `physics`:
  bones   [{bone, volume (m³), density (kg/m³), points: base64 int16, 0.1 mm, the mesh's frame}]
  keys    {shape key: {density, volume: [m³ per bone, at 1], points: base64 int16, each bone's in turn}}
"""

import base64

import numpy as np
from scipy.spatial import ConvexHull

import rig as rigmod
from character import weld

POINTS = 40              # points per shape, at most
UNIT = 0.0001            # metres: the unit points are stored in
MIN_VERTS = 20           # a bone with less skin than this lends it to its parent
# bones whose skin is shared out to the nearest of these above them; their density in kg/m³
BONES = {"Hips": 1010, "Spine": 1000, "Chest": 990, "UpperChest": 980, "Neck": 1040, "Head": 1070,
         "Shoulder": 1030, "UpperArm": 1060, "LowerArm": 1080, "Hand": 1100,
         "UpperLeg": 1050, "LowerLeg": 1080, "Foot": 1100}


def side_free(name):
    return name.removeprefix("Left").removeprefix("Right")


def owners(c):
    """Per vertex, the bone whose shape it belongs to: its heaviest bone, or the nearest of BONES above it."""
    dense = rigmod.dense_weights(c.joints, c.weights, len(c.names))
    top = dense.argmax(1)
    up = np.arange(len(c.names))
    for b in range(len(c.names)):
        a = b
        while a >= 0 and side_free(c.names[a]) not in BONES:
            a = c.parents[a]
        up[b] = a
    own = up[top]
    for b in np.unique(own):                                  # too little skin: the parent's
        if b >= 0 and (own == b).sum() < MIN_VERTS and c.parents[b] >= 0:
            own[own == b] = up[c.parents[b]]
    return own


def axis(c, b, verts):
    """The bone's axis: from its joint to its children's mean, or through its skin for an end bone."""
    head = c.rest[b][:3, 3]
    kids = [k for k in range(len(c.names)) if c.parents[k] == b and side_free(c.names[k]) in BONES]
    if kids:
        return head, np.mean([c.rest[k][:3, 3] for k in kids], 0)
    d = verts - head
    along = c.rest[b][:3, 1]
    return head, head + along * np.quantile(d @ along, 0.95).clip(0.01)


def cones(verts, faces, apex):
    """Signed volume of each triangle's cone from its apex (n, 3)."""
    a, b, d = (verts[faces[:, i]] - apex for i in range(3))
    return np.einsum("ij,ij->i", a, np.cross(b, d)) / 6


def opening(verts, faces):
    """The middle of the mesh's open edges: a point on the neck's opening."""
    welded, wpos = weld(verts)
    f = np.sort(np.concatenate([welded[faces][:, [0, 1]], welded[faces][:, [1, 2]], welded[faces][:, [2, 0]]]), 1)
    pairs, count = np.unique(f, axis=0, return_counts=True)
    rim = np.unique(pairs[count == 1])
    return wpos[rim].mean(0) if len(rim) else wpos.mean(0)


def volumes(verts, faces, tri_owner, apexes, bones, origin):
    """Per bone, its share of the mesh's volume."""
    total = cones(verts, faces, origin).sum()
    share = np.bincount(np.searchsorted(bones, tri_owner), cones(verts, faces, apexes), minlength=len(bones))
    return share * (total / share.sum())


def pick(points, n):
    """Up to n of the points, spread out: the farthest from those taken, in turn."""
    if len(points) <= n:
        return np.arange(len(points))
    taken = [int(np.argmax(np.linalg.norm(points - points.mean(0), axis=1)))]
    far = np.linalg.norm(points - points[taken[0]], axis=1)
    while len(taken) < n:
        taken.append(int(np.argmax(far)))
        far = np.minimum(far, np.linalg.norm(points - points[taken[-1]], axis=1))
    return np.array(taken)


def hull_vertices(points):
    try:
        return ConvexHull(points).vertices
    except Exception:                                         # flat or too few
        return np.arange(len(points))


def encode(points):
    q = np.round(np.asarray(points, float).ravel() / UNIT).clip(-32768, 32767).astype("<i2")
    return base64.b64encode(q.tobytes()).decode()


def decode(text):
    return np.frombuffer(base64.b64decode(text), "<i2").astype(float).reshape(-1, 3) * UNIT


def physics(c, morphs, density, gained=None):
    """The piece's shapes and masses (the extras' `physics`), or None if no bone has skin. morphs:
    its shape keys [(name, dp, dn)]; density: kg/m³ by slider name (the slider mesh's extras), a key
    named X_minus taking X's. Keys without a density (face shapes) are left out. gained: (key, times), for a body that rests
    with that many times the key's volume already on it, which then has the key's density too: a
    clothing size made of another by its weight."""
    own = owners(c)
    tri_owner = own[c.faces[:, 0]]                            # a triangle goes with its first corner's bone
    bones = np.unique(tri_owner[tri_owner >= 0])
    if not len(bones):
        return None
    rho = lambda n: density.get(n, density.get(n.removesuffix("_minus")))
    keys = [(n, d) for n, d, _ in morphs if rho(n) is not None]
    apexes = np.zeros((len(c.faces), 3))
    origin = opening(c.verts, c.faces)
    chosen = {}
    for b in bones:
        mine = np.flatnonzero(own == b)
        h, t = axis(c, b, c.verts[mine])
        tri = np.flatnonzero(tri_owner == b)
        mid = c.verts[c.faces[tri]].mean(1)
        s = ((mid - h) @ (t - h) / max((t - h) @ (t - h), 1e-12)).clip(0, 1)
        apexes[tri] = h + s[:, None] * (t - h)
        candidates = set(hull_vertices(c.verts[mine]))
        for _, d in keys:
            candidates |= set(hull_vertices(c.verts[mine] + d[mine]))
        candidates = mine[sorted(candidates)]
        chosen[b] = candidates[pick(c.verts[candidates], POINTS)]
    tri_owner = np.where(tri_owner >= 0, tri_owner, bones[0])
    rest = volumes(c.verts, c.faces, tri_owner, apexes, bones, origin)
    out = {"bones": [{"bone": c.names[b], "volume": round(float(v), 7), "density": BONES[side_free(c.names[b])],
                      "points": encode(c.verts[chosen[b]])} for b, v in zip(bones, rest)], "keys": {}}
    for name, d in keys:
        dv = volumes(c.verts + d, c.faces, tri_owner, apexes, bones, origin) - rest
        out["keys"][name] = {"density": rho(name),
                             "volume": [round(float(x), 7) for x in dv],
                             "points": encode(np.concatenate([d[chosen[b]] for b in bones]))}
    if gained and gained[0] in out["keys"]:
        key = out["keys"][gained[0]]
        for b, dv in zip(out["bones"], key["volume"]):
            on = gained[1] * dv
            b["density"] = round((b["density"] * (b["volume"] - on) + key["density"] * on) / b["volume"], 1)
    return out


def summary(p):
    """A line about a piece's physics: its mass at rest and at each slider's ends."""
    rest = sum(b["volume"] * b["density"] for b in p["bones"])
    ends = ", ".join(f"{n} {rest + k['density'] * sum(k['volume']):.1f}" for n, k in p["keys"].items())
    return f"{len(p['bones'])} shapes, {rest:.1f} kg" + (f"; at 1: {ends}" if ends else "")
