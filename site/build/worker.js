// Solving runs here so the page stays smooth. Messages: {id, type, ...} in, {id, ...} out.
import { DESIGNS, STYLES, letter } from "./designs.js";
import { GLYPHS, spell } from "./letters.js";
import { solve, isReady, choices } from "./solver.js";
import { report } from "./stability.js";
import { steps, partsList } from "./steps.js";

const finish = (r, extra = {}) => ({ ...extra, pieces: r.pieces, missing: r.missing, groups: r.groups, mixed: r.mixed, colours: r.colours, swaps: r.swaps,
  ready: isReady(r), steps: steps(r.pieces), parts: partsList(r.pieces), report: report(r.pieces) });

/** The largest size you can build in colours that suit it; then in any colours; otherwise the closest one. */
function best(design, stock, effort) {
  const rank = (r) => (isReady(r) ? (r.swaps || r.mixed ? 1 : 0) : 2 + r.missing);
  let pick = null;
  for (const size of Object.keys(design.sizes).reverse()) {
    const r = solve(design, size, stock, { effort });
    if (!pick || rank(r) < rank(pick)) pick = r;
    if (rank(r) === 0) break;
  }
  return pick;
}

export function word(text, style, stock, colour, effort = 150) {
  const chars = spell(text), same = typeof colour === "number" ? [colour] : [null];
  const run = (c) => {
    let left = stock, x = 0;
    const letters = [], pieces = [], order = chars.map((ch, i) => i);
    const done = new Array(chars.length);
    // Letters are built one after another from what is left over.
    for (const i of order) {
      const d = letter(chars[i], style), r = solve(d, "One size", left, { effort, seed: i + 1, key: `${style}/${chars[i]}`, colours: c == null ? {} : style === "bloom" || style === "flat" ? { X: c } : { X: c, "#": c } });
      done[i] = r;
      left = r.left;
    }
    done.forEach((r, i) => {
      const lo = Math.min(...r.pieces.map((p) => p.x)), hi = Math.max(...r.pieces.map((p) => p.x + p.w));
      const mine = r.pieces.map((p) => ({ ...p, x: p.x - lo + x, letter: i }));
      letters.push({ char: chars[i], missing: r.missing, groups: r.groups, ready: isReady(r), mixed: r.mixed, pieces: mine });
      pieces.push(...mine);
      x += hi - lo + 1;
    });
    return { letters, pieces, missing: done.reduce((a, r) => a + r.missing, 0), colour: c };
  };
  let out;
  if (colour === "same") {
    const have = new Map();
    for (const [k, n] of stock) { const c = +k.split("|")[1]; have.set(c, (have.get(c) ?? 0) + n); }
    for (const c of [...have].sort((a, b) => b[1] - a[1]).slice(0, 8).map(([c]) => c)) {
      const r = run(c);
      if (!out || r.missing < out.missing) out = r;
      if (!r.missing) break;
    }
  }
  out ??= run(same[0]);
  // Steps and checks letter by letter, then joined into one booklet.
  let start = 0;
  const all = [], reports = [];
  for (const l of out.letters) {
    for (const s of steps(l.pieces)) all.push({ ...s, letter: l.char, pieces: s.pieces.map((i) => i + start) });
    reports.push(report(l.pieces));
    start += l.pieces.length;
    delete l.pieces;
  }
  const whole = reports.length ? {
    ...reports[0], pieces: out.pieces.length, onePiece: reports.every((r) => r.onePiece), loose: reports.reduce((a, r) => a + r.loose, 0),
    stands: reports.every((r) => r.stands), tipDegrees: Math.min(...reports.map((r) => r.tipDegrees)), safety: Math.min(...reports.map((r) => r.safety)),
    grams: Math.round(reports.reduce((a, r) => a + r.grams, 0)), delicate: reports.flatMap((r) => r.delicate),
    size: [Math.max(...out.pieces.map((p) => p.x + p.w)) * 8, Math.max(...reports.map((r) => r.size[1])), Math.max(...reports.map((r) => r.size[2]))],
  } : null;
  return { ...out, mixed: out.letters.some((l) => l.mixed), swaps: 0, ready: out.letters.length > 0 && out.letters.every((l) => l.ready), steps: all, parts: partsList(out.pieces), report: whole };
}

const JOBS = {
  idea: ({ design, stock }) => { const d = DESIGNS.find((q) => q.id === design); return finish(best(d, stock, 50)); },
  build: ({ design, size, stock, colours }) => {
    const d = DESIGNS.find((q) => q.id === design), s = size ?? best(d, stock, 50).size;
    return finish(solve(d, s, stock, { colours, effort: 250 }), { size: s, choices: choices(d, s, stock) });
  },
  word: ({ text, style, stock, colour }) => word(text, style, stock, colour),
  alphabet: ({ style, stock }) => Object.fromEntries(Object.keys(GLYPHS).map((g) => [g, solve(letter(g, style), "One size", stock, { effort: 40, key: `${style}/${g}` }).missing])),
};

// Newer requests of the same kind replace older ones that have not started.
const queue = new Map();
let busy = false;
function next() {
  const [k, job] = queue.entries().next().value ?? [];
  if (!job) { busy = false; return; }
  busy = true;
  queue.delete(k);
  let out;
  try { out = { id: job.id, result: JOBS[job.type](job) }; } catch (e) { console.error(e); out = { id: job.id, error: String(e.message ?? e) }; }
  postMessage(out);
  setTimeout(next);
}
if (typeof WorkerGlobalScope !== "undefined") onmessage = ({ data }) => {
  const k = data.type === "idea" ? `idea/${data.design}` : data.type;
  const old = queue.get(k);
  if (old) { queue.delete(k); postMessage({ id: old.id, stale: true }); }
  if (data.type === "idea" || data.type === "alphabet") queue.set(k, data);
  else { const rest = [...queue]; queue.clear(); queue.set(k, data); rest.forEach(([a, b]) => queue.set(a, b)); }       // what you are looking at goes first
  if (!busy) { busy = true; setTimeout(next); }
};
