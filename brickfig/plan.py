"""Coloured volume -> brick model that holds together.

Follows LEGO_RULES.md: hollow 2-stud shell (4.2), running bond with alternating direction (4.1),
one colour per brick with free-colour hidden cells (2.1), every brick connected (3.1), stands up (4.3).
"""
import math
import random
from dataclasses import dataclass, field
import numpy as np
from . import stability
from .parts import SYSTEMS, shapes
from .voxel import Volume, components, erode, exposed, shift

EMPTY, ANY = -1, -2          # colour grid codes; ANY = hidden cell, colour is free


@dataclass
class Options:
    system: str = "nano"
    layers: int = 24
    wall: int = 2             # shell thickness in studs; 0 = solid
    max_colours: int = 10
    smooth: float = 0.35      # 0 = keep every speckle
    stand: str = "auto"       # auto, always, never
    effort: int = 300         # improvement rounds
    seed: int = 1


@dataclass
class Brick:
    x: int
    y: int
    z: int
    shape: object
    colour: int
    real: int = ANY           # the colour taken from the owned bricks, for a hidden brick whose colour is free

    @property
    def cells(self):
        return [(self.x + i, self.y + j) for i, j in self.shape.cells]


@dataclass
class Model:
    options: Options
    palette: object
    size: tuple
    bricks: list
    report: dict = field(default_factory=dict)

    @property
    def system(self):
        return SYSTEMS[self.options.system]


# ---------------------------------------------------------------- colours
def paint(volume, palette, max_colours, smooth):
    """One palette colour per visible cell; everything else ANY or EMPTY."""
    occ = volume.occ
    skin = exposed(occ)
    grid = np.where(occ, ANY, EMPTY)
    cells = np.argwhere(skin)
    if not len(cells):
        return grid
    v = volume.votes[tuple(cells.T)].astype(np.float64)
    index = {tuple(c): i for i, c in enumerate(cells)}
    nbrs = [[index[t] for d in np.ndindex(3, 3, 3) if d != (1, 1, 1)
             and (t := (c[0] + d[0] - 1, c[1] + d[1] - 1, c[2] + d[2] - 1)) in index] for c in map(tuple, cells)]
    # Cells no photo or sample reached copy their neighbours, spreading outwards.
    known = v.sum(1) > 0
    if not known.any():
        v[:] = 1.0
        known[:] = True
    while not known.all():
        fresh = [i for i in np.nonzero(~known)[0] if any(known[j] for j in nbrs[i])]
        if not fresh:
            v[~known] = v[known].sum(0)
            break
        add = [v[[j for j in nbrs[i] if known[j]]].sum(0) for i in fresh]
        for i, a in zip(fresh, add):
            v[i] = a
        known[fresh] = True
    v /= v.sum(1, keepdims=True)

    # Drop the colours that cost least to replace until few enough remain. A colour that is distinct from
    # everything else (black eyes) survives even when it is rare.
    dist = np.linalg.norm(palette.lab[:, None] - palette.lab[None], axis=2)
    lab = v.argmax(1)
    keep = sorted(set(lab.tolist()))
    while len(keep) > 1:
        count = np.bincount(lab, minlength=len(palette))
        cost = [(math.sqrt(count[k]) * min(dist[k, j] for j in keep if j != k), k) for k in keep]
        c, k = min(cost)
        if len(keep) <= max_colours and c > 0.12:
            break
        keep.remove(k)
        to = min(keep, key=lambda j: dist[k, j])
        v[:, to] += v[:, k]
        v[:, k] = 0
        lab = v.argmax(1)
        keep = sorted(set(lab.tolist()) & set(keep))

    # Small high-contrast details (eyes, a mouth) carry the character: let them win a cell that they only
    # partly cover.
    for i, nb in enumerate(nbrs):
        if nb:
            around = np.bincount(lab[nb], minlength=len(palette)).argmax()
            v[i] *= np.where((dist[around] > 0.35) & (v[i] > 0.25), 1.8, 1.0)
    lab = v.argmax(1)

    # Smooth speckle: a cell changes when its neighbours outvote its own evidence.
    if smooth > 0:
        for _ in range(4):
            new = lab.copy()
            for i, nb in enumerate(nbrs):
                if nb:
                    s = v[i] + smooth * np.bincount(lab[nb], minlength=len(palette)) / len(nb)
                    new[i] = int(s.argmax())
            if (new == lab).all():
                break
            lab = new
    grid[tuple(cells.T)] = lab
    return grid


# ---------------------------------------------------------------- tiling
class Tiler:
    def __init__(self, grid, system, seed=1, stock=None, filler=0):
        self.grid = grid
        self.stock, self.filler = stock, filler
        if stock:
            stock.reset()
        self.shapes = shapes(system)
        self.sizes = sorted({len(s.cells) for s in self.shapes}, reverse=True)
        self.ids = np.full(grid.shape, -1, int)
        self.bricks = {}
        self.next = 0
        self.locked = set()       # bricks laid as bridges; taking one out would undo a repair
        self.rng = random.Random(seed)
        # For a target cell: every shape at every offset that covers it.
        self.placements = [(s, [(i - a, j - b) for i, j in s.cells], a, b) for s in self.shapes for a, b in s.cells]

    def add(self, b):
        self.bricks[self.next] = b
        if self.stock:
            b.real = self.stock.take(b.shape.name, b.colour, self.filler)
        for x, y in b.cells:
            self.ids[x, y, b.z] = self.next
        self.next += 1

    def remove(self, i):
        b = self.bricks.pop(i)
        if self.stock:
            self.stock.give_back(b.shape.name, b.real)
        for x, y in b.cells:
            self.ids[x, y, b.z] = -1
        return b

    def fill_layer(self, z, cells, noise=0.0):
        """Greedy tiling of the given free cells, hardest-to-connect cells first."""
        ids, grid = self.ids, self.grid
        nz = grid.shape[2]
        free = {c: int(grid[c[0], c[1], z]) for c in cells}
        below = {c: int(ids[c[0], c[1], z - 1]) for c in free} if z > 0 else {}
        above = {c: int(ids[c[0], c[1], z + 1]) for c in free} if z + 1 < nz else {}
        solid_up = {c: z + 1 < nz and grid[c[0], c[1], z + 1] != EMPTY for c in free}
        solid_dn = {c: z > 0 and grid[c[0], c[1], z - 1] != EMPTY for c in free}
        rnd = self.rng.random
        stock = self.stock
        order = sorted(free, key=lambda c: (solid_up[c] + solid_dn[c],
                                            sum((c[0] + i, c[1] + j) in free for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))),
                                            rnd() * noise, c[1], c[0]))
        along_x = z % 2 == 0
        for cell in order:
            if cell not in free:
                continue
            cx, cy = cell
            best, score = None, -1e9
            if stock:
                helps = {c: stock.helps(c) for c in set(free.values())}
            for shape, offs, ax, ay in self.placements:
                cols, fp = set(), []
                for i, j in offs:
                    c = (cx + i, cy + j)
                    col = free.get(c)
                    if col is None:
                        break
                    if col != ANY:
                        cols.add(col)
                        if len(cols) > 1:
                            break
                    fp.append(c)
                else:
                    n = len(fp)
                    u = [t for c in fp if (t := below.get(c, -1)) >= 0]
                    o = [t for c in fp if (t := above.get(c, -1)) >= 0]
                    us, os_ = set(u), set(o)
                    s = n * 10 + len(us) * 8 + len(u) * 2 + len(os_) * 8 + len(o) * 2
                    # A brick must be able to grip something above or below.
                    if not any(solid_dn[c] or solid_up[c] for c in fp):
                        s -= 500
                    elif z > 0 and not any(solid_dn[c] for c in fp):
                        s -= 120
                    for st in (us, os_):
                        if len(st) == 1:
                            b = self.bricks[next(iter(st))]
                            if len(b.shape.cells) == n and set(b.cells) == set(fp):
                                s -= 30            # same footprint stacked straight on: no lock
                    if cols:
                        s -= 3 * sum(free[c] == ANY for c in fp)
                    if stock:
                        c = next(iter(cols)) if cols else ANY
                        if helps[c] and not stock.has(shape.name, c):
                            s -= 1000 if stock.only else 12 * n + 30
                    if shape.name == "corner":
                        s += 3
                    elif shape.w != shape.d and (shape.w > shape.d) == along_x:
                        s += 4
                    if noise:
                        s += noise * rnd() * 14
                    if s > score:
                        best, score = (shape, cx - ax, cy - ay, next(iter(cols)) if cols else ANY, fp), s
            shape, x, y, col, fp = best
            self.add(Brick(x, y, z, shape, col))
            for c in fp:
                del free[c]

    def layer_cells(self, z):
        return [tuple(c) for c in np.argwhere(self.grid[:, :, z] != EMPTY).tolist()]

    def tile_all(self, sweeps=1):
        nz = self.grid.shape[2]
        for z in range(nz):
            self.fill_layer(z, self.layer_cells(z))
        for _ in range(sweeps):
            for z in range(nz - 1, -1, -1):
                for i in {int(i) for i in np.unique(self.ids[:, :, z]) if i >= 0}:
                    self.remove(i)
                self.fill_layer(z, self.layer_cells(z))

    def redo(self, centre, radius=3, noise=0.0, depth=1):
        """Take out the bricks around a cell and tile that patch again. Returns (removed, first new id)."""
        x, y, z = centre
        gone = []
        first = self.next
        zs = list(range(max(0, z - depth), min(self.grid.shape[2], z + depth + 1)))
        window = (slice(max(0, x - radius), x + radius + 1), slice(max(0, y - radius), y + radius + 1))
        for k in zs:
            for i in np.unique(self.ids[(*window, k)]):
                if i >= 0:
                    gone.append(self.remove(int(i)))
        if noise:
            self.rng.shuffle(zs)
        for k in zs:
            todo = {c for b in gone if b.z == k for c in b.cells}
            sub = self.grid[(*window, k)]
            for i, j in np.argwhere((sub != EMPTY) & (self.ids[(*window, k)] < 0)).tolist():
                todo.add((i + window[0].start, j + window[1].start))
            self.fill_layer(k, sorted(todo), noise)
        return gone, first

    def undo(self, gone, first):
        for i in [i for i in range(first, self.next) if i in self.bricks]:
            self.remove(i)
        for b in gone:
            self.add(b)


def bridge(t, comp, main, inside):
    """Join a loose piece to the body with a 1x2 laid across a place where they touch side by side.

    Within the layer itself that costs nothing. Otherwise the brick goes one layer up or down, adding a
    cell or two: hidden inside the figure if possible. Returns the visible cells added, or None."""
    nx, ny, nz = t.grid.shape
    grips = lambda x, y, z, group: any(0 <= k < nz and int(t.ids[x, y, k]) in group for k in (z - 1, z + 1))
    best, cost = None, 1e9
    for i in sorted(comp):
        b = t.bricks[i]
        for x, y in b.cells:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                p, q = x + dx, y + dy
                if not (0 <= p < nx and 0 <= q < ny) or int(t.ids[p, q, b.z]) not in main:
                    continue
                for z in (b.z, b.z - 1, b.z + 1):
                    if not 0 <= z < nz or (z == b.z and not (grips(x, y, z, comp) and grips(p, q, z, main))):
                        continue
                    now = [int(t.grid[x, y, z]), int(t.grid[p, q, z])]
                    c = sum((1 if inside[u] else 10) for u, g in zip(((x, y, z), (p, q, z)), now) if g == EMPTY)
                    c += 25 * sum(int(j) in t.locked for j in {t.ids[x, y, z], t.ids[p, q, z]})
                    seen = {g for g in now if g >= 0}
                    c += 6 * (len(seen) - 1) if seen else 0
                    if c < cost:
                        best, cost = (x, y, p, q, z, now, dx != 0), c
    if best is None:
        return None
    x, y, p, q, z, now, along_x = best
    colour = next((g for g in now if g >= 0), None)
    cells = ((x, y), (p, q))
    if colour is None:
        colour = ANY
        if any(g == EMPTY and not inside[u[0], u[1], z] for u, g in zip(cells, now)):
            colour = nearest_colour(t.grid, (x, y, z))
    gone = [t.remove(j) for j in {int(t.ids[u[0], u[1], z]) for u in cells} if j >= 0]
    added = []
    for u, g in zip(cells, now):
        if g == EMPTY and not inside[u[0], u[1], z]:
            added.append((u[0], u[1], z))
        if g >= 0 or not inside[u[0], u[1], z]:
            t.grid[u[0], u[1], z] = colour
        elif g == EMPTY:
            t.grid[u[0], u[1], z] = ANY
    shape = next(s for s in t.shapes if s.name == "1x2" and (s.w == 2) == along_x)
    t.locked.add(t.next)
    t.add(Brick(min(x, p), min(y, q), z, shape, colour))
    t.fill_layer(z, sorted({c for g in gone for c in g.cells} - set(cells)))
    return added


def connect(t, inside, limit=200):
    """Join every loose piece to the main body (rule 4.2). Returns the visible cells added."""
    visible = []
    for _ in range(limit):
        groups = stability.Graph(t.bricks, t.ids).groups()
        if len(groups) == 1:
            break
        for comp in groups[1:]:
            added = bridge(t, comp, groups[0], inside)
            if added is not None:                   # the bricks have changed, so look again
                visible += added
                break
        else:
            break
    return visible


def nearest_colour(grid, cell):
    c = np.argwhere(grid >= 0)
    if not len(c):
        return ANY
    return int(grid[tuple(c[np.abs(c - np.array(cell)).sum(1).argmin()])])


def improve(t, rounds):
    """Local search: rebuild small patches, keep changes that make the model stronger or simpler."""
    if rounds <= 0:
        return
    dear = 0 if not t.stock else 40 if t.stock.only else 10          # cost of each brick that is not owned
    short = lambda: t.stock.short * dear if dear else 0
    g = stability.Graph(t.bricks, t.ids)
    cost = g.cost() + short()
    for r in range(rounds):
        bad = g.trouble()
        if dear and t.stock.short:
            bad = bad + [i for i, b in t.bricks.items() if t.stock.left[b.shape.name, b.real] < 0]
        pool = bad if bad and t.rng.random() < 0.7 else list(t.bricks)
        i = t.rng.choice(pool)
        x, y = t.rng.choice(t.bricks[i].cells)
        gone, first = t.redo((x, y, t.bricks[i].z), t.rng.choice((2, 3, 4)), t.rng.choice((0.3, 1.0, 2.0)))
        g2 = stability.Graph(t.bricks, t.ids)
        new = g2.cost() + short()
        if new <= cost:
            g, cost = g2, new
        else:
            t.undo(gone, first)
            g = stability.Graph(t.bricks, t.ids)


# ---------------------------------------------------------------- whole pipeline
def tidy(volume):
    """Drop floating crumbs and empty space around the figure."""
    lab, sizes = components(volume.occ)
    if not sizes:
        raise ValueError("nothing solid was found in the input; try more layers")
    occ = lab == 1
    for i, n in enumerate(sizes[1:], 2):
        if n < max(6, 0.03 * sizes[0]):
            continue                                # a crumb
        # A real part whose link was too thin to survive: join it along the shortest straight path.
        part, main = np.argwhere(lab == i), np.argwhere(occ & exposed(occ))
        best = (1e9, None, None)
        for p in part[:: max(1, len(part) // 400)]:
            d = np.abs(main - p).sum(1)
            if d.min() < best[0]:
                best = (d.min(), p, main[d.argmin()])
        p, q = best[1].copy(), best[2]
        occ |= lab == i
        for ax in (2, 0, 1):
            while p[ax] != q[ax]:
                p[ax] += np.sign(q[ax] - p[ax])
                occ[tuple(p)] = True
    c = np.argwhere(occ)
    a, b = c.min(0), c.max(0) + 1
    box = tuple(slice(i, j) for i, j in zip(a, b))
    return Volume(occ[box], volume.votes[box])


def add_stand(grid, colour, margin):
    """Two crossed layers under the feet, reaching `margin` studs past them on every side."""
    nx, ny, nz = grid.shape
    m = margin
    out = np.full((nx + 2 * m, ny + 2 * m, nz + 2), EMPTY)
    out[m:nx + m, m:ny + m, 2:] = grid
    feet = np.argwhere(grid[:, :, 0] != EMPTY)
    a, b = feet.min(0), feet.max(0) + 2 * m + 1
    out[a[0]:b[0], a[1]:b[1], :2] = colour
    used = np.argwhere((out != EMPTY).any(2))
    a, b = used.min(0), used.max(0) + 1
    return out[a[0]:b[0], a[1]:b[1]]


def hollow(grid, wall):
    solid = grid != EMPTY
    inner = solid.copy()
    for _ in range(wall):
        inner = erode(inner)
    if not wall:
        inner[:] = False
    g = grid.copy()
    g[inner] = EMPTY
    return g, inner


def thicken(grid, contact, z):
    """Widen a thin neck by one stud all round in the two layers it joins."""
    ring = np.zeros(grid.shape[:2], bool)
    for x, y in contact:
        ring[x, y] = True
    wide = ring | shift(ring, 0, 1) | shift(ring, 0, -1) | shift(ring, 1, 1) | shift(ring, 1, -1)
    done = False
    for k in (z, z + 1):
        for x, y in np.argwhere(wide & (grid[:, :, k] == EMPTY)):
            near = []
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                i, j = x + dx, y + dy
                if 0 <= i < grid.shape[0] and 0 <= j < grid.shape[1] and grid[i, j, k] >= 0:
                    near.append(int(grid[i, j, k]))
            grid[x, y, k] = max(set(near), key=near.count) if near else nearest_colour(grid, (x, y, k))
            done = True
    return done


def rehide(grid, solid):
    """After cells were added, colours are only needed where a cell can be seen."""
    hidden = solid & ~exposed(solid)
    grid[hidden & (grid != EMPTY)] = ANY
    return grid


def build(volume, palette, options, progress=lambda text, share: None, stock=None):
    """stock: a stock.Stock of owned bricks to design with, or None."""
    if options.system not in SYSTEMS:
        raise ValueError(f"unknown brick system '{options.system}'")
    system = SYSTEMS[options.system]
    volume = tidy(volume)
    progress("Choosing colours", 0.0)
    target = paint(volume, palette, options.max_colours, options.smooth)
    n_target = int((target != EMPTY).sum())
    counts = np.bincount(target[target >= 0], minlength=len(palette))
    filler = int(counts.argmax())
    swaps = {}
    if stock:
        swaps = stock.choose_colours({int(c): int(counts[c]) for c in np.nonzero(counts)[0]}, palette)
        new = np.arange(len(palette))
        for a, b in swaps.items():
            new[a] = b
        target[target >= 0] = new[target[target >= 0]]
        stock.shown = set(swaps.values())
        used, have = np.bincount(target[target >= 0], minlength=len(palette)), stock.area()
        filler = max(range(len(palette)), key=lambda c: (have[c] - used[c], used[c])) if have else filler
    figure, stand, necks = target.copy(), 0, 0        # stand: studs it reaches past the feet
    if options.stand == "always":
        stand = 1

    for attempt in range(8):
        progress("Laying bricks", 0.1 + 0.1 * attempt)
        grid = add_stand(figure, filler, stand) if stand else figure.copy()
        shell, inner = hollow(grid, options.wall)
        t = Tiler(shell, system, options.seed, stock, filler)
        t.tile_all()
        added = connect(t, inner)
        improve(t, options.effort // 3)
        added += connect(t, inner)
        g = stability.Graph(t.bricks, t.ids)
        thin = [j for j in stability.joints(g, system) if j["share"] >= 0.08 and j["studs"] < 4]
        if thin and necks < 4 and not stand and any([thicken(figure, j["cells"], j["z"]) for j in thin]):
            necks += 1
            figure = rehide(figure, figure != EMPTY)
            continue
        bal = stability.balance(t.ids, system.ratio)
        if bal["tip_degrees"] < 6 and options.stand != "never" and stand < 4:
            stand += 1
            continue
        break

    progress("Strengthening", 0.7)
    improve(t, options.effort - options.effort // 3)
    connect(t, inner)
    progress("Checking stability", 0.95)
    # Hidden bricks can be any colour; use the figure's main one so there are fewer kinds to buy.
    bricks = sorted(t.bricks.values(), key=lambda b: (b.z, b.y, b.x))
    for b in bricks:
        if b.colour == ANY:
            b.colour = b.real if stock else filler
    ids = np.full(t.ids.shape, -1, int)
    for i, b in enumerate(bricks):
        for x, y in b.cells:
            ids[x, y, b.z] = i
    model = Model(options, palette, t.ids.shape, bricks)
    rep = stability.report(dict(enumerate(bricks)), ids, system)
    want = target != EMPTY
    solid = np.zeros(want.shape, bool)
    if stand:                                   # compare the figure only, not what it stands on
        body = ids[:, :, 2:] >= 0
        a = np.argwhere((figure != EMPTY).any(2)).min(0)
        base = add_stand(figure, 0, stand)[:, :, 2:] != EMPTY
        off = np.argwhere(base.any(2)).min(0) - a
        solid = body[off[0]:off[0] + want.shape[0], off[1]:off[1] + want.shape[1]]
        solid = np.pad(solid, [(0, w - n) for w, n in zip(want.shape, solid.shape)])
    else:
        solid = ids >= 0
    solid = solid | hollow(target, options.wall)[1]
    rep.update(shape_match=round(float((solid & want).sum() / (solid | want).sum()), 4),
               cells_wanted=n_target, stand=stand > 0, necks_thickened=necks)
    if stock:
        rep["stock"] = {"only": stock.only, "used": len(bricks) - stock.short, "missing": stock.short,
                        "swaps": [[palette.names[a], palette.names[b]] for a, b in swaps.items() if a != b]}
    model.report = rep
    return model
