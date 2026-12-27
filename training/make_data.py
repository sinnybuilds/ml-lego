"""Make training data for PhotoNet: random procedural figures, "photos" of each, and labelled points.

    python training/make_data.py --out /tmp/photonet --count 10000
    python training/make_data.py --out /tmp/sidenet --count 10000 --faces      (pictures only, for train_sides.py)
"""
import argparse
import os
import sys
from multiprocessing import Pool
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from brickfig import figures, net, render                                   # noqa: E402
from brickfig.photos import View, crop, scale_for                            # noqa: E402

RES, POINTS, VIEWS = 88, 5000, 7


def one(job):
    seed, faces = job
    rng = np.random.default_rng(seed)
    parts = figures.random_figure(rng, faces)
    lo, hi = figures.bounds(parts)
    cell = float((hi - lo).max()) / (64 if faces else RES)
    lo = lo - cell
    lab = figures.rasterise(parts, lo, cell, tuple(np.ceil((hi - lo) / cell).astype(int) + 2))
    used = np.argwhere(lab)
    a, b = used.min(0), used.max(0) + 1
    lab = lab[a[0]:b[0], a[1]:b[1], a[2]:b[2]]
    dims = np.array(lab.shape)
    base = np.array([-dims[0] * cell / 2, -dims[1] * cell / 2, 0.0])

    az = np.array([0, 90, 180, 270, *rng.uniform(0, 360, VIEWS - 4)])
    distance = None if rng.random() < .2 else rng.uniform(2.2, 7)
    lift = rng.uniform(-3, 14) if rng.random() < .6 else 0.0
    views = []
    for t in az:
        light = rng.normal([-.3, -.7, .8], .4)
        rgb, m = render.render(lab, [p.rgb for p in parts], base, cell, t + rng.normal(0, 4), 96,
                               elevation=lift + rng.normal(0, 2), distance=distance, light=light,
                               span=float(np.linalg.norm(dims) * cell) * 1.15,
                               ambient=rng.uniform(.4, .8))
        if m.sum() < 30:
            return None
        views.append(View((rgb * 255).astype(np.uint8), m, t))
    s = scale_for(views)
    images = np.stack([(crop(v, s) * 255).round().astype(np.uint8) for v in views])
    if faces:
        return images, az.astype(np.float32)

    # Half the points anywhere in the box around the figure, half close to its surface.
    n = POINTS // 2
    far = rng.uniform(-.06, 1.06, (n, 3)) * dims
    skin = np.argwhere((lab > 0) & (render_shell(lab)))
    near = skin[rng.integers(len(skin), size=POINTS - n)] + .5 + rng.normal(0, 2.5, (POINTS - n, 3))
    q = np.concatenate([far, near])
    i = np.floor(q).astype(int)
    ok = ((i >= 0) & (i < dims)).all(1)
    inside = np.zeros(POINTS, bool)
    inside[ok] = lab[tuple(i[ok].T)] > 0
    pts = (q * cell + base) * s / (dims[2] * cell)          # normalised like photos.reconstruct
    return images, az.astype(np.float32), pts.astype(np.float16), inside


def render_shell(lab):
    from brickfig.voxel import exposed
    return exposed(lab > 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--count", type=int, default=10000)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--seed", type=int, default=1_000_000)
    ap.add_argument("--faces", action="store_true", help="figures with a clear front, pictures only")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    out = [[] for _ in range(2 if a.faces else 4)]
    with Pool(a.workers) as pool:
        for k, r in enumerate(pool.imap_unordered(one, ((s, a.faces) for s in range(a.seed, a.seed + a.count)), chunksize=8), 1):
            if r:
                for o, v in zip(out, r):
                    o.append(v)
            if k % 1000 == 0:
                print(k, flush=True)
    for name, o in zip(("images", "azimuths", "points", "inside"), out):
        np.save(os.path.join(a.out, name + ".npy"), np.stack(o))


if __name__ == "__main__":
    main()
