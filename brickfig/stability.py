"""Does it hold together, and does it stand? (LEGO_RULES.md sections 3 and 4)"""
import math
from collections import defaultdict
import numpy as np

PUSH_N = 0.5          # sideways push used for the handling test, about a 50 g weight


class Graph:
    """Bricks linked by studs. bricks: {id: Brick}; ids: (X, Y, Z) brick id per cell or -1."""

    def __init__(self, bricks, ids):
        self.bricks, self.ids = bricks, ids
        a, b = ids[:, :, :-1], ids[:, :, 1:]
        m = (a >= 0) & (b >= 0)
        base = int(ids.max()) + 1 if ids.size else 1
        pair, n = np.unique(a[m] * base + b[m], return_counts=True)
        self.edges = list(zip((pair // base).tolist(), (pair % base).tolist(), n.tolist()))   # lower, upper, studs
        self.adj = {i: [] for i in bricks}
        self.under = set()                                  # bricks resting on something
        for lo, hi, k in self.edges:
            self.adj[lo].append(hi)
            self.adj[hi].append(lo)
            self.under.add(hi)

    def groups(self, skip_level=None):
        """Connected sets of bricks, largest first."""
        left, out = set(self.bricks), []
        while left:
            stack = [left.pop()]
            comp = set(stack)
            while stack:
                i = stack.pop()
                zi = self.bricks[i].z
                for j in self.adj[i]:
                    if j in left and (skip_level is None or min(zi, self.bricks[j].z) != skip_level):
                        left.remove(j)
                        comp.add(j)
                        stack.append(j)
            out.append(comp)
        return sorted(out, key=lambda c: (-len(c), min(c)))

    def hanging(self):
        return [i for i, b in self.bricks.items() if b.z > 0 and i not in self.under]

    def weak(self):
        return [i for i, n in self.adj.items() if len(n) <= 1 and self.bricks[i].z > 0]

    def seams(self):
        """Vertical joints that run straight on from one layer to the next."""
        n = 0
        for ax in (0, 1):
            a = self.ids.take(range(self.ids.shape[ax] - 1), ax)
            b = self.ids.take(range(1, self.ids.shape[ax]), ax)
            s = (a >= 0) & (b >= 0) & (a != b)
            n += int((s[:, :, :-1] & s[:, :, 1:]).sum())
        return n

    def stacked(self):
        """Pairs with the same footprint, one straight on the other: they lock nothing together."""
        return sum(k == len(self.bricks[a].shape.cells) == len(self.bricks[b].shape.cells) for a, b, k in self.edges)

    def cost(self):
        return (1000 * (len(self.groups()) - 1) + 25 * len(self.hanging()) + 12 * len(self.weak())
                + 2.0 * len(self.bricks) + 0.5 * self.seams() + 5 * self.stacked())

    def trouble(self):
        return self.weak() + self.hanging()


def hull(points):
    """Convex hull, counter-clockwise (Andrew's monotone chain)."""
    p = sorted(set(map(tuple, points)))
    if len(p) < 3:
        return p

    def half(seq):
        h = []
        for q in seq:
            while len(h) > 1 and ((h[-1][0] - h[-2][0]) * (q[1] - h[-2][1])
                                  - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0])) <= 0:
                h.pop()
            h.append(q)
        return h[:-1]
    return half(p) + half(reversed(p))


def edge_margin(point, poly):
    """Distance from a point to the nearest edge; negative when outside."""
    m = math.inf
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        dx, dy = bx - ax, by - ay
        m = min(m, (dx * (point[1] - ay) - dy * (point[0] - ax)) / math.hypot(dx, dy))
    return m


def corners(cells):
    return [(x + i, y + j) for x, y in cells for i in (0, 1) for j in (0, 1)]


def balance(ids, ratio=1.0):
    """Centre of mass against the footprint of the bottom layer."""
    c = np.argwhere(ids >= 0) + 0.5
    com = c.mean(0)
    margin = edge_margin(com[:2], hull(corners(np.argwhere(ids[:, :, 0] >= 0).tolist())))
    return {"centre": [round(float(v), 2) for v in com], "margin_studs": round(float(margin), 2),
            "tip_degrees": round(math.degrees(math.atan2(margin, float(com[2]) * ratio)), 1)}


def joints(g, system):
    """Every place where a part of the model hangs on the rest through one layer boundary.

    For each boundary the model is cut there; each piece that comes away is checked for
      - carry: does its own weight lever the studs apart? (safety factor)
      - push: force at its far end that would pry it off, in newtons
    Stud force and brick weight are typical values, so treat the numbers as a guide."""
    out = []
    total = sum(len(b.shape.cells) for b in g.bricks.values())
    arm = system.pitch_mm / 1000
    ground = {i for i, b in g.bricks.items() if b.z == 0}
    links = defaultdict(list)
    for lo, hi, _ in g.edges:
        links[g.bricks[lo].z].append((lo, hi))
    for z, pairs in links.items():
        groups = g.groups(skip_level=z)
        if len(groups) < 2:
            continue
        main = max(groups, key=lambda c: (len(c & ground), len(c)))
        for c in groups:
            if c is main:
                continue
            cells = [q for lo, hi in pairs if (lo in c) != (hi in c)
                     for q in set(g.bricks[lo].cells) & set(g.bricks[hi].cells)]
            if not cells:
                continue
            pts = np.array([(x + .5, y + .5, b.z + .5) for i in c for b in (g.bricks[i],) for x, y in b.cells])
            com = pts.mean(0)
            studs = np.array(cells) + 0.5
            weight = len(pts) * system.grams_per_stud / 1000 * 9.81
            up = com[2] > z + 1
            # Narrowest direction to pry in: try eight.
            pry = math.inf
            tall = (abs(pts[:, 2] - (z + 1)).max() + 0.5) * system.ratio
            for a in np.arange(8) * math.pi / 4:
                d = np.array([math.cos(a), math.sin(a)])
                s = studs @ d
                pry = min(pry, float((s.max() + 0.5 - s).sum()) * system.clutch_n / max(tall, 0.5))
            off = com[:2] - studs.mean(0)
            r = float(np.hypot(*off))
            if r < 1e-6:
                safety = math.inf if up else len(cells) * system.clutch_n / weight
            else:
                d = off / r
                s = studs @ d
                edge = s.max() + 0.5
                over = float(com[:2] @ d - edge)
                hold = float((edge - s).sum()) * system.clutch_n * arm
                turn = weight * max(over, 0) * arm
                safety = hold / turn if turn > 0 else math.inf
                if not up:
                    safety = min(safety, len(cells) * system.clutch_n / weight)
            out.append({"z": z, "cells": cells, "studs": len(cells), "share": len(pts) / total,
                        "push_n": pry, "safety": safety, "bricks": len(c)})
    return out


def report(bricks, ids, system):
    g = Graph(bricks, ids)
    js = joints(g, system)
    groups = g.groups()
    n = sum(len(b.shape.cells) for b in bricks.values())
    size = [ids.shape[0] * system.pitch_mm, ids.shape[1] * system.pitch_mm,
            ids.shape[2] * system.layer_mm + system.stud_mm]
    bal = balance(ids, system.ratio)
    worst = min((j["safety"] for j in js), default=math.inf)
    big = [j for j in js if j["share"] >= 0.03]
    frail = sorted((j for j in js if j["push_n"] < PUSH_N and j["bricks"] > 1), key=lambda j: j["push_n"])
    return {
        "bricks": len(bricks), "studs": n, "layers": ids.shape[2], "size_mm": [round(v, 1) for v in size],
        "weight_g": round(n * system.grams_per_stud, 1),
        "connected": len(groups) == 1, "loose": sum(map(len, groups[1:])),
        "hanging": len(g.hanging()), "weak": len(g.weak()), "straight_seams": g.seams(),
        "balance": bal, "stands": bal["margin_studs"] > 0,
        "weight_safety": None if math.isinf(worst) else round(float(worst), 1),
        "thinnest_joint_studs": min((j["studs"] for j in big), default=None),
        "fragile_spots": [{"layer": j["z"] + 1, "studs": j["studs"], "bricks": j["bricks"],
                           "push_n": round(float(j["push_n"]), 2)} for j in frail[:8]],
    }
