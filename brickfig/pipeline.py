"""The whole journey in two calls, shared by the command line and the web page."""
import io
import os
import zipfile
from . import export, mesh, photos, plan, sides, voxel
from .palette import default_palette
from .parts import SYSTEMS


def from_scan(name, data, options, palette=None, up=None, turn=0.0, read=lambda n: None, progress=lambda t, s: None):
    palette = palette or default_palette()
    progress("Reading the 3D file", 0.0)
    m = mesh.load_bytes(name, data, read, up, turn)
    progress("Filling the shape", 0.05)
    v = voxel.voxelise(m, options.layers, SYSTEMS[options.system].ratio, palette)
    return plan.build(v, palette, options, progress)


def find_sides(items):
    """Fill in the azimuth of every item that has None there (see from_photos)."""
    views = [photos.make_view(data, az or 0, mask) for data, az, mask in items]
    found = sides.guess(views, {i: az for i, (_, az, _) in enumerate(items) if az is not None})
    return [(data, new if az is None else az, mask) for (data, az, mask), new in zip(items, found)]


def from_photos(items, options, palette=None, use_net=True, progress=lambda t, s: None):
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
    v = photos.reconstruct(views, options.layers, SYSTEMS[options.system].ratio, palette, use_net)
    return plan.build(v, palette, options, progress)


def outputs(model, name, stock=None):
    """{file name: text} for everything a builder needs."""
    d = export.to_dict(model, name, stock)
    import json
    files = {"model.json": json.dumps(d, separators=(",", ":")), "instructions.html": export.instructions_html(d),
             "parts.csv": export.parts_csv(d)}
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
