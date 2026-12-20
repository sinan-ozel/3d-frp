"""Gives a person made with MPFB the rig "Mixamo (unity extensions)", if they were exported with another.

Used by tools/importers/mpfb.py. The rig's bones stand at points of MakeHuman's base mesh, and its weights
are listed per point of it, so a body with MPFB's "Default" rig gets exactly what MPFB would have given it.

  ./run mpfb_rig RIG.json WEIGHTS.json BASE.obj     once: writes tools/importers/mpfb_rig.npz

They are data/rigs/standard/rig.mixamo_unity.json, weights.mixamo_unity.json and data/3dobjs/base.obj
of the MPFB add-on, all CC0.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

import mhclo
from character import load_bonemap, standard_names
from rig import top4

DATA = Path(__file__).with_name("mpfb_rig.npz")
NEEDED = {"LeftEye", "RightEye", "Jaw", "Hips"}
EYES = {"eye.L": "LeftEye", "eye.R": "RightEye"}                 # in MPFB's "Default" rig


def pack(rig, weights, base):
    cubes, group, count = {}, None, 0
    for line in open(base):
        t = line.split()
        if t and t[0] == "v":
            count += 1
        elif t and t[0] == "g":
            group = t[1]
        elif t and t[0] == "f" and group.startswith("joint-"):
            cubes.setdefault(group, set()).update(int(k.split("/")[0]) - 1 for k in t[1:])
    rig = json.loads(Path(rig).read_text())
    names, todo = [], list(rig)
    while todo:                                                  # parents first
        ready = [n for n in todo if not rig[n]["parent"] or rig[n]["parent"] in names]
        names += ready
        todo = [n for n in todo if n not in ready]
    points = []
    for n in names:
        h = rig[n]["head"]
        points.append(sorted(cubes[h["cube_name"]]) if h["strategy"] == "CUBE" else
                      h["vertex_indices"] if h["strategy"] == "MEAN" else [h["vertex_index"]])
    dense = np.zeros((count, len(names)))
    for n, rows in json.loads(Path(weights).read_text())["weights"].items():
        for v, w in rows:
            dense[v, names.index(n)] = w
    joints, w = top4(dense)
    np.savez_compressed(DATA, names=np.array(names), parents=np.array([names.index(rig[n]["parent"]) if rig[n]["parent"] else -1 for n in names]),
                        points=np.concatenate(points).astype(np.uint16), per_bone=np.array([len(p) for p in points]),
                        joints=joints.astype(np.uint8), weights=w.astype(np.float32))
    print(f"wrote {DATA.name}: {len(names)} bones, {count} points, {DATA.stat().st_size / 1024:.0f} KB")


def check(bones, path):
    """Stop with what to click if the rig with these BONES cannot be changed to the Mixamo one."""
    if not {*EYES, "jaw", "head"} <= set(bones):
        raise SystemExit(f"{path}: the rig is neither 'Mixamo (unity extensions)' nor 'Default'. In Blender, delete the rig, "
                         f"select the body, and in the MPFB tab: Rigging > Standard rig, Rig 'Mixamo (unity extensions)', "
                         f"Add standard rig.")


def rerig(c, path=""):
    """The character C on the Mixamo rig. The body takes the weights of its own points; eyes
    and teeth keep theirs; tongue, brows, hair and clothes take those of the base mesh next to them."""
    mesh, rig = np.load(mhclo.BASEMESH), np.load(DATA)
    order = None
    for i in range(len(c.parts)):
        used = np.unique(c.faces[c.face_part == i])
        if len(used) > 10000 and (order := mhclo.base_order(c.verts[used], c.uv[used], mesh)) is not None:
            body, places = used, c.verts[used[order]]
            break
    if order is None:
        raise SystemExit(f"{path}: the rig is not 'Mixamo (unity extensions)', and the importer can only change it on a file "
                         f"exported with Data > Mesh > Apply Modifiers off. Export again with that off.")
    names = standard_names([str(n) for n in rig["names"]], load_bonemap("mixamo"))
    rest = np.array([np.eye(4) for _ in names])
    bone_of = np.repeat(np.arange(len(names)), rig["per_bone"])
    for k in range(len(names)):
        rest[k][:3, 3] = places[rig["points"][bone_of == k]].mean(0)
    dense = np.zeros((len(places), len(names)))
    np.put_along_axis(dense, rig["joints"].astype(int), rig["weights"], 1)
    dense /= dense.sum(1, keepdims=True).clip(1e-9)
    eye = np.isin(np.arange(len(names)), [names.index(e) for e in EYES.values()])
    still = np.flatnonzero((dense[:, eye].sum(1) < 0.01) & (dense.sum(1) > 0))
    near, k = cKDTree(places[still]).query(c.verts, 3)
    w = 1 / (near + 1e-5)
    out = np.einsum("nk,nkb->nb", w / w.sum(1, keepdims=True), dense[still[k]])
    has = lambda bone: (c.weights * (c.joints == c.names.index(bone))).sum(1)
    one = np.eye(len(names))
    for old, new in EYES.items():
        out[has(old) > 0.5] = one[names.index(new)]
    jaw, head = has("jaw"), has("head")
    for i in range(len(c.parts)):
        v = np.unique(c.faces[c.face_part == i])
        if jaw[v].max() > 0.5 and (jaw + head)[v].mean() > 0.9:                          # teeth
            out[v] = jaw[v, None] * one[names.index("Jaw")] + (1 - jaw[v, None]) * one[names.index("Head")]
    out[body] = dense[cKDTree(places).query(c.verts[body])[1]]
    c.names, c.parents, c.rest = names, rig["parents"].astype(int), rest
    c.joints, c.weights = top4(out)
    return c


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    pack(*sys.argv[1:])
