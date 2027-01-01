"""Work out which side of the figurine each photo shows, for photos given in any order.

SideNet, a small neural network trained in training/train_sides.py, scores the eight sides for every photo.
The sides are then shared out over the whole set, using that opposite photos have mirrored outlines and that people
rarely photograph the same side twice."""
import os
import numpy as np
from . import net, photos

WEIGHTS = os.path.join(os.path.dirname(__file__), "sidenet.npz")
SIDES = 8                  # 45 degrees apart, starting at the front
NAMES = ["front", "front right", "right", "back right", "back", "back left", "left", "front left"]
# Costs and gains in log-probability:
FIRST = 1.0                # the first photo being the front
SAME = 3.0                 # giving a second photo the same side
OPPOSITE = 15.0            # weight of two outlines being mirror images, as they are from opposite sides
CORNER = 2.0               # a side between two plain ones, in a set of four photos or fewer: few people start there


def scores(views, path=WEIGHTS):
    """(V, 8) log-probabilities."""
    s = photos.scale_for(views)
    x = np.stack([photos.crop(v, s) for v in views])
    with np.load(path) as z:
        w = {k: z[k].astype(np.float32) for k in z.files}
    dense = lambda n, x: x @ w[n + ".weight"].T + w[n + ".bias"]
    conv = lambda n, x: net.relu(net.conv(x, w[n + ".weight"], w[n + ".bias"], 2))
    x = conv("c3", conv("c2", conv("c1", x)))
    x = net.relu(dense("f1", np.concatenate([conv("c4", x).reshape(len(x), -1), x.max((2, 3))], 1)))
    pool = np.broadcast_to(np.concatenate([x.mean(0), x.max(0)]), (len(x), 2 * x.shape[1]))
    x = dense("h2", net.relu(dense("h1", np.concatenate([x, pool], 1))))
    x = x - x.max(1, keepdims=True)
    return x - np.log(np.exp(x).sum(1, keepdims=True))


def mirrored(views):
    """(V, V) overlap of each outline with every other one flipped. Photos of opposite sides give about 1."""
    s = photos.scale_for(views)
    m = np.stack([photos.crop(v, s, 48)[3] for v in views]).reshape(len(views), -1)
    f = m.reshape(-1, 48, 48)[:, :, ::-1].reshape(len(views), -1)
    both = m @ f.T
    return both / (m.sum(1)[:, None] + f.sum(1)[None] - both)


def share_out(logp, mirror=None, known=None):
    """Best side for each photo, 0 to 7. known: {photo index: side} for photos whose side is already sure."""
    n, known = len(logp), known or {}
    own = np.array(logp, float)
    own[0, 0] += FIRST
    if n <= 4:
        own[:, 1::2] -= CORNER
    for i, s in known.items():
        own[i] = np.where(np.arange(SIDES) == s, 0, -1e6)
    pair = np.zeros((n, n)) if mirror is None else np.clip(OPPOSITE * (mirror - 0.87), -6, 3)
    rows = np.arange(n)

    def total(a):
        d = (a[:, None] - a[None]) % SIDES
        return own[rows, a].sum() + (pair * (d == 4)).sum() / 2 - SAME * (n - len(set(a.tolist())))

    # Climb from several starting points by turning everything, changing one photo, or swapping two.
    best, top = None, -np.inf
    plain = own.argmax(1)
    for start in [plain, *((plain + k) % SIDES for k in (2, 4, 6))]:
        a, now = start.copy(), total(start)
        while True:
            tries = [(a + k) % SIDES for k in range(1, SIDES)]
            for i in range(n):
                for s in range(SIDES):
                    tries.append(np.where(rows == i, s, a))
                for j in range(i):
                    b = a.copy()
                    b[[i, j]] = b[[j, i]]
                    tries.append(b)
            points = [total(t) for t in tries]
            k = int(np.argmax(points))
            if points[k] <= now + 1e-9:
                break
            a, now = tries[k], points[k]
        if now > top:
            best, top = a, now
    return best.tolist()


def guess(views, known=None):
    """Azimuth in degrees for each view. known: {view index: azimuth}."""
    known = {i: round(a / 45) % SIDES for i, a in (known or {}).items()}
    if len(views) == 1 and not known:
        return [0]                                       # a single photo is nearly always the front
    return [s * 45 for s in share_out(scores(views), mirrored(views), known)]
