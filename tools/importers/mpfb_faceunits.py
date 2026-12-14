"""Pack MakeHuman's ARKit face shapes for tools/importers/mpfb.py (run once; the result is committed).

  ./run mpfb_faceunits BASE.obj FACEUNITS.zip

BASE.obj is the MakeHuman base mesh (data/3dobjs/base.obj in the MPFB add-on); FACEUNITS.zip is the
"Faceunits 01" asset pack (https://static.makehumancommunity.org/assets/assetpacks/faceunits01.html),
by Mika Suominen. Both are CC0. Writes tools/importers/mpfb_faceunits.npz:
  names   (K,)        ARKit shape names (those in expressions.ORDER; tongueOut is left out)
  uv      (N, 2)      texture coordinates of the base mesh's face vertices (glTF convention)
  deltas  (N, K, 3)   each shape's movement there, int16, in SCALE metres
  mouth   (M, 2)      texture coordinates of the vertices inside the mouth, behind the lips: the
                      cavity reaches down the throat, where it would be taken for the neck's skin

The shapes are stored by texture coordinate because a glTF export renumbers the vertices, while
every MPFB character keeps the base mesh's texture layout, whatever its shape.
"""

import sys
import zipfile
from pathlib import Path

import numpy as np

from character import components
from expressions import ORDER

OUT = Path(__file__).with_name("mpfb_faceunits.npz")
SCALE = 1e-5                # metres per int16 step
DECIMETRE = 0.1             # the base mesh's unit


def read_targets(path):
    """{shape name: {vertex: (x, y, z) in decimetres}}"""
    out = {}
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.endswith(".target"):
                rows = [line.split() for line in z.read(n).decode().splitlines() if line.strip() and line[0] != "#"]
                out[Path(n).stem] = {int(r[0]): [float(x) for x in r[1:4]] for r in rows}
    return out


def body_corners(path):
    """Every (vertex, texture coordinate) pair of the base mesh's body, without the helper geometry."""
    vt, pairs, group = [], set(), None
    for line in open(path):
        t = line.split()
        if not t:
            continue
        if t[0] == "vt":
            vt.append((float(t[1]), 1 - float(t[2])))
        elif t[0] == "g":
            group = t[1]
        elif t[0] == "f" and group == "body":
            pairs |= {tuple(int(x) - 1 for x in c.split("/")[:2]) for c in t[1:]}
    return sorted(pairs), np.array(vt)


def mouth_cavity(path):
    """Texture indices of the corners inside the mouth. The cavity is a texture island of its own:
    the only one on the body's middle line that is narrower than the mouth is wide."""
    v, faces, group = [], [], None
    for line in open(path):
        t = line.split()
        if t and t[0] == "v":
            v.append([float(x) for x in t[1:4]])
        elif t and t[0] == "g":
            group = t[1]
        elif t and t[0] == "f" and group == "body":
            c = [[int(x) - 1 for x in k.split("/")[:2]] for k in t[1:]]
            faces += [(c[0], c[i], c[i + 1]) for i in range(1, len(c) - 1)]
    v, faces = np.array(v) * DECIMETRE, np.array(faces)
    island = components(faces[..., 1].max() + 1, faces[..., 1])[faces[:, 0, 1]]
    found = []
    for k in np.unique(island):
        p = v[faces[island == k][..., 0]].reshape(-1, 3)
        if abs(p[:, 0].mean()) < 0.005 and np.ptp(p[:, 0]) < 0.1:
            found.append((k, len(p) // 3, np.ptp(p[:, 1])))
    if len(found) != 1:
        raise SystemExit(f"{path}: expected one mouth cavity, found {found}")
    k, n, tall = found[0]
    print(f"mouth cavity: {n} triangles, {tall * 100:.1f} cm tall")
    return np.unique(faces[island == k][..., 1])


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    targets = read_targets(sys.argv[2])
    missing = [n for n in ORDER if n not in targets]
    if missing:
        raise SystemExit(f"{sys.argv[2]} lacks {missing}")
    pairs, vt = body_corners(sys.argv[1])
    moved = set().union(*(targets[n] for n in ORDER))
    pairs = [(v, t) for v, t in pairs if v in moved]
    deltas = np.zeros((len(pairs), len(ORDER), 3))
    for q, name in enumerate(ORDER):
        for i, (v, _) in enumerate(pairs):
            deltas[i, q] = targets[name].get(v, (0, 0, 0))
    steps = np.round(deltas * DECIMETRE / SCALE)
    assert np.abs(steps).max() < 32767
    np.savez_compressed(OUT, names=np.array(ORDER), uv=vt[[t for _, t in pairs]].astype(np.float32),
                        deltas=steps.astype(np.int16), mouth=vt[mouth_cavity(sys.argv[1])].astype(np.float32))
    print(f"wrote {OUT.name}: {len(ORDER)} shapes on {len(pairs)} face vertices, {OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
