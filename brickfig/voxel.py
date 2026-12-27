"""Mesh or point cloud -> brick-sized cells, plus the shared volume helpers."""
from dataclasses import dataclass
import numpy as np


@dataclass
class Volume:
    """occ[x, y, z]: solid cells. votes: (n_solid_cells_with_colour, colours) sparse colour evidence."""
    occ: np.ndarray
    votes: np.ndarray     # (X, Y, Z, C) float32 colour votes; all zero where no colour was seen


def shift(a, axis, step, fill=False):
    """a moved by step along axis; result[i] = a[i + step]."""
    out = np.full_like(a, fill)
    src, dst = [slice(None)] * a.ndim, [slice(None)] * a.ndim
    if step > 0:
        src[axis], dst[axis] = slice(step, None), slice(None, -step)
    else:
        src[axis], dst[axis] = slice(None, step), slice(-step, None)
    out[tuple(dst)] = a[tuple(src)]
    return out


SIDES = [(ax, s) for ax in range(3) for s in (1, -1)]


def erode(a):
    out = a.copy()
    for ax, s in SIDES:
        out &= shift(a, ax, s)
    return out


def dilate(a):
    out = a.copy()
    for ax, s in SIDES:
        out |= shift(a, ax, s)
    return out


def exposed(occ):
    return occ & ~erode(occ)


def flood_outside(wall):
    """Empty cells reachable from outside, except through the floor: scans are often open underneath."""
    p = np.pad(wall, 1)
    p[:, :, 0] = True
    out = np.zeros_like(p)
    out[0], out[-1], out[:, 0], out[:, -1], out[:, :, -1] = (True,) * 5
    out &= ~p
    count = -1
    while count != (count := int(out.sum())):
        out = dilate(out) & ~p
    return out[1:-1, 1:-1, 1:-1]


def components(occ):
    """6-connected component labels (0 = empty) and sizes, largest first."""
    lab = np.zeros(occ.shape, int)
    todo = {tuple(c) for c in np.argwhere(occ)}
    groups = []
    while todo:
        stack = [todo.pop()]
        comp = []
        while stack:
            c = stack.pop()
            comp.append(c)
            for ax, s in SIDES:
                n = list(c)
                n[ax] += s
                n = tuple(n)
                if n in todo:
                    todo.remove(n)
                    stack.append(n)
        groups.append(comp)
    groups.sort(key=len, reverse=True)
    for i, g in enumerate(groups, 1):
        lab[tuple(np.array(g).T)] = i
    return lab, [len(g) for g in groups]


def _winding(tri, shape, axis):
    """Winding number at voxel centres, from rays along one axis. tri is in voxel units.
    Returns (inside, trusted): a ray that ends with non-zero winding met a hole in the scan."""
    a, b = [i for i in range(3) if i != axis]
    n = shape[axis]
    p = tri[:, :, [a, b]] - 0.5
    # A tiny irrational offset keeps rays from passing exactly through shared edges.
    p = p + np.array([1.234e-5, 2.718e-5])
    lo = np.ceil(p.min(1)).astype(int).clip(0)
    hi = np.floor(p.max(1)).astype(int)
    hi = np.minimum(hi, [shape[a] - 1, shape[b] - 1])
    cnt = (hi - lo + 1).clip(0)
    tot = cnt[:, 0] * cnt[:, 1]
    acc = np.zeros((shape[a], shape[b], n + 1), np.int32)
    hits = np.zeros_like(acc)
    keep = np.nonzero(tot)[0]
    start = 0
    while start < len(keep):                           # chunks keep memory bounded
        c = np.cumsum(tot[keep[start:]])
        stop = start + max(1, int(np.searchsorted(c, 4_000_000)))
        ids = keep[start:stop]
        start = stop
        rep = np.repeat(ids, tot[ids])
        k = np.arange(len(rep)) - np.repeat(np.cumsum(tot[ids]) - tot[ids], tot[ids])
        u = lo[rep, 0] + k // cnt[rep, 1]
        v = lo[rep, 1] + k % cnt[rep, 1]
        q = p[rep]
        d = lambda i, j: (q[:, j, 0] - q[:, i, 0]) * (v - q[:, i, 1]) - (q[:, j, 1] - q[:, i, 1]) * (u - q[:, i, 0])
        w0, w1, w2 = d(1, 2), d(2, 0), d(0, 1)
        hit = ((w0 > 0) & (w1 > 0) & (w2 > 0)) | ((w0 < 0) & (w1 < 0) & (w2 < 0))
        rep, u, v, w0, w1, w2 = (x[hit] for x in (rep, u, v, w0, w1, w2))
        area = w0 + w1 + w2
        t = tri[rep][:, :, axis]
        depth = (w0 * t[:, 0] + w1 * t[:, 1] + w2 * t[:, 2]) / area
        cell = np.ceil(depth - 0.5).astype(int).clip(0, n)     # first voxel centre past the hit
        np.add.at(acc, (u, v, cell), np.sign(area).astype(np.int32))
        np.add.at(hits, (u, v, cell), 1)
    wind = np.cumsum(acc, 2)
    count = np.cumsum(hits, 2)
    closed, even = wind[..., -1:] == 0, count[..., -1:] % 2 == 0
    # Where triangles face inconsistent ways, count crossings instead of using their direction.
    inside = np.where(closed, wind != 0, count % 2 == 1)[..., :n]
    trusted = np.broadcast_to(closed | even, inside.shape)
    return np.moveaxis(inside, 2, axis), np.moveaxis(trusted, 2, axis)


def surface_samples(mesh, spacing, limit=1_500_000):
    """Evenly spaced points on the surface: positions, face index, barycentric weights."""
    t = mesh.vertices[mesh.faces]
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2
    want = area / spacing ** 2
    if want.sum() > limit:
        want *= limit / want.sum()
    rng = np.random.default_rng(0)
    n = np.floor(want + rng.random(len(want))).astype(int)
    f = np.repeat(np.arange(len(n)), n)
    r = rng.random((len(f), 2))
    s = np.sqrt(r[:, 0])
    bary = np.stack([1 - s, s * (1 - r[:, 1]), s * r[:, 1]], 1)
    return (t[f] * bary[..., None]).sum(1), f, bary


def grid_for(extent, layers, ratio):
    """Grid size and cell sizes for a model of the given extent, `layers` layers tall."""
    cz = extent[2] / layers
    cxy = cz / ratio
    nx, ny = (max(1, int(np.ceil(extent[i] / cxy - 0.15))) for i in (0, 1))
    return (nx, ny, layers), np.array([cxy, cxy, cz])


def voxelise(mesh, layers, ratio, palette, fill_threshold=0.45, sub=3):
    lo, hi = mesh.vertices.min(0), mesh.vertices.max(0)
    if len(mesh.faces):
        # Scans often carry a few specks far from the figure. Measure the figure by surface area instead.
        p = surface_samples(mesh, float((hi - lo).max()) / 300)[0]
        a, b = np.percentile(p, [0.02, 99.98], axis=0)
        speck = 0.03 * (b - a).max()
        lo, hi = np.where(a - lo > speck, a, lo), np.where(hi - b > speck, b, hi)
    extent = np.maximum(hi - lo, 1e-9)
    if extent[2] < 1e-6 * extent.max():
        raise ValueError("the model is flat: check which way is up")
    shape, cell = grid_for(extent, layers, ratio)
    if max(shape) > 160:
        raise ValueError(f"the model would be {shape[0]}x{shape[1]} studs wide; check which way is up or use fewer layers")
    origin = (lo + hi) / 2 - np.array(shape) * cell / 2
    unit = (mesh.vertices - origin) / cell
    fine = tuple(s * sub for s in shape)

    if len(mesh.faces):
        tri = unit[mesh.faces] * sub
        votes = np.zeros(fine, np.int8)
        for ax in range(3):
            inside, trusted = _winding(tri, fine, ax)
            votes += np.where(trusted, np.where(inside, 1, -1), 0).astype(np.int8)
        solid = votes > 0
        pts, f, bary = surface_samples(mesh, cell[0] / 8)
        rgb = mesh.colour_at(f, bary)
        pts = (pts - origin) / cell
    else:
        pts = unit
        rgb = mesh.vertex_rgb if mesh.vertex_rgb is not None else np.full((len(pts), 3), 0.72)
        solid = np.zeros(fine, bool)

    # Fill what the surface encloses: hollow prints, open bases and point clouds have no solid inside.
    wall = np.zeros(fine, bool)
    wall[tuple(np.floor(pts * sub).astype(int).clip(0, np.array(fine) - 1).T)] = True
    enclosed = ~flood_outside(wall) & ~wall
    if enclosed.sum() > 0.02 * solid.size:
        solid |= dilate(enclosed) & (wall | enclosed)
    for _ in range(3):                          # small holes: thicken the surface until it closes
        if solid.mean() >= 0.05:
            break
        wall = dilate(wall)
        solid |= dilate(~flood_outside(wall) & ~wall)

    frac = solid.reshape(shape[0], sub, shape[1], sub, shape[2], sub).mean((1, 3, 5))
    occ = frac >= fill_threshold

    if occ.sum() < 0.02 * occ.size:
        raise ValueError("this scan has too many holes to tell inside from outside; repair the mesh first")

    votes = np.zeros(shape + (len(palette),), np.float32)
    idx = np.floor(pts).astype(int).clip(0, np.array(shape) - 1)
    np.add.at(votes, (*idx.T, palette.nearest(rgb)), 1.0)
    return Volume(occ, votes)
