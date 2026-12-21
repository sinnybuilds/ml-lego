"""Nano-style micro-brick generator: hollow shell, real nano piece set (incl. L pieces).

Reference implementation from the Penpen project (see LEGO_RULES.md, sections 2-4 and 9).
Demo shape: an ellipsoid figure with a flower-ring face, eyes, beak and a sash.
Grid: x = width, y = depth (0 = front), z = layer. H = layer height / stud pitch
(1.2 for LEGO-like proportions, 1.0 for cube-shaped nano bricks).
"""
import json, math
import numpy as np

H = 1.2                 # brick height / stud pitch
W, D, L = 16, 15, 14    # grid x (width), y (depth, 0 = front), z (layers)
CX, CY = (W - 1) / 2, (D - 1) / 2
RX, RY, RZ = 6.6, 6.0, 7.4
ZC = 6.3
FACE_ZS = ZC + 1.0
WALL = 2                # shell thickness in studs

COLORS = {
    "white":  "#F4F2EC",
    "pink":   "#F29BB5",
    "orange": "#F2913A",
    "black":  "#2A2A2E",
    "brown":  "#8A5A3B",
    "filler": "#B9BDC4",
}


def erode(a):
    p = np.pad(a, 1, constant_values=False)
    return (p[1:-1, 1:-1, 1:-1] & p[2:, 1:-1, 1:-1] & p[:-2, 1:-1, 1:-1]
            & p[1:-1, 2:, 1:-1] & p[1:-1, :-2, 1:-1] & p[1:-1, 1:-1, 2:] & p[1:-1, 1:-1, :-2])


def solid_mask():
    I = np.indices((W, D, L)).astype(float)
    px, py, pz = I[0] - CX, I[1] - CY, (I[2] + 0.5) * H
    return (px / RX) ** 2 + (py / RY) ** 2 + ((pz - ZC) / RZ) ** 2 <= 1


def build(extra_fill=()):
    solid = solid_mask()
    inner = solid.copy()
    for _ in range(WALL):
        inner = erode(inner)
    grid = np.full((W, D, L), None, dtype=object)
    grid[solid & ~inner] = "white"

    def front(x, z):
        for y in range(D):
            if solid[x, y, z]:
                return y
        return None

    for x in range(W):
        for z in range(L):
            fy = front(x, z)
            if fy is None:
                continue
            px, pz = x - CX, (z + 0.5) * H - FACE_ZS
            r = math.hypot(px, pz)
            th = math.atan2(pz, px)
            outer = 3.9 + 1.3 * abs(math.cos(3 * th))
            if 2.6 <= r <= outer:
                grid[x, fy, z] = "pink"
                if r >= 3.9 and fy > 0 and abs(math.cos(3 * th)) > 0.55:
                    grid[x, fy - 1, z] = "pink"
    ez = int(round((FACE_ZS + 0.9) / H - 0.5))
    for ex in (round(CX - 1.5), round(CX + 1.5)):
        grid[ex, front(ex, ez), ez] = "black"
    bz = ez - 2
    for bx in (int(CX), int(CX) + 1):
        fy = front(bx, bz)
        grid[bx, fy, bz] = "orange"
        grid[bx, fy - 1, bz] = "orange"
    for x in range(W):
        for y in range(D):
            for z in range(L):
                if grid[x, y, z] != "white":
                    continue
                d = 0.8 * (x - CX) - 0.6 * ((z + 0.5) * H - ZC)
                # sash only on the outer skin (next to empty space)
                if abs(d) <= 0.85 and y - CY > -3.5 and exposed(solid, x, y, z):
                    grid[x, y, z] = "brown"
    for c, col in dict(extra_fill).items():   # support cells added by solve()
        if grid[c] is None:
            grid[c] = col
    return grid


def exposed(solid, x, y, z):
    for a, b, c in ((x+1,y,z),(x-1,y,z),(x,y+1,z),(x,y-1,z),(x,y,z+1),(x,y,z-1)):
        if not (0 <= a < W and 0 <= b < D and 0 <= c < L) or not solid[a, b, c]:
            return True
    return False


# ---- piece catalogue: name, footprint offsets --------------------------------
SHAPES = []
for n in range(1, 9):
    SHAPES.append((f"1×{n}", [(i, 0) for i in range(n)]))
    if n > 1:
        SHAPES.append((f"1×{n}", [(0, j) for j in range(n)]))
for n in range(2, 9):
    SHAPES.append((f"2×{n}", [(i, j) for i in range(n) for j in range(2)]))
    if n > 2:
        SHAPES.append((f"2×{n}", [(i, j) for i in range(2) for j in range(n)]))
for missing in ((0, 0), (1, 0), (0, 1), (1, 1)):
    SHAPES.append(("L", [(i, j) for i in range(2) for j in range(2) if (i, j) != missing]))


def _tile_layer(z, cells, below, above, bricks_below, bricks_above):
    """Greedy tiling of one layer; scores bricks by how many bricks they lock onto below AND above."""
    out, cur = [], {}
    prefer_x = z % 2 == 0
    nb = lambda c: (c in below) + (c in above)
    order = sorted(cells, key=lambda c: (nb(c), c[1], c[0]))
    for cell in order:
        if cell in cur:
            continue
        best, bscore = None, -1e9
        for name, offs in SHAPES:
            for ax, ay in offs:
                fp = [(cell[0] + i - ax, cell[1] + j - ay) for i, j in offs]
                if any(c not in cells or c in cur for c in fp):
                    continue
                cols = {cells[c] for c in fp} - {"filler"}
                if len(cols) > 1:
                    continue
                bcol = next(iter(cols)) if cols else "filler"
                under = [below[c] for c in fp if c in below]
                over = [above[c] for c in fp if c in above]
                uset, oset = set(under), set(over)
                n = len(fp)
                s = n * 10 + len(uset) * 8 + len(under) * 2 + len(oset) * 4 + len(over)
                if z > 0 and not under:
                    s -= 500 if not over else 120
                for st, bl in ((uset, bricks_below), (oset, bricks_above)):
                    if len(st) == 1 and bl is not None:
                        ub = bl[next(iter(st))]
                        if sorted(map(tuple, ub)) == sorted(fp):
                            s -= 30                        # stacked straight on: no lock
                if bcol not in ("white", "filler"):
                    s -= 12 * sum(1 for c in fp if cells[c] == "filler")
                if name == "L":
                    s += 3
                elif len(fp) > 1:
                    xs = {c[0] for c in fp}; ys = {c[1] for c in fp}
                    if (len(xs) > len(ys)) == prefer_x:
                        s += 4
                if s > bscore:
                    best, bscore = (name, fp, bcol), s
        name, fp, bcol = best
        k = len(out)
        out.append((name, fp, bcol))
        for c in fp:
            cur[c] = k
    return out, cur


def tile(grid, refine=2):
    layers = [{(x, y): grid[x, y, z] for x in range(W) for y in range(D) if grid[x, y, z] is not None}
              for z in range(L)]
    res = [None] * L          # per layer: (list of (name, fp, col), cell -> index)
    for z in range(L):        # first pass: bottom-up, looking only below
        below = res[z - 1][1] if z > 0 else {}
        bb = [b[1] for b in res[z - 1][0]] if z > 0 else None
        res[z] = _tile_layer(z, layers[z], below, {}, bb, None)
    for _ in range(refine):   # refine: re-tile each layer seeing both neighbours
        for z in list(range(L)) + list(range(L - 1, -1, -1)):
            below = res[z - 1][1] if z > 0 else {}
            above = res[z + 1][1] if z + 1 < L else {}
            bb = [b[1] for b in res[z - 1][0]] if z > 0 else None
            ba = [b[1] for b in res[z + 1][0]] if z + 1 < L else None
            res[z] = _tile_layer(z, layers[z], below, above, bb, ba)
    bricks = []
    for z in range(L):
        for name, fp, bcol in res[z][0]:
            bricks.append(dict(id=len(bricks), z=z, shape=name, cells=fp, color=bcol))
    return bricks


def analyse(bricks):
    occ = {(x, y, b["z"]): b["id"] for b in bricks for x, y in b["cells"]}
    adj = {b["id"]: set() for b in bricks}
    for (x, y, z), bid in occ.items():
        o = occ.get((x, y, z + 1))
        if o is not None:
            adj[bid].add(o); adj[o].add(bid)
    z0 = min(b["z"] for b in bricks)                     # the lowest layer is the floor
    seeds = [b["id"] for b in bricks if b["z"] == z0]
    seen, stack = set(seeds), list(seeds)
    while stack:
        for m in adj[stack.pop()]:
            if m not in seen:
                seen.add(m); stack.append(m)
    loose = [b for b in bricks if b["id"] not in seen]
    hanging = [b for b in bricks if b["z"] > z0 and not any((x, y, b["z"] - 1) in occ for x, y in b["cells"])]
    weak = [b for b in bricks if len(adj[b["id"]]) <= 1 and b["z"] > z0]
    return loose, hanging, weak


def solve():
    """Add interior support pieces only where a brick would otherwise float or fall off."""
    solid = solid_mask()
    extra = {}
    for _ in range(40):
        bricks = tile(build(extra))
        loose, hanging, _ = analyse(bricks)
        bad = {b["id"]: b for b in loose + hanging}
        if not bad:
            break
        added = False
        for b in bad.values():
            z = b["z"] - 1
            # support the brick from below: nearest interior cell under it
            if z < 0:
                continue
            # prefer a hidden cell inside the hollow; otherwise extend the layer below
            cands = [(x, y, z) for x, y in b["cells"] if (x, y, z) not in extra]
            cands.sort(key=lambda c: (not solid[c], abs(c[0] - CX) + abs(c[1] - CY)))
            if cands:
                c = cands[0]
                extra[c] = "filler" if solid[c] else ("white" if b["color"] == "brown" else b["color"])
                added = True
        if not added:
            break
    return bricks


if __name__ == "__main__":
    bricks = solve()
    loose, hanging, weak = analyse(bricks)
    from collections import Counter
    print("bricks", len(bricks), "loose", len(loose), "hanging", len(hanging), "weak", len(weak))
    print(Counter(b["shape"] for b in bricks))
    print(Counter(b["color"] for b in bricks))
    json.dump(dict(W=W, D=D, L=L, H=H, colors=COLORS, bricks=bricks), open("model.json", "w"))
