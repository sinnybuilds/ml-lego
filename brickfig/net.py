"""PhotoNet: a small neural network that predicts 3D shape from 1 to 8 photos. Runs on numpy alone.

Each photo goes through a small convolutional U-Net. For every 3D point, features are read from each
photo where that point projects, processed per view, pooled over views, and turned into "inside" or
"outside". It is trained in training/train.py (PyTorch); this file must match that model exactly.
"""
import os
import numpy as np

SIZE = 64          # input image side
SPAN = 1.5         # image side, in units of the figure's normalised height
WEIGHTS = os.path.join(os.path.dirname(__file__), "photonet.npz")


def conv(x, w, b, stride=1):
    """3x3 convolution with padding 1. x: (N, C, H, W); w: (O, C, 3, 3)."""
    n, c, h, wd = x.shape
    p = np.pad(x, ((0, 0), (0, 0), (1, 1), (1, 1)))
    win = np.lib.stride_tricks.sliding_window_view(p, (3, 3), (2, 3))[:, :, ::stride, ::stride]
    _, _, oh, ow = win.shape[:4]
    flat = win.transpose(0, 2, 3, 1, 4, 5).reshape(n * oh * ow, c * 9)
    return (flat @ w.reshape(len(w), -1).T + b).reshape(n, oh, ow, -1).transpose(0, 3, 1, 2)


def relu(x):
    return np.maximum(x, 0)


def up2(x):
    return x.repeat(2, 2).repeat(2, 3)


def bilinear(img, u, v):
    """img: (C, H, W); u, v in 0..1 across the image (v from the top). Clamped at the border."""
    c, h, w = img.shape
    x, y = (u * w - 0.5).clip(0, w - 1), (v * h - 0.5).clip(0, h - 1)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = (x - x0).astype(np.float32), (y - y0).astype(np.float32)
    flat = img.reshape(c, -1)
    return (flat[:, y0 * w + x0] * (1 - fx) * (1 - fy) + flat[:, y0 * w + x1] * fx * (1 - fy)
            + flat[:, y1 * w + x0] * (1 - fx) * fy + flat[:, y1 * w + x1] * fx * fy)


def camera(azimuth_deg):
    """Unit vectors (right, forward) in the ground plane. 0 = front; 90 = camera on the +x side."""
    a = np.deg2rad(azimuth_deg)
    return np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])


def project(points, azimuth_deg):
    """Normalised points (x, y centred on 0; z from 0 at the feet to 1) -> image u, v in 0..1 and depth."""
    r, f = camera(azimuth_deg)
    return ((points[:, 0] * r[0] + points[:, 1] * r[1]) / SPAN + 0.5,
            0.5 - (points[:, 2] - 0.5) / SPAN,
            points[:, 0] * f[0] + points[:, 1] * f[1])


class PhotoNet:
    def __init__(self, path=WEIGHTS):
        with np.load(path) as z:
            self.w = {k: z[k].astype(np.float32) for k in z.files}

    def _c(self, name, x, stride=1):
        return relu(conv(x, self.w[name + ".weight"], self.w[name + ".bias"], stride))

    def _l(self, name, x):
        return x @ self.w[name + ".weight"].T + self.w[name + ".bias"]

    def encode(self, images):
        """images: (V, 4, 64, 64) float32: rgb * mask, mask."""
        a = self._c("c1", images)
        b = self._c("c3", self._c("c2", a, 2))
        c = self._c("c5", self._c("c4", b, 2))
        d = self._c("c7", self._c("c6", c, 2))
        glob = np.concatenate([d.mean((2, 3)), d.max((2, 3))], 1)
        x = self._c("u1", np.concatenate([up2(d), c], 1))
        return self._c("u2", np.concatenate([up2(x), b], 1)), glob

    def predict(self, images, azimuths, points, batch=20000):
        """Probability that each normalised point (N, 3) is inside the figure."""
        images = images.astype(np.float32)
        feats, glob = self.encode(images)
        out = np.empty(len(points), np.float32)
        for s in range(0, len(points), batch):
            pts = points[s:s + batch]
            per_view, masks = [], []
            for i, az in enumerate(azimuths):
                u, v, d = project(pts, az)
                m = bilinear(images[i, 3:4], u, v)
                x = np.concatenate([bilinear(feats[i], u, v), m,
                                    np.stack([d, pts[:, 2] - 0.5, (u - 0.5) * SPAN]).astype(np.float32),
                                    np.repeat(glob[i][:, None], len(pts), 1)]).T.astype(np.float32)
                per_view.append(relu(self._l("v2", relu(self._l("v1", x)))))
                masks.append(m[0])
            h, m = np.stack(per_view), np.stack(masks)
            x = np.concatenate([h.mean(0), h.max(0), m.min(0)[:, None], m.mean(0)[:, None],
                                np.full((len(pts), 1), 1 / len(azimuths), np.float32)], 1)
            x = relu(self._l("p2", relu(self._l("p1", x))))
            out[s:s + batch] = 1 / (1 + np.exp(-np.clip(self._l("p3", x)[:, 0], -30, 30)))
        return out
