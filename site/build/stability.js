// Does it hold together, and does it stand? The same checks as brickfig/stability.py (LEGO_RULES.md sections 3, 4),
// for models that mix plates, bricks and flower parts. Sizes are in studs; one plate is 0.4 studs high.
const PLATE = 0.4, CLUTCH_N = 1.0, PUSH_N = 0.5, STUD_M = 0.008;
const grams = (p) => (p.role === "spray" ? (p.slot === undefined ? 0.35 : 0.1) : p.cells.length * (p.h === 3 ? 0.32 : 0.16));
const id3 = (x, y, z) => `${x},${y},${z}`;

/** Which pieces grip which. Flowers on a stem belong to the stem. */
export function graph(pieces) {
  const at = new Map(), edges = [], adj = pieces.map(() => new Set());
  pieces.forEach((p, i) => { if (p.slot === undefined) for (const [a, b] of p.cells) at.set(id3(p.x + a, p.y + b, p.z), i); });
  const link = (lo, hi, studs) => { edges.push({ lo, hi, studs }); adj[lo].add(hi); adj[hi].add(lo); };
  pieces.forEach((p, i) => {
    if (p.slot !== undefined) return link(pieces.findIndex((q) => q.x === p.x && q.y === p.y && q.role === "spray" && q.slot === undefined && /^(3741|24855)$/.test(q.part)), i, [[p.x, p.y]]);
    const on = new Map();
    for (const [a, b] of p.cells) {
      const j = at.get(id3(p.x + a, p.y + b, p.z + p.h));
      if (j !== undefined) on.set(j, [...(on.get(j) ?? []), [p.x + a, p.y + b]]);
    }
    for (const [j, studs] of on) link(i, j, studs);
  });
  return { edges, adj };
}

export function groups(pieces, adj, cut = () => false) {
  const seen = new Set(), out = [];
  pieces.forEach((_, s) => {
    if (seen.has(s)) return;
    const comp = [s];
    seen.add(s);
    for (let k = 0; k < comp.length; k++) for (const j of adj[comp[k]]) if (!seen.has(j) && !cut(comp[k], j)) { seen.add(j); comp.push(j); }
    out.push(comp);
  });
  return out.sort((a, b) => b.length - a.length);
}

function hull(points) {
  const p = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const half = (seq) => {
    const h = [];
    for (const q of seq) {
      while (h.length > 1 && (h.at(-1)[0] - h.at(-2)[0]) * (q[1] - h.at(-2)[1]) - (h.at(-1)[1] - h.at(-2)[1]) * (q[0] - h.at(-2)[0]) <= 0) h.pop();
      h.push(q);
    }
    return h.slice(0, -1);
  };
  return [...half(p), ...half(p.reverse())];
}
const margin = ([x, y], poly) => Math.min(...poly.map(([ax, ay], i) => {
  const [bx, by] = poly[(i + 1) % poly.length], dx = bx - ax, dy = by - ay;
  return (dx * (y - ay) - dy * (x - ax)) / Math.hypot(dx, dy);
}));
function centre(pieces) {
  let m = 0, x = 0, y = 0, z = 0;
  for (const p of pieces) {
    const g = grams(p), n = p.cells.length;
    for (const [a, b] of p.cells) { x += (p.x + a + 0.5) * g / n; y += (p.y + b + 0.5) * g / n; }
    z += (p.z + p.h / 2) * PLATE * g;
    m += g;
  }
  return { m, x: x / m, y: y / m, z: z / m };
}

export function report(pieces) {
  const { edges, adj } = graph(pieces), all = groups(pieces, adj), c = centre(pieces);
  const floor = pieces.filter((p) => p.z === 0).flatMap((p) => p.cells.flatMap(([a, b]) => [[0, 0], [1, 0], [0, 1], [1, 1]].map(([i, j]) => [p.x + a + i, p.y + b + j])));
  const edge = margin([c.x, c.y], hull(floor));
  // Cut the model at every height. What comes away must carry its own weight, and survive a light push.
  const delicate = new Map();
  let safety = Infinity;
  for (const z of new Set(edges.map((e) => pieces[e.hi].z))) {
    const crosses = (a, b) => Math.max(pieces[a].z, pieces[b].z) === z && pieces[a].z !== pieces[b].z;
    const parts = groups(pieces, adj, crosses);
    if (parts.length < 2) continue;
    const ground = (g) => g.filter((i) => pieces[i].z === 0).length;
    const main = parts.reduce((a, b) => (ground(b) > ground(a) ? b : a));
    for (const g of parts) {
      if (g === main) continue;
      const mine = new Set(g), studs = edges.filter((e) => pieces[e.hi].z === z && mine.has(e.lo) !== mine.has(e.hi)).flatMap((e) => e.studs);
      if (!studs.length) continue;
      const com = centre(g.map((i) => pieces[i])), weight = com.m / 1000 * 9.81, up = com.z > z * PLATE;
      const tall = Math.max(0.5, ...g.map((i) => Math.abs(pieces[i].z + (up ? pieces[i].h : 0) - z) * PLATE));
      let pry = Infinity;
      for (let k = 0; k < 8; k++) {
        const u = Math.cos(k * Math.PI / 4), v = Math.sin(k * Math.PI / 4), s = studs.map(([x, y]) => x * u + y * v), e = Math.max(...s) + 0.5;
        pry = Math.min(pry, s.reduce((a, q) => a + e - q, 0) * CLUTCH_N / tall);
      }
      const mx = studs.reduce((a, q) => a + q[0] + 0.5, 0) / studs.length, my = studs.reduce((a, q) => a + q[1] + 0.5, 0) / studs.length;
      const r = Math.hypot(com.x - mx, com.y - my);
      if (!up) safety = Math.min(safety, studs.length * CLUTCH_N / weight);
      if (r > 1e-6) {
        const u = (com.x - mx) / r, v = (com.y - my) / r, s = studs.map(([x, y]) => (x + 0.5) * u + (y + 0.5) * v), e = Math.max(...s) + 0.5;
        const over = com.x * u + com.y * v - e, hold = s.reduce((a, q) => a + e - q, 0) * CLUTCH_N * STUD_M;
        if (over > 0) safety = Math.min(safety, hold / (weight * over * STUD_M));
      }
      if (pry < PUSH_N && g.length > 1) for (const i of g) delicate.set(i, Math.min(delicate.get(i) ?? Infinity, pry));
    }
  }
  const xs = pieces.flatMap((p) => [p.x, p.x + p.w]), ys = pieces.flatMap((p) => [p.y, p.y + p.d]);
  const top = Math.max(...pieces.map((p) => (p.slot === undefined ? p.z + p.h : p.z + 4.5)));
  return {
    pieces: pieces.length, onePiece: all.length === 1, loose: pieces.length - all[0].length, stands: edge > 0,
    tipDegrees: Math.round(Math.atan2(edge, c.z) * 180 / Math.PI * 10) / 10, safety, delicate: [...delicate.keys()],
    grams: Math.round(c.m * 10) / 10,
    size: [(Math.max(...xs) - Math.min(...xs)) * 8, (Math.max(...ys) - Math.min(...ys)) * 8, top * 3.2 + 1.7],
  };
}
