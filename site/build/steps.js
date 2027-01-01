// Build order: bottom to top, a few pieces at a time. Every piece grips something already placed.
import { graph } from "./stability.js";

export function steps(pieces, perStep = 8) {
  const { adj } = graph(pieces), placed = new Set(), out = [];
  const emit = (ids, note = "") => {
    ids.sort((a, b) => pieces[a].y - pieces[b].y || pieces[a].x - pieces[b].x);
    for (let i = 0; i < ids.length; i += perStep) out.push({ pieces: ids.slice(i, i + perStep), note });
  };
  const index = pieces.map((_, i) => i), stems = index.filter((i) => pieces[i].slot !== undefined);
  let waiting = new Set();
  for (const z of [...new Set(pieces.map((p) => p.z))].sort((a, b) => a - b)) {
    const here = index.filter((i) => pieces[i].z === z && pieces[i].slot === undefined);
    const now = here.filter((i) => z === 0 || [...adj[i]].some((j) => placed.has(j) && pieces[j].z < z));
    for (const i of here) if (!now.includes(i)) waiting.add(i);
    for (const i of now) placed.add(i);
    if (now.length) emit(now);
    // Pieces with nothing below them can clip on once what they hang from is there.
    let edge = now, late = [];
    while (edge.length) {
      edge = [...new Set(edge.flatMap((i) => [...adj[i]]))].filter((i) => waiting.has(i));
      for (const i of edge) { waiting.delete(i); placed.add(i); late.push(i); }
    }
    if (late.length) emit(late, "These have nothing below them. Press them on from underneath.");
  }
  if (stems.length) emit(stems, "Push a flower onto each tip of the stems.");
  if (waiting.size) emit([...waiting], "These have nothing to grip. Leave them out or use a drop of glue.");
  return out;
}

/** Pieces grouped by part and colour: [{part, colour, count, missing}]. */
export function partsList(pieces) {
  const out = new Map();
  for (const p of pieces) {
    const k = `${p.part}|${p.colour}`, e = out.get(k) ?? { part: p.part, colour: p.colour, count: 0, missing: 0 };
    e.count++;
    if (p.missing) e.missing++;
    out.set(k, e);
  }
  return [...out.values()].sort((a, b) => a.colour - b.colour || a.part.localeCompare(b.part));
}
