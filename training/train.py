"""Train PhotoNet and export it as brickfig/photonet.npz (float16, read by brickfig/net.py).

    python training/train.py --data /tmp/photonet --steps 9000
"""
import argparse
import os
import time
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

SPAN = 1.5
HELD_OUT = 400


class PhotoNet(nn.Module):
    def __init__(self):
        super().__init__()
        c = lambda i, o, s=1: nn.Conv2d(i, o, 3, s, 1)
        self.c1, self.c2, self.c3 = c(4, 24), c(24, 32, 2), c(32, 32)
        self.c4, self.c5 = c(32, 64, 2), c(64, 64)
        self.c6, self.c7 = c(64, 96, 2), c(96, 96)
        self.u1, self.u2 = c(160, 64), c(96, 32)
        self.v1, self.v2 = nn.Linear(228, 96), nn.Linear(96, 96)
        self.p1, self.p2, self.p3 = nn.Linear(195, 128), nn.Linear(128, 64), nn.Linear(64, 1)

    def forward(self, img, az, pts):
        """img (B, V, 4, 64, 64), az (B, V) degrees, pts (B, N, 3) -> logits (B, N)."""
        B, V = az.shape
        N = pts.shape[1]
        x = img.flatten(0, 1)
        a = F.relu(self.c1(x))
        b = F.relu(self.c3(F.relu(self.c2(a))))
        c = F.relu(self.c5(F.relu(self.c4(b))))
        d = F.relu(self.c7(F.relu(self.c6(c))))
        glob = torch.cat([d.mean((2, 3)), d.amax((2, 3))], 1)
        up = lambda t: F.interpolate(t, scale_factor=2, mode="nearest")
        y = F.relu(self.u1(torch.cat([up(d), c], 1)))
        y = F.relu(self.u2(torch.cat([up(y), b], 1)))
        r = torch.deg2rad(az)[..., None]
        px, py, pz = (pts[:, None, :, k] for k in range(3))
        u = px * r.cos() + py * r.sin()
        depth = -px * r.sin() + py * r.cos()
        z = (pz - .5).expand(B, V, N)
        g = torch.stack([u, -z], -1).flatten(0, 1)[:, None] * 2 / SPAN
        s = lambda t: F.grid_sample(t, g, mode="bilinear", padding_mode="border", align_corners=False)[:, :, 0]
        m = s(x[:, 3:4])
        h = torch.cat([s(y), m, torch.stack([depth, z, u], 2).flatten(0, 1),
                       glob[:, :, None].expand(-1, -1, N)], 1).transpose(1, 2)
        h = F.relu(self.v2(F.relu(self.v1(h)))).view(B, V, N, -1)
        m = m.view(B, V, N)
        q = torch.cat([h.mean(1), h.amax(1), m.amin(1)[..., None], m.mean(1)[..., None],
                       torch.full((B, N, 1), 1 / V)], -1)
        return self.p3(F.relu(self.p2(F.relu(self.p1(q)))))[..., 0]


def choose_views(rng, total):
    t = rng.random()
    if t < .22:
        return [0] if rng.random() < .7 else [int(rng.integers(total))]
    if t < .40:
        return [0, int(rng.choice([1, 2, 3]))]
    if t < .75:
        return [0, 1, 2, 3]
    return list(rng.choice(total, int(rng.integers(3, 7)), replace=False))


def iou(model, data, ids, views):
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(ids), 40):
            img, az, pts, y = batch(data, ids[i:i + 40], views)
            p = model(img, az, pts[:, :2500]) > 0        # the uniformly spread half
            y = y[:, :2500] > .5
            out += ((p & y).sum(1) / (p | y).sum(1).clamp(min=1)).tolist()
    model.train()
    return float(np.mean(out))


def batch(data, ids, views, pick=None):
    images, az, pts, inside = data
    ids = np.sort(ids)
    img = torch.from_numpy(images[ids][:, views].astype(np.float32) / 255)
    p, y = pts[ids].astype(np.float32), inside[ids].astype(np.float32)
    if pick is not None:
        p, y = p[:, pick], y[:, pick]
    return img, torch.from_numpy(az[ids][:, views]), torch.from_numpy(p), torch.from_numpy(y)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--steps", type=int, default=9000)
    ap.add_argument("--batch", type=int, default=24)
    ap.add_argument("--points", type=int, default=1024)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "brickfig", "photonet.npz"))
    a = ap.parse_args()
    data = [np.load(os.path.join(a.data, n + ".npy"), mmap_mode="r") for n in ("images", "azimuths", "points", "inside")]
    n = len(data[0])
    test = np.arange(n - HELD_OUT, n)
    rng = np.random.default_rng(0)
    torch.manual_seed(0)
    model = PhotoNet()
    opt = torch.optim.AdamW(model.parameters(), 2e-3, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 2.5e-3, a.steps, pct_start=.08)
    t0, run = time.time(), 0.0
    for step in range(1, a.steps + 1):
        views = choose_views(rng, data[0].shape[1])
        img, az, pts, y = batch(data, rng.choice(n - HELD_OUT, a.batch, replace=False), views,
                                rng.choice(data[2].shape[1], a.points, replace=False))
        # Colour carries hints, never proof: vary it so the network leans on shape and shading.
        gain = torch.rand(len(img), 1, 3, 1, 1) * .8 + .5
        img[:, :, :3] = (img[:, :, :3] * gain).clamp(0, 1)
        if rng.random() < .3:
            img[:, :, :3] = img[:, :, :3].mean(2, keepdim=True)
        flip = rng.random() < .5             # mirror world: x -> -x swaps the side views
        if flip:
            img, az, pts = img.flip(-1), -az, pts * torch.tensor([-1., 1., 1.])
        loss = F.binary_cross_entropy_with_logits(model(img, az, pts), y)
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        run += loss.item()
        if step % 500 == 0 or step == a.steps:
            scores = {k: round(iou(model, data, test, v), 3) for k, v in
                      {"front only": [0], "front+right": [0, 1], "four sides": [0, 1, 2, 3]}.items()}
            print(step, f"loss {run / 500:.4f}", scores, f"{time.time() - t0:.0f}s", flush=True)
            run = 0.0
            np.savez_compressed(a.out, **{k: v.numpy().astype(np.float16) for k, v in model.state_dict().items()})


if __name__ == "__main__":
    main()
