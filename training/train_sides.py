"""Train SideNet, which works out the side each photo shows, and export it as brickfig/sidenet.npz.

    python training/make_data.py --out /tmp/sidenet --count 10000 --faces
    python training/train_sides.py --data /tmp/sidenet --steps 5000

It takes a set of photos in any order, and learns from figures that have a clear front.
The layers must match brickfig/sides.py, which runs them without PyTorch.
"""
import argparse
import os
import time
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

HELD_OUT = 400
SIDES = 8            # 45 degrees apart: front, front right, right, ...


class SideNet(nn.Module):
    def __init__(self):
        super().__init__()
        c = lambda i, o: nn.Conv2d(i, o, 3, 2, 1)
        self.c1, self.c2, self.c3, self.c4 = c(4, 16), c(16, 32), c(32, 48), c(48, 64)
        self.f1 = nn.Linear(1024 + 48, 96)
        self.h1, self.h2 = nn.Linear(288, 96), nn.Linear(96, SIDES)
        for m in self.modules():             # keeps the signal alive through seven layers without normalisation
            if isinstance(m, (nn.Conv2d, nn.Linear)):
                nn.init.kaiming_normal_(m.weight, nonlinearity="relu")
                nn.init.zeros_(m.bias)

    def forward(self, img, drop=0.0):
        """img (B, V, 4, 64, 64) -> logits (B, V, 8). Every photo is judged next to the others of the set."""
        B, V = img.shape[:2]
        x = img.flatten(0, 1)
        x = F.relu(self.c3(F.relu(self.c2(F.relu(self.c1(x))))))
        small = x.amax((2, 3))               # a small thing seen anywhere, such as a pair of eyes
        x = torch.cat([F.relu(self.c4(x)).flatten(1), small], 1)
        x = F.dropout(F.relu(self.f1(F.dropout(x, drop))), drop).view(B, V, -1)
        pool = torch.cat([x.mean(1), x.amax(1)], 1)[:, None].expand(-1, V, -1)
        return self.h2(F.relu(self.h1(torch.cat([x, pool], 2))))


def jitter(img):
    """Different light, tint, distance and framing, a little blur, and sometimes no colour at all."""
    B, V = img.shape[:2]
    x = img.flatten(0, 1)
    n = len(x)
    zoom = 1 + torch.rand(n) * .3 - .1
    t = torch.zeros(n, 2, 3)
    t[:, 0, 0] = t[:, 1, 1] = zoom
    t[:, 0, 1], t[:, 1, 0] = (lambda a: (a, -a))(torch.randn(n) * .04)
    t[:, :, 2] = torch.randn(n, 2) * .04
    x = F.grid_sample(x, F.affine_grid(t, list(x.shape), align_corners=False), align_corners=False)
    m = x[:, 3:]
    rgb = x[:, :3] * (torch.rand(B, 1, 3, 1, 1) * .7 + .55).expand(-1, V, -1, -1, -1).flatten(0, 1)
    rgb = rgb * (torch.rand(n, 1, 1, 1) * .3 + .85)
    grey = (torch.rand(B, 1, 1, 1, 1) < .2).expand(-1, V, -1, -1, -1).flatten(0, 1)
    rgb = torch.where(grey, rgb.mean(1, keepdim=True), rgb)
    rgb = (rgb + torch.randn_like(rgb) * .03) * m
    return torch.cat([rgb.clamp(0, 1), m], 1).view(img.shape)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--steps", type=int, default=5000)
    ap.add_argument("--batch", type=int, default=48)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "brickfig", "sidenet.npz"))
    a = ap.parse_args()
    images, azimuths = (np.load(os.path.join(a.data, n + ".npy"), mmap_mode="r") for n in ("images", "azimuths"))
    n, total = images.shape[:2]
    rng = np.random.default_rng(0)
    torch.manual_seed(0)
    model = SideNet()
    opt = torch.optim.AdamW(model.parameters(), 2e-3, weight_decay=2e-2)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 2.5e-3, a.steps, pct_start=.1)
    side = lambda az: torch.from_numpy(np.round(np.asarray(az, np.float64) / 45).astype(np.int64) % SIDES)
    load = lambda ids, vs: torch.from_numpy(images[ids][:, vs].astype(np.float32) / 255)
    t0, run = time.time(), 0.0
    for step in range(1, a.steps + 1):
        ids = np.sort(rng.choice(n - HELD_OUT, a.batch, replace=False))
        # The four plain sides are what most people photograph.
        vs = rng.permutation(4) if rng.random() < .4 else rng.choice(total, int(rng.integers(1, total + 1)), replace=False)
        img, az = jitter(load(ids, vs)), azimuths[ids][:, vs]
        if rng.random() < .5:                    # mirror world: left and right swap
            img, az = img.flip(-1), -az
        loss = F.cross_entropy(model(img, .2).flatten(0, 1), side(az).flatten(), label_smoothing=.05)
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        sched.step()
        run += loss.item()
        if step % 500 == 0 or step == a.steps:
            model.eval()
            test = np.arange(n - HELD_OUT, n)
            with torch.no_grad():
                score = {k: round(float((model(load(test, v)).argmax(2) == side(azimuths[test][:, v])).float().mean()), 3)
                         for k, v in {"front alone": [0], "four sides": [0, 1, 2, 3], "all seven": list(range(total))}.items()}
            model.train()
            print(step, f"loss {run / 500:.3f}", score, f"{time.time() - t0:.0f}s", flush=True)
            run = 0.0
            np.savez_compressed(a.out, **{k: v.numpy().astype(np.float16) for k, v in model.state_dict().items()})


if __name__ == "__main__":
    main()
