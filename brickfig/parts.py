"""Brick systems and the parts available in each (LEGO_RULES.md sections 1 and 2)."""
from dataclasses import dataclass


@dataclass(frozen=True)
class System:
    key: str
    label: str
    pitch_mm: float       # stud to stud
    layer_mm: float       # height of one layer
    stud_mm: float        # height of the stud on top
    straight: dict        # (short, long) -> part number, or None when there is no universal number
    corner: object        # part number of the 3-stud corner
    ldraw_height: int     # layer height in LDraw units, 0 when LDraw has no such part
    grams_per_stud: float # approximate mass of one stud cell
    clutch_n: float       # assumed holding force of one stud, newtons

    @property
    def ratio(self):
        return self.layer_mm / self.pitch_mm


SYSTEMS = {
    "lego": System("lego", "LEGO bricks", 8.0, 9.6, 1.7, {
        (1, 1): "3005", (1, 2): "3004", (1, 3): "3622", (1, 4): "3010", (1, 6): "3009", (1, 8): "3008",
        (2, 2): "3003", (2, 3): "3002", (2, 4): "3001", (2, 6): "2456", (2, 8): "3007",
    }, "2357", 24, 0.32, 1.0),
    "lego-plates": System("lego-plates", "LEGO plates", 8.0, 3.2, 1.7, {
        (1, 1): "3024", (1, 2): "3023", (1, 3): "3623", (1, 4): "3710", (1, 6): "3666", (1, 8): "3460",
        (2, 2): "3022", (2, 3): "3021", (2, 4): "3020", (2, 6): "3795", (2, 8): "3034",
    }, "2420", 8, 0.16, 1.0),
    "nano": System("nano", "Nano bricks", 4.0, 4.0, 1.5, {
        **{(1, n): None for n in range(1, 9)}, **{(2, n): None for n in range(2, 9)},
    }, None, 0, 0.045, 0.3),
}


@dataclass(frozen=True)
class Shape:
    name: str             # "2x4", "1x1", "corner"
    part: object
    cells: tuple          # ((dx, dy), ...) with min 0
    w: int
    d: int


def shapes(system):
    out = []
    for (a, b), part in system.straight.items():
        for w, d in {(a, b), (b, a)}:
            cells = tuple((i, j) for i in range(w) for j in range(d))
            out.append(Shape(f"{a}x{b}", part, cells, w, d))
    square = [(0, 0), (1, 0), (0, 1), (1, 1)]
    for missing in square:
        out.append(Shape("corner", system.corner, tuple(c for c in square if c != missing), 2, 2))
    return sorted(out, key=lambda s: (-len(s.cells), s.name, s.w))
