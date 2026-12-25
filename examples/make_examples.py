"""Make the example inputs: photos of a penguin and coloured 3D scans of a bunny and a robot.

    python examples/make_examples.py          (needs scikit-image)
"""
import os
import sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from brickfig import figures, render                                          # noqa: E402
from brickfig.photos import _blur                                             # noqa: E402


def grid(parts, res):
    lo, hi = figures.bounds(parts)
    cell = float((hi - lo).max()) / res
    lo = lo - 2 * cell
    return figures.rasterise(parts, lo, cell, tuple(np.ceil((hi - lo) / cell).astype(int) + 3)), lo, cell


def photo(parts, azimuth, size=600, seed=0, res=220):
    """A studio-style photo: grey-beige backdrop with uneven light, a soft floor shadow and sensor noise."""
    lab, lo, cell = grid(parts, res)
    ext = np.array(lab.shape) * cell
    ss = 1
    rgb, mask = render.render(lab, [p.rgb for p in parts], lo, cell, azimuth, size * ss, span=float(ext.max()) * 1.45,
                              elevation=5, distance=3.2, ambient=.62)
    rgb = rgb.reshape(size, ss, size, ss, 3).mean((1, 3))
    a = mask.reshape(size, ss, size, ss).mean((1, 3))[..., None]
    y, x = np.mgrid[0:size, 0:size] / size - .5
    back = np.array([.80, .79, .76]) * (1.02 - .20 * (x + .2) ** 2 - .25 * (y + .1) ** 2)[..., None]
    ys, xs = np.nonzero(mask[::ss, ::ss])
    foot, cx, half = ys.max() / size - .5, xs.mean() / size - .5, np.ptp(xs) / size / 2
    back = back * (1 - .13 * np.exp(-(((x - cx) / half) ** 2 + ((y - foot) / .035) ** 2)))[..., None]
    out = back * (1 - a) + rgb * a
    out = _blur(out, 1) + np.random.default_rng(seed).normal(0, .008, out.shape)
    return Image.fromarray((out.clip(0, 1) * 255).astype(np.uint8))


def scan(parts, path, res=110):
    from skimage.measure import marching_cubes
    lab, lo, cell = grid(parts, res)
    soft = np.pad(lab > 0, 1).astype(float)
    for ax in range(3):
        soft = (np.roll(soft, 1, ax) + 2 * soft + np.roll(soft, -1, ax)) / 4
    v, f, n, _ = marching_cubes(soft, .5)
    i = np.round(v - n * 0).astype(int) - 1
    colour = np.zeros((len(v), 3))
    todo = np.ones(len(v), bool)
    for d in sorted(np.ndindex(5, 5, 5), key=lambda d: sum((k - 2) ** 2 for k in d)):
        j = (i[todo] + np.array(d) - 2).clip(0, np.array(lab.shape) - 1)
        l = lab[tuple(j.T)]
        ids = np.nonzero(todo)[0][l > 0]
        colour[ids] = np.array([p.rgb for p in parts])[l[l > 0] - 1]
        todo[ids] = False
    v = v * cell
    vert = np.zeros(len(v), [("p", "<f4", 3), ("c", "u1", 3)])
    vert["p"], vert["c"] = v, (colour * 255).round()
    face = np.zeros(len(f), [("n", "u1"), ("i", "<i4", 3)])
    face["n"], face["i"] = 3, f
    head = (f"ply\nformat binary_little_endian 1.0\nelement vertex {len(v)}\nproperty float x\nproperty float y\nproperty float z\n"
            f"property uchar red\nproperty uchar green\nproperty uchar blue\nelement face {len(f)}\n"
            "property list uchar int vertex_indices\nend_header\n")
    with open(path, "wb") as h:
        h.write(head.encode() + vert.tobytes() + face.tobytes())


if __name__ == "__main__":
    for name, az in (("front", 0), ("right", 90), ("back", 180), ("left", 270)):
        photo(figures.penguin(), az, seed=az).save(os.path.join(HERE, f"penguin-{name}.jpg"), quality=88)
    scan(figures.bunny(), os.path.join(HERE, "bunny-scan.ply"))
    scan(figures.robot(), os.path.join(HERE, "robot-scan.ply"))
