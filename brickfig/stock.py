"""The bricks someone owns: reading the list, and designing with them.

The list is a CSV with the columns Part, Color and Quantity, as exported by Rebrickable. Part may also be a shape
such as 2x4 or corner (nano bricks have no part numbers). Color may be a number or a name.
"""
import csv
import io
from collections import Counter
import numpy as np
from .palette import default_palette
from .parts import SYSTEMS

_COLUMNS = {"part": "part", "part_num": "part", "part number": "part", "shape": "part",
            "color": "color", "colour": "color", "color_id": "color", "colour_id": "color",
            "quantity": "quantity", "qty": "quantity", "count": "quantity"}
# The same brick from another mould, by the number used here.
_MOULDS = {v: k for k, vs in {"3001": "3001a 3001b 3001c 3001d 3001e 3556", "3002": "3002a 3002c", "3003": "3003a 3003b 6223",
                              "3004": "3065 3065a 3065b", "3007": "3007b 3007c", "3008": "3008b", "3009": "3009b",
                              "3010": "3066", "3020": "3020a", "3023": "3023a 3023b", "3034": "3034a"}.items()
           for v in vs.split()}
_REBRICKABLE = {326: 330}              # colours whose Rebrickable number differs from LDraw's: Olive Green


def _colour_id(text, names):
    t = " ".join(text.lower().replace("grey", "gray").split())
    if t.lstrip("-").isdigit():
        return _REBRICKABLE.get(int(t), int(t))
    return names.get(t)


def read_stock(text):
    """CSV text -> {(part number or shape name, LDraw colour id): quantity}. Colours with an unknown name are skipped."""
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    rows = [r for r in rows if any(c.strip() for c in r)]
    head = [_COLUMNS.get(c.strip().lower()) for c in rows[0]] if rows else []
    if not {"part", "color", "quantity"} <= set(head):
        raise ValueError("the brick list needs the columns Part, Color and Quantity")
    at = {k: head.index(k) for k in ("part", "color", "quantity")}
    pal = default_palette()
    names = {n.lower(): i for n, i in zip(pal.names, pal.ids)}
    out = Counter()
    for line, r in enumerate(rows[1:], 2):
        try:
            part, colour = r[at["part"]].strip().lower().replace("×", "x").replace(" ", ""), r[at["color"]]
            n = int(float(r[at["quantity"]]))
        except (IndexError, ValueError, OverflowError):
            raise ValueError(f"line {line} of the brick list could not be read: {', '.join(r)[:60]}") from None
        cid = _colour_id(colour, names)
        if part and cid is not None and n > 0:
            out[part, cid] += n
    return out


class Stock:
    """What is left of the bricks that fit one brick system while a model is being laid out."""

    def __init__(self, counts, system, palette, only=False):
        """only: use nothing else. Otherwise missing bricks may be bought."""
        self.only = only
        by_id = {i: k for k, i in enumerate(palette.ids) if i is not None}
        shape = {n: f"{a}x{b}" for (a, b), n in SYSTEMS[system].straight.items() if n}
        shape.update({f"{a}x{b}": f"{a}x{b}" for a, b in SYSTEMS[system].straight})
        shape.update({f"{b}x{a}": f"{a}x{b}" for a, b in SYSTEMS[system].straight})
        shape.update({"corner": "corner", SYSTEMS[system].corner: "corner"})
        self.left = Counter()
        for (part, cid), n in counts.items():
            s = shape.get(_MOULDS.get(part, part))
            if s and cid in by_id:
                self.left[s, by_id[cid]] += n
        self.start = Counter(self.left)
        self.size = {s: 3 if s == "corner" else int(np.prod([int(v) for v in s.split("x")])) for s in set(shape.values())}
        self.shown = set()             # colours the figure needs on the outside; kept for that where possible
        self.short = 0                 # bricks used beyond what is owned

    def reset(self):
        self.left, self.short = Counter(self.start), 0

    def area(self):
        """{colour: studs covered by all the bricks of that colour}"""
        out = Counter()
        for (s, c), n in self.start.items():
            out[c] += n * self.size[s]
        return out

    def has(self, shape, colour):
        if colour >= 0:
            return self.left[shape, colour] > 0
        return any(self.left[shape, c] > 0 for c in self._kinds(shape))

    def helps(self, colour):
        """Is any brick left that could go here? If not, one missing brick is as good as another."""
        if colour >= 0:
            return any(self.left[s, colour] > 0 for s in self.size)
        return any(n > 0 for n in self.left.values())

    def _kinds(self, shape):
        if not hasattr(self, "_by_shape"):
            self._by_shape = {}
            for s, c in self.start:
                self._by_shape.setdefault(s, []).append(c)
        return self._by_shape.get(shape, [])

    def take(self, shape, colour, spare):
        """Use one brick and return its colour. A hidden brick (negative colour) takes whatever is plentiful."""
        if colour < 0:
            have = [c for c in self._kinds(shape) if self.left[shape, c] > 0]
            colour = min(have, key=lambda c: (c in self.shown, -self.left[shape, c], c)) if have else spare
        self.short += self.left[shape, colour] <= 0
        self.left[shape, colour] -= 1
        return colour

    def give_back(self, shape, colour):
        self.left[shape, colour] += 1
        self.short -= self.left[shape, colour] <= 0

    def choose_colours(self, demand, palette):
        """Which owned colour stands in for each wanted one. demand: {colour: cells}. Returns {wanted: used}.

        With only owned bricks, every colour must become one that is owned, in sufficient quantity. Otherwise a colour
        is swapped only for one that looks almost the same. Either way, colours that differ should stay different."""
        area = self.area()
        lab = palette.lab
        far = lambda a, b: float(np.linalg.norm(lab[a] - lab[b]))
        want = sorted(demand, key=lambda c: -demand[c])
        if not area or not want:
            return {c: c for c in want}
        options = {c: sorted(area, key=lambda o: far(c, o))[:12] for c in want}
        if not self.only:
            options = {c: [c] + [o for o in options[c] if o != c and far(c, o) < 0.07] for c in want}

        def cost(m):
            t, used = 0.0, Counter()
            for c, o in m.items():
                t += demand[c] ** 0.5 * far(c, o)
                used[o] += demand[c]
                if not self.only and area[o] < demand[c]:
                    t += 0.03 * demand[c] ** 0.5          # owning it is a small plus
            for o, n in used.items():
                if self.only:                            # bricks never fit perfectly, so leave some slack
                    t += 0.15 * max(0, n * 1.15 - area[o])
            for i, a in enumerate(want):
                for b in want[:i]:
                    if m[a] == m[b]:
                        t += 1.5 * min(demand[a], demand[b]) ** 0.5 * far(a, b)
            return t

        best = {c: options[c][0] for c in want}
        now = cost(best)
        while True:
            tries = [{**best, c: o} for c in want for o in options[c] if o != best[c]]
            tries += [{**best, a: best[b], b: best[a]} for i, a in enumerate(want) for b in want[:i]
                      if best[b] in options[a] and best[a] in options[b]]
            m = min(tries, key=cost, default=best)
            if cost(m) >= now - 1e-9:
                return best
            best, now = m, cost(m)


def to_buy_csv(parts):
    """Missing bricks as a Rebrickable part list, from export.parts_list rows."""
    back = {v: k for k, v in _REBRICKABLE.items()}
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["Part", "Color", "Quantity"])
    for p in parts:
        if p.get("missing"):
            w.writerow([p["part"] or p["shape"], back.get(p["colour_id"], p["colour_id"]), p["missing"]])
    return f.getvalue()
