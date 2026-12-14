"""Rigged characters in standard form, and skinned GLB output.

A Character holds one welded-or-not triangle mesh in its bind pose, in metres, with standard bone
names (ADR 0005), skin weights, UVs (glTF convention, origin top-left) and the textures of each
source part. Every source, whatever its rig, units or node transforms, loads into this form.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph
import yaml

from gltfio import Gltf, GlbWriter, decompose

HERE = Path(__file__).parent
FORWARD = np.array([0.0, 0.0, 1.0])            # glTF characters face +Z


# ---- bone names --------------------------------------------------------------------------------

def load_bonemap(name):
    return yaml.safe_load((HERE / "bonemaps" / f"{name}.yaml").read_text())


def standard_names(raw_names, bonemap):
    """Source bone names -> standard names. Sketchfab appends '_<index>' to every bone and
    '_<index>_<k>' to helper bones it adds; those become '<Bone>_aux<k>'."""
    table = bonemap["bones"]
    prefix = bonemap.get("prefix") or ""
    out = []
    for raw in raw_names:
        if raw in table:
            out.append(table[raw])
            continue
        name = re.sub(rf"^{re.escape(prefix)}[:_]?", "", raw) if prefix else raw
        tokens = name.split("_")
        one = "_".join(tokens[:-1]) if len(tokens) > 1 and tokens[-1].isdigit() else name
        two = "_".join(tokens[:-2]) if len(tokens) > 2 and tokens[-1].isdigit() and tokens[-2].isdigit() else None
        if one in table:
            out.append(table[one])
        elif two is not None and two in table:
            out.append(f"{table[two]}_aux{tokens[-1]}")
        else:
            out.append(one)
    dupes = sorted({n for n in out if out.count(n) > 1})
    if dupes:
        raise SystemExit(f"bone names collide after renaming: {dupes}")
    return out


# ---- the character -----------------------------------------------------------------------------

@dataclass
class Part:
    name: str
    image: Path | None = None
    normal_image: Path | None = None
    roughness: float = 0.8
    metallic: float = 0.0
    double_sided: bool = False
    color: tuple | None = None     # an untextured material's flat colour (RGB, 0-1)
    role: str = ""                 # "inner": the mouth's inside, which the neck is not measured on;
                                   # "hair": the same, and never cut at the neck: all of it is the head's
    alpha: bool = False            # the texture's alpha cuts holes (hair, eyebrows)
    source: str = ""               # the mesh's full name in the file


@dataclass
class Character:
    names: list                    # bone names
    parents: np.ndarray            # parent bone index or -1
    rest: np.ndarray               # (B, 4, 4) bone world transforms at bind, rigid, metres
    verts: np.ndarray              # (n, 3)
    normals: np.ndarray            # (n, 3)
    uv: np.ndarray                 # (n, 2) glTF convention
    faces: np.ndarray              # (m, 3)
    face_part: np.ndarray          # (m,) index into parts
    joints: np.ndarray             # (n, 4)
    weights: np.ndarray            # (n, 4)
    parts: list = field(default_factory=list)

    def bone(self, name):
        return self.names.index(name) if name in self.names else None

    def pos(self, name):
        i = self.bone(name)
        return None if i is None else self.rest[i][:3, 3]

    def ancestors(self, i):
        while i >= 0:
            yield i
            i = self.parents[i]

    def subtree(self, root):
        keep = {root}
        for i in range(len(self.names)):
            if root in self.ancestors(i):
                keep.add(i)
        return sorted(keep)


def polar(m):
    u, _, vt = np.linalg.svd(m)
    r = u @ vt
    if np.linalg.det(r) < 0:
        u[:, -1] *= -1
        r = u @ vt
    return r


def load_character(path, bonemap_name):
    """Any rigged glTF -> Character in its bind pose, metres, standard bone names."""
    g = Gltf(path)
    if not g.json.get("skins"):
        raise SystemExit(f"{path}: no skin")
    skin = g.json["skins"][0]
    joints = skin["joints"]
    ibm = g.accessor(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float)
    world = np.array([g.world(j) for j in joints])
    skinning = world @ ibm                                  # bind space -> world, per joint

    verts, normals, uvs, faces, face_part, js, ws, parts = [], [], [], [], [], [], [], []
    base = 0
    for i, node in enumerate(g.nodes):
        if "mesh" not in node or node.get("skin") != 0:
            continue
        mesh = g.json["meshes"][node["mesh"]]
        for p in mesh["primitives"]:
            a = p["attributes"]
            if "TEXCOORD_0" not in a or "JOINTS_0" not in a:
                continue
            v = g.accessor(a["POSITION"]).astype(float)
            n = g.accessor(a["NORMAL"]).astype(float) if "NORMAL" in a else np.zeros_like(v)
            # shape keys that are on in the file are part of its shape
            for weight, target in zip(node.get("weights", mesh.get("weights", [])), p.get("targets", [])):
                if weight:
                    v += weight * g.accessor(target["POSITION"])
                    if "NORMAL" in target:
                        n += weight * g.accessor(target["NORMAL"])
            j = g.accessor(a["JOINTS_0"]).astype(int)
            w = g.accessor(a["WEIGHTS_0"]).astype(float)
            w /= w.sum(1, keepdims=True).clip(1e-9)
            hom = np.c_[v, np.ones(len(v))]
            x = sum(w[:, k:k + 1] * np.einsum("nij,nj->ni", skinning[j[:, k]], hom)[:, :3] for k in range(4))
            lin = np.linalg.inv(skinning[:, :3, :3]).transpose(0, 2, 1)
            n = sum(w[:, k:k + 1] * np.einsum("nij,nj->ni", lin[j[:, k]], n) for k in range(4))
            n /= np.linalg.norm(n, axis=1, keepdims=True).clip(1e-12)
            f = g.accessor(p["indices"]).reshape(-1, 3).astype(int) if "indices" in p else np.arange(len(v)).reshape(-1, 3)
            part = Part(name=re.split(r"[_.\s]", mesh.get("name") or "part")[0].lower() or "part",
                        source=node.get("name") or mesh.get("name") or "part")
            if "material" in p:
                m = g.json["materials"][p["material"]]
                pbr = m.get("pbrMetallicRoughness", {})
                sg = m.get("extensions", {}).get("KHR_materials_pbrSpecularGlossiness")   # older exports
                tex = pbr.get("baseColorTexture") or (sg or {}).get("diffuseTexture")
                if tex is not None:
                    part.image = g.image_path(g.json["textures"][tex["index"]]["source"])
                if "normalTexture" in m:
                    part.normal_image = g.image_path(g.json["textures"][m["normalTexture"]["index"]]["source"])
                part.roughness = pbr.get("roughnessFactor", 1.0) if sg is None else 1.0 - sg.get("glossinessFactor", 1.0)
                part.metallic = pbr.get("metallicFactor", 1.0) if sg is None else 0.0
                part.double_sided = m.get("doubleSided", False)
                part.alpha = m.get("alphaMode", "OPAQUE") != "OPAQUE"
            verts.append(x); normals.append(n); uvs.append(g.accessor(a["TEXCOORD_0"]).astype(float))
            faces.append(f + base); face_part.append(np.full(len(f), len(parts))); js.append(j); ws.append(w)
            parts.append(part)
            base += len(v)
    verts = np.concatenate(verts)
    height = verts[:, 1].max() - verts[:, 1].min()
    scale = 0.01 if height > 3 else 1.0                     # centimetre sources
    rest = np.array([np.eye(4) for _ in joints])
    for k in range(len(joints)):
        rest[k][:3, :3] = polar(world[k][:3, :3])
        rest[k][:3, 3] = world[k][:3, 3] * scale
    index = {j: k for k, j in enumerate(joints)}
    parents = np.array([index.get(g.parent.get(j), -1) for j in joints])
    names = standard_names([g.nodes[j].get("name", f"bone{k}") for k, j in enumerate(joints)], load_bonemap(bonemap_name))
    return Character(names, parents, rest, verts * scale, np.concatenate(normals), np.concatenate(uvs),
                     np.concatenate(faces), np.concatenate(face_part), np.concatenate(js), np.concatenate(ws), parts)


def load_cooked(path):
    """A GLB written by write_glb: one skinned mesh, standard names, metres already."""
    c = load_character(path, "standard")
    return c


def load_morphs(path):
    """The shape keys of a GLB written by write_glb: [(name, position deltas, normal deltas or None)],
    in the order of the skinned primitives' vertices, as load_character concatenates them."""
    g = Gltf(path)
    prims = []                                   # (vertex count, {key name: target})
    for node in g.nodes:
        if "mesh" not in node or node.get("skin") != 0:
            continue
        mesh = g.json["meshes"][node["mesh"]]
        names = (mesh.get("extras") or {}).get("targetNames", [])
        for p in mesh["primitives"]:
            a = p["attributes"]
            if "TEXCOORD_0" in a and "JOINTS_0" in a:
                targets = p.get("targets", [])
                prims.append((g.json["accessors"][a["POSITION"]]["count"],
                              {names[k] if k < len(names) else f"key{k}": t for k, t in enumerate(targets)}))
    order = list(dict.fromkeys(key for _, ts in prims for key in ts))

    def stack(key, attr):
        return np.concatenate([g.accessor(ts[key][attr]).astype(float) if key in ts and attr in ts[key]
                               else np.zeros((n, 3)) for n, ts in prims])
    return [(key, stack(key, "POSITION"), stack(key, "NORMAL")) for key in order]


def load_extras(path):
    """The glTF extras of the skinned mesh's node."""
    g = Gltf(path)
    return next((dict(n.get("extras") or {}) for n in g.nodes if "mesh" in n and n.get("skin") == 0), {})


# ---- mesh helpers ------------------------------------------------------------------------------

def weld(verts, tol=1e-6):
    """Map each vertex to a welded index (same position). Returns (welded index per vertex, positions)."""
    key = np.round(verts / tol).astype(np.int64)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return inverse.ravel(), verts[first]


def components(n, faces):
    a = sp.coo_matrix((np.ones(faces.size), (faces.ravel(), np.roll(faces, 1, 1).ravel())), (n, n))
    return csgraph.connected_components(a, directed=False)[1]


def submesh(c, face_mask):
    """A Character with only the selected faces and the vertices they use."""
    faces = c.faces[face_mask]
    used, inverse = np.unique(faces.ravel(), return_inverse=True)
    return Character(c.names, c.parents, c.rest, c.verts[used], c.normals[used], c.uv[used],
                     inverse.reshape(-1, 3), c.face_part[face_mask], c.joints[used], c.weights[used], c.parts), used


def vertex_tangents(verts, normals, uv, faces):
    """Per-vertex tangents (x, y, z, w) for normal mapping, glTF convention."""
    p = verts[faces]
    t = uv[faces] * [1, -1]                                 # V up for the handedness test
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    d1, d2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    r = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    r = np.where(np.abs(r) < 1e-12, 1e-12, r)
    ft = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / r[:, None]
    fb = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) / r[:, None]
    tan, bit = np.zeros_like(verts), np.zeros_like(verts)
    for k in range(3):
        np.add.at(tan, faces[:, k], ft)
        np.add.at(bit, faces[:, k], fb)
    tan -= normals * np.sum(tan * normals, 1, keepdims=True)
    bad = np.linalg.norm(tan, axis=1) < 1e-12
    tan[bad] = np.cross(normals[bad], [0, 1, 0]) + 1e-6
    tan /= np.linalg.norm(tan, axis=1, keepdims=True)
    w = np.where(np.sum(np.cross(normals, tan) * bit, 1) < 0, -1.0, 1.0)
    return np.c_[tan, w]


def face_normals_to_vertex(verts, faces):
    fn = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
    n = np.zeros_like(verts)
    for k in range(3):
        np.add.at(n, faces[:, k], fn)
    return n / np.linalg.norm(n, axis=1, keepdims=True).clip(1e-12)


# ---- output ------------------------------------------------------------------------------------

def write_glb(path, c, bones=None, material=None, name="mesh", extras=None, animations=(), morphs=(), tangents=None):
    """One skinned mesh with the given bones (indices into c.names; default all). Bones outside the
    set must carry no weight. Bone transforms are written as rest poses (local TRS).
    animations: [(name, times, {bone index: {"rotation": (T, 4) xyzw, "translation": (T, 3)}})].
    morphs: [(name, position deltas (n, 3), normal deltas (n, 3) or None)]: shape keys, named in
    the mesh's extras.targetNames, which Blender and Godot read as the shape key names.
    tangents: (n, 4) to write instead of computing them (a rewrite keeps the file's own)."""
    bones = list(range(len(c.names))) if bones is None else list(bones)
    slot = {b: k for k, b in enumerate(bones)}
    w = GlbWriter()
    node_of = {b: w.add("nodes", {"name": c.names[b]}) for b in bones}
    roots = []
    for b in bones:
        p = c.parents[b]
        while p >= 0 and p not in slot:
            p = c.parents[p]
        local = c.rest[b] if p < 0 else np.linalg.inv(c.rest[p]) @ c.rest[b]
        w.json["nodes"][node_of[b]].update(decompose(local))
        if p < 0:
            roots.append(node_of[b])
        else:
            w.json["nodes"][node_of[p]].setdefault("children", []).append(node_of[b])
    if len(roots) != 1:
        raise ValueError(f"expected one root bone, got {len(roots)}")
    ibm = np.array([np.linalg.inv(c.rest[b]) for b in bones])
    ibm_acc = w.accessor(ibm.transpose(0, 2, 1).reshape(-1, 16).astype(np.float32), "MAT4")
    w.add("skins", {"joints": [node_of[b] for b in bones], "inverseBindMatrices": ibm_acc, "skeleton": roots[0]})
    joints = np.vectorize(lambda b: slot.get(b, -1))(c.joints)
    stray = (joints < 0) & (c.weights > 1e-6)
    if stray.any():
        raise ValueError(f"{stray.any(1).sum()} vertices weighted to bones outside the set")
    joints = np.where(joints < 0, 0, joints)
    w.add("materials", material or {"name": name, "pbrMetallicRoughness": {
        "baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.8}})
    prim = w.primitive(c.verts, c.faces, c.normals, c.uv, joints, c.weights, material=0)
    tan = vertex_tangents(c.verts, c.normals, c.uv, c.faces) if tangents is None else tangents
    prim["attributes"]["TANGENT"] = w.accessor(np.asarray(tan, np.float32), "VEC4", 34962)
    mesh = {"name": name, "primitives": [prim]}
    if morphs:
        prim["targets"] = []
        for _, dp, dn in morphs:
            t = {"POSITION": w.accessor(np.asarray(dp, np.float32), "VEC3", 34962, bounds=True)}
            if dn is not None:
                t["NORMAL"] = w.accessor(np.asarray(dn, np.float32), "VEC3", 34962)
            prim["targets"].append(t)
        mesh["weights"] = [0.0] * len(morphs)
        mesh["extras"] = {"targetNames": [m[0] for m in morphs]}
    mesh_node = {"name": name, "mesh": w.add("meshes", mesh), "skin": 0}
    if extras:
        mesh_node["extras"] = extras
    w.json["scenes"][0]["nodes"] = [roots[0], w.add("nodes", mesh_node)]
    for anim_name, times, tracks in animations:
        t_acc = w.accessor(np.asarray(times, np.float32).reshape(-1, 1), "SCALAR", bounds=True)
        samplers, channels = [], []
        for b, paths in tracks.items():
            if b not in slot:
                continue
            for p, values in paths.items():
                kind = "VEC4" if p == "rotation" else "VEC3"
                samplers.append({"input": t_acc, "output": w.accessor(np.asarray(values, np.float32), kind),
                                 "interpolation": "LINEAR"})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": node_of[b], "path": p}})
        w.add("animations", {"name": anim_name, "samplers": samplers, "channels": channels})
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    w.save(path)
