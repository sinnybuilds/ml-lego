"""Mesh and point-cloud loading (.obj, .stl, .ply, .glb) with colour, using numpy only.

Everything is converted to one frame: x = right, y = away from the viewer (front is low y), z = up.
"""
import base64
import io
import json
import os
import struct
from dataclasses import dataclass, field
import numpy as np

class ScanError(ValueError):
    """A problem with the file that the person can act on."""


GREY = (0.72, 0.72, 0.74)


@dataclass
class Mesh:
    vertices: np.ndarray                      # (V, 3)
    faces: np.ndarray                         # (F, 3); empty for a point cloud
    vertex_rgb: object = None                 # (V, 3) 0..1
    face_rgb: object = None                   # (F, 3) 0..1
    uv: object = None                         # (F, 3, 2), v measured from the image top
    face_tex: object = None                   # (F,) texture index or -1
    textures: list = field(default_factory=list)  # (h, w, 3) uint8 arrays

    @property
    def has_colour(self):
        return self.vertex_rgb is not None or self.face_rgb is not None or bool(self.textures)

    def colour_at(self, face_idx, bary):
        """Colour of points given by face index and barycentric weights (N, 3)."""
        n = len(face_idx)
        out = np.tile(np.array(GREY), (n, 1))
        if self.face_rgb is not None:
            out = self.face_rgb[face_idx].copy()
        if self.vertex_rgb is not None:
            vc = (self.vertex_rgb[self.faces[face_idx]] * bary[..., None]).sum(1)
            out = vc * out if self.face_rgb is not None else vc
        if self.uv is not None and self.textures:
            uv = (self.uv[face_idx] * bary[..., None]).sum(1)
            tex = self.face_tex[face_idx]
            for t, img in enumerate(self.textures):
                m = tex == t
                if img is None or not m.any():
                    continue
                h, w = img.shape[:2]
                px = np.floor((uv[m, 0] % 1.0) * w).astype(int).clip(0, w - 1)
                py = np.floor((uv[m, 1] % 1.0) * h).astype(int).clip(0, h - 1)
                out[m] = out[m] * (img[py, px, :3] / 255.0)
        return out


def _image(data):
    from PIL import Image
    return np.asarray(Image.open(io.BytesIO(data)).convert("RGB"))


def _linear_to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


# ---------------------------------------------------------------- OBJ
def _load_mtl(text, read):
    mats, cur = {}, None
    for line in text.splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "newmtl":
            cur = mats.setdefault(" ".join(p[1:]), {"rgb": GREY, "tex": None})
        elif cur is not None and p[0] == "Kd" and len(p) >= 4:
            cur["rgb"] = tuple(float(v) for v in p[1:4])
        elif cur is not None and p[0] == "map_Kd":
            data = read(p[-1])
            cur["tex"] = _image(data) if data else None
            if cur["tex"] is not None:
                cur["rgb"] = (1.0, 1.0, 1.0)
    return mats


def load_obj(data, read=lambda name: None):
    v, vc, vt, faces, fuv, fmat = [], [], [], [], [], []
    mats, cur = {}, None
    for line in data.decode("utf-8", "replace").splitlines():
        p = line.split()
        if not p:
            continue
        k = p[0]
        if k == "v":
            v.append([float(t) for t in p[1:4]])
            if len(p) >= 7:
                vc.append([float(t) for t in p[4:7]])
        elif k == "vt":
            vt.append([float(p[1]), float(p[2]) if len(p) > 2 else 0.0])
        elif k == "f":
            idx = []
            for t in p[1:]:
                q = t.split("/")
                a = int(q[0])
                b = int(q[1]) if len(q) > 1 and q[1] else 0
                idx.append((a - 1 if a > 0 else len(v) + a, b - 1 if b > 0 else (len(vt) + b if b < 0 else -1)))
            for i in range(1, len(idx) - 1):
                tri = (idx[0], idx[i], idx[i + 1])
                faces.append([t[0] for t in tri])
                fuv.append([t[1] for t in tri])
                fmat.append(cur)
        elif k == "usemtl":
            cur = " ".join(p[1:])
        elif k == "mtllib":
            m = read(" ".join(p[1:]))
            if m:
                mats.update(_load_mtl(m.decode("utf-8", "replace"), read))
    mesh = Mesh(np.array(v, float).reshape(-1, 3), np.array(faces, int).reshape(-1, 3))
    if vc and len(vc) == len(v):
        mesh.vertex_rgb = np.array(vc)
        if mesh.vertex_rgb.max() > 1.0:
            mesh.vertex_rgb = mesh.vertex_rgb / 255.0
    if mats and faces:
        mesh.face_rgb = np.array([mats.get(m, {"rgb": GREY})["rgb"] for m in fmat])
        names = [n for n, m in mats.items() if m["tex"] is not None]
        if names and vt:
            mesh.textures = [mats[n]["tex"] for n in names]
            fi = np.array(fuv)
            uv = np.array(vt)[np.maximum(fi, 0)]
            uv[..., 1] = 1.0 - uv[..., 1]
            mesh.uv = uv
            lookup = {n: i for i, n in enumerate(names)}
            mesh.face_tex = np.where((fi >= 0).all(1), [lookup.get(m, -1) for m in fmat], -1)
    return mesh


# ---------------------------------------------------------------- STL
def load_stl(data):
    n = struct.unpack("<I", data[80:84])[0] if len(data) >= 84 else 0
    rgb = None
    if len(data) >= 84 and len(data) == 84 + 50 * n:
        rec = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]),
                            count=n, offset=84)
        tri = rec["v"].astype(float)
        a = rec["a"]
        if n and (a & 0x8000).all():               # common "VisCAM" per-face colour extension
            rgb = np.stack([(a >> 10) & 31, (a >> 5) & 31, a & 31], 1) / 31.0
    else:
        nums = [[float(t) for t in ln.split()[1:4]] for ln in data.decode("ascii", "replace").splitlines()
                if ln.strip().startswith("vertex")]
        tri = np.array(nums, float).reshape(-1, 3, 3)
    v, inv = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
    return Mesh(v, inv.reshape(-1, 3), face_rgb=rgb)


# ---------------------------------------------------------------- PLY
_PLY = {"char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1", "short": "i2", "int16": "i2", "ushort": "u2",
        "uint16": "u2", "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4", "float": "f4", "float32": "f4",
        "double": "f8", "float64": "f8"}


def load_ply(data):
    end = data.index(b"end_header")
    end = data.index(b"\n", end) + 1
    fmt, elements = "ascii", []
    for line in data[:end].decode("ascii", "replace").splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "format":
            fmt = p[1]
        elif p[0] == "element":
            elements.append((p[1], int(p[2]), []))
        elif p[0] == "property":
            elements[-1][2].append(p[1:])
    e = ">" if fmt == "binary_big_endian" else "<"
    pos, verts, faces = end, None, []
    lines = iter(data[end:].decode("ascii", "replace").splitlines()) if fmt == "ascii" else None
    for name, count, props in elements:
        has_list = any(p[0] == "list" for p in props)
        if not has_list:
            if fmt == "ascii":
                rows = np.array([[float(t) for t in next(lines).split()] for _ in range(count)])
                cols = {p[1]: rows[:, i] for i, p in enumerate(props)} if count else {}
            else:
                dt = np.dtype([(p[1], e + _PLY[p[0]]) for p in props])
                rec = np.frombuffer(data, dtype=dt, count=count, offset=pos)
                pos += dt.itemsize * count
                cols = {p[1]: rec[p[1]] for p in props}
            if name == "vertex":
                verts = (cols, {p[1]: p[0] for p in props})
            continue
        # Fast path: every polygon is a triangle and the index list is the only property.
        if fmt != "ascii" and len(props) == 1 and count:
            _, ct, it, _ = props[0]
            dt = np.dtype([("n", e + _PLY[ct]), ("i", e + _PLY[it], 3)])
            if pos + dt.itemsize * count <= len(data):
                rec = np.frombuffer(data, dtype=dt, count=count, offset=pos)
                if (rec["n"] == 3).all():
                    pos += dt.itemsize * count
                    if name == "face":
                        faces = rec["i"].astype(int)
                    continue
        for _ in range(count):
            row = iter(next(lines).split()) if fmt == "ascii" else None
            for p in props:
                if p[0] != "list":
                    if row is not None:
                        next(row)
                    else:
                        pos += np.dtype(_PLY[p[0]]).itemsize
                    continue
                if row is not None:
                    n = int(next(row))
                    idx = [int(float(next(row))) for _ in range(n)]
                else:
                    ct, it = np.dtype(e + _PLY[p[1]]), np.dtype(e + _PLY[p[2]])
                    n = int(np.frombuffer(data, ct, 1, pos)[0])
                    pos += ct.itemsize
                    idx = np.frombuffer(data, it, n, pos).tolist()
                    pos += it.itemsize * n
                if name == "face" and p[3] in ("vertex_indices", "vertex_index"):
                    faces.extend([idx[0], idx[i], idx[i + 1]] for i in range(1, n - 1))
    cols, types = verts
    m = Mesh(np.stack([np.asarray(cols[a], float) for a in "xyz"], 1), np.array(faces, int).reshape(-1, 3))
    for names in (("red", "green", "blue"), ("r", "g", "b"), ("diffuse_red", "diffuse_green", "diffuse_blue")):
        if all(n in cols for n in names):
            m.vertex_rgb = np.stack([np.asarray(cols[n], float) for n in names], 1)
            if _PLY[types[names[0]]] == "u1":
                m.vertex_rgb = m.vertex_rgb / 255.0
            break
    return m


# ---------------------------------------------------------------- GLB / glTF 2.0
_COMP = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_NUM = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _node_matrix(n):
    if "matrix" in n:
        return np.array(n["matrix"], float).reshape(4, 4).T
    m = np.eye(4)
    x, y, z, w = n.get("rotation", [0, 0, 0, 1])
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m[:3, :3] = r * np.array(n.get("scale", [1, 1, 1]))
    m[:3, 3] = n.get("translation", [0, 0, 0])
    return m


def load_gltf(data, read=lambda name: None):
    binary = None
    if data[:4] == b"glTF":
        pos, doc = 12, None
        while pos + 8 <= len(data):
            n, kind = struct.unpack("<II", data[pos:pos + 8])
            chunk = data[pos + 8:pos + 8 + n]
            if kind == 0x4E4F534A:
                doc = json.loads(chunk)
            elif kind == 0x004E4942:
                binary = chunk
            pos += 8 + n
    else:
        doc = json.loads(data)
    if not isinstance(doc, dict):
        raise ValueError("no glTF content")
    blocked = {"KHR_draco_mesh_compression", "EXT_meshopt_compression"} & set(doc.get("extensionsRequired", []))
    if blocked:
        raise ScanError(f"this file uses {', '.join(blocked)}; export it again without compression")

    def uri(u):
        return base64.b64decode(u.split(",", 1)[1]) if u.startswith("data:") else read(u)

    buffers = [uri(b["uri"]) if "uri" in b else binary for b in doc.get("buffers", [])]

    def view(i):
        bv = doc["bufferViews"][i]
        o = bv.get("byteOffset", 0)
        return buffers[bv["buffer"]][o:o + bv["byteLength"]], bv.get("byteStride")

    def accessor(i):
        a = doc["accessors"][i]
        dt, k = np.dtype(_COMP[a["componentType"]]), _NUM[a["type"]]
        if "bufferView" not in a:
            return np.zeros((a["count"], k))
        buf, stride = view(a["bufferView"])
        off = a.get("byteOffset", 0)
        size = dt.itemsize * k
        if stride and stride != size:
            raw = np.lib.stride_tricks.as_strided(
                np.frombuffer(buf, np.uint8, offset=off), (a["count"], size), (stride, 1))
            arr = np.frombuffer(raw.tobytes(), dt)
        else:
            arr = np.frombuffer(buf, dt, a["count"] * k, off)
        arr = arr.reshape(a["count"], k).astype(float)
        return arr / np.iinfo(dt).max if a.get("normalized") else arr

    images = {}

    def texture(i):
        src = doc["textures"][i].get("source")
        if src is None:
            return None
        if src not in images:
            im = doc["images"][src]
            raw = view(im["bufferView"])[0] if "bufferView" in im else uri(im["uri"])
            images[src] = _image(raw) if raw else None
        return images[src]

    V, F, VC, FC, UV, FT, textures, base = [], [], [], [], [], [], [], 0

    def visit(i, parent):
        nonlocal base
        n = doc["nodes"][i]
        m = parent @ _node_matrix(n)
        if "mesh" in n:
            for pr in doc["meshes"][n["mesh"]]["primitives"]:
                if pr.get("mode", 4) != 4:
                    continue
                at = pr["attributes"]
                v = accessor(at["POSITION"])
                f = (accessor(pr["indices"]).astype(int) if "indices" in pr else np.arange(len(v))).reshape(-1, 3)
                if np.linalg.det(m[:3, :3]) < 0:
                    f = f[:, ::-1]
                V.append(v @ m[:3, :3].T + m[:3, 3])
                F.append(f + base)
                base += len(v)
                pbr = (doc["materials"][pr["material"]] if "material" in pr else {}).get("pbrMetallicRoughness", {})
                rgb = _linear_to_srgb(pbr.get("baseColorFactor", [1, 1, 1, 1])[:3])
                FC.append(np.tile(rgb, (len(f), 1)))
                VC.append(_linear_to_srgb(accessor(at["COLOR_0"])[:, :3]) if "COLOR_0" in at else np.ones((len(v), 3)))
                tid, uv = -1, np.zeros((len(f), 3, 2))
                if "baseColorTexture" in pbr:
                    tx = pbr["baseColorTexture"]
                    img = texture(tx["index"])
                    key = f"TEXCOORD_{tx.get('texCoord', 0)}"
                    if img is not None and key in at:
                        tid = len(textures)
                        textures.append(img)
                        uv = accessor(at[key])[f]
                UV.append(uv)
                FT.append(np.full(len(f), tid))
        for c in n.get("children", []):
            visit(c, m)

    scene = doc.get("scenes", [{}])[doc.get("scene", 0)]
    for r in scene.get("nodes", range(len(doc.get("nodes", [])))):
        visit(r, np.eye(4))
    if not V:
        raise ScanError("no triangles found in this glTF file")
    return Mesh(np.concatenate(V), np.concatenate(F), np.concatenate(VC), np.concatenate(FC),
                np.concatenate(UV), np.concatenate(FT), textures)


# ---------------------------------------------------------------- entry points
Y_UP = {".obj", ".glb", ".gltf"}


def load_bytes(name, data, read=lambda n: None, up=None, turn=0.0):
    """up: 'y' or 'z' (default: y for obj/glb, z for stl/ply). turn: degrees about the vertical axis."""
    ext = os.path.splitext(name.lower())[1]
    loaders = {".obj": lambda: load_obj(data, read), ".stl": lambda: load_stl(data), ".ply": lambda: load_ply(data),
               ".glb": lambda: load_gltf(data, read), ".gltf": lambda: load_gltf(data, read)}
    if ext not in loaders:
        raise ScanError(f"unsupported 3D file type '{ext}'; use .obj, .stl, .ply or .glb")
    try:
        mesh = loaders[ext]()
    except ScanError:
        raise
    except (ValueError, IndexError, KeyError, TypeError, StopIteration, struct.error, OSError) as e:
        raise ScanError(f"this {ext} file could not be read; it may be damaged or a different format") from e
    if len(mesh.faces):                 # stray points that no triangle uses would distort the size
        used, inv = np.unique(mesh.faces, return_inverse=True)
        mesh.vertices, mesh.faces = mesh.vertices[used], inv.reshape(-1, 3)
        if mesh.vertex_rgb is not None:
            mesh.vertex_rgb = mesh.vertex_rgb[used]
    v = mesh.vertices
    if len(v) == 0 or not np.isfinite(v).all():
        raise ScanError("this 3D file has no usable points")
    if (up or ("y" if ext in Y_UP else "z")) == "y":
        v = np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)
    if turn:
        t = np.deg2rad(turn)
        v = v @ np.array([[np.cos(t), np.sin(t), 0], [-np.sin(t), np.cos(t), 0], [0, 0, 1]])
    mesh.vertices = v
    return mesh


def load(path, **kw):
    folder = os.path.dirname(os.path.abspath(path))

    def read(name):
        # Only files next to the model: a model file must not be able to name any path on the disk.
        p = os.path.join(folder, os.path.basename(name.replace("\\", "/")))
        if not os.path.isfile(p):
            return None
        with open(p, "rb") as f:
            return f.read()

    with open(path, "rb") as f:
        return load_bytes(path, f.read(), read, **kw)
