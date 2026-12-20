"""MakeHuman clothes (.mhclo) on a body of a group, without Blender (tools/importers/garment.py).

Every point of a MakeHuman garment hangs on three points of MakeHuman's base mesh: 19,158 points, the
body and the invisible helper shapes around it. A body made with MPFB keeps those points in

  <group>/bodies/<name>/makehuman.glb      the base mesh in this person's shape and in the pose MPFB
                                           exported, on the source's rig: points in the base mesh's order

which ./run mpfb writes when the export has the helper shapes in it (Apply Modifiers off).

  ./run mhclo pack BASE.obj                       once: writes tools/importers/mhclo_basemesh.npz
  ./run mhclo form EXPORT.glb GROUP NAME          adds makehuman.glb to a body that was made before
                                                  it existed, from the export the body was made from

BASE.obj is data/3dobjs/base.obj of the MPFB add-on, which is CC0.
"""

import re
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree

from character import Character, Part, face_normals_to_vertex, load_character, load_cooked, write_glb

BASEMESH = Path(__file__).with_name("mhclo_basemesh.npz")
FORM = "makehuman.glb"
SAME_UV = 2e-6
ON_MESH = 1e-4           # metres: an exported point is on the base mesh if it is this near


# ---- the base mesh in a person's shape ---------------------------------------------------------

def read_obj(path):
    """(vertices, texture coordinates with V down, triangles as (vertex, texture) indices)"""
    v, vt, faces = [], [], []
    for line in open(path, encoding="utf-8", errors="replace"):
        t = line.split()
        if not t:
            continue
        if t[0] == "v":
            v.append([float(x) for x in t[1:4]])
        elif t[0] == "vt":
            vt.append((float(t[1]), 1 - float(t[2])))
        elif t[0] == "f":
            c = [[int(x) if x else 0 for x in (k.split("/") + ["0"])[:2]] for k in t[1:]]
            if any(x <= 0 for k in c for x in k):
                raise SystemExit(f"{path}: a face without texture coordinates, or with relative indices")
            c = [[a - 1, b - 1] for a, b in c]
            faces += [(c[0], c[i], c[i + 1]) for i in range(1, len(c) - 1)]
    return np.array(v), np.array(vt), np.array(faces)


def pack(path):
    v, vt, faces = read_obj(path)
    pairs = np.unique(faces.reshape(-1, 2), axis=0)
    np.savez_compressed(BASEMESH, verts=(v * 0.1).astype(np.float32), pairs=pairs.astype(np.uint16),
                        uv=vt[pairs[:, 1]].astype(np.float32), faces=faces[..., 0].astype(np.uint16))
    print(f"wrote {BASEMESH.name}: {len(v)} points, {BASEMESH.stat().st_size / 1024:.0f} KB")


def base_order(verts, uv, mesh):
    """For each point of the base mesh, the exported vertex it became, or None if the export is not
    the whole base mesh. An export renumbers the points but keeps their texture coordinates; where
    several points share one, the neighbours that are known already tell which is which."""
    base, vertex = mesh["verts"].astype(float), mesh["pairs"][:, 0].astype(int)
    hits = cKDTree(mesh["uv"]).query_ball_point(uv, SAME_UV)
    could = [sorted({vertex[k] for k in h}) for h in hits]
    source = np.full(len(base), -1)
    for i, c in enumerate(could):
        if len(c) == 1:
            source[c[0]] = i
    known = source >= 0
    if known.mean() < 0.5:
        return None
    tree, moved = cKDTree(base[known]), verts[source[known]] - base[known]
    sets = {}                                                # points that share a texture spot: vertices there
    for i, c in enumerate(could):
        if len(c) > 1:
            sets.setdefault(tuple(c), []).append(i)
    for points, there in sets.items():
        d, k = tree.query(base[list(points)], 8)
        w = 1 / (d + 1e-4)
        about = base[list(points)] + (moved[k] * w[..., None]).sum(1) / w.sum(1, keepdims=True)
        spots = np.array(there)[np.unique(np.round(verts[there] / 1e-6), axis=0, return_index=True)[1]]
        far = np.linalg.norm(about[:, None] - verts[spots][None], axis=-1)
        a, b = linear_sum_assignment(far)                    # each vertex is one of them
        taken = far.argmin(1)
        taken[a] = b
        for v, i in zip(points, spots[taken]):
            if not known[v]:
                source[v] = i
    if (source < 0).any() or cKDTree(verts[source]).query(verts)[0].max() > ON_MESH:
        return None
    return source


def form(raw, c, scale, sources):
    """The base mesh of an export as a Character on c's skeleton. raw: the export as it was loaded,
    with the helper shapes; c: the same person as prepared for the group, scaled by SCALE; sources:
    the names of the meshes that may be the base mesh. None if the helpers are not in the file."""
    mesh = np.load(BASEMESH)
    for i, p in enumerate(raw.parts):
        if p.source not in sources:
            continue
        used = np.unique(raw.faces[raw.face_part == i])
        order = base_order(raw.verts[used], raw.uv[used], mesh)
        if order is None:
            continue
        v, verts = used[order], raw.verts[used[order]] * scale
        faces = mesh["faces"].astype(int)
        return Character(list(c.names), c.parents, c.rest.copy(), verts, face_normals_to_vertex(verts, faces), raw.uv[v],
                         faces, np.zeros(len(faces), int), raw.joints[v], raw.weights[v], [Part("makehuman")])
    return None


def save_form(body, f):
    """Write makehuman.glb into a body's folder, or remove one that no longer fits (f None)."""
    out = Path(body) / FORM
    if f is None:
        out.unlink(missing_ok=True)
        print(f"  note: no {FORM}, so MakeHuman clothes cannot be put on this body straight from a download. "
              f"Export again with Data > Mesh > Apply Modifiers off.")
        return
    write_glb(out, f, name="makehuman")
    print(f"  wrote {out}: what MakeHuman clothes hang on")


# ---- clothes -----------------------------------------------------------------------------------

def find_file(folder, name):
    """A file named in an .mhclo or .mhmat. Its letter case may differ, and MakeHuman's site adds _0 to
    a name it already has."""
    want = Path(name.replace("\\", "/")).name.lower()
    plain = lambda n: re.sub(r"_\d+(?=\.\w+$)", "", n)
    files = sorted(folder.iterdir())
    return next((f for f in files if f.name.lower() == want), None) or \
        next((f for f in files if plain(f.name.lower()) == plain(want)), None)


def read_material(path):
    """The texture and normal map named in an .mhmat."""
    out = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        t = line.strip().split(None, 1)
        if len(t) == 2 and t[0].lower() in ("diffusetexture", "normalmaptexture", "bumpmaptexture", "bumptexture"):
            out[t[0].lower()] = find_file(path.parent, t[1].strip())
    # some normal maps are listed as bump maps; real bump maps, which are grey, are left out later
    return out.get("diffusetexture"), out.get("normalmaptexture") or out.get("bumpmaptexture") or out.get("bumptexture")


def read(path):
    """An .mhclo: {name, about: {author, licence}, obj, material, scale: {axis: (a, b, length)},
    on (n, 3), weights (n, 3), offsets (n, 3), hides: the base mesh's points its author hides}"""
    path = Path(path)
    out = {"name": path.stem, "about": {}, "scale": {}}
    rows, hides, reading = [], set(), None
    for line in open(path, encoding="utf-8", errors="replace"):
        t = line.split()
        if not t:
            continue
        if m := re.match(r"#\s*(author|license)\s*:?\s+(.+)", line.strip(), re.I):
            out["about"]["licence" if m[1].lower() == "license" else "author"] = m[2].strip()
        elif t[0] == "#":
            continue
        elif t[0] in ("verts", "delete_verts"):
            reading = t[0]
        elif reading == "delete_verts" and re.fullmatch(r"[\d\s-]+", line):              # 12 15 - 18 30
            for a, b in re.findall(r"(\d+)(?:\s*-\s*(\d+))?", line):
                hides |= set(range(int(a), int(b or a) + 1))
        elif reading and re.fullmatch(r"-?\d+", t[0]):
            if len(t) == 1:                                  # a point that sits on one of the base mesh's
                rows.append([int(t[0])] * 3 + [1, 0, 0, 0, 0, 0])
            elif len(t) >= 6:
                rows.append([int(x) for x in t[:3]] + [float(x) for x in t[3:9]] + [0.0] * (9 - len(t[:9])))
        else:
            reading = None
            if t[0] in ("x_scale", "y_scale", "z_scale"):
                out["scale"][t[0][0]] = (int(t[1]), int(t[2]), float(t[3]))
            elif t[0] in ("obj_file", "material"):
                out[t[0].split("_")[0]] = find_file(path.parent, line.split(None, 1)[1].strip())
    if not rows or not out.get("obj"):
        raise SystemExit(f"{path}: " + ("its .obj file is missing: keep the download's files together" if rows else "not an .mhclo file of clothes"))
    rows = np.array(rows, float)
    return {**out, "on": rows[:, :3].astype(int), "weights": rows[:, 3:6], "offsets": rows[:, 6:9], "hides": sorted(hides)}


def hang(clothes, points):
    """Where the garment's points are, around a base mesh whose points are POINTS. Their offsets grow
    with the person: along each axis, by the distance between two points the file names."""
    on = points[clothes["on"]]
    scale = np.full(3, 0.1)                                  # the file's unit is a decimetre
    for axis, (a, b, length) in clothes["scale"].items():
        k = "xyz".index(axis)
        scale[k] = abs(points[a, k] - points[b, k]) / length
    return (on * clothes["weights"][..., None]).sum(1) + clothes["offsets"] * scale


def dress(path, body):
    """(the garment of an .mhclo file around makehuman.glb of a body's folder, as a Character; what
    read() says about it; the base mesh it hangs on)"""
    f = Path(body) / FORM
    if not f.exists():
        raise SystemExit(f"{body} has no {FORM}, so clothes cannot be put on it straight from a download. Make it from the "
                         f"export the body came from: ./run mhclo form EXPORT.glb {Path(body).parent.parent} {Path(body).name}")
    b, clothes = load_cooked(f), read(path)
    _, vt, faces = read_obj(clothes["obj"])
    if faces[..., 0].max() >= len(clothes["on"]):
        raise SystemExit(f"{path}: it places {len(clothes['on'])} points, but {clothes['obj'].name} has more")
    if clothes["on"].max() >= len(b.verts):
        raise SystemExit(f"{path}: made for another base mesh than MakeHuman's hm08")
    place = hang(clothes, b.verts)
    # each point takes the weights of the three it hangs on
    nb = len(b.names)
    dense = np.zeros((len(place), nb))
    for q in range(3):
        w = clothes["weights"][:, q].clip(0)
        for k in range(4):
            on = clothes["on"][:, q]
            np.add.at(dense, (np.arange(len(place)), b.joints[on, k]), w * b.weights[on, k])
    joints = np.argsort(-dense, 1)[:, :4]
    weights = np.take_along_axis(dense, joints, 1)
    weights /= weights.sum(1, keepdims=True).clip(1e-9)
    corners, at = np.unique(faces.reshape(-1, 2), axis=0, return_inverse=True)        # one vertex per point and texture spot
    v, normals = corners[:, 0], face_normals_to_vertex(place, faces[..., 0])
    image, normal = read_material(clothes["material"]) if clothes.get("material") else (None, None)
    part = Part("garment", image=image, normal_image=normal, double_sided=True, alpha=True, source=clothes["name"])
    faces = at.reshape(-1, 3)
    return Character(list(b.names), b.parents, b.rest.copy(), place[v], normals[v], vt[corners[:, 1]], faces,
                     np.zeros(len(faces), int), joints[v], weights[v], [part]), clothes, b


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "pack":
        return pack(sys.argv[2])
    if len(sys.argv) == 5 and sys.argv[1] == "form":
        import mpfb
        source, group, name = sys.argv[2], Path(sys.argv[3]), sys.argv[4]
        body = group / "bodies" / name
        if not (body / "mesh.glb").exists():
            raise SystemExit(f"{body}: no such body")
        mpfb.check_export(source)
        c, base, on_head, _ = mpfb.load(source)
        _, moved, jaw = mpfb.face_shapes(c, base, on_head)
        f = mpfb.clothes_form(source, c, mpfb.fit_to_group(c, base, jaw, moved, group), group)
        _, skin = mpfb.bare_skin(c, base, group)
        off = float(np.quantile(cKDTree(load_cooked(body / "mesh.glb").verts).query(skin)[0], 0.9))
        if off > mpfb.SAME_BODY:
            raise SystemExit(f"{source} is not the export this body was made from: its skin is {off * 1000:.0f} mm off")
        save_form(body, f)
        sys.exit(0 if f else 1)
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
