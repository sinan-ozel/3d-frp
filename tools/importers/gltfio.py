"""Read and write glTF 2.0 (.gltf with .bin, or .glb), keeping skins: the parts trimesh drops.

Reading gives numpy arrays per accessor and world matrices per node. Writing builds a GLB from
numpy arrays: meshes with skin attributes, a joint hierarchy and inverse bind matrices.
Matrices are 4x4 numpy arrays acting on column vectors (glTF stores them column-major).
"""

import hashlib
import json
import struct
import tempfile
from pathlib import Path

import numpy as np

COMPONENT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}


class Gltf:
    def __init__(self, path):
        path = Path(path)
        self.path = path
        data = path.read_bytes()
        if data[:4] == b"glTF":
            length = struct.unpack_from("<I", data, 12)[0]
            self.json = json.loads(data[20:20 + length])
            rest = 20 + length
            self.blobs = [data[rest + 8:rest + 8 + struct.unpack_from("<I", data, rest)[0]]] if rest < len(data) else []
        else:
            self.json = json.loads(data)
            self.blobs = [(path.parent / b["uri"]).read_bytes() for b in self.json.get("buffers", [])]
        self.nodes = self.json.get("nodes", [])
        self.parent = {c: i for i, n in enumerate(self.nodes) for c in n.get("children", [])}

    def accessor(self, index):
        a = self.json["accessors"][index]
        dtype = np.dtype(COMPONENT[a["componentType"]])
        width = WIDTH[a["type"]]
        out = np.zeros((a["count"], width), dtype)
        if "bufferView" in a:
            bv = self.json["bufferViews"][a["bufferView"]]
            blob = self.blobs[bv["buffer"]]
            offset = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
            stride = bv.get("byteStride") or dtype.itemsize * width
            rows = np.frombuffer(blob, np.uint8, count=stride * (a["count"] - 1) + dtype.itemsize * width, offset=offset)
            rows = np.lib.stride_tricks.as_strided(rows, (a["count"], dtype.itemsize * width), (stride, 1))
            out = rows.copy().view(dtype).reshape(a["count"], width)
        if "sparse" in a:
            def part(ref, kind, columns):
                bv = self.json["bufferViews"][ref["bufferView"]]
                return np.frombuffer(self.blobs[bv["buffer"]], kind, count=a["sparse"]["count"] * columns,
                                     offset=bv.get("byteOffset", 0) + ref.get("byteOffset", 0)).reshape(-1, columns)
            at = a["sparse"]["indices"]
            out[part(at, np.dtype(COMPONENT[at["componentType"]]), 1)[:, 0]] = part(a["sparse"]["values"], dtype, width)
        if a.get("normalized") and dtype.kind in "ui":
            out = out.astype(np.float32) / np.iinfo(dtype).max
        return out

    def local(self, i):
        return trs_matrix(self.nodes[i])

    def world(self, i):
        m = self.local(i)
        while i in self.parent:
            i = self.parent[i]
            m = self.local(i) @ m
        return m

    def image_path(self, index):
        img = self.json["images"][index]
        if "uri" in img:
            return self.path.parent / img["uri"]
        bv = self.json["bufferViews"][img["bufferView"]]        # embedded, as in a .glb: unpacked to a temporary file
        start = bv.get("byteOffset", 0)
        data = self.blobs[bv["buffer"]][start:start + bv["byteLength"]]
        suffix = {"image/png": ".png", "image/jpeg": ".jpg"}.get(img.get("mimeType"), ".img")
        out = Path(tempfile.gettempdir()) / "gltf_images" / (hashlib.sha1(data).hexdigest() + suffix)
        if not out.exists():
            out.parent.mkdir(exist_ok=True)
            out.write_bytes(data)
        return out


def quat_matrix(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def matrix_quat(r):
    """Rotation matrix -> unit quaternion (x, y, z, w), w >= 0."""
    t = np.trace(r)
    if t > 0:
        s = np.sqrt(t + 1) * 2
        q = [(r[2, 1] - r[1, 2]) / s, (r[0, 2] - r[2, 0]) / s, (r[1, 0] - r[0, 1]) / s, s / 4]
    else:
        i = int(np.argmax(np.diag(r)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = np.sqrt(1 + r[i, i] - r[j, j] - r[k, k]) * 2
        q = [0.0] * 4
        q[i] = s / 4
        q[j] = (r[j, i] + r[i, j]) / s
        q[k] = (r[k, i] + r[i, k]) / s
        q[3] = (r[k, j] - r[j, k]) / s
    q = np.array(q)
    q /= np.linalg.norm(q)
    return q if q[3] >= 0 else -q


def trs_matrix(node):
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    m = np.eye(4)
    m[:3, :3] = quat_matrix(node.get("rotation", [0, 0, 0, 1])) * np.array(node.get("scale", [1, 1, 1]))
    m[:3, 3] = node.get("translation", [0, 0, 0])
    return m


def decompose(m, tol=1e-4):
    """4x4 -> glTF TRS fields, omitting defaults. Raises if the matrix shears."""
    t = m[:3, 3]
    s = np.linalg.norm(m[:3, :3], axis=0)
    r = m[:3, :3] / s
    if np.abs(r.T @ r - np.eye(3)).max() > 1e-3:
        raise ValueError("matrix has shear; cannot store as TRS")
    if np.linalg.det(r) < 0:
        s[0], r[:, 0] = -s[0], -r[:, 0]
    out = {}
    if np.abs(t).max() > 1e-9:
        out["translation"] = [round(float(v), 7) for v in t]
    q = matrix_quat(r)
    if np.abs(q - [0, 0, 0, 1]).max() > 1e-7:
        out["rotation"] = [round(float(v), 7) for v in q]
    if np.abs(s - 1).max() > tol:
        out["scale"] = [round(float(v), 7) for v in s]
    return out


class GlbWriter:
    """Accumulates buffer data and JSON; save() writes one GLB."""

    def __init__(self, generator="npc-world importers"):
        self.json = {"asset": {"version": "2.0", "generator": generator}, "scene": 0, "scenes": [{"nodes": []}],
                     "nodes": [], "meshes": [], "accessors": [], "bufferViews": [], "buffers": [{"byteLength": 0}]}
        self.blob = bytearray()

    def add(self, key, item):
        self.json.setdefault(key, []).append(item)
        return len(self.json[key]) - 1

    def accessor(self, array, kind, target=None, bounds=False):
        array = np.ascontiguousarray(array)
        ctype = {np.dtype(v): k for k, v in COMPONENT.items()}[array.dtype]
        while len(self.blob) % 4:
            self.blob.append(0)
        view = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": array.nbytes}
        if target:
            view["target"] = target
        self.blob += array.tobytes()
        acc = {"bufferView": self.add("bufferViews", view), "componentType": ctype,
               "count": len(array), "type": kind}
        if bounds:
            acc["min"] = [float(v) for v in array.min(0)]
            acc["max"] = [float(v) for v in array.max(0)]
        return self.add("accessors", acc)

    def primitive(self, positions, faces, normals=None, uv=None, joints=None, weights=None, material=None):
        attrs = {"POSITION": self.accessor(positions.astype(np.float32), "VEC3", 34962, bounds=True)}
        if normals is not None:
            attrs["NORMAL"] = self.accessor(normals.astype(np.float32), "VEC3", 34962)
        if uv is not None:
            attrs["TEXCOORD_0"] = self.accessor(uv.astype(np.float32), "VEC2", 34962)
        if joints is not None:
            attrs["JOINTS_0"] = self.accessor(joints.astype(np.uint16), "VEC4", 34962)
            attrs["WEIGHTS_0"] = self.accessor(weights.astype(np.float32), "VEC4", 34962)
        prim = {"attributes": attrs, "indices": self.accessor(faces.astype(np.uint32).ravel(), "SCALAR", 34963)}
        if material is not None:
            prim["material"] = material
        return prim

    def save(self, path):
        while len(self.blob) % 4:
            self.blob.append(0)
        self.json["buffers"][0]["byteLength"] = len(self.blob)
        for key in [k for k, v in self.json.items() if v == []]:
            del self.json[key]
        text = json.dumps(self.json, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(text) + 8 + len(self.blob)))
            f.write(struct.pack("<I", len(text)) + b"JSON" + text)
            f.write(struct.pack("<I", len(self.blob)) + b"BIN\0" + bytes(self.blob))
