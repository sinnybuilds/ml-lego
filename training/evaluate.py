"""Test photo reconstruction on real 3D models the network has never seen.

    python training/evaluate.py bunny.obj dragon.ply ...

Each model is "photographed" with a perspective camera, rebuilt from those pictures, and compared with the
original on the brick grid. IoU 1.0 is a perfect match. "outlines" uses no network.
"""
import argparse
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from brickfig import mesh, net, photos, render, voxel                         # noqa: E402
from brickfig.palette import default_palette                                  # noqa: E402

SETS = {"1 photo": [0], "2 photos": [0, 90], "4 photos": [0, 90, 180, 270]}


def score(got, lab):
    i = [((np.arange(n) + .5) / n * m).astype(int) for n, m in zip(got.shape, lab.shape)]
    t = lab[np.ix_(*i)]
    return (got & t).sum() / (got | t).sum()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--up", choices=["y", "z"])
    ap.add_argument("--weights", default=net.WEIGHTS)
    a = ap.parse_args()
    pal, model = default_palette(), net.PhotoNet(a.weights)
    print(f"{'':16}" + "".join(f"{k:>22}" for k in SETS) + "\n" + " " * 16 + f"{'outlines   network':>22}" * len(SETS))
    for f in a.files:
        occ = voxel.voxelise(mesh.load(f, up=a.up), 72, 1.0, pal).occ
        c = np.argwhere(occ)
        occ = occ[tuple(slice(i, j) for i, j in zip(c.min(0), c.max(0) + 1))]
        row = f"{os.path.basename(f)[:15]:16}"
        for az in SETS.values():
            vs = []
            for t in az:
                rgb, m = render.render(occ.astype(np.uint8), [(.7, .6, .5)], np.zeros(3), 1.0, t, 160, elevation=5, distance=4)
                vs.append(photos.View((rgb * 255).astype(np.uint8), m, t))
            r = [score(photos.reconstruct(vs, 24, 1.0, pal, use_net=n, model=model).occ, occ) for n in (False, True)]
            row += f"{r[0]:>13.2f}{r[1]:>9.2f}"
        print(row, flush=True)


if __name__ == "__main__":
    main()
