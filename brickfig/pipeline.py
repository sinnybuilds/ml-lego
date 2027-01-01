"""The whole journey in two calls, shared by the command line and the web page."""
import io
import json
import os
import zipfile
from dataclasses import replace
from . import export, mesh, photos, plan, sides, voxel
from .palette import default_palette
from .parts import SYSTEMS
from .stock import to_buy_csv


SMALLEST = {"nano": 10, "lego": 10, "lego-plates": 24}


def design(shape, options, palette, stock, progress):
    """Bricks for a figure. shape(layers) gives its volume at that height.

    With only owned bricks, a figure that needs more than there are is made smaller: quick drafts find about the tallest
    height that works by halving the range, and a careful one confirms it. If even the smallest does not work, the
    result lists what is missing."""
    build = lambda n, effort, say: plan.build(shape(n), palette, replace(options, layers=n, effort=effort), say, stock)
    low = SMALLEST[options.system]
    if not (stock and stock.only) or options.layers <= low:
        return build(options.layers, options.effort, progress)
    quiet = lambda text, share: None
    # A draft that is a few bricks short can usually be rearranged to fit.
    fits = lambda n: build(n, min(options.effort, 60), quiet).report["stock"]["missing"] <= 3
    progress("Checking your bricks are enough", None)
    n = options.layers
    if not fits(n):
        high = n
        while high - low > 1:
            progress("Finding the tallest one your bricks can make", None)
            n = (low + high) // 2
            low, high = (n, high) if fits(n) else (low, n)
        n = low
    while True:
        model = build(n, options.effort, progress)
        if not model.report["stock"]["missing"] or n <= SMALLEST[options.system]:
            break
        n -= 1
    if n < options.layers:
        model.report["stock"]["layers_wanted"] = options.layers
    return model


def from_scan(name, data, options, palette=None, up=None, turn=0.0, read=lambda n: None, progress=lambda t, s: None,
              stock=None):
    palette = palette or default_palette()
    progress("Reading the 3D file", 0.0)
    m = mesh.load_bytes(name, data, read, up, turn)
    progress("Filling the shape", 0.05)
    ratio = SYSTEMS[options.system].ratio
    return design(lambda n: voxel.voxelise(m, n, ratio, palette), options, palette, stock, progress)


def find_sides(items):
    """Fill in the azimuth of every item that has None there (see from_photos)."""
    views = [photos.make_view(data, az or 0, mask) for data, az, mask in items]
    found = sides.guess(views, {i: az for i, (_, az, _) in enumerate(items) if az is not None})
    return [(data, new if az is None else az, mask) for (data, az, mask), new in zip(items, found)]


def from_photos(items, options, palette=None, use_net=True, progress=lambda t, s: None, stock=None):
    """items: [(image bytes, azimuth in degrees, mask or None)]"""
    palette = palette or default_palette()
    progress("Cutting out the figure", 0.0)
    views = []
    for i, (data, az, mask) in enumerate(items, 1):
        try:
            views.append(photos.make_view(data, az, mask))
        except ValueError as e:
            raise ValueError(f"Photo {i}: {e}") from None
    progress("Rebuilding the 3D shape", 0.05)
    ratio = SYSTEMS[options.system].ratio
    return design(lambda n: photos.reconstruct(views, n, ratio, palette, use_net), options, palette, stock, progress)


def outputs(model, name, stock=None):
    """{file name: text} for everything a builder needs."""
    d = export.to_dict(model, name, stock)
    files = {"model.json": json.dumps(d, separators=(",", ":")), "instructions.html": export.instructions_html(d),
             "parts.csv": export.parts_csv(d)}
    if stock and any(p["missing"] for p in d["parts"]):
        files["to-buy.csv"] = to_buy_csv(d["parts"])
    if model.system.ldraw_height:
        files["model.ldr"] = export.ldraw(model, d)
    return files


def zip_reader(data):
    """For a zipped scan (an .obj with its materials and textures): (main file name, bytes, reader)."""
    z = zipfile.ZipFile(io.BytesIO(data))
    names = {os.path.basename(n): n for n in z.namelist() if not n.endswith("/") and "__MACOSX" not in n}
    main = next((n for e in (".glb", ".gltf", ".obj", ".ply", ".stl") for n in names if n.lower().endswith(e)), None)
    if main is None:
        raise ValueError("no .obj, .stl, .ply or .glb file inside this zip")
    return main, z.read(names[main]), lambda n: z.read(names[b]) if (b := os.path.basename(n.replace("\\", "/"))) in names else None
