"""Procedural figurines: demo models, test fixtures and training data for the photo network.

A figure is a list of parts. Each part is a tapered superellipsoid
    (|x|^p + |y|^p)^(q/p) + |z|^q <= 1       in the part's own frame,
which covers balls, eggs, cylinders, cones, rounded boxes and boxes. "Paint" parts only recolour.
Frame: x right, y away from the viewer, z up. The feet are at z = 0.
"""
from dataclasses import dataclass
import numpy as np


@dataclass
class Part:
    c: tuple
    r: tuple
    rgb: tuple
    p: int = 2
    q: int = 2
    taper: float = 0.0            # width shrinks by this fraction towards the top
    rot: object = None            # 3x3, or None
    paint: bool = False

    def value(self, x, y, z):
        """< 1 inside. x, y, z broadcast together."""
        x, y, z = x - self.c[0], y - self.c[1], z - self.c[2]
        if self.rot is not None:
            m = self.rot                     # columns are the part's axes
            x, y, z = (m[0, i] * x + m[1, i] * y + m[2, i] * z for i in range(3))
        z = z / self.r[2]
        w = 1.0 if not self.taper else np.maximum(1 - self.taper * (np.clip(z, -1, 1) + 1) / 2, 0.02)
        s = np.abs(x / (self.r[0] * w)) ** self.p + np.abs(y / (self.r[1] * w)) ** self.p
        if self.p != self.q:
            s = s ** (self.q / self.p)
        return s + np.abs(z) ** self.q


def rotation(ax=0.0, ay=0.0, az=0.0):
    a, b, c = np.deg2rad([ax, ay, az])
    rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    rz = np.array([[np.cos(c), -np.sin(c), 0], [np.sin(c), np.cos(c), 0], [0, 0, 1]])
    return rz @ ry @ rx


def bounds(parts):
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    for t in parts:
        if t.paint:
            continue
        # Exact for balls, generous for boxes.
        m = np.eye(3) if t.rot is None else t.rot
        r = np.abs(m) @ np.array(t.r) if max(t.p, t.q) > 2 else np.sqrt((m ** 2) @ (np.array(t.r) ** 2))
        lo, hi = np.minimum(lo, np.array(t.c) - r), np.maximum(hi, np.array(t.c) + r)
    return lo, hi


def rasterise(parts, lo, cell, shape):
    """Label grid: 0 = empty, i + 1 = part i. Later parts win where they overlap."""
    lab = np.zeros(shape, np.uint8)
    lo = np.asarray(lo, float)
    for i, t in enumerate(parts):
        m = np.eye(3) if t.rot is None else t.rot
        r = np.abs(m) @ np.array(t.r)
        a = np.floor((np.array(t.c) - r - lo) / cell).astype(int).clip(0, shape)
        b = (np.ceil((np.array(t.c) + r - lo) / cell).astype(int) + 1).clip(0, shape)
        if (b <= a).any():
            continue
        x, y, z = (((np.arange(a[k], b[k]) + 0.5) * cell + lo[k]).astype(np.float32) for k in range(3))
        hit = t.value(x[:, None, None], y[None, :, None], z[None, None, :]) <= 1
        box = lab[a[0]:b[0], a[1]:b[1], a[2]:b[2]]
        box[hit & (box > 0) if t.paint else hit] = i + 1
    return lab


# ---------------------------------------------------------------- demo figures
def penguin():
    navy, white, orange, blk = (.10, .16, .30), (.96, .96, .94), (.98, .55, .12), (.06, .06, .08)
    pink = (.93, .55, .66)
    p = [Part((0, 0, .40), (.33, .29, .38), navy),
         Part((0, 0, .86), (.37, .32, .32), navy),
         Part((0, -.10, .40), (.25, .22, .30), white), Part((0, -.10, .84), (.28, .25, .22), white),
         Part((0, -.34, .79), (.085, .10, .05), orange)]
    for s in (-1, 1):
        p += [Part((s * .17, -.12, .05), (.13, .19, .055), orange, q=4),
              Part((s * .35, 0, .44), (.065, .14, .26), navy, rot=rotation(0, -s * 14, 0)),
              Part((s * .13, -.32, .90), (.042, .10, .05), blk, paint=True),
              Part((s * .20, -.30, .79), (.05, .10, .03), pink, paint=True)]
    return p + [Part((0, 0, .60), (.31, .28, .05), (.80, .10, .10), q=4),
                Part((.13, -.28, .50), (.06, .05, .13), (.80, .10, .10), 4, 4)]


def bunny():
    fur, inner, blk, blue = (.97, .96, .95), (.93, .62, .70), (.08, .07, .08), (.36, .60, .82)
    p = [Part((0, .02, .30), (.27, .24, .29), blue), Part((0, 0, .72), (.33, .29, .27), fur),
         Part((0, .28, .22), (.10, .10, .10), fur)]
    for s in (-1, 1):
        p += [Part((s * .15, -.10, .06), (.12, .18, .065), fur, q=4),
              Part((s * .27, -.06, .36), (.08, .09, .17), fur, rot=rotation(0, -s * 24, 0)),
              Part((s * .15, .02, 1.12), (.085, .075, .27), fur, rot=rotation(0, s * 6, 0)),
              Part((s * .15, -.06, 1.12), (.045, .05, .20), inner, rot=rotation(0, s * 6, 0), paint=True),
              Part((s * .13, -.27, .75), (.038, .10, .05), blk, paint=True),
              Part((s * .20, -.25, .65), (.05, .10, .03), inner, paint=True)]
    return p + [Part((0, -.28, .67), (.035, .06, .03), inner)]


def robot():
    grey, dark, teal, yel, red = (.66, .69, .70), (.40, .41, .42), (.10, .55, .60), (.97, .82, .20), (.78, .10, .06)
    p = [Part((0, 0, .50), (.28, .20, .22), teal, 8, 8), Part((0, 0, .95), (.25, .21, .18), grey, 8, 8),
         Part((0, 0, .74), (.10, .10, .07), dark, 2, 8), Part((0, 0, 1.20), (.04, .04, .10), dark, 2, 8),
         Part((0, 0, 1.32), (.075, .075, .075), red), Part((0, -.18, .55), (.13, .06, .08), yel, 8, 8, paint=True)]
    for s in (-1, 1):
        p += [Part((s * .14, -.03, .06), (.12, .18, .07), dark, 8, 8), Part((s * .14, 0, .22), (.075, .08, .12), grey, 2, 8),
              Part((s * .36, 0, .52), (.075, .09, .20), grey, 8, 8),
              Part((s * .11, -.19, .98), (.055, .06, .055), yel, 8, 8, paint=True),
              Part((s * .11, -.19, .98), (.022, .06, .022), dark, 8, 8, paint=True)]
    return p


DEMOS = {"penguin": penguin, "bunny": bunny, "robot": robot}


# ---------------------------------------------------------------- random figures for training
def _colour(rng):
    h, s, v = rng.random(), rng.random() ** 0.7, rng.uniform(.12, 1)
    k = (np.array([5, 3, 1]) + h * 6) % 6
    return tuple(v - v * s * np.clip(np.minimum(k, 4 - k), 0, 1))


def random_figure(rng, faces=False):
    """faces: only figures with a clear front, whose faces and bellies vary more."""
    kind = rng.choice(["biped", "biped", "animal"] if faces else ["biped", "biped", "animal", "blobs", "object"])
    cols = [_colour(rng) for _ in range(5)]
    c = lambda: cols[rng.integers(5)]
    u = rng.uniform
    e = lambda box=.25: (int(rng.choice([4, 8])) if rng.random() < box else 2)
    P = []

    def pair(x, y, z, r, rgb, p=2, q=2, rx=0., ry=0., rz=0., taper=0., wobble=0.):
        for s in (-1, 1):
            j = rng.normal(0, 1, 3) * wobble
            P.append(Part((s * x + j[0], y + j[1], z + j[2]), r, rgb, p, q, taper,
                          rotation(rx + j[0] * 90, s * ry + j[1] * 90, s * rz)))

    def face(cx, cy, cz, r):
        pair_x = r[0] * u(.3, .5)
        if faces and rng.random() < .45:         # pale mask or muzzle
            P.append(Part((cx, cy - r[1], cz + r[2] * u(-.5, .1)), (r[0] * u(.45, .95), r[1] * u(.4, .9), r[2] * u(.35, .9)),
                          tuple(1 - (1 - np.array(c())) * .3), paint=True))
        size = u(.7, 2) if faces else 1
        if faces and rng.random() < .35:         # whites of the eyes
            for s in (-1, 1):
                P.append(Part((cx + s * pair_x, cy - r[1], cz + r[2] * .15), (r[0] * .22 * size, r[1] * .55, r[2] * .27 * size),
                              (.95, .95, .95), paint=True))
        for s in (-1, 1):
            P.append(Part((cx + s * pair_x, cy - r[1], cz + r[2] * (.15 if faces else u(0, .3))),
                          (r[0] * .14 * size, r[1] * .5, r[2] * .18 * size), (.06, .06, .07), paint=True))
        if faces and rng.random() < .4:          # mouth
            P.append(Part((cx, cy - r[1], cz - r[2] * u(.3, .55)), (r[0] * u(.12, .4), r[1] * .5, r[2] * u(.05, .12)),
                          (.5, .1, .1) if rng.random() < .5 else (.06, .06, .07), paint=True))
        if rng.random() < .5:
            k = u(.12, .35)
            P.append(Part((cx, cy - r[1] * u(.9, 1.1), cz - r[2] * .15), (r[0] * k, r[1] * u(.2, .6), r[2] * k * .8), c()))

    if kind == "biped":
        bw, bh, bd = u(.16, .38), u(.16, .38), u(.14, .32)
        leg = u(.03, .28)
        bz = leg + bh * .9
        hr = np.array([u(.16, .42), 0, u(.16, .36)])
        hr[1] = hr[0] * u(.7, 1.05)
        P.append(Part((0, 0, bz), (bw, bd, bh), c(), e(), e(), u(0, .5) * (rng.random() < .4)))
        pair(bw * u(.35, .65), u(-.05, .03), leg / 2 + .03, (bw * u(.25, .48), bd * u(.35, .7), leg / 2 + .05), c(), e(), e())
        if rng.random() < .6:
            pair(bw * u(.35, .65), -bd * u(.2, .6), .04, (bw * u(.3, .5), bd * u(.5, .9), .05), c(), 2, 4)
        hz = bz + bh * .85 + hr[2] * u(.7, .95)
        P.append(Part((0, u(-.05, .05), hz), tuple(hr), c(), e(.2), e(.2)))
        if rng.random() < .9:
            pair(bw + u(-.01, .08), u(-.1, .04), bz + bh * u(.05, .45), (u(.04, .11), u(.05, .12), u(.1, .28)), c(), e(), e(),
                 u(-70, 20) if rng.random() < .4 else 0, u(-75, 5) if rng.random() < .8 else u(0, 120), wobble=.03 * (rng.random() < .4))
        if faces and rng.random() < .4:          # belly or shirt front
            P.append(Part((0, -bd, bz - bh * u(-.1, .3)), (bw * u(.45, .85), bd * u(.4, .8), bh * u(.5, .9)), c(), paint=True))
        face(0, 0, hz, hr)
        top = hz + hr[2]
        t = rng.random()
        if t < .3:
            h = u(.05, .34)
            pair(hr[0] * u(.3, .9), u(-.05, .08), top + h * u(-.1, .7), (u(.04, .15), u(.03, .1), h), c(), 2, 2, 0, u(-10, 35))
        elif t < .55:
            h = u(.06, .25)
            P.append(Part((0, 0, top + h * .5), (hr[0] * u(.5, 1), hr[1] * u(.5, 1), h), c(), 2, int(rng.choice([2, 8])), u(0, .95)))
            if rng.random() < .5:
                P.append(Part((0, -.02, top - .02), (hr[0] * u(1, 1.35), hr[1] * u(1, 1.35), u(.025, .05)), c(), 2, 8))
        elif t < .8:       # hair or hood wrapping the back of the head
            P.insert(0, Part((0, hr[1] * .22, hz + hr[2] * .1), (hr[0] * 1.12, hr[1] * 1.08, hr[2] * 1.12), c()))
            if rng.random() < .5:
                P.append(Part((0, hr[1] * .8, hz - hr[2] * .6), (hr[0] * u(.5, 1), .10, hr[2] * u(.8, 1.4)), c(), e(), e()))
        if rng.random() < .25:
            P.append(Part((0, bd * u(.9, 1.2), bz - bh * .4), (u(.05, .12), u(.06, .2), u(.05, .14)), c()))
        if rng.random() < .15:     # cape or wings
            P.append(Part((0, bd * 1.05, bz), (bw * u(.9, 1.7), .045, bh * u(.8, 1.2)), c(), 4, 4))
        if rng.random() < .2:      # held object
            s = rng.choice([-1, 1])
            P.append(Part((s * bw * u(.4, 1.3), -bd * u(.9, 1.4), bz + u(-.1, .2)), (u(.05, .12), u(.05, .1), u(.05, .25)), c(), e(.5), e(.5)))
    elif kind == "animal":
        bl, bw, bh = u(.28, .5), u(.13, .27), u(.13, .27)
        leg = u(.08, .32)
        bz = leg + bh * .75
        P.append(Part((0, 0, bz), (bw, bl, bh), c(), 2, 2, 0, rotation(u(-25, 5))))
        for fy in (-1, 1):
            pair(bw * u(.5, .8), fy * bl * u(.5, .72), leg / 2 + .02, (u(.045, .09), u(.05, .1), leg / 2 + .05), c(), 2, 4)
        hr = (u(.13, .27), u(.13, .27), u(.12, .24))
        hy, hz = -bl * u(.85, 1.15), bz + bh * u(.4, 1.6)
        P += [Part((0, hy * .8, (bz + hz) / 2), (hr[0] * .6, hr[1] * .6, max(.08, (hz - bz) * .8)), c()), Part((0, hy, hz), hr, c())]
        face(0, hy, hz, hr)
        if rng.random() < .8:
            pair(hr[0] * u(.4, .9), hy + u(0, .1), hz + hr[2] * u(.7, 1.2), (u(.03, .09), u(.02, .06), u(.05, .22)), c(), 2, 2, 0, u(-10, 50))
        if rng.random() < .8:
            P.append(Part((0, bl * u(.95, 1.2), bz + bh * u(-.2, 1)), (u(.03, .08), u(.05, .1), u(.06, .28)), c(), rot=rotation(u(-60, 60))))
    elif kind == "blobs":
        x = np.array([0., 0., .3])
        for _ in range(rng.integers(3, 9)):
            r = tuple(u(.08, .35, 3))
            P.append(Part(tuple(x), r, c(), e(), e(), 0, rotation(*u(-90, 90, 3))))
            x = x + rng.normal(0, .5, 3) * r
    else:
        z = 0.
        for _ in range(rng.integers(2, 6)):
            h, w = u(.04, .3), u(.08, .42)
            P.append(Part((u(-.05, .05), u(-.05, .05), z + h), (w, w * u(.6, 1), h), c(), int(rng.choice([2, 2, 8])), int(rng.choice([2, 8, 8])), u(0, .9) * (rng.random() < .4)))
            z += h * u(1.2, 1.95)
        if rng.random() < .5:
            pair(u(.2, .4), 0, z * u(.3, .7), (u(.04, .1), u(.04, .1), u(.08, .2)), c(), e(), e(), 0, u(-40, 40))
    turn = rotation(0, 0, rng.normal(0, 12) if rng.random() < .3 else 0)
    for t in P:
        t.c = tuple(turn @ np.array(t.c))
        t.rot = turn if t.rot is None else turn @ t.rot
    return P
