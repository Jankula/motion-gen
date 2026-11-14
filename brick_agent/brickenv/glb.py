"""Read triangle geometry from binary glTF (.glb) files, including Habitat's quantized ones.

The iTHOR scenes from hssd/ai2thor-hab store positions as normalized integers
(KHR_mesh_quantization) with the scale in the node transform, and textures as Basis
Universal images. We read the geometry and each primitive's base colour, and ignore textures.
"""

import json
import struct
from dataclasses import dataclass

import numpy as np

from . import quat as Q

_CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


@dataclass
class MeshPart:
    name: str              # node path, e.g. "FloorPlan1_physics/Wall"
    vertices: np.ndarray   # (V, 3) in the file's scene frame
    faces: np.ndarray      # (F, 3)
    color: tuple           # RGBA base colour factor of the material (texture ignored)


def _node_matrix(n):
    if "matrix" in n:
        return np.array(n["matrix"], dtype=np.float64).reshape(4, 4).T
    m = np.eye(4)
    q = np.array(n.get("rotation", [0, 0, 0, 1]), dtype=np.float64)
    m[:3, :3] = Q.to_matrix(q) * np.array(n.get("scale", [1, 1, 1]))
    m[:3, 3] = n.get("translation", [0, 0, 0])
    return m


def read_glb(path):
    """All mesh primitives of the default scene, transformed to the scene frame."""
    b = open(path, "rb").read()
    if b[:4] != b"glTF":
        raise ValueError(f"{path} is not a binary glTF file")
    jlen = struct.unpack("<I", b[12:16])[0]
    g = json.loads(b[20:20 + jlen])
    off = 20 + jlen
    blen = struct.unpack("<I", b[off:off + 4])[0]
    binc = b[off + 8: off + 8 + blen]

    def accessor(i):
        a = g["accessors"][i]
        bv = g["bufferViews"][a["bufferView"]]
        dt = np.dtype(_CT[a["componentType"]])
        n = _NC[a["type"]]
        stride = bv.get("byteStride", dt.itemsize * n)
        start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        rows = np.frombuffer(binc, np.uint8, count=stride * (a["count"] - 1) + dt.itemsize * n, offset=start)
        rows = np.lib.stride_tricks.as_strided(rows, (a["count"], n * dt.itemsize), (stride, 1))
        arr = np.ascontiguousarray(rows).view(dt).reshape(a["count"], n).astype(np.float64)
        if a.get("normalized"):
            arr = np.maximum(arr / np.iinfo(dt).max, -1.0)
        return arr

    parts = []

    def walk(i, parent_m, parent_name):
        node = g["nodes"][i]
        m = parent_m @ _node_matrix(node)
        name = f"{parent_name}/{node.get('name', i)}" if parent_name else str(node.get("name", i))
        if "mesh" in node:
            for p in g["meshes"][node["mesh"]]["primitives"]:
                if p.get("mode", 4) != 4:
                    continue
                v = accessor(p["attributes"]["POSITION"])
                v = v @ m[:3, :3].T + m[:3, 3]
                f = accessor(p["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in p else np.arange(len(v)).reshape(-1, 3)
                color = (0.7, 0.7, 0.7, 1.0)
                if "material" in p:
                    color = tuple(g["materials"][p["material"]].get("pbrMetallicRoughness", {}).get("baseColorFactor", color))
                parts.append(MeshPart(name, v, f, color))
        for c in node.get("children", []):
            walk(c, m, name)

    for root in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(root, np.eye(4), "")
    return parts


def merge(parts):
    """One (vertices, faces) mesh from several parts."""
    vs, fs, n = [], [], 0
    for p in parts:
        vs.append(p.vertices)
        fs.append(p.faces + n)
        n += len(p.vertices)
    if not vs:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    return np.concatenate(vs), np.concatenate(fs)
