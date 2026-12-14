"""Summarise glTF files: meshes, skins, bones, shape keys, size, pose, textures.

  ./run inspect_gltf downloaded/*/scene.gltf

Sizes are in metres after the scene's own transforms. Pose is read from the upper arms:
T-pose (arms near horizontal) or A-pose (arms angled down).
"""

import re
import sys
from pathlib import Path

import numpy as np

from gltfio import Gltf

# Bone names that give away a rig from a tool whose licence forbids redistribution.
RESTRICTED = [((r"^CC_Base_",), "Reallusion Character Creator (./run charactercreator converts it locally)"),
              ((r"^abdomenLower", r"^lShldrBend", r"^rShldrBend"), "Daz 3D (Genesis)"),
              ((r"^spine_05$", r"^FACIAL_"), "MetaHuman or the Unreal Engine 5 mannequin")]


def bone(names, *patterns):
    for p in patterns:
        for i, n in enumerate(names):
            if re.search(p, n, re.I):
                return i
    return None


def inspect(path):
    g = Gltf(path)
    print(f"=== {path}")
    lic = Path(path).parent / "license.txt"
    if lic.exists():
        t = lic.read_text()
        m = lambda k: (re.search(rf"\*\s*{k}:\s*(.+)", t) or [None, "?"])[1].strip()
        print(f"  {m('title')} | {m('author')} | {m('license type')}")
    images = [img.get("uri", "(embedded)") for img in g.json.get("images", [])]
    print(f"  images: {', '.join(images) or 'none'}")
    lo, hi, total = np.full(3, np.inf), np.full(3, -np.inf), 0
    for i, node in enumerate(g.nodes):
        if "mesh" not in node:
            continue
        mesh = g.json["meshes"][node["mesh"]]
        world = g.world(i) if "skin" not in node else None
        for p in mesh["primitives"]:
            pos = g.accessor(p["attributes"]["POSITION"]).astype(float)
            if "skin" in node:                      # bind pose: skinning at rest
                skin = g.json["skins"][node["skin"]]
                ibm = g.accessor(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
                j = g.accessor(p["attributes"]["JOINTS_0"]).astype(int)
                w = g.accessor(p["attributes"]["WEIGHTS_0"]).astype(float)
                mats = np.array([g.world(n) @ ibm[k] for k, n in enumerate(skin["joints"])])
                hom = np.c_[pos, np.ones(len(pos))]
                pos = sum(w[:, k:k + 1] * np.einsum("nij,nj->ni", mats[j[:, k]], hom)[:, :3] for k in range(4))
            else:
                pos = pos @ world[:3, :3].T + world[:3, 3]
            lo, hi = np.minimum(lo, pos.min(0)), np.maximum(hi, pos.max(0))
            nf = g.json["accessors"][p["indices"]]["count"] // 3 if "indices" in p else len(pos) // 3
            total += nf
            mat = g.json["materials"][p["material"]]["name"] if "material" in p else "-"
            shapes = len(p.get("targets", []))
            print(f"  mesh {mesh.get('name')!r}: {len(pos)} verts, {nf} tris, material {mat!r}"
                  + (f", skinned" if "skin" in node else "") + (f", {shapes} shape keys" if shapes else "")
                  + f", attrs {'/'.join(sorted(p['attributes']))}")
    size = hi - lo
    print(f"  bounds: {np.round(lo, 3).tolist()} .. {np.round(hi, 3).tolist()} (size {np.round(size, 3).tolist()}, {total} tris)")
    for s, skin in enumerate(g.json.get("skins", [])):
        names = [g.nodes[j].get("name", "") for j in skin["joints"]]
        print(f"  skin {s}: {len(names)} bones: {', '.join(names[:12])}{' ...' if len(names) > 12 else ''}")
        for marks, tool in RESTRICTED:
            if any(re.search(mk, n) for mk in marks for n in names):
                print(f"  WARNING: the rig looks like {tool}, whose licence forbids redistributing it: "
                      f"convert it only into packs/local/ (docs/asset_sources.md)")
        arm = bone(names, r"left.?(up)?.?arm(?!.*twist)", r"upperarm_l", r"l_?upperarm", r"arm_l")
        fore = bone(names, r"left.?fore.?arm", r"lowerarm_l", r"forearm_l", r"l_?forearm")
        if arm is not None and fore is not None:
            a, b = g.world(skin["joints"][arm])[:3, 3], g.world(skin["joints"][fore])[:3, 3]
            d = b - a
            angle = np.degrees(np.arctan2(-d[1], np.hypot(d[0], d[2])))
            print(f"  pose: left upper arm points {angle:.0f} degrees below horizontal "
                  f"({'T-pose' if abs(angle) < 15 else 'A-pose' if angle < 60 else 'arms down'})")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        try:
            inspect(p)
        except Exception as e:      # keep going over a batch
            print(f"=== {p}\n  ERROR {type(e).__name__}: {e}")
