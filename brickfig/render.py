"""Minimal renderer for procedural figures: makes training views, demo photos and test photos."""
import numpy as np
from . import net


def render(lab, colours, lo, cell, azimuth, size=64, span=None, centre=None, elevation=0.0, distance=None,
           light=(-0.5, -0.7, 0.8), ambient=0.55):
    """March rays through a label grid. Returns (rgb float (size, size, 3), mask).
    span: world width of the image; centre: world point in the middle; distance: perspective camera
    distance in units of span, or None for a parallel camera."""
    shape = np.array(lab.shape)
    ext = shape * cell
    centre = np.array(lo) + ext / 2 if centre is None else np.asarray(centre, float)
    span = span or float(ext.max()) * 1.1
    r2, f2 = net.camera(azimuth)
    e = np.deg2rad(elevation)
    f = np.array([f2[0] * np.cos(e), f2[1] * np.cos(e), -np.sin(e)])
    r = np.array([r2[0], r2[1], 0.0])
    up = np.cross(r, f)
    t = (np.arange(size) + 0.5) / size - 0.5
    U, V = np.meshgrid(t, -t)
    plane = centre + span * (U[..., None] * r + V[..., None] * up)
    if distance:
        eye = centre - f * distance * span
        d = plane - eye
        d /= np.linalg.norm(d, axis=-1, keepdims=True)
    else:
        d = np.broadcast_to(f, plane.shape)
    found = np.zeros((size, size), int)
    pos = np.zeros((size, size, 3))
    start = (plane - np.asarray(lo)) / cell
    # Only march rays that cross the grid's box, starting where they enter it.
    with np.errstate(divide="ignore", invalid="ignore"):
        t0, t1 = -start / d, (shape - start) / d
    enter = np.nanmax(np.minimum(t0, t1), -1)
    leave = np.nanmin(np.maximum(t0, t1), -1)
    live = leave > enter
    pad = np.pad(lab, 1)
    s = 0.01
    while live.any():
        q = start[live] + d[live] * (enter[live] + s)[:, None]
        i = (np.floor(q).astype(int) + 1).clip(0, shape + 1)
        h = pad[i[:, 0], i[:, 1], i[:, 2]]
        if h.any():
            idx = np.argwhere(live)[h > 0]
            found[idx[:, 0], idx[:, 1]] = h[h > 0]
            pos[idx[:, 0], idx[:, 1]] = q[h > 0]
            live[idx[:, 0], idx[:, 1]] = False
        s += 0.7
        live &= enter + s < leave
    mask = found > 0
    # Normal: average direction towards empty space in a small neighbourhood.
    p = pos[mask]
    nrm = np.zeros_like(p)
    k = max(1.5, 0.02 * shape.max())
    for o in np.array(np.meshgrid(*[[-1, 0, 1]] * 3)).reshape(3, -1).T:
        if o.any():
            i = (np.floor(p + o * k).astype(int) + 1).clip(0, shape + 1)
            nrm += (pad[i[:, 0], i[:, 1], i[:, 2]] == 0)[:, None] * o / np.linalg.norm(o)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
    L = np.array(light, float)
    L = L / np.linalg.norm(L)
    L = r * L[0] - f * -L[1] * 1.0 + np.array([0, 0, 1.0]) * L[2]      # light moves with the camera
    shade = ambient + (1 - ambient) * np.clip(nrm @ (L / np.linalg.norm(L)), 0, 1) * 1.15
    out = np.zeros((size, size, 3))
    out[mask] = np.clip(np.asarray(colours)[found[mask] - 1] * shade[:, None], 0, 1)
    return out, mask
