"""Brick colours, perceptual colour matching and letter codes.

Colour ids and hex values follow the LDraw colour table (LDConfig.ldr).
"""
import json
import numpy as np

# name, LDraw id, hex
_BRICK = """
Black 0 05131D|Blue 1 0055BF|Green 2 257A3E|Dark Turquoise 3 00838F|Red 4 C91A09|Dark Pink 5 C870A0
Bright Green 10 4B9F4A|Yellow 14 F2CD37|White 15 FFFFFF|Tan 19 E4CD9E|Orange 25 FE8A18|Magenta 26 923978
Lime 27 BBE90B|Dark Tan 28 958A73|Bright Pink 29 E4ADC8|Medium Lavender 30 AC78BA|Lavender 31 E1D5ED
Reddish Brown 70 582A12|Light Bluish Gray 71 A0A5A9|Dark Bluish Gray 72 6C6E68|Medium Blue 73 5C9DD1
Light Nougat 78 F6D7B3|Medium Nougat 84 CC702A|Dark Purple 85 3F3691|Nougat 92 D09168
Bright Light Orange 191 F8BB3D|Bright Light Blue 212 86C1E1|Bright Light Yellow 226 FFF03A
Dark Blue 272 0D325B|Dark Green 288 184632|Dark Brown 308 352100|Dark Red 320 720E0F
Medium Azure 322 3EC2DD|Light Aqua 323 BDDCD8|Olive Green 330 9B9A5A|Sand Green 378 A0BCAC
Sand Blue 379 597184|Dark Orange 484 A95500
"""


def srgb_to_oklab(rgb):
    """rgb in 0..1, shape (..., 3)."""
    c = np.clip(np.asarray(rgb, dtype=np.float64), 0, 1)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                   [0.2119034982, 0.6806995451, 0.1073969566],
                   [0.0883024619, 0.2817188376, 0.6299787005]])
    m2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                   [1.9779984951, -2.4285922050, 0.4505937099],
                   [0.0259040371, 0.7827717662, -0.8086757660]])
    return np.cbrt(lin @ m1.T) @ m2.T


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


class Palette:
    def __init__(self, entries):
        """entries: list of (name, ldraw id or None, '#rrggbb')."""
        self.names = [e[0] for e in entries]
        self.ids = [e[1] for e in entries]
        self.hex = ["#" + e[2].lstrip("#").upper() for e in entries]
        self.rgb = np.array([hex_to_rgb(h) for h in self.hex])
        self.lab = srgb_to_oklab(self.rgb)
        self.codes = self._letter_codes()

    def __len__(self):
        return len(self.names)

    def _letter_codes(self):
        """Short, unique codes so instructions still read in black and white (rules section 7.2)."""
        codes, used = [], set()
        for n in self.names:
            words = n.upper().split()
            letters = "".join(words)
            tries = [words[0][0]] if len(words) == 1 else ["".join(w[0] for w in words)]
            tries += [letters[0] + c for c in letters[1:]] + [letters[0] + str(i) for i in range(1, 100)]
            code = next(t for t in tries if t not in used)
            used.add(code)
            codes.append(code)
        return codes

    def distance2(self, rgb, lightness_weight=0.5):
        """Squared perceptual distance (N, colours). Lightness counts less, because shadows in
        photos and baked textures change lightness far more than hue."""
        d = srgb_to_oklab(rgb)[:, None, :] - self.lab[None]
        return d[..., 0] ** 2 * lightness_weight + (d[..., 1] ** 2 + d[..., 2] ** 2) * 2.0

    def nearest(self, rgb):
        rgb = np.asarray(rgb, dtype=np.float64).reshape(-1, 3)
        out = np.empty(len(rgb), dtype=np.int64)
        for s in range(0, len(rgb), 20000):
            out[s:s + 20000] = self.distance2(rgb[s:s + 20000]).argmin(1)
        return out

    def subset(self, keep):
        return Palette([(self.names[i], self.ids[i], self.hex[i]) for i in keep])


def default_palette():
    out = []
    for item in _BRICK.replace("\n", "|").split("|"):
        if item.strip():
            name, cid, hx = item.strip().rsplit(" ", 2)
            out.append((name, int(cid), hx))
    return Palette(out)


def load_palette(path):
    """JSON file: {"Colour name": "#rrggbb", ...}, for example the colours you own.
    Names that match a standard brick colour keep their LDraw id."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    ids = dict(zip(default_palette().names, default_palette().ids))
    if not data:
        raise ValueError("palette file has no colours")
    return Palette([(n, ids.get(n), h) for n, h in data.items()])
