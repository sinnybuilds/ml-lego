import csv
import io
import json
import struct
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path
import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from brickfig import export, figures, mesh, net, photos, pipeline, plan, render, sides, stability, stock, voxel   # noqa: E402
from brickfig.palette import default_palette, load_palette                                          # noqa: E402
from brickfig.parts import SYSTEMS, shapes                                                          # noqa: E402

PAL = default_palette()
RED, BLUE, WHITE = (PAL.names.index(n) for n in ("Red", "Blue", "White"))


def volume(occ, colour=RED):
    votes = np.zeros(occ.shape + (len(PAL),), np.float32)
    votes[..., colour] = occ
    return voxel.Volume(occ, votes)


def cube(lo=(0, 0, 0), hi=(1, 1, 1)):
    v = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float)
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
                  [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    return v, f


def check_model(m):
    """Things that must hold for every model, checked from the bricks alone."""
    seen = {}
    for i, b in enumerate(m.bricks):
        for x, y in b.cells:
            assert 0 <= x < m.size[0] and 0 <= y < m.size[1] and 0 <= b.z < m.size[2]
            assert (x, y, b.z) not in seen, "two bricks share a cell"
            seen[(x, y, b.z)] = i
    allowed = {(s.name, s.cells) for s in shapes(m.system)}
    assert all((b.shape.name, b.shape.cells) in allowed and 0 <= b.colour < len(m.palette) for b in m.bricks)
    # Connected, worked out independently of the stability module.
    link = {i: set() for i in range(len(m.bricks))}
    for (x, y, z), i in seen.items():
        if (j := seen.get((x, y, z + 1))) is not None:
            link[i].add(j)
            link[j].add(i)
    reach, stack = {0}, [0]
    while stack:
        for j in link[stack.pop()] - reach:
            reach.add(j)
            stack.append(j)
    assert len(reach) == len(m.bricks), "model is not in one piece"
    assert m.report["connected"] and m.report["stands"]
    return seen, link


# ---------------------------------------------------------------- loading
def test_every_format_loads_the_same_cube():
    v, f = cube()
    obj = "\n".join(["v " + " ".join(map(str, p)) for p in v] + ["f " + " ".join(str(i + 1) for i in t) for t in f]).encode()
    tri = v[f].astype("<f4")
    stl = b"\0" * 80 + struct.pack("<I", 12) + b"".join(b"\0" * 12 + t.tobytes() + b"\0\0" for t in tri)
    ascii_stl = ("solid x\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join(f"vertex {p[0]} {p[1]} {p[2]}\n" for p in t)
                                         + "endloop\nendfacet\n" for t in tri)).encode()
    ply = ("ply\nformat ascii 1.0\nelement vertex 8\nproperty float x\nproperty float y\nproperty float z\nelement face 12\n"
           "property list uchar int vertex_indices\nend_header\n" + "".join("%g %g %g\n" % tuple(p) for p in v)
           + "".join("3 %d %d %d\n" % tuple(t) for t in f)).encode()
    for name, data in (("a.obj", obj), ("a.stl", stl), ("b.stl", ascii_stl), ("a.ply", ply), ("a.glb", glb(v, f))):
        m = mesh.load_bytes(name, data, up="z")
        assert len(m.faces) == 12, name
        assert np.allclose(np.ptp(m.vertices, axis=0), 1), name
        vol = voxel.voxelise(m, 6, 1.0, PAL)
        assert vol.occ.all() and vol.occ.shape == (6, 6, 6), name


def glb(v, f, colour=(1, 0, 0, 1), image=None):
    v32, idx = v.astype("<f4").tobytes(), f.astype("<u2").tobytes()
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
           "materials": [{"pbrMetallicRoughness": {"baseColorFactor": list(colour)}}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(v), "type": "VEC3"},
                         {"bufferView": 1, "componentType": 5123, "count": f.size, "type": "SCALAR"}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(v32)},
                           {"buffer": 0, "byteOffset": len(v32), "byteLength": len(idx)}]}
    blob = v32 + idx
    if image is not None:
        uv = np.stack([v[:, 0], 1 - v[:, 2]], 1).astype("<f4").tobytes()
        o = len(blob)
        blob += uv + image
        doc["bufferViews"] += [{"buffer": 0, "byteOffset": o, "byteLength": len(uv)}, {"buffer": 0, "byteOffset": o + len(uv), "byteLength": len(image)}]
        doc["accessors"].append({"bufferView": 2, "componentType": 5126, "count": len(v), "type": "VEC2"})
        doc["images"], doc["textures"] = [{"bufferView": 3, "mimeType": "image/png"}], [{"source": 0}]
        doc["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
        doc["meshes"][0]["primitives"][0]["attributes"]["TEXCOORD_0"] = 2
    blob += b"\0" * (-len(blob) % 4)
    doc["buffers"] = [{"byteLength": len(blob)}]
    j = json.dumps(doc).encode()
    j += b" " * (-len(j) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 20 + len(j) + 8 + len(blob)) + struct.pack("<II", len(j), 0x4E4F534A) + j
            + struct.pack("<II", len(blob), 0x004E4942) + blob)


def test_glb_texture_lands_the_right_way_up():
    img = np.zeros((8, 8, 3), np.uint8)
    img[:4] = (201, 26, 9)          # red at the top of the picture
    img[4:] = (0, 85, 191)
    f = io.BytesIO()
    Image.fromarray(img).save(f, "PNG")
    v, t = cube()
    m = mesh.load_bytes("a.glb", glb(v, t, (1, 1, 1, 1), f.getvalue()), up="z")
    g = plan.paint(voxel.voxelise(m, 8, 1.0, PAL), PAL, 10, 0.3)
    assert (g[1:-1, 0, 6] == RED).all() and (g[1:-1, 0, 1] == BLUE).all()


def test_y_up_front_faces_low_y():
    # glTF: +y up, +z towards the viewer. A nose at +z must end up at the front (low y).
    v, f = cube((0, 0, 0), (1, 2, 5))
    m = mesh.load_bytes("a.glb", glb(v, f))
    assert np.allclose(np.ptp(m.vertices, axis=0), (1, 5, 2)) and m.vertices[:, 1].min() == -5


def test_model_file_cannot_read_outside_its_folder(tmp_path):
    (tmp_path / "secret.mtl").write_text("newmtl a\nKd 1 0 0\n")
    d = tmp_path / "in"
    d.mkdir()
    (d / "a.obj").write_text("mtllib ../secret.mtl\nusemtl a\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    assert mesh.load(str(d / "a.obj")).face_rgb is None


@pytest.mark.parametrize("ext", ["ply", "stl", "obj", "glb", "gltf", "xyz"])
def test_damaged_files_give_a_plain_message(ext):
    for data in (b"", b"nope", b"glTF" + bytes(30), b"ply\nend_header\n", bytes(200)):
        with pytest.raises(mesh.ScanError):
            mesh.load_bytes("a." + ext, data)


# ---------------------------------------------------------------- filling
def ball(n=40, r=1.0, open_below=None):
    th, ph = np.meshgrid(np.linspace(0, np.pi, n), np.linspace(0, 2 * np.pi, 2 * n), indexing="ij")
    v = r * np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], -1).reshape(-1, 3)
    i = np.arange((n - 1) * 2 * n).reshape(n - 1, 2 * n)[:, :-1].ravel()
    f = np.concatenate([np.stack([i, i + 2 * n, i + 1], 1), np.stack([i + 1, i + 2 * n, i + 2 * n + 1], 1)])
    if open_below is not None:
        f = f[v[f][:, :, 2].min(1) > open_below]
    return v, f


@pytest.mark.parametrize("kind", ["closed", "open base", "hollow", "flipped triangles", "points", "specks"])
def test_scans_with_common_faults_come_out_solid(kind):
    v, f = ball(open_below=-0.7 if kind == "open base" else None)
    if kind == "hollow":
        v2, f2 = ball(r=0.93)
        v, f = np.concatenate([v, v2]), np.concatenate([f, f2[:, ::-1] + len(v)])
    if kind == "flipped triangles":
        f[::2] = f[::2, ::-1]
    if kind == "specks":
        v = np.concatenate([v, [[0, 0, -3], [0.001, 0, -3], [0, 0.001, -3]]])
        f = np.concatenate([f, [[len(v) - 3, len(v) - 2, len(v) - 1]]])
    vol = voxel.voxelise(mesh.Mesh(v, f if kind != "points" else np.zeros((0, 3), int)), 20, 1.0, PAL)
    nx, ny, nz = vol.occ.shape
    assert vol.occ[nx // 2, ny // 2, 1:-1].all(), "hollow or missing inside"
    want = {"open base": 0.62}.get(kind, np.pi / 6)
    assert abs(vol.occ.mean() - want) < 0.1


def test_unusable_scan_is_refused():
    v, f = cube()
    with pytest.raises(ValueError):
        voxel.voxelise(mesh.Mesh(v, f[:2]), 20, 1.0, PAL)


# ---------------------------------------------------------------- planning
@pytest.mark.parametrize("system", list(SYSTEMS))
@pytest.mark.parametrize("name", ["bunny", "robot"])
def test_example_scans_build(system, name):
    data = (ROOT / "examples" / f"{name}-scan.ply").read_bytes()
    layers = 40 if system == "lego-plates" else 20
    m = pipeline.from_scan(f"{name}.ply", data, plan.Options(system=system, layers=layers, effort=60))
    check_model(m)
    assert m.report["shape_match"] > 0.93
    names = {PAL.names[b.colour] for b in m.bricks}
    assert ("Medium Blue" in names and "White" in names) if name == "bunny" else ("Yellow" in names)


@pytest.mark.parametrize("seed", range(12))
def test_random_figures_hold_together(seed):
    parts = figures.random_figure(np.random.default_rng(seed))
    lo, hi = figures.bounds(parts)
    cell = (hi[2] - lo[2]) / 18
    shape = tuple(np.ceil((hi - lo) / cell).astype(int) + 1)
    lab = figures.rasterise(parts, lo, cell, shape)
    votes = np.zeros(shape + (len(PAL),), np.float32)
    col = PAL.nearest([p.rgb for p in parts])
    for c in np.argwhere(lab):
        votes[(*c, col[lab[tuple(c)] - 1])] = 1
    check_model(plan.build(voxel.Volume(lab > 0, votes), PAL, plan.Options(effort=30)))


def test_thin_diagonal_gets_joined():
    occ = np.zeros((8, 3, 8), bool)
    for i in range(8):
        occ[i, 1, i] = occ[min(i + 1, 7), 1, i] = True
    occ[:, :, 0] = True
    check_model(plan.build(volume(occ), PAL, plan.Options(effort=0, stand="never")))


def test_top_heavy_figure_is_made_to_stand():
    occ = np.zeros((9, 9, 10), bool)
    occ[4, 4, :5] = occ[4, 5, :5] = True
    occ[:, :, 5:] = True
    m = plan.build(volume(occ), PAL, plan.Options(effort=0))
    check_model(m)
    assert (m.report["stand"] or m.report["necks_thickened"]) and m.report["balance"]["tip_degrees"] >= 6


def test_one_colour_per_brick_and_seams_overlap():
    occ = np.ones((8, 8, 6), bool)
    vol = volume(occ)
    vol.votes[4:, ..., RED], vol.votes[4:, ..., BLUE] = 0, 1
    m = plan.build(vol, PAL, plan.Options(effort=50))
    for b in m.bricks:
        for x, y in b.cells:
            if x in (0, 7) or y in (0, 7) or b.z in (0, 5):
                assert b.colour == (RED if x < 4 else BLUE)
    prints = Counter((b.z, frozenset(b.cells)) for b in m.bricks)
    stacked = sum((z + 1, c) in prints for z, c in prints)
    assert stacked <= 2


def test_hanging_weight_and_balance():
    # A 1x8 beam on a single stud at one end: its weight must show up as a lever on that joint.
    s = SYSTEMS["nano"]
    by = {t.name + str(t.w): t for t in shapes(s)}
    bricks = {0: plan.Brick(0, 0, 0, by["1x11"], RED), 1: plan.Brick(0, 0, 1, by["1x88"], RED)}
    ids = np.full((8, 1, 2), -1)
    ids[0, 0, 0], ids[:, 0, 1] = 0, 1
    j, = stability.joints(stability.Graph(bricks, ids), s)
    weight = 8 * s.grams_per_stud / 1000 * 9.81
    assert j["safety"] == pytest.approx((0.5 * s.clutch_n) / (weight * 3))
    assert stability.balance(ids)["margin_studs"] < 0


# ---------------------------------------------------------------- photos
def views(name="bunny", azimuths=(0, 90, 180, 270), size=128):
    parts = figures.DEMOS[name]()
    lo, hi = figures.bounds(parts)
    cell = float((hi - lo).max()) / 70
    lab = figures.rasterise(parts, lo - cell, cell, tuple(np.ceil((hi - lo) / cell).astype(int) + 2))
    out = []
    for az in azimuths:
        rgb, m = render.render(lab, [p.rgb for p in parts], lo - cell, cell, az, size)
        out.append(photos.View((rgb * 255).astype(np.uint8), m, az))
    return out, lab


def overlap(a, lab):
    """IoU after resampling the true shape onto the brick grid."""
    c = np.argwhere(lab)
    t = lab[tuple(slice(i, j) for i, j in zip(c.min(0), c.max(0) + 1))] > 0
    i = [((np.arange(n) + .5) / n * m).astype(int) for n, m in zip(a.shape, t.shape)]
    t = t[np.ix_(*i)]
    return (a & t).sum() / (a | t).sum()


def test_side_views_are_not_mirrored():
    """An L-shaped figure reaching towards +x and +y must come back with the same handedness."""
    lab = np.zeros((30, 30, 30), np.uint8)
    lab[10:20, 10:20], lab[20:28, 12:18, 20:26], lab[12:18, 20:28, 4:10] = 1, 2, 3
    cols = [PAL.rgb[WHITE], PAL.rgb[RED], PAL.rgb[BLUE]]
    vs = []
    for az in (0, 90, 180, 270):
        rgb, m = render.render(lab, cols, np.zeros(3), 1.0, az, 128)
        vs.append(photos.View((rgb * 255).astype(np.uint8), m, az))
    vol = photos.reconstruct(vs, 20, 1.0, PAL, use_net=False)
    assert overlap(vol.occ, lab) > 0.85
    g = plan.paint(vol, PAL, 6, 0.3)
    red, blue = np.argwhere(g == RED).mean(0), np.argwhere(g == BLUE).mean(0)
    mid = np.array(g.shape) / 2
    assert red[0] > mid[0] and red[2] > mid[2] and blue[1] > mid[1] and blue[2] < mid[2]


# One photo leaves the depth to guesswork: the penguin works, while the bunny only reaches 0.43.
@pytest.mark.parametrize("name,az,least", [("bunny", (0, 90, 180, 270), 0.80), ("bunny", (0, 90), 0.72),
                                           ("bunny", (20, 140, 260), 0.72), ("penguin", (0,), 0.65)])
def test_network_rebuilds_shape(name, az, least):
    vs, lab = views(name, az)
    assert overlap(photos.reconstruct(vs, 24, 1.0, PAL).occ, lab) > least


def test_cut_out_on_uneven_backdrop():
    y, x = np.mgrid[0:200, 0:200] / 200
    img = np.stack([.8 - .15 * x, .79 - .15 * x, .76 - .1 * y], -1) + np.random.default_rng(0).normal(0, .01, (200, 200, 3))
    true = (x - .5) ** 2 / .04 + (y - .55) ** 2 / .09 < 1
    img[true] = (.2, .3, .7)
    img[true & (abs(x - .5) < .07) & (abs(y - .55) < .1)] = (.93, .93, .92)     # pale patch inside
    m = photos.cut_out((img.clip(0, 1) * 255).astype(np.uint8))
    assert (m & true).sum() / (m | true).sum() > 0.93


def test_shadow_is_not_a_new_colour():
    img = np.zeros((90, 90, 3))
    img[:] = np.array([.1, .33, .75]) * np.linspace(1, .6, 90)[:, None, None]
    img[30:60, 30:60] = (.95, .95, .95)
    v = photos.without_shading([photos.View((img * 255).astype(np.uint8), np.ones((90, 90), bool), 0)])[0]
    names = {PAL.names[c] for c in PAL.nearest(v.rgb[::7, ::7] / 255)}
    assert "White" in names and len(names) == 2


def test_example_photos_become_a_penguin():
    items = [((ROOT / "examples" / f"penguin-{n}.jpg").read_bytes(), az, None) for n, az in photos.HEAD_ON.items()]
    m = pipeline.from_photos(items, plan.Options(layers=28, effort=30))
    check_model(m)
    names = {PAL.names[b.colour] for b in m.bricks}
    assert {"Dark Blue", "White", "Orange", "Red", "Black"} <= names and len(names) <= 8
    # The beak is the furthest forward part of the head, and it is orange.
    head = [(y, b) for b in m.bricks if 16 <= b.z <= 23 for _, y in b.cells]
    assert PAL.names[min(head, key=lambda t: t[0])[1].colour] == "Orange"


def test_sides_of_unordered_photos():
    order = ("left", "front", "back", "right")
    items = [((ROOT / "examples" / f"penguin-{s}.jpg").read_bytes(), None, None) for s in order]
    assert [az for _, az, _ in pipeline.find_sides(items)] == [270, 0, 180, 90]


def test_sides_are_shared_out():
    flat = np.log(np.full(8, 1 / 8))
    front = np.log(np.array([.7, .02, .2, .02, .02, .01, .01, .02]))
    assert sorted(sides.share_out([front, front])) == [0, 2]             # the second-best side is close enough
    sure = np.log(np.array([.993] + [.001] * 7))
    assert sides.share_out([sure, sure]) == [0, 0]                       # two photos of the same side
    assert sides.share_out([front, flat], known={1: 0})[1] == 0                # a side the user chose is kept
    assert len(sides.share_out([flat] * 30)) == 30


def test_blank_photo_is_refused():
    f = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(f, "PNG")
    with pytest.raises(ValueError, match="Photo 1"):
        pipeline.from_photos([(f.getvalue(), 0, None)], plan.Options())


# ---------------------------------------------------------------- output
@pytest.fixture(scope="module")
def built():
    data = (ROOT / "examples" / "bunny-scan.ply").read_bytes()
    return pipeline.from_scan("b.ply", data, plan.Options(system="lego", layers=16, effort=30))


def test_steps_place_each_brick_once_onto_something(built):
    d = export.to_dict(built)
    seen, link = check_model(built)
    placed, order = set(), [i for s in d["steps"] for i in s["bricks"]]
    assert sorted(order) == list(range(len(built.bricks)))
    for s in d["steps"]:
        new = set(s["bricks"])
        for i in s["bricks"]:
            if built.bricks[i].z > 0 and "own" not in s["note"]:
                assert link[i] & placed, "brick placed in mid air"
        placed |= new


def owned(text, only=False, system="nano"):
    return stock.Stock(stock.read_stock(text), system, PAL, only)


def used(model):
    return Counter((b.shape.name, b.colour) for b in model.bricks)


def test_parts_and_stock(built):
    s = owned("Shape,Colour,Count\n1x2,white,3\n")
    d = export.to_dict(built, stock=s)
    assert sum(p["count"] for p in d["parts"]) == len(built.bricks)
    row = next(p for p in d["parts"] if p["shape"] == "1x2" and p["colour"] == "White")
    assert row["owned"] == min(3, row["count"]) and row["missing"] == row["count"] - row["owned"]
    assert sum(int(r["count"]) for r in csv.DictReader(io.StringIO(export.parts_csv(d)))) == len(built.bricks)
    buy = stock.read_stock(pipeline.outputs(built, "x", s)["to-buy.csv"])
    assert sum(buy.values()) == sum(p["missing"] for p in d["parts"])


def test_brick_lists_are_read():
    got = stock.read_stock('\ufeffPart,Color,Quantity,Is Spare\n3001,4,2,False\n3001,Red,1,True\n"3020",326,5,False\n'
                           "3004,Light Bluish Grey,7,\n3005,No Such Colour,4,\n3005,1,0,\n")
    assert got == {("3001", 4): 3, ("3020", 330): 5, ("3004", 71): 7}
    s = owned("Part,Color,Quantity\n3065,4,2\n3004,4,1\n3004pr0001,4,9\n3023,4,5\n", system="lego")
    assert s.start == {("1x2", RED): 3}, "other mould counts, printed bricks and plates do not"
    for bad in ("", "a,b\n1,2\n", "Part,Color,Quantity\n3001,4,many\n"):
        with pytest.raises(ValueError):
            stock.read_stock(bad)


def sample(only, share=1.0):
    rows = stock.read_stock((ROOT / "site" / "sample-bricks.csv").read_text())
    return stock.Stock({k: int(n * share) for k, n in rows.items()}, "lego", PAL, only)


@pytest.mark.parametrize("name", ["bunny", "robot"])
def test_only_owned_bricks_are_used(name):
    s = sample(True)
    o = plan.Options(system="lego", layers=24, effort=120)
    m = pipeline.from_scan("a.ply", (ROOT / "examples" / f"{name}-scan.ply").read_bytes(), o, stock=s)
    assert not used(m) - s.start, "more bricks than there are"
    assert m.report["connected"] and m.report["stands"] and m.report["stock"]["missing"] == 0
    # Hidden bricks may be any colour, but none of them may show.
    ids = export.id_grid(m)
    inside = voxel.components(np.pad(ids < 0, 1, constant_values=True))[0][1:-1, 1:-1, 1:-1] > 1
    seen = {m.bricks[ids[tuple(c)]].colour for c in np.argwhere(voxel.exposed((ids >= 0) | inside) & (ids >= 0))}
    assert seen <= s.shown


def test_too_few_bricks_say_what_is_missing():
    s = sample(True, 0.1)
    o = plan.Options(system="lego", layers=16, effort=30)
    m = pipeline.from_scan("a.ply", (ROOT / "examples" / "robot-scan.ply").read_bytes(), o, stock=s)
    assert m.report["stock"]["missing"] == sum((used(m) - s.start).values()) > 0
    assert m.options.layers == pipeline.SMALLEST["lego"]


def test_owned_bricks_come_first():
    o = plan.Options(system="lego", layers=18, effort=120)
    data = (ROOT / "examples" / "robot-scan.ply").read_bytes()
    free, mine = (pipeline.from_scan("a.ply", data, o, stock=s) for s in (None, sample(False)))
    have = lambda m: sum((used(m) & sample(False).start).values()) / len(m.bricks)
    assert have(mine) > have(free)
    assert mine.report["stock"]["missing"] == sum((used(mine) - sample(False).start).values())


def test_ldraw_bricks_cover_the_same_cells(built):
    """Rebuild the occupied cells from the LDraw file alone and compare."""
    text = export.ldraw(built, export.to_dict(built))
    size = {v: k for k, v in SYSTEMS["lego"].straight.items()}
    cells = Counter()
    for ln in text.splitlines():
        p = ln.split()
        if p[0] != "1":
            continue
        x, y, z = map(float, p[2:5])
        r = np.array(list(map(float, p[5:14]))).reshape(3, 3)
        assert np.linalg.det(r) == pytest.approx(1)
        part = p[14][:-4]
        if part == "2357":
            local = [(0, 0), (20, 0), (0, 20)]           # stud positions in the LDraw part
        else:
            a, b = size[part]                             # long side along x
            local = [((i - (b - 1) / 2) * 20, (j - (a - 1) / 2) * 20) for i in range(b) for j in range(a)]
        for lx, lz in local:
            q = r @ [lx, 0, lz]
            cells[(round((x + q[0] - 10) / 20), round((z + q[2] - 10) / 20), round(-y / 24) - 1)] += 1
    assert cells == Counter((x, y, b.z) for b in built.bricks for x, y in b.cells)


def test_html_is_self_contained_and_escaped(built):
    h = pipeline.outputs(built, "<script>alert(1)</script>")["instructions.html"]
    assert "<script" not in h and "http" not in h.replace("http://www.w3.org", "")


def test_custom_palette(tmp_path):
    p = tmp_path / "p.json"
    p.write_text('{"Red": "#C91A09", "My mint": "#aaffcc"}')
    pal = load_palette(p)
    assert pal.ids[0] == 4 and pal.ids[1] is None and len(set(pal.codes)) == 2
    assert len(set(PAL.codes)) == len(PAL)


def test_command_line(tmp_path):
    z = tmp_path / "scan.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.write(ROOT / "examples" / "robot-scan.ply", "folder/robot.ply")
    r = subprocess.run([sys.executable, "-m", "brickfig", "scan", str(z), "-o", str(tmp_path / "out"), "--layers", "12",
                        "--effort", "10", "--system", "lego"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert {p.name for p in (tmp_path / "out").iterdir()} == {"model.json", "instructions.html", "parts.csv", "model.ldr"}
    r = subprocess.run([sys.executable, "-m", "brickfig", "scan", "missing.ply"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode and "Traceback" not in r.stderr
