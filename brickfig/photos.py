"""Photos -> 3D: cut out the figure, line the views up, rebuild the shape, project the colours."""
import io
from dataclasses import dataclass
import numpy as np
from . import net
from .palette import srgb_to_oklab
from .voxel import Volume, grid_for, exposed

HEAD_ON = {"front": 0, "right": 90, "back": 180, "left": 270}


@dataclass
class View:
    rgb: np.ndarray        # (h, w, 3) uint8
    mask: np.ndarray       # (h, w) bool
    azimuth: float


def _blur(a, r):
    """Box blur by cumulative sums, edges repeated."""
    for ax in (0, 1):
        p = np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in range(a.ndim)], mode="edge")
        c = np.cumsum(p, ax, dtype=np.float64)
        n = a.shape[ax]
        a = (np.take(c, np.arange(2 * r + 1, n + 2 * r + 1), ax) - np.take(c, np.arange(n), ax)) / (2 * r + 1)
    return a


def _flood2(seed, allowed):
    """Grow seed through allowed pixels with row and column sweeps."""
    cur = seed & allowed
    n = -1
    while n != (n := int(cur.sum())):
        for ax in (0, 1):
            for flip in (False, True):
                a, c = (np.flip(allowed, ax), np.flip(cur, ax)) if flip else (allowed, cur)
                idx = np.arange(a.shape[ax]).reshape((-1, 1) if ax == 0 else (1, -1))
                last_seed = np.maximum.accumulate(np.where(c, idx, -1), ax)
                last_wall = np.maximum.accumulate(np.where(a, -1, idx), ax)
                g = a & (last_seed > last_wall)
                cur = cur | (np.flip(g, ax) if flip else g)
    return cur


def _largest(mask):
    """Largest connected blob."""
    left, best, size = mask.copy(), mask, 0
    for _ in range(50):
        if int(left.sum()) <= size:
            break
        seed = np.zeros_like(mask)
        seed.flat[int(np.argmax(left))] = True
        blob = _flood2(seed, left)
        if int(blob.sum()) > size:
            best, size = blob, int(blob.sum())
        left &= ~blob
    return best


def cut_out(rgb):
    """Find the figure on a fairly plain background: model the background from the photo's border,
    then keep what differs from it. Returns a bool mask."""
    lab = _blur(srgb_to_oklab(rgb / 255.0), 1)
    h, w = lab.shape[:2]
    b = max(2, min(h, w) // 40)
    yy, xx = np.mgrid[0:h, 0:w]
    # Smooth lighting across the backdrop is fitted with a quadratic surface per channel.
    x, y = (xx / w - 0.5).ravel(), (yy / h - 0.5).ravel()
    A = np.stack([np.ones(h * w), x, y, x * x, y * y, x * y], 1)
    border = ((yy < b) | (yy >= h - b) | (xx < b) | (xx >= w - b)).ravel()
    flat = lab.reshape(-1, 3)
    use = border.copy()
    for _ in range(4):                       # refit without outliers, e.g. a foot touching the border
        coef = np.linalg.lstsq(A[use], flat[use], rcond=None)[0]
        d = flat - A @ coef
        tint = np.hypot(d[:, 1], d[:, 2])
        # A floor shadow is darker than the backdrop but keeps its tint, so darkening alone counts less.
        dark = np.where((d[:, 0] < 0) & (tint < 0.03), 0.4, 0.8)
        res = np.hypot(d[:, 0] * dark, tint * 1.6)
        use = border & (res <= max(np.median(res[border]) * 3.5, 0.02))
    noise = np.percentile(res[use], 95)
    # Otsu threshold between backdrop and figure, kept above the backdrop's own noise.
    hist, edges = np.histogram(res, 128)
    p, mid = hist / hist.sum(), (edges[1:] + edges[:-1]) / 2
    w0, m0 = np.cumsum(p), np.cumsum(p * mid)
    with np.errstate(divide="ignore", invalid="ignore"):
        between = np.nan_to_num((m0[-1] * w0 - m0) ** 2 / (w0 * (1 - w0)))
    thr = max(min(mid[int(between.argmax())] * 0.55, 0.16), noise * 1.8, 0.03)
    # Start from pixels that clearly differ, then follow weaker differences that touch them, such as
    # a white belly in front of a pale wall.
    weak = max(noise * 1.8, 0.035)
    fg = _flood2((res > thr).reshape(h, w), (res > min(thr, weak)).reshape(h, w))
    r = max(1, min(h, w) // 250)
    fg = _blur(fg.astype(float), r) > 0.5
    fg = _largest(fg)
    edge = np.zeros_like(fg)
    edge[0], edge[-1], edge[:, 0], edge[:, -1] = True, True, True, True
    return ~_flood2(edge, ~fg)               # fill holes such as a white belly on a white backdrop


def read_photo(data, max_side=512):
    """(rgb uint8, alpha mask or None), upright and at a workable size."""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    im.thumbnail((max_side, max_side))
    a = None
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        im = im.convert("RGBA")
        a = np.asarray(im)[..., 3] > 127
        if a.all() or not a.any():
            a = None
    return np.asarray(im.convert("RGB")), a


def make_view(data, azimuth, mask=None):
    rgb, alpha = read_photo(data)
    m = alpha if mask is None else mask
    if m is None:
        m = cut_out(rgb)
    share = m.mean()
    if share < 0.01 or share > 0.9:
        raise ValueError("could not separate the figure from the background; use a plain backdrop "
                         "with space around the figure, or a PNG with the background removed")
    return View(rgb, m, float(azimuth) % 360)


def _colour_centres(lab, k):
    """Representative colours by k-means. Pixels are first pooled into fine colour bins that count almost
    equally, so a tiny black eye is not swallowed by a large navy body."""
    bins, where, n = np.unique(np.round(lab / 0.03).astype(int), axis=0, return_inverse=True, return_counts=True)
    keep = n >= max(8, len(lab) // 20000)
    mean = np.stack([np.bincount(where.ravel(), lab[:, i]) for i in range(3)], 1) / n[:, None]
    p, weight = (mean[keep], n[keep] ** 0.3) if keep.sum() >= 2 else (mean, n * 1.0)
    c = [p[weight.argmax()]]
    for _ in range(min(k, len(p)) - 1):
        d = ((p[:, None] - np.array(c)[None]) ** 2).sum(2).min(1)
        c.append(p[(d * weight).argmax()])
    c = np.array(c)
    for _ in range(12):
        near = ((p[:, None] - c[None]) ** 2).sum(2).argmin(1)
        c = np.array([np.average(p[near == i], axis=0, weights=weight[near == i]) if (near == i).any() else c[i]
                      for i in range(len(c))])
    return c


def without_shading(views, k=22):
    """The same views with each painted area in one flat colour.

    A shaded patch has the same colour ratios as its lit neighbour and blends into it smoothly. Two real
    colours meet at a sharp edge. Groups that pass both tests are treated as one paint."""
    # Tint counts more than lightness here: light changes within one paint, tint hardly does.
    w = np.array([0.7, 2.2, 2.2])
    pix = [srgb_to_oklab(v.rgb / 255.0) * w for v in views]
    pool = np.concatenate([p[v.mask] for p, v in zip(pix, views)])
    c = _colour_centres(pool, k)
    k = len(c)
    labels = []
    for p, v in zip(pix, views):
        lab = np.full(v.mask.shape, -1)
        q = p[v.mask]
        lab[v.mask] = np.concatenate([((q[i:i + 20000, None] - c[None]) ** 2).sum(2).argmin(1)
                                      for i in range(0, len(q), 20000)])
        labels.append(lab)
    soft, total = np.zeros((k, k)), np.zeros((k, k))
    for p, lab in zip(pix, labels):
        for ax in (0, 1):
            n = lab.shape[ax]
            take = lambda a, lo, hi: a.take(range(lo, hi), ax)
            a, b = take(lab, 0, n - 3), take(lab, 3, n)
            step = np.linalg.norm((take(p, 0, n - 3) - take(p, 3, n)) / w, axis=2)
            m = (a >= 0) & (b >= 0) & (a != b)
            np.add.at(total, (a[m], b[m]), 1)
            np.add.at(soft, (a[m], b[m]), step[m] < 0.05)
    soft, total = soft + soft.T, total + total.T
    # For one paint under more or less light, OKLab a/L and b/L stay the same.
    c = c / w
    ratio = c[:, 1:] / np.maximum(c[:, :1], 0.05)
    bright = np.maximum(c[:, None, 0], c[None, :, 0])
    same = ((np.linalg.norm(ratio[:, None] - ratio[None], axis=2) < 0.1)
            & (np.minimum(c[:, None, 0], c[None, :, 0]) > 0.55 * bright))
    touch = (total > 20) & (soft > 0.4 * total)
    # Every pair in a group must match, so that navy cannot creep into black through ever darker shades.
    groups = [{i} for i in range(k)]
    for i, j in sorted(zip(*np.nonzero(touch & same)), key=lambda p: -soft[p]):
        a, b = (next(g for g in groups if q in g) for q in (i, j))
        if a is not b and all(same[p, q] for p in a for q in b):
            a |= b
            groups.remove(b)
    flat = [np.zeros_like(v.rgb) for v in views]
    for g in groups:
        where = [np.isin(lab, list(g)) for lab in labels]
        mine = np.concatenate([v.rgb[m] for v, m in zip(views, where)])
        if not len(mine):
            continue
        # The well-lit part shows the true colour best; the very brightest may be a reflection.
        light = mine.sum(1)
        a, b = np.quantile(light, [0.55, 0.9])
        colour = mine[(light >= a) & (light <= b)].mean(0)
        for f, m in zip(flat, where):
            f[m] = colour.round()
    # Photos are often a little dark. If the figure has pale neutral paint, lift the brightest to white.
    paint = np.concatenate([f[v.mask] for f, v in zip(flat, views)]) / 255
    top = paint.max(1)
    pale = (top > 0.72) & (top - paint.min(1) < 0.12 * top)
    gain = float(np.clip(0.98 / top[pale].max(), 1, 1.3)) if pale.mean() > 0.01 else 1.0
    return [View((f * gain).clip(0, 255).astype(np.uint8), v.mask, v.azimuth) for f, v in zip(flat, views)]


def frame(view):
    """(centre column, bottom row, height in px, width in px) of the figure."""
    ys, xs = np.nonzero(view.mask)
    return (xs.min() + xs.max() + 1) / 2, ys.max() + 1, ys.max() + 1 - ys.min(), xs.max() + 1 - xs.min()


def scale_for(views):
    """World height given to the figure so that every view fits the square crop."""
    widest = max(frame(v)[3] / frame(v)[2] for v in views)
    return min(1.0, 1.4 / widest)


def crop(view, scale, size=net.SIZE):
    """(4, size, size) network input: figure centred, resampled with area averaging."""
    cx, bottom, h, _ = frame(view)
    px = net.SPAN * h / scale                      # crop side in photo pixels
    x0, y0 = cx - px / 2, bottom - h / scale * (0.5 + net.SPAN / 2)
    ss = 4
    t = (np.arange(size * ss) + 0.5) / (size * ss) * px
    xi, yi = np.floor(x0 + t).astype(int), np.floor(y0 + t).astype(int)
    H, W = view.mask.shape
    ok = ((yi >= 0) & (yi < H))[:, None] & ((xi >= 0) & (xi < W))[None]
    yi, xi = yi.clip(0, H - 1)[:, None], xi.clip(0, W - 1)[None]
    m = (view.mask[yi, xi] & ok).astype(np.float32)
    im = np.concatenate([view.rgb[yi, xi] / 255.0 * m[..., None], m[..., None]], 2).astype(np.float32)
    return im.reshape(size, ss, size, ss, 4).mean((1, 3)).transpose(2, 0, 1)


def _to_pixels(view, scale, pts):
    cx, bottom, h, _ = frame(view)
    r, f = net.camera(view.azimuth)
    x = cx + (pts[:, 0] * r[0] + pts[:, 1] * r[1]) * h / scale
    y = bottom - pts[:, 2] * h / scale
    return x, y, pts[:, 0] * f[0] + pts[:, 1] * f[1]


def reconstruct(views, layers, ratio, palette, use_net=True, sub=2, model=None):
    """Views -> Volume. The network fills in what outlines alone cannot show (undersides, hollows and
    the depth of a single photo); the outlines then trim anything that sticks out of any photo."""
    if not views:
        raise ValueError("no photos given")
    s = scale_for(views)
    nz = layers * sub
    dz = s / nz
    dxy = dz / ratio
    nx = int(np.ceil(net.SPAN / dxy / 2)) * 2
    g = (np.arange(nx) + 0.5 - nx / 2) * dxy
    z = (np.arange(nz) + 0.5) * dz
    X, Y, Z = np.meshgrid(g, g, z, indexing="ij")
    pts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)

    hull = np.ones(len(pts), bool)
    for v in views:
        soft = _blur(v.mask.astype(float), max(1, int(frame(v)[2] * dxy / s / 3)))
        x, y, _ = _to_pixels(v, s, pts)
        H, W = soft.shape
        xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
        ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
        hull &= ok & (soft[yi.clip(0, H - 1), xi.clip(0, W - 1)] > (0.4 if len(views) < 5 else 0.3))
    if not hull.any():
        raise ValueError("the photos do not agree with each other; check that each one has the right direction")

    solid = hull.copy()
    if use_net:
        ids = np.nonzero(hull)[0]
        p = (model or net.PhotoNet()).predict(np.stack([crop(v, s) for v in views]), [v.azimuth for v in views], pts[ids])
        field = np.zeros(len(pts), np.float32)
        field[ids] = p
        field = field.reshape(nx, nx, nz)
        for ax in range(3):                        # a light blur removes single-stud bumps and pits
            q = np.pad(field, [(1, 1) if i == ax else (0, 0) for i in range(3)], mode="edge")
            field = (q.take(range(0, q.shape[ax] - 2), ax) + 2 * field + q.take(range(2, q.shape[ax]), ax)) / 4
        solid = (field.ravel() > 0.5) & hull
        if solid.sum() < 0.15 * hull.sum():        # far outside what the network has learned
            solid = hull
    else:
        azs = np.array([v.azimuth for v in views])
        side_on = np.abs(np.sin(np.deg2rad(azs[:, None] - azs[None]))).max() > 0.5
        if not side_on:                            # outlines from one direction say nothing about depth
            half = max(frame(v)[3] / frame(v)[2] for v in views) * s / 2 * 0.8
            _, f = net.camera(views[0].azimuth)
            solid &= np.abs(pts[:, 0] * f[0] + pts[:, 1] * f[1]) <= half
    solid = solid.reshape(nx, nx, nz)

    # Crop to the figure and average down to brick cells.
    used = [np.nonzero(solid.any(tuple(j for j in range(3) if j != a)))[0] for a in (0, 1)]
    ext = [(u[-1] + 1 - u[0]) * dxy for u in used]
    shape, cell = grid_for((*ext, s), layers, ratio)
    pick = []
    for a in (0, 1):
        n = shape[a] * sub
        start = (used[a][0] + used[a][-1] + 1 - n) // 2
        pick.append(np.arange(start, start + n))
    pad = max(0, -min(p[0] for p in pick), max(p[-1] for p in pick) - nx + 1)
    solid = np.pad(solid, ((pad, pad), (pad, pad), (0, 0)))
    fine = solid[np.ix_(pick[0] + pad, pick[1] + pad, np.arange(nz))]
    occ = fine.reshape(shape[0], sub, shape[1], sub, shape[2], sub).mean((1, 3, 5)) >= 0.5

    origin = np.array([(pick[a][0] - nx / 2) * dxy for a in (0, 1)] + [0.0])
    return Volume(occ, project_colours(occ, origin, cell, without_shading(views), s, palette))


def project_colours(occ, origin, cell, views, scale, palette):
    """Each surface cell collects palette votes from the photos that see it."""
    votes = np.zeros(occ.shape + (len(palette),), np.float32)
    skin = exposed(occ)
    cells = np.argwhere(skin)
    for v in views:
        r, f = net.camera(v.azimuth)
        # Points on the faces that look towards this camera.
        for axis, sign in ((0, 1), (0, -1), (1, 1), (1, -1)):
            facing = -sign * f[axis]
            if facing < 0.3:
                continue
            nb = cells.copy()
            nb[:, axis] += sign
            inside = (nb[:, axis] >= 0) & (nb[:, axis] < occ.shape[axis])
            open_ = ~inside
            open_[inside] = ~occ[tuple(nb[inside].T)]
            c = cells[open_]
            base = c + 0.5
            base[:, axis] += 0.5 * sign
            # March towards the camera to skip faces hidden behind another part.
            seen = np.ones(len(c), bool)
            for step in np.arange(0.5, max(occ.shape[:2]) * 1.5, 0.5):
                q = base[:, :2] - f * step
                i = np.floor(q).astype(int)
                ok = (i >= 0).all(1) & (i < occ.shape[:2]).all(1)
                if not ok.any():
                    break
                hit = np.zeros(len(c), bool)
                hit[ok] = occ[i[ok, 0], i[ok, 1], c[ok, 2]]
                seen &= ~hit
            c, base = c[seen], base[seen]
            for du in (-.33, -.11, .11, .33):
                for dv in (-.33, -.11, .11, .33):
                    q = base.copy()
                    q[:, 1 - axis] += du
                    q[:, 2] += dv
                    x, y, _ = _to_pixels(v, scale, origin + q * cell)
                    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
                    H, W = v.mask.shape
                    ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
                    ok[ok] = v.mask[yi[ok], xi[ok]]
                    col = palette.nearest(v.rgb[yi[ok], xi[ok]] / 255.0)
                    np.add.at(votes, (*c[ok].T, col), facing ** 2)
    return votes
