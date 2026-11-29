"""Minimal glTF 2.0 binary (.glb) writer.

Only what the testbed needs: triangle meshes with normals and UVs, PBR
materials with optional embedded textures, node hierarchy with extras,
and KHR_lights_punctual lights. Output is deterministic for identical input.
"""

import io
import json
import struct

import numpy as np
from PIL import Image

FLOAT = 5126
UINT32 = 5125
ARRAY_BUFFER = 34962
ELEMENT_ARRAY_BUFFER = 34963


class Glb:
    def __init__(self):
        self._bin = bytearray()
        self.doc = {
            "asset": {"version": "2.0", "generator": "3d-frp tools/testbed_assets"},
            "scene": 0,
            "scenes": [{"nodes": []}],
            "nodes": [],
            "meshes": [],
            "materials": [],
            "accessors": [],
            "bufferViews": [],
            "buffers": [],
        }
        self._lights = []

    # -- buffers -----------------------------------------------------------

    def _view(self, data: bytes, target=None) -> int:
        while len(self._bin) % 4:
            self._bin.append(0)
        view = {"buffer": 0, "byteOffset": len(self._bin), "byteLength": len(data)}
        if target:
            view["target"] = target
        self._bin.extend(data)
        self.doc["bufferViews"].append(view)
        return len(self.doc["bufferViews"]) - 1

    def _accessor(self, array: np.ndarray, kind: str, target, with_bounds=False) -> int:
        if kind == "SCALAR":
            array = np.ascontiguousarray(array, dtype=np.uint32)
            ctype, count = UINT32, array.size
        else:
            array = np.ascontiguousarray(array, dtype=np.float32)
            ctype, count = FLOAT, array.shape[0]
        acc = {
            "bufferView": self._view(array.tobytes(), target),
            "componentType": ctype,
            "count": int(count),
            "type": kind,
        }
        if with_bounds:
            acc["min"] = [float(v) for v in array.min(axis=0)]
            acc["max"] = [float(v) for v in array.max(axis=0)]
        self.doc["accessors"].append(acc)
        return len(self.doc["accessors"]) - 1

    # -- content -----------------------------------------------------------

    def image(self, img: Image.Image, name: str) -> int:
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        self.doc.setdefault("images", []).append(
            {"name": name, "mimeType": "image/png", "bufferView": self._view(buf.getvalue())}
        )
        self.doc.setdefault("samplers", [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}])
        self.doc.setdefault("textures", []).append({"source": len(self.doc["images"]) - 1, "sampler": 0})
        return len(self.doc["textures"]) - 1

    def material(self, name, color=(1, 1, 1, 1), roughness=0.8, metallic=0.0,
                 texture=None, emissive=None, emissive_strength=None, double_sided=False) -> int:
        pbr = {"baseColorFactor": list(color), "roughnessFactor": roughness, "metallicFactor": metallic}
        if texture is not None:
            pbr["baseColorTexture"] = {"index": texture}
        mat = {"name": name, "pbrMetallicRoughness": pbr, "doubleSided": double_sided}
        if emissive is not None:
            mat["emissiveFactor"] = list(emissive)
            if emissive_strength is not None:
                mat["extensions"] = {"KHR_materials_emissive_strength": {"emissiveStrength": emissive_strength}}
                self._use("KHR_materials_emissive_strength")
        self.doc["materials"].append(mat)
        return len(self.doc["materials"]) - 1

    def mesh(self, name, parts) -> int:
        """parts: list of (geometry, material) where geometry is (pos, nrm, uv, idx)."""
        prims = []
        for (pos, nrm, uv, idx), mat in parts:
            prims.append({
                "attributes": {
                    "POSITION": self._accessor(pos, "VEC3", ARRAY_BUFFER, with_bounds=True),
                    "NORMAL": self._accessor(nrm, "VEC3", ARRAY_BUFFER),
                    "TEXCOORD_0": self._accessor(uv, "VEC2", ARRAY_BUFFER),
                },
                "indices": self._accessor(idx, "SCALAR", ELEMENT_ARRAY_BUFFER),
                "material": mat,
                "mode": 4,
            })
        self.doc["meshes"].append({"name": name, "primitives": prims})
        return len(self.doc["meshes"]) - 1

    def point_light(self, name, color, intensity_cd, range_m=None) -> int:
        light = {"name": name, "type": "point", "color": list(color), "intensity": intensity_cd}
        if range_m:
            light["range"] = range_m
        self._lights.append(light)
        self._use("KHR_lights_punctual")
        return len(self._lights) - 1

    def node(self, name, mesh=None, translation=None, light=None, extras=None,
             children=None, root=True) -> int:
        n = {"name": name}
        if mesh is not None:
            n["mesh"] = mesh
        if translation is not None:
            n["translation"] = [float(v) for v in translation]
        if light is not None:
            n["extensions"] = {"KHR_lights_punctual": {"light": light}}
        if extras:
            n["extras"] = extras
        if children:
            n["children"] = children
        self.doc["nodes"].append(n)
        idx = len(self.doc["nodes"]) - 1
        if root:
            self.doc["scenes"][0]["nodes"].append(idx)
        return idx

    def _use(self, ext):
        used = self.doc.setdefault("extensionsUsed", [])
        if ext not in used:
            used.append(ext)

    # -- output ------------------------------------------------------------

    def write(self, path):
        if self._lights:
            self.doc.setdefault("extensions", {})["KHR_lights_punctual"] = {"lights": self._lights}
        for key in ("materials", "meshes"):
            if not self.doc[key]:
                del self.doc[key]
        while len(self._bin) % 4:
            self._bin.append(0)
        self.doc["buffers"] = [{"byteLength": len(self._bin)}]
        js = json.dumps(self.doc, separators=(",", ":"), sort_keys=True).encode()
        js += b" " * ((4 - len(js) % 4) % 4)
        total = 12 + 8 + len(js) + 8 + len(self._bin)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total))
            f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
            f.write(struct.pack("<II", len(self._bin), 0x004E4942) + bytes(self._bin))
