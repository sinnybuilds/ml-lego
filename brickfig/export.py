"""Save a model: JSON for the viewer, printable HTML instructions, parts list (CSV) and LDraw."""
import csv
import html
import io
from collections import Counter
import numpy as np
from . import steps as steps_mod


def id_grid(model):
    ids = np.full(model.size, -1, int)
    for i, b in enumerate(model.bricks):
        for x, y in b.cells:
            ids[x, y, b.z] = i
    return ids


def parts_list(model, stock=None):
    """Rows sorted by colour then size. stock: {(shape, colour name): count} of bricks already owned."""
    p = model.palette
    count = Counter((b.shape.name, b.shape.part, b.colour) for b in model.bricks)
    rows = [{"shape": s, "part": part, "colour": p.names[c], "colour_id": p.ids[c], "hex": p.hex[c],
             "code": p.codes[c], "count": n} for (s, part, c), n in count.items()]
    totals = Counter()
    for r in rows:
        totals[r["colour"]] += r["count"]
    rows.sort(key=lambda r: (-totals[r["colour"]], r["colour"], r["shape"] == "corner", r["shape"]))
    if stock is not None:
        for r in rows:
            r["owned"] = min(r["count"], stock.get((r["shape"], r["colour"].lower()), 0))
            r["missing"] = r["count"] - r["owned"]
    return rows


def read_stock(text):
    """CSV with columns shape, colour, count. Shapes: 1x1, 2x4, corner."""
    out = Counter()
    for r in csv.DictReader(io.StringIO(text)):
        r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
        if not {"shape", "colour", "count"} <= set(r):
            raise ValueError("the stock file needs the columns shape, colour and count")
        out[(r["shape"].lower().replace("×", "x"), r["colour"].lower())] += int(r["count"])
    return out


def to_dict(model, name="Figurine", stock=None):
    s, p = model.system, model.palette
    ids = id_grid(model)
    used = sorted({b.colour for b in model.bricks})
    shapes = []
    for b in model.bricks:
        if b.shape not in shapes:
            shapes.append(b.shape)
    return {
        "format": 1, "name": name, "size": list(map(int, model.size)),
        "system": {"key": s.key, "label": s.label, "pitch_mm": s.pitch_mm, "layer_mm": s.layer_mm, "stud_mm": s.stud_mm},
        "colours": [{"name": p.names[c], "id": p.ids[c], "hex": p.hex[c], "code": p.codes[c]} for c in used],
        "shapes": [{"name": t.name, "part": t.part, "w": t.w, "d": t.d, "cells": [list(c) for c in t.cells]} for t in shapes],
        "bricks": [[int(b.x), int(b.y), int(b.z), shapes.index(b.shape), used.index(b.colour)] for b in model.bricks],
        "steps": steps_mod.order(model, ids),
        "parts": parts_list(model, stock), "report": model.report,
    }


def parts_csv(d):
    f = io.StringIO()
    cols = ["shape", "part", "colour", "colour_id", "count"] + (["owned", "missing"] if d["parts"] and "owned" in d["parts"][0] else [])
    w = csv.DictWriter(f, cols, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(d["parts"])
    return f.getvalue()


# ---------------------------------------------------------------- LDraw
_TURN = {  # missing cell of a corner brick -> rotation; LDraw's corner has its arms along +x and +z
    (1, 1): "1 0 0 0 1 0 0 0 1", (0, 1): "0 0 -1 0 1 0 1 0 0",
    (0, 0): "-1 0 0 0 1 0 0 0 -1", (1, 0): "0 0 1 0 1 0 -1 0 0"}


def ldraw(model, d):
    """Opens in BrickLink Studio, LeoCAD and other LDraw programs, with the same build steps."""
    h = model.system.ldraw_height
    if not h:
        raise ValueError("LDraw export needs LEGO bricks or plates; nano bricks have no LDraw parts")
    name = "".join(c for c in d["name"] if c.isprintable())
    out = [f"0 {name}", "0 Name: model.ldr", "0 Author: brickfig"]
    for st in d["steps"]:
        for i in st["bricks"]:
            b = model.bricks[i]
            t = b.shape
            if t.name == "corner":
                gap = next(c for c in ((0, 0), (1, 0), (0, 1), (1, 1)) if c not in t.cells)
                x, y, rot = b.x + 1.5 - gap[0], b.y + 1.5 - gap[1], _TURN[gap]
            else:
                x, y = b.x + t.w / 2, b.y + t.d / 2
                rot = "1 0 0 0 1 0 0 0 1" if t.w >= t.d else "0 0 1 0 1 0 -1 0 0"
            cid = model.palette.ids[b.colour]
            cid = cid if cid is not None else "0x2" + model.palette.hex[b.colour].lstrip("#")
            out.append(f"1 {cid} {x * 20:g} {-(b.z + 1) * h} {y * 20:g} {rot} {t.part}.dat")
        out.append("0 STEP")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- drawings
def _mix(hx, other, t):
    a, b = (np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) for h in (hx, other))
    return "#%02x%02x%02x" % tuple(int(v) for v in np.round(a * (1 - t) + b * t))


def _ink(hx):
    r, g, b = (int(hx[i:i + 2], 16) for i in (1, 3, 5))
    return "#000" if 0.3 * r + 0.59 * g + 0.11 * b > 120 else "#fff"


def iso(ids, colour_of, ratio, new=None, turns=0, scale=24.0):
    """Corner view drawn face by face, far to near. new: set of brick ids shown in full colour."""
    g = np.rot90(ids, turns)
    nx, ny, nz = g.shape
    p = np.pad(g, 1, constant_values=-1)
    c, e = 0.7071, 0.42                       # turn 45 degrees, camera about 25 degrees up
    P = lambda x, y, z: ((x + y) * c * scale, -(z * ratio * 0.907 + (y - x) * c * e) * scale)
    out, box, run, last = [], [1e9, 1e9, -1e9, -1e9], [], None

    def flush():
        if run:
            out.append(f'<path fill="{last}" d="{"".join(run)}"/>')
            run.clear()

    cells = np.argwhere(g >= 0)
    order = np.lexsort((cells[:, 2], cells[:, 0], -cells[:, 1]))
    for x, y, z in cells[order].tolist():
        i = int(g[x, y, z])
        a, b, k = x + 1, y + 1, z + 1
        faces = []
        if p[a, b, k + 1] < 0:
            faces.append(((x, y, z + 1), (1, 0, 0), (0, 1, 0), 0))
        if p[a, b - 1, k] < 0:
            faces.append(((x, y, z), (1, 0, 0), (0, 0, 1), 1))
        if p[a + 1, b, k] < 0:
            faces.append(((x + 1, y, z), (0, 1, 0), (0, 0, 1), 2))
        if not faces:
            continue
        hx = colour_of[i]
        if new is not None and i not in new:
            hx = _mix(hx, "#ffffff", 0.72)
        for o, u, v, shade in faces:
            fill = _mix(hx, "#000000", (0, .14, .28)[shade])
            q = [P(*o), P(*(o[t] + u[t] for t in range(3))), P(*(o[t] + u[t] + v[t] for t in range(3))),
                 P(*(o[t] + v[t] for t in range(3)))]
            q = [(round(s[0]), round(s[1])) for s in q]
            for s in q:
                box = [min(box[0], s[0]), min(box[1], s[1]), max(box[2], s[0]), max(box[3], s[1])]
            if fill != last:
                flush()
                last = fill
            step = "".join(f"{q[t + 1][0] - q[t][0]} {q[t + 1][1] - q[t][1]} " for t in range(3)).strip().replace(" -", "-")
            run.append(f"M{q[0][0]} {q[0][1]}l{step}z")
            if new is not None and i not in new:
                continue                      # bricks already in place stay plain, which also keeps files small
            # Outline only where one brick meets another, or at an edge.
            edges = []
            for (m, n, side) in ((0, 1, (-v[0], -v[1], -v[2])), (1, 2, u), (2, 3, v), (3, 0, (-u[0], -u[1], -u[2]))):
                if p[a + side[0], b + side[1], k + side[2]] != i:
                    edges.append(f"M{q[m][0]} {q[m][1]}L{q[n][0]} {q[n][1]}")
            if edges:
                flush()
                last = None
                out.append(f'<path class="i" d="{"".join(edges)}"/>')
    flush()
    if box[0] > box[2]:
        return '<svg viewBox="0 0 1 1"></svg>'
    m = 6
    return (f'<svg viewBox="{box[0] - m:.0f} {box[1] - m:.0f} {box[2] - box[0] + 2 * m:.0f} {box[3] - box[1] + 2 * m:.0f}">'
            + "".join(out) + "</svg>")


def _outline(cells):
    s = set(cells)
    d = []
    for x, y in cells:
        for (dx, dy, a, b) in ((-1, 0, (0, 0), (0, 1)), (1, 0, (1, 0), (1, 1)), (0, -1, (0, 0), (1, 0)), (0, 1, (0, 1), (1, 1))):
            if (x + dx, y + dy) not in s:
                d.append((x + a[0], y + a[1], x + b[0], y + b[1]))
    return d


def top_view(d, step, upto, footprint):
    """Plan of one layer seen from above; the front of the figure is at the bottom."""
    z = step["layer"]
    nx, ny = d["size"][:2]
    k = 16
    Y = lambda y: (ny - y) * k
    new = set(step["bricks"])
    out = [f'<path class="g" d="{"".join(f"M{x * k} {Y(y)}h{k}v{-k}h{-k}z" for x, y in footprint)}"/>']
    for i in sorted(upto):
        x, y, bz, s, c = d["bricks"][i]
        if bz != z:
            continue
        cells = [(x + a, y + b) for a, b in d["shapes"][s]["cells"]]
        col = d["colours"][c]
        fill = col["hex"] if i in new else _mix(col["hex"], "#ffffff", .72)
        out.append(f'<path fill="{fill}" d="{"".join(f"M{a * k} {Y(b)}h{k}v{-k}h{-k}z" for a, b in cells)}"/>')
        out.append(f'<path class="{"n" if i in new else "f"}" d="'
                   + "".join(f"M{a * k} {Y(b)}L{e * k} {Y(h)}" for a, b, e, h in _outline(cells)) + '"/>')
        if i in new:
            mx, my = cells[0] if d["shapes"][s]["name"] == "corner" else (x + (d["shapes"][s]["w"] - 1) / 2, y + (d["shapes"][s]["d"] - 1) / 2)
            if d["shapes"][s]["name"] == "corner":
                mx, my = next((p for p in cells if sum(abs(p[0] - q[0]) + abs(p[1] - q[1]) == 1 for q in cells) == 2))
            out.append(f'<text x="{(mx + .5) * k:g}" y="{Y(my + .5) + 3.5:g}" fill="{_ink(fill)}">{html.escape(col["code"])}</text>')
    return f'<svg class="top" viewBox="-2 -2 {nx * k + 4} {ny * k + 4}">' + "".join(out) + "</svg>"


def _chip(shape, hx, k=9):
    if shape == "corner":
        cells = [(0, 0), (1, 0), (0, 1)]
    else:
        b, a = map(int, shape.split("x"))
        cells = [(i, j) for i in range(a) for j in range(b)]
    w, h = max(c[0] for c in cells) + 1, max(c[1] for c in cells) + 1
    s = "".join(f"M{x * k} {y * k}h{k}v{k}h{-k}z" for x, y in cells)
    o = "".join(f"M{a * k} {b * k}L{e * k} {f * k}" for a, b, e, f in _outline(cells))
    studs = "".join(f'<circle cx="{(x + .5) * k}" cy="{(y + .5) * k}" r="{k * .28:g}"/>' for x, y in cells)
    return (f'<svg class="chip" width="{w * k + 2}" height="{h * k + 2}" viewBox="-1 -1 {w * k + 2} {h * k + 2}">'
            f'<path fill="{hx}" d="{s}"/><g fill="none" stroke="{_ink(hx)}" stroke-opacity=".35">{studs}</g><path class="e" d="{o}"/></svg>')


_CSS = """
:root{font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:#1d1d1f;background:#fff}
body{margin:0 auto;max-width:1080px;padding:24px}h1{font-size:34px;letter-spacing:-.02em;margin:0 0 4px}h2{font-size:21px;margin:36px 0 12px}
p{margin:4px 0;color:#515154}svg{display:block}.e,.n{fill:none;stroke:#1d1d1f;stroke-width:.8;stroke-linecap:round}.n{stroke-width:1.6}.i{fill:none;stroke:#1d1d1f;stroke-width:2;stroke-linecap:round}
.f{fill:none;stroke:#b5b5ba;stroke-width:.5}.g{fill:#f1f1f4;stroke:#fff;stroke-width:1}
.top text{font:700 9.5px -apple-system,Arial,sans-serif;text-anchor:middle}
.views{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:end;max-width:640px}.views svg{width:100%;max-height:420px}
.views figcaption{text-align:center;color:#6e6e73}figure{margin:0}
.parts{display:flex;flex-wrap:wrap;gap:10px}.part{border:1px solid #d9d9de;border-radius:10px;padding:8px 11px;display:flex;gap:9px;align-items:center}
.part small{color:#6e6e73;display:block}.steps{display:grid;grid-template-columns:repeat(auto-fill,minmax(480px,1fr));gap:18px}
.step{border:1px solid #d9d9de;border-radius:14px;padding:14px;break-inside:avoid}.step header{display:flex;justify-content:space-between;align-items:baseline}
.step b{font-size:22px}.step header span{color:#6e6e73}.pics{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:center;margin-top:8px}
.pics svg{width:100%;max-height:270px}.call{display:flex;flex-wrap:wrap;gap:6px 14px;background:#f1f7fc;border-radius:9px;padding:8px 10px;margin-top:8px}
.call div{display:flex;gap:6px;align-items:center}.note{color:#8a4b00;font-weight:600}
@media(max-width:560px){.steps{grid-template-columns:1fr}body{padding:14px}}@media print{body{max-width:none;padding:0}.steps{grid-template-columns:1fr 1fr}.step{border-color:#999}}
"""


def label(shape):
    return "Corner" if shape == "corner" else shape.replace("x", " × ")


def instructions_html(d):
    """One self-contained page: views, parts, then every step with a parts call-out."""
    ids = np.full(d["size"], -1, int)
    for i, (x, y, z, s, _) in enumerate(d["bricks"]):
        for a, b in d["shapes"][s]["cells"]:
            ids[x + a, y + b, z] = i
    hexes = [d["colours"][b[4]]["hex"] for b in d["bricks"]]
    ratio = d["system"]["layer_mm"] / d["system"]["pitch_mm"]
    r = d["report"]
    n = html.escape(d["name"])
    o = [f'<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{n}: building instructions</title><style>{_CSS}</style>',
         f'<h1>{n}</h1><p>{r["bricks"]} bricks, {r["layers"]} layers, {len(d["steps"])} steps. {html.escape(d["system"]["label"])}, '
         f'about {r["size_mm"][0] / 10:.1f} × {r["size_mm"][1] / 10:.1f} × {r["size_mm"][2] / 10:.1f} cm.</p>',
         '<div class="views">',
         f'<figure>{iso(ids, hexes, ratio)}<figcaption>Front</figcaption></figure>',
         f'<figure>{iso(ids, hexes, ratio, turns=2)}<figcaption>Back</figcaption></figure></div>', '<h2>Parts</h2><div class="parts">']
    for p in d["parts"]:
        miss = f'<small>{p["missing"]} still needed</small>' if p.get("missing") else ""
        o.append(f'<div class="part">{_chip(p["shape"], p["hex"])}<div><b>{p["count"]}×</b> {label(p["shape"])}'
                 f'<small>{html.escape(p["code"])}: {html.escape(p["colour"])}{", part " + p["part"] if p["part"] else ""}</small>{miss}</div></div>')
    o.append('</div><h2>Steps</h2><p>Pale bricks are already in place. In the plan on the right you look straight down, with the '
             'front of the figure at the bottom; grey squares are the layer below. Letters match the colour codes in the parts list.</p><div class="steps">')
    done = set()
    for k, st in enumerate(d["steps"], 1):
        done |= set(st["bricks"])
        cur = np.where(np.isin(ids, list(done)), ids, -1)
        z = st["layer"]
        under = [tuple(c) for c in np.argwhere(cur[:, :, z - 1] >= 0).tolist()] if z else []
        call = Counter((d["shapes"][d["bricks"][i][3]]["name"], d["bricks"][i][4]) for i in st["bricks"])
        o.append(f'<section class="step"><header><b>{k}</b><span>Layer {z + 1} of {d["size"][2]}</span></header>'
                 + (f'<p class="note">{st["note"]}</p>' if st["note"] else "") + '<div class="call">'
                 + "".join(f'<div>{_chip(s, d["colours"][c]["hex"], 7)}{m}× {label(s)} {html.escape(d["colours"][c]["code"])}</div>' for (s, c), m in sorted(call.items()))
                 + f'</div><div class="pics">{iso(cur, hexes, ratio, set(st["bricks"]))}{top_view(d, st, done, under)}</div></section>')
    o.append("</div></html>")
    return "".join(o)
