// Fills a design with bricks you own.
//
// 1. Pick colours: for each role, the colours that suit it and that you have most of.
// 2. Fill the shape piece by piece, bottom to top, liking big pieces that bridge the joints below.
// 3. Improve: take a small patch apart, fill it again, keep it if the result is better (`cost`).
// Where nothing you own fits, it uses a piece you would have to get and marks it `missing`.
import { PARTS, COLOUR, COLOUR_LIST, wasMade, madeIn } from "./catalog.js";
import { LIKE } from "./designs.js";

/** Small repeatable random numbers, so the same bricks always give the same answer. */
export function random(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ------------------------------------------------------------ every way a part can sit on the grid
const ORIENT = [];
for (const p of PARTS.values()) {
  if (["stem", "head"].includes(p.kind)) continue;                // these go in `sprays`
  const add = (w, d, cells, turn) => ORIENT.push({ part: p, w, d, h: p.h, cells, turn, size: cells.length * p.h, plain: p.kind === "box" || p.kind === "corner" });
  const rect = (w, d) => Array.from({ length: w * d }, (_, i) => [i % w, Math.floor(i / w)]);
  if (p.kind === "corner") {
    const square = rect(2, 2);
    square.forEach((gap, turn) => add(2, 2, square.filter((c) => c !== gap), turn));
  } else {
    add(p.w, p.d, rect(p.w, p.d), 0);
    if (p.w !== p.d) add(p.d, p.w, rect(p.d, p.w), 1);
  }
}
const id3 = (x, y, z) => (x + 64) + 256 * ((y + 64) + 256 * z);
const allowed = (role, o) => (role.parts ? role.parts.includes(o.part.id) : o.plain);

/** Everything about the shape that does not depend on your bricks. */
function prepare(design, size) {
  const made = design.sizes[size]();
  const cells = Array.isArray(made) ? made : made.cells, sprays = made.sprays ?? [];
  const at = new Map(cells.map((c, i) => [id3(c.x, c.y, c.z), i]));
  if (at.size !== cells.length) throw new Error(`${design.id}: two roles share a cell`);
  const up = cells.map((c) => at.get(id3(c.x, c.y, c.z + 1)) ?? -1);
  const down = cells.map((c) => at.get(id3(c.x, c.y, c.z - 1)) ?? -1);
  const places = [], byCell = cells.map(() => []);
  for (const c of cells) for (const o of ORIENT) {
    if (!allowed(design.roles[c.r], o) && !o.cells.every(([a, b]) => a || b)) continue;
    const mine = [];
    let r = null, ok = true;
    for (const [a, b] of o.cells) {
      for (let k = 0; ok && k < o.h; k++) {
        const i = at.get(id3(c.x + a, c.y + b, c.z + k));
        if (i === undefined || (r !== null && cells[i].r !== r)) ok = false;
        else { r = cells[i].r; mine.push(i); }
      }
      if (!ok) break;
    }
    if (!ok || !allowed(design.roles[r], o)) continue;
    const p = { o, x: c.x, y: c.y, z: c.z, r, cells: mine, base: mine.filter((i) => cells[i].z === c.z), tops: mine.filter((i) => cells[i].z === c.z + o.h - 1) };
    for (const i of mine) byCell[i].push(places.length);
    places.push(p);
  }
  // Corner pieces can start at a cell outside the shape (their missing corner).
  for (const c of cells) for (const o of ORIENT) {
    if (o.part.kind !== "corner" || o.turn !== 0) continue;
    const x = c.x - 1, y = c.y, z = c.z;
    if (at.has(id3(x, y, z))) continue;                           // already tried above
    const mine = [];
    for (const [a, b] of o.cells) for (let k = 0; k < o.h; k++) mine.push(at.get(id3(x + a, y + b, z + k)));
    if (mine.includes(undefined) || mine.some((i) => cells[i].r !== c.r) || !allowed(design.roles[c.r], o)) continue;
    const p = { o, x, y, z, r: c.r, cells: mine, base: mine.filter((i) => cells[i].z === z), tops: mine.filter((i) => cells[i].z === z + o.h - 1) };
    for (const i of mine) byCell[i].push(places.length);
    places.push(p);
  }
  const need = {};
  for (const c of cells) need[c.r] = (need[c.r] ?? 0) + 1;
  return { design, size, cells, sprays, up, down, places, byCell, need, heads: design.heads, stems: design.stems };
}
const ready = new Map();
export function shapeOf(design, size, key = `${design.id}/${size}`) {
  if (!ready.has(key)) ready.set(key, prepare(design, size));
  return ready.get(key);
}

// ------------------------------------------------------------ colours
/** How many cells of a role each colour could fill, from the bricks you own. */
function capacity(shape, stock) {
  const out = {};
  for (const r in shape.need) {
    const role = shape.design.roles[r], parts = new Map();
    for (const p of shape.places) if (p.r === r) parts.set(p.o.part.id, p.o.size);
    const cap = (out[r] = new Map());
    for (const [k, n] of stock) {
      const cut = k.lastIndexOf("|"), size = parts.get(k.slice(0, cut)), c = +k.slice(cut + 1);
      if (!size || n <= 0 || !COLOUR.has(c)) continue;
      // The preferred part (real leaves) counts for more than its stand-ins.
      cap.set(c, (cap.get(c) ?? 0) + size * n * (role.prefer === k.slice(0, cut) ? 3 : 1));
    }
  }
  return out;
}
const suits = (role, c) => {
  const like = LIKE[role.like];
  if (!like.length) return COLOUR.get(c)?.clear ? 0.5 : 1;
  const i = like.indexOf(c);
  return i < 0 ? 0 : 1 - 0.35 * (i / like.length);
};
const fallback = (role, avoid) => (LIKE[role.like].length ? LIKE[role.like] : [4, 1, 15]).find((c) => c !== avoid);

/** Colour plans to try, best first: each is {role: [colours]}. */
function colourPlans(shape, stock, fixed = {}) {
  const cap = capacity(shape, stock), roles = Object.keys(shape.need);
  const def = (r) => shape.design.roles[r];
  const totals = new Map(), sizes = new Map(shape.places.map((p) => [p.o.part.id, p.o.size]));
  for (const [k, n] of stock) {
    const cut = k.lastIndexOf("|"), c = +k.slice(cut + 1);
    totals.set(c, (totals.get(c) ?? 0) + n * (sizes.get(k.slice(0, cut)) ?? 0));
  }
  const main = roles.filter((r) => !def(r).parts).sort((a, b) => shape.need[b] - shape.need[a])[0];
  const rank = (r, left, avoid) => [...cap[r]].filter(([c]) => c !== avoid).map(([c, n]) => {
    // What other roles take comes first out of the parts this role cannot use.
    const spare = (totals.get(c) ?? 0) - n, s = suits(def(r), c);
    const got = Math.min(1, (n - Math.max(0, (left.get(c) ?? 0) - spare)) / shape.need[r]);
    return { c, v: got * 2 + s * 1.6 + Math.min(n / shape.need[r], 4) * 0.05 - (s ? 0 : 1.5), s, got };
  }).sort((a, b) => b.v - a.v || a.c - b.c);
  const make = (pick, mixMain) => {
    const plan = {}, used = new Map();
    for (const r of [...roles].sort((a, b) => (a === main ? -1 : b === main ? 1 : shape.need[b] - shape.need[a]))) {
      const d = def(r), avoid = d.not ? plan[d.not]?.[0] : undefined, list = rank(r, used, avoid);
      if (fixed[r] != null) plan[r] = [fixed[r]];
      else if (d.mix || (mixMain && r === main)) {
        const nice = list.filter((e) => e.s > 0);
        plan[r] = (nice.length ? nice : list).map((e) => e.c);
      } else {
        const e = list[r === main ? pick : 0];
        // A colour that does not suit the role is only worth it if it finishes the job.
        plan[r] = e && (e.s > 0 || e.got >= 1) ? [e.c] : [(list.find((q) => q.s > 0) ?? { c: fallback(d, avoid) }).c];
      }
      if (!plan[r].length) plan[r] = [fallback(d, avoid)];
      if (plan[r].length === 1) used.set(plan[r][0], (used.get(plan[r][0]) ?? 0) + shape.need[r]);
    }
    return plan;
  };
  const n = fixed[main] != null ? 1 : Math.min(3, Math.max(1, cap[main]?.size ?? 1));
  const plans = Array.from({ length: n }, (_, i) => make(i, false));
  if (fixed[main] == null && (cap[main]?.size ?? 0) > 1) plans.push(make(0, true));
  return plans.map((p, i) => ({ colours: p, mixed: i === n }));
}

// ------------------------------------------------------------ filling
const COMMON = new Set(["3005", "3004", "3622", "3010", "3003", "3002", "3001", "3024", "3023", "3623", "3710", "3022", "3021", "3020",
  "2420", "2357", "6141", "3062b", "24866", "32607", "3795", "2456", "3031"]);

function fillShape(shape, stock, plan, rng, rounds) {
  const { cells, places, byCell, up, down } = shape, roles = shape.design.roles, N = cells.length;
  const left = new Map(stock), owner = new Int32Array(N).fill(-1), usedColour = new Map();
  const key = (p, c) => `${places[p].o.part.id}|${c}`;
  let pieces = new Map(), next = 0;
  // Pieces to choose from: ones you own in the right colour, plus common ones you could get.
  const options = places.map((p, i) => plan[p.r].filter((c) => left.get(key(i, c)) > 0));
  const buy = places.map((p) => {
    if (!COMMON.has(p.o.part.id) || roles[p.r].optional) return null;
    return plan[p.r].find((c) => wasMade(p.o.part.id, c)) ?? null;
  });
  const order = cells.map((_, i) => i).sort((a, b) => cells[a].z - cells[b].z || cells[a].y - cells[b].y || cells[a].x - cells[b].x);

  const put = (p, c, missing) => {
    const id = next++;
    pieces.set(id, { p, c, missing });
    for (const i of places[p].cells) owner[i] = id;
    if (!missing) left.set(key(p, c), left.get(key(p, c)) - 1);
    usedColour.set(c, (usedColour.get(c) ?? 0) + 1);
  };
  const take = (id) => {
    const { p, c, missing } = pieces.get(id);
    for (const i of places[p].cells) owner[i] = -1;
    if (!missing) left.set(key(p, c), left.get(key(p, c)) + 1);
    usedColour.set(c, usedColour.get(c) - 1);
    pieces.delete(id);
  };
  /** getMore: also consider pieces you would have to get, even where one of yours fits. */
  const fillIn = (todo, noise, getMore = false) => {
    for (const i of todo) {
      if (owner[i] !== -1) continue;
      let best = null, bestV = -Infinity;
      for (const p of byCell[i]) {
        const pl = places[p], role = roles[pl.r];
        if (!options[p].length && buy[p] == null) continue;
        let free = true;
        for (const q of pl.cells) if (owner[q] !== -1) { free = false; break; }
        if (!free) continue;
        const touch = new Set();
        for (const q of pl.base) if (down[q] >= 0 && owner[down[q]] >= 0) touch.add(owner[down[q]]);
        for (const q of pl.tops) if (up[q] >= 0 && owner[up[q]] >= 0) touch.add(owner[up[q]]);
        let v = Math.sqrt(pl.o.size) * 1.5 + 1.6 * Math.min(touch.size, 4) + rng() * noise;
        if (role.prefer === pl.o.part.id) v += 6;
        if (role.parts && pl.o.part.kind === "round") v += 1.5;      // round stalks look better than square ones
        let c = null, cv = -Infinity;
        for (const k of options[p]) if (left.get(key(p, k)) > 0) {
          const w = role.mix ? -1.2 * (usedColour.get(k) ?? 0) + rng() : plan[pl.r].length > 1 ? Math.min(3, left.get(key(p, k)) * 0.2) + rng() * 2 : 0;
          if (w > cv) { cv = w; c = k; }
        }
        const missing = c == null;
        if (missing) { if (buy[p] == null) continue; c = buy[p]; v -= getMore ? 2 : 60 - Math.min(pl.o.size, 12); }
        if (v > bestV) { bestV = v; best = [p, c, missing]; }
      }
      if (best) put(...best);
      else if (roles[cells[i].r].optional) owner[i] = -2;
      else {                                                       // colour never made in this part: take the closest that exists
        const p = byCell[i].find((q) => places[q].o.size === 1) ?? byCell[i].find((q) => places[q].cells.every((k) => owner[k] === -1));
        if (p === undefined) { owner[i] = -2; continue; }
        const want = plan[places[p].r][0], part = places[p].o.part.id;
        put(p, LIKE[roles[places[p].r].like].find((c) => wasMade(part, c)) ?? madeIn(part)[0] ?? want, true);
      }
    }
  };
  const cost = () => {
    const root = new Map(), links = new Map();
    for (const id of pieces.keys()) { root.set(id, id); links.set(id, new Set()); }
    const find = (a) => { while (root.get(a) !== a) { root.set(a, root.get(root.get(a))); a = root.get(a); } return a; };
    let groups = pieces.size, v = 0;
    const under = new Set();
    for (let i = 0; i < N; i++) {
      const a = owner[i], b = up[i] >= 0 ? owner[up[i]] : -1;
      if (a < 0 || b < 0 || a === b) continue;
      under.add(b);
      links.get(a).add(b); links.get(b).add(a);
      const ra = find(a), rb = find(b);
      if (ra !== rb) { root.set(ra, rb); groups--; }
    }
    const trouble = [], size = new Map();
    for (const id of pieces.keys()) { const r = find(id); size.set(r, (size.get(r) ?? 0) + 1); }
    const biggest = Math.max(0, ...size.values());
    for (const [id, { p, missing }] of pieces) {
      const pl = places[p];
      if (missing) { v += 100 - Math.min(pl.o.size, 24) * 0.5; trouble.push(id); }
      if (size.get(find(id)) < biggest) trouble.push(id);
      if (pl.z > 0 && !under.has(id)) { v += 5; trouble.push(id); }
      if (links.get(id).size < 2 && pl.o.plain && pl.z > 0) { v += 2; trouble.push(id); }
      const below = new Set(pl.base.map((i) => (down[i] >= 0 ? owner[down[i]] : -1)));
      if (below.size === 1) { const o = pieces.get([...below][0]); if (o && places[o.p].base.length === pl.base.length && pl.base.length > 1) v += 1.5; }
    }
    return { v: v + 250 * Math.max(0, groups - 1) + 0.6 * pieces.size, groups, trouble };
  };

  fillIn(order, 1);
  let now = cost(), calm = 0;
  for (let r = 0; r < rounds && calm < 120; r++) {
    const ids = [...pieces.keys()];
    if (ids.length < 2) break;
    const pool = now.trouble.length && rng() < 0.75 ? now.trouble : ids;
    const c0 = places[pieces.get(pool[Math.floor(rng() * pool.length)]).p], reach = 1 + Math.floor(rng() * 3);
    const near = ids.filter((id) => {
      const q = places[pieces.get(id).p];
      return q.x < c0.x + c0.o.w + reach && q.x + q.o.w > c0.x - reach && q.y < c0.y + c0.o.d + reach && q.y + q.o.d > c0.y - reach
        && q.z <= c0.z + c0.o.h + reach && q.z + q.o.h >= c0.z - reach;
    });
    const before = near.map((id) => ({ ...pieces.get(id) })), skipped = [];
    near.forEach(take);
    for (let i = 0; i < N; i++) if (owner[i] === -2) { owner[i] = -1; skipped.push(i); }
    const mark = next;
    fillIn(rng() < 0.5 ? order : [...order].sort((a, b) => cells[a].z - cells[b].z || cells[a].x - cells[b].x || cells[a].y - cells[b].y), 4, now.groups > 1 && rng() < 0.4);
    const then = cost();
    if (then.v <= now.v + 1e-9) { calm = then.v < now.v - 1e-9 ? 0 : calm + 1; now = then; continue; }
    calm++;
    for (const id of [...pieces.keys()]) if (id >= mark) take(id);
    for (let i = 0; i < N; i++) if (owner[i] === -2) owner[i] = -1;
    for (const b of before) put(b.p, b.c, b.missing);
    for (const i of skipped) owner[i] = -2;
    now = cost();
  }
  const out = [...pieces.values()].map(({ p, c, missing }) => {
    const { o, x, y, z, r } = places[p];
    return { part: o.part.id, colour: c, x, y, z, w: o.w, d: o.d, h: o.h, turn: o.turn, cells: o.cells, role: r, missing };
  });
  return { pieces: out, groups: now.groups, cost: now.v, left };
}

// ------------------------------------------------------------ flower stems
const HEADS = ["24866", "33291", "3742"];
/** Each spray is a stem holding three flowers. 3741 presses onto a stud; 24855 has a bar that needs a hollow stud. */
function plantSprays(shape, stock, rng) {
  const left = new Map(stock), out = [];
  const take = (part, colours, any = true) => {
    const found = [...left].filter(([k, n]) => n > 0 && k.startsWith(part + "|")).map(([k]) => +k.slice(part.length + 1));
    const c = colours.find((q) => found.includes(q)) ?? (any ? found[0] : undefined);
    if (c === undefined) return null;
    left.set(`${part}|${c}`, left.get(`${part}|${c}`) - 1);
    return { part, colour: c };
  };
  const petals = LIKE.petal, used = new Map();
  for (const at of shape.sprays) {
    const green = LIKE[shape.stems.like], pieces = [];
    let z = at.z, stem = take("3741", green);
    if (!stem) {
      stem = take("24855", green);
      const socket = stem && (take("85861", green) ?? take("3062b", green));
      if (stem && !socket) pieces.push({ part: "85861", colour: 15, z, missing: true });
      if (socket) pieces.push({ ...socket, z });
      if (stem) z += pieces[0].part === "3062b" ? 3 : 1;
      else { pieces.push({ part: "3062b", colour: 2, z, missing: true }); z += 3; stem = { part: "24855", colour: 2, missing: true }; }
    }
    // Three heads of one colour if possible, in the colour used least so far.
    const count = new Map();
    for (const [k, n] of left) for (const h of HEADS) if (n > 0 && k.startsWith(h + "|")) { const c = +k.slice(h.length + 1); count.set(c, (count.get(c) ?? 0) + n); }
    const rank = [...count].sort((a, b) => Math.min(b[1], 3) - Math.min(a[1], 3) || (used.get(a[0]) ?? 0) - (used.get(b[0]) ?? 0) || petals.indexOf(a[0]) - petals.indexOf(b[0])).map(([c]) => c);
    const heads = [0, 1, 2].map(() => {
      for (const h of HEADS) { const got = take(h, rank.slice(0, 1), false); if (got) return got; }
      for (const h of HEADS) { const got = take(h, rank); if (got) return got; }
      return { part: "24866", colour: rank[0] !== undefined && wasMade("24866", rank[0]) ? rank[0] : 29, missing: true };
    });
    if (rank.length) used.set(rank[0], (used.get(rank[0]) ?? 0) + 1);
    const place = (p) => ({ missing: false, x: at.x, y: at.y, w: 1, d: 1, h: PARTS.get(p.part).h, turn: 0, cells: [[0, 0]], role: "spray", ...p });
    pieces.push({ ...stem, z });
    out.push(...pieces.map(place), ...heads.map((h, i) => place({ ...h, z, slot: i })));
  }
  return { pieces: out, left };
}

// ------------------------------------------------------------ putting it together
/** Leaves reach over one corner of the stud grid: turn each one to where there is most room. */
function turnLeaves(pieces) {
  const taken = new Set();
  for (const p of pieces) for (const [a, b] of p.cells) for (let k = 0; k < p.h; k++) taken.add(id3(p.x + a, p.y + b, p.z + k));
  for (const p of pieces) {
    if (p.part !== "32607") continue;
    const room = [[1, -1], [-1, -1], [-1, 1], [1, 1]].map(([sx, sy]) => {
      let n = 0;
      for (const [a, b] of [[sx, 0], [0, sy], [sx, sy]]) if (taken.has(id3(p.x + a, p.y + b, p.z))) n++;
      return n;
    });
    p.turn = room.indexOf(Math.min(...room));
  }
}

const score = (r) => r.missing * 100 + (r.groups - 1) * 250 + (r.mixed ? 30 : 0) + r.swaps * (isReady(r) ? 8 : 250) + r.pieces.length * 0.1;

/** Best way to build a design from `stock` (Map "part|colour" -> count).
 *  options: colours {role: id} to insist on, effort (improvement rounds), seed.
 *  Returns {pieces, missing, mixed, groups, colours, left}. */
export function solve(design, size, stock, { colours = {}, effort = 150, seed = 1, key } = {}) {
  const shape = shapeOf(design, size, key), rng = random(seed);
  const sprayed = shape.sprays.length ? plantSprays(shape, stock, rng) : { pieces: [], left: stock };
  let best = null;
  const attempt = (plan, mixed) => {
    const f = fillShape(shape, sprayed.left, plan, rng, effort);
    const pieces = [...f.pieces, ...sprayed.pieces];
    const swaps = Object.keys(plan).filter((r) => plan[r].length === 1 && colours[r] == null && suits(design.roles[r], plan[r][0]) === 0).length;
    const r = { design: design.id, size, plan, pieces, missing: pieces.filter((p) => p.missing).length, groups: f.groups, mixed, swaps,
      colours: Object.fromEntries(Object.entries(plan).map(([k, c]) => [k, c[0]])), left: f.left };
    if (!best || score(r) < score(best)) best = r;
  };
  for (const { colours: plan, mixed } of colourPlans(shape, sprayed.left, colours)) {
    if (mixed && isReady(best)) break;
    attempt(plan, mixed);
  }
  // Still short: see whether another colour you own works for the part that falls short.
  const cap = capacity(shape, sprayed.left), stuck = [...new Set(best.pieces.filter((p) => p.missing).map((p) => p.role))];
  for (const r of stuck) {
    if (!cap[r] || colours[r] != null || design.roles[r].mix) continue;
    const taken = Object.entries(design.roles).filter(([k, d]) => d.not === r || design.roles[r].not === k).map(([k]) => best.plan[k]?.[0]);
    const other = [...cap[r]].filter(([c, n]) => n >= shape.need[r] && c !== best.plan[r][0] && !taken.includes(c))
      .sort((a, b) => suits(design.roles[r], b[0]) - suits(design.roles[r], a[0]) || b[1] - a[1]).slice(0, 3);
    for (const [c] of other) if (!isReady(best)) attempt({ ...best.plan, [r]: [c] }, best.mixed);
  }
  turnLeaves(best.pieces);
  return best;
}

export const isReady = (r) => r.missing === 0 && r.groups === 1;

/** Colours you own that could fill a role, for the colour menus. */
export function choices(design, size, stock, key) {
  const shape = shapeOf(design, size, key), cap = capacity(shape, stock);
  return Object.fromEntries(Object.keys(shape.need).map((r) => [r, [...cap[r]].sort((a, b) => b[1] - a[1]).map(([c, n]) => ({ colour: c, enough: n >= shape.need[r] }))]));
}

/** A stock with as much as anyone could want, used by the tests and by "what if I had everything". */
export function plenty(parts = [...PARTS.keys()], colours = COLOUR_LIST.map((c) => c.id), n = 999) {
  return new Map(parts.flatMap((p) => colours.filter((c) => wasMade(p, c)).map((c) => [`${p}|${c}`, n])));
}
