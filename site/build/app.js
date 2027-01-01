import { PARTS, COLOUR, COLOUR_LIST, wasMade, colourId } from "./catalog.js";
import { readBricks, writeBricks, merge, total, entries } from "./bricks.js";
import { DESIGNS, STYLES } from "./designs.js";
import { spell } from "./letters.js";
import { Scene, picture } from "./scene.js";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const many = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const colourName = (c) => COLOUR.get(c)?.name ?? `Colour ${c}`;

// ---------------------------------------------------------------- the brick list, shared with the figurine builder
const KEY = "brickfig.stock";
let sample = new Map(), mine = new Map(), undo = null;
let unread = [];                     // rows in the shared list this page cannot read, kept for the other tool
const keep = {
  read() { try { return localStorage.getItem(KEY); } catch { return null; } },
  write(text) { try { text ? localStorage.setItem(KEY, text) : localStorage.removeItem(KEY); return true; } catch { return false; } },
};
try { const t = keep.read(); if (t) ({ stock: mine, unread } = readBricks(t)); } catch (e) { console.error(e); }
const stock = () => (mine.size ? mine : sample);
function setMine(next) {
  mine = new Map([...next].filter(([, n]) => n > 0));
  if (!keep.write(mine.size || unread.length ? writeBricks(mine, unread) : "")) say("This browser is not letting the page store your list. Save a copy before you leave.");
  stale = true;
}
addEventListener("storage", (e) => {
  if (e.key !== KEY && e.key !== null) return;
  try { ({ stock: mine, unread } = e.newValue ? readBricks(e.newValue) : { stock: new Map(), unread: [] }); } catch { return; }
  stale = true;
  route();
});

// ---------------------------------------------------------------- background solver
const worker = new Worker("worker.js", { type: "module" }), jobs = new Map();
let jobId = 0;
worker.onmessage = ({ data }) => { const j = jobs.get(data.id); jobs.delete(data.id); if (data.stale) return; data.error ? j?.no(new Error(data.error)) : j?.ok(data.result); };
worker.onerror = (e) => { console.error(e); $("wordStatus").textContent = "The builder could not start. Reload the page and try again."; };
const ask = (type, data) => new Promise((ok, no) => { const id = ++jobId; jobs.set(id, { ok, no }); worker.postMessage({ id, type, stock: stock(), ...data }); });
const oops = (e) => console.error(e);

// ---------------------------------------------------------------- pictures
let scene = null;
const canvas = el("canvas");
canvas.setAttribute("aria-label", "3D view. Drag to turn it.");
canvas.setAttribute("role", "img");
try { scene = new Scene(canvas); } catch (e) { console.error(e); }
const no3d = () => el("p", { className: "notice", textContent: "This browser cannot show 3D graphics. The steps and parts still work." });
function stageIn(box) { if (!scene) return box.replaceChildren(no3d()); if (canvas.parentNode !== box) box.replaceChildren(canvas); }
const draw = (c, ...args) => { if (scene) try { picture(c, ...args); } catch (e) { console.error(e); } return c; };
const loose = (part, colour) => {
  const p = PARTS.get(part), cells = p.kind === "corner" ? [[0, 0], [1, 0], [0, 1]] : Array.from({ length: p.w * p.d }, (_, i) => [i % p.w, Math.floor(i / p.w)]);
  return [{ part, colour, x: 0, y: 0, z: 0, w: p.w, d: p.d, h: p.h, turn: 0, cells, role: p.kind === "stem" ? "spray" : "" }];
};
const icon = (part, colour, w = 104, h = 88) => draw(el("canvas", { width: w, height: h }), loose(part, colour));

// ---------------------------------------------------------------- ideas
let stale = true, style = "stand";
const settled = (r) => (r.ready ? { text: r.mixed ? "Ready, in mixed colours" : r.swaps ? "Ready, with other colours" : "Ready to build", ok: true }
  : r.missing ? { text: `${many(r.missing, "piece")} short`, ok: false } : { text: "Would not hold together", ok: false });

for (const [k, s] of Object.entries(STYLES)) {
  if (!$("styles").children[1]) $("styles").append(el("div"));
  const input = el("input", { type: "radio", name: "style", value: k, checked: k === style, onchange: () => { style = k; wordNow(); alphabet(); } });
  $("styles").children[1].append(el("label", {}, input, el("span", {}, s.name, el("small", { textContent: s.about }))));
}
for (const d of DESIGNS) {
  const c = el("canvas", { width: 480, height: 400 }), status = el("span", { textContent: "Checking your bricks…" });
  const card = el("a", { className: "card", href: `#build/${d.id}` }, c, el("div", {}, el("b", { textContent: d.name }), status));
  Object.assign(d, { card, canvas: c, status });
  $(`g-${d.group}`).append(card);
}

const wordColour = () => { const v = $("wordColour").value; return v === "" ? null : v === "same" ? "same" : +v; };
function colourMenu() {
  const was = $("wordColour").value, have = new Map();
  for (const { part, colour, count } of entries(stock())) if (["box", "corner"].includes(PARTS.get(part)?.kind)) have.set(colour, (have.get(colour) ?? 0) + count);
  $("wordColour").replaceChildren(new Option("Best colour for each letter", ""), new Option("One colour for all", "same"),
    ...[...have].sort((a, b) => b[1] - a[1]).map(([c]) => new Option(colourName(c), c)));
  $("wordColour").value = [...$("wordColour").options].some((o) => o.value === was) ? was : "";
}
const wordLink = () => `#word/${style}/${wordColour() ?? "each"}/${encodeURIComponent(spell($("text").value).join(""))}`;
function wordNow() {
  const text = $("text").value, s = $("wordStatus");
  $("wordOpen").href = wordLink();
  $("wordOpen").hidden = !spell(text).length;
  if (!spell(text).length) { s.className = "status"; s.textContent = "Type a letter to start."; return; }
  ask("word", { text, style, colour: wordColour() }).then((r) => {
    if ($("ideas").hidden) return;
    scene?.load(r.pieces);
    const short = r.letters.filter((l) => !l.ready);
    s.className = "status " + (r.ready ? "yes" : "no");
    s.textContent = r.ready ? `You can build this with ${many(r.pieces.length, "piece")}${r.mixed ? ", mixing some colours" : ""}.`
      : `${many(r.missing, "piece")} short, for ${short.map((l) => l.char).join(", ")}.`;
  }).catch(oops);
}
$("text").oninput = $("wordColour").onchange = wordNow;

function alphabet() {
  ask("alphabet", { style }).then((r) => {
    const all = Object.entries(r).sort(([a], [b]) => (a < "A") - (b < "A") || a.localeCompare(b)), ok = all.filter(([, n]) => !n).length;
    $("alphabetText").textContent = ok === all.length ? "You have enough for any single letter or number. Tap one to add it."
      : `You have enough for ${ok} of these ${all.length}. Faded ones are short of pieces. Tap one to add it.`;
    $("alphabet").replaceChildren(...all.map(([ch, n]) => {
      const b = el("button", { textContent: ch, className: n ? "short" : "", title: n ? `${many(n, "piece")} short` : "Ready to build",
        onclick: () => { if ($("text").value.length < $("text").maxLength) { $("text").value += ch; wordNow(); } } });
      b.setAttribute("aria-label", `Add ${ch}${n ? `, ${many(n, "piece")} short` : ""}`);
      return b;
    }));
  }).catch(oops);
}

function ideas() {
  stageIn($("wordShow"));
  $("sampleNote").hidden = mine.size > 0;
  if (stale) colourMenu();
  wordNow();
  if (!stale) return;
  stale = false;
  alphabet();
  const done = { flowers: [], things: [] };
  for (const d of DESIGNS) ask("idea", { design: d.id }).then((r) => {
    const s = settled(r);
    d.status.textContent = s.text;
    d.status.className = s.ok ? "yes" : "no";
    d.card.classList.toggle("short", !s.ok);
    draw(d.canvas, r.pieces);
    // Ready ones first, then the nearest misses. Wait for the whole group so cards do not jump about.
    done[d.group].push([r.ready ? 0 : r.missing + 1, DESIGNS.indexOf(d), d.card]);
    if (done[d.group].length === DESIGNS.filter((q) => q.group === d.group).length)
      $(`g-${d.group}`).append(...done[d.group].sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((e) => e[2]));
  }).catch(oops);
}

// ---------------------------------------------------------------- one build
let model = null, step = 0, timer = null, whole = true;
const placedAt = (k) => new Set(model.steps.slice(0, k + 1).flatMap((s) => s.pieces));

function open(r, name, about) {
  const first = !model;
  model = { ...r, name };
  $("name").textContent = name;
  const cm = r.report.size.map((v) => (v / 10).toFixed(1));
  $("facts").textContent = `${many(r.pieces.length, "piece")}, ${cm[0]} × ${cm[1]} cm, ${cm[2]} cm tall`;
  const s = settled(r), need = r.parts.filter((p) => p.missing), text = el("p");
  if (!r.ready && r.missing) text.textContent = `Still needed: ${need.map((p) => `${p.missing} × ${PARTS.get(p.part).name} in ${colourName(p.colour)}`).join(", ")}.`;
  else if (!r.ready) text.textContent = "With these bricks some pieces would have nothing to grip. Try another colour or size.";
  else text.textContent = about ?? "";
  $("verdict").replaceChildren(el("b", { className: s.ok ? "yes" : "no", textContent: s.text }), text);
  $("step").max = r.steps.length;
  $("saveMissing").hidden = !r.missing;
  scene?.load(r.pieces);
  showParts();
  showChecks();
  go(r.steps.length - 1, { done: true });
  if (first) scrollTo(0, 0);
}

function go(k, { done = false, animate = false } = {}) {
  step = Math.max(0, Math.min(model.steps.length - 1, k));
  whole = done;
  const st = model.steps[step];
  scene?.show(placedAt(step), whole ? null : new Set(st.pieces), model.pieces, animate);
  $("step").value = step + 1;
  $("stepLabel").textContent = whole ? `Finished, ${many(model.steps.length, "step")}` : `Step ${step + 1} of ${model.steps.length}`;
  $("prev").disabled = step === 0;
  $("next").disabled = step === model.steps.length - 1;
  $("stepPanel").hidden = whole;
  if (whole) return;
  $("stepTitle").textContent = `Step ${step + 1}${st.letter ? `, letter ${st.letter}` : ""}`;
  $("stepNote").textContent = st.note;
  $("stepParts").replaceChildren(...tally(st).map((p) => el("div", { className: "chip" }, icon(p.part, p.colour), el("span", {}, `${p.count} × ${PARTS.get(p.part).name}`, el("small", { textContent: colourName(p.colour) })))));
  $("plan").replaceChildren(plan(step), el("figcaption", { textContent: "Seen from above, with the front at the bottom. New pieces have a dark outline." }));
}
function tally(st) {
  const out = new Map();
  for (const i of st.pieces) { const p = model.pieces[i], k = `${p.part}|${p.colour}`; out.set(k, { part: p.part, colour: p.colour, count: (out.get(k)?.count ?? 0) + 1 }); }
  return [...out.values()];
}

// The step from above: everything already there in grey, new pieces in colour.
const NS = "http://www.w3.org/2000/svg";
const svg = (tag, attrs, ...kids) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); e.append(...kids); return e; };
function plan(k) {
  const st = model.steps[k], same = (p) => st.letter === undefined || model.pieces[st.pieces[0]].letter === p.letter;
  const all = model.pieces.filter((p) => same(p) && p.slot === undefined), u = 20;
  const x0 = Math.min(...all.map((p) => p.x)), x1 = Math.max(...all.map((p) => p.x + p.w)), y0 = Math.min(...all.map((p) => p.y)), y1 = Math.max(...all.map((p) => p.y + p.d));
  const at = (x, y) => `${(x - x0) * u} ${(y1 - y) * u}`, fresh = new Set(st.pieces), out = svg("svg", { viewBox: `-14 -14 ${(x1 - x0) * u + 28} ${(y1 - y0) * u + 28}`, role: "img", "aria-label": "Where the new pieces go, seen from above" });
  const outline = (p) => {
    const s = new Set(p.cells.map(String));
    let d = "";
    for (const [a, b] of p.cells) for (const [dx, dy, e, f] of [[-1, 0, [0, 0], [0, 1]], [1, 0, [1, 0], [1, 1]], [0, -1, [0, 0], [1, 0]], [0, 1, [0, 1], [1, 1]]])
      if (!s.has(`${a + dx},${b + dy}`)) d += `M${at(p.x + a + e[0], p.y + b + e[1])}L${at(p.x + a + f[0], p.y + b + f[1])}`;
    return d;
  };
  const order = [...placedAt(k)].filter((i) => same(model.pieces[i])).sort((a, b) => fresh.has(a) - fresh.has(b) || model.pieces[a].z - model.pieces[b].z);
  for (const i of order) {
    const p = model.pieces[i], isNew = fresh.has(i), hex = COLOUR.get(p.colour)?.hex ?? "#999";
    if (p.slot !== undefined) {
      if (isNew) { const [dx, dy] = [[0, -0.72], [-0.68, 0.39], [0.74, 0.43]][p.slot]; out.append(svg("circle", { cx: (p.x - x0 + 0.5 + dx) * u, cy: (y1 - p.y - 0.5 - dy) * u, r: 8, fill: hex, stroke: "#111", "stroke-width": 1.5 })); }
      continue;
    }
    if (PARTS.get(p.part).kind === "box" || PARTS.get(p.part).kind === "corner") {
      out.append(svg("path", { d: p.cells.map(([a, b]) => `M${at(p.x + a, p.y + b)}h${u}v${-u}h${-u}z`).join(""), fill: isNew ? hex : "#d4d7dc" }),
        svg("path", { d: outline(p), fill: "none", stroke: isNew ? "#111" : "#a4a8af", "stroke-width": isNew ? 2 : 0.7, "stroke-linecap": "round" }));
    } else out.append(svg("circle", { cx: (p.x - x0 + 0.5) * u, cy: (y1 - p.y - 0.5) * u, r: 9, fill: isNew ? hex : "#d4d7dc", stroke: isNew ? "#111" : "#a4a8af", "stroke-width": isNew ? 2 : 0.7 }));
  }
  return out;
}

function showParts() {
  $("partsTitle").textContent = many(model.pieces.length, "piece");
  $("parts").replaceChildren(...model.parts.map((p) => el("div", { className: "row" }, icon(p.part, p.colour),
    el("div", {}, PARTS.get(p.part).name, el("small", { textContent: `${colourName(p.colour)}, no. ${p.part}` })),
    p.missing ? el("span", { className: "no", textContent: `need ${p.missing}` }) : "", el("strong", { textContent: p.count }))));
}
function showChecks() {
  const r = model.report, rows = [
    ["In one piece", r.onePiece ? "Yes" : `${r.loose} loose`, r.onePiece, model.letters?.length > 1 ? "Each letter is joined up through its studs." : "Every piece is joined to the rest through its studs."],
    ["Stands up", r.stands ? "Yes" : "No", r.stands, `Tips over when leaned more than ${Math.max(0, r.tipDegrees)}°.`],
  ];
  if (r.delicate.length) rows.push(["Handle with care", many(r.delicate.length, "piece"), null, "A light push could knock off thin or narrow parts, such as stalks and ears. Press them on firmly."]);
  rows.push(["Weight", `about ${Math.max(1, Math.round(r.grams))} g`, null, "Worked out from typical brick weight and grip, so treat these checks as a guide."]);
  $("checks").replaceChildren(...rows.map(([t, v, ok, d]) => el("div", {}, el("dt", { textContent: t }), el("dd", { className: "v" + (ok == null ? "" : ok ? " yes" : " no"), textContent: v }), el("dd", { className: "d", textContent: d }))));
}

function makeIdea(d, size, colours) {
  const mineNow = location.hash;
  ask("build", { design: d.id, size, colours }).then((r) => {
    if (location.hash !== mineNow) return;
    open(r, d.name, d.about);
    const sizes = Object.keys(d.sizes), kids = [];
    if (sizes.length > 1) kids.push(el("fieldset", {}, el("legend", { textContent: "Size" }), el("div", { className: "seg" }, ...sizes.map((s) =>
      el("label", {}, el("input", { type: "radio", name: "size", checked: s === r.size, onchange: () => makeIdea(d, s, {}) }), el("span", { textContent: s }))))));
    const pickers = Object.entries(r.choices).filter(([k]) => !d.roles[k].optional && !d.roles[k].parts).map(([k, list]) => {
      const sel = el("select", { onchange: () => makeIdea(d, r.size, { ...colours, [k]: sel.value === "" ? undefined : +sel.value }) },
        new Option(colours[k] == null ? (r.mixed ? "Mixed (automatic)" : `${colourName(r.colours[k])} (automatic)`) : "Automatic", ""),
        ...list.map((c) => new Option(colourName(c.colour) + (c.enough ? "" : " (not enough)"), c.colour)));
      if (colours[k] != null) sel.value = colours[k];
      return el("label", { className: "field" }, d.roles[k].label, sel);
    });
    if (pickers.length) kids.push(el("div", { className: "pickers" }, ...pickers));
    $("make").replaceChildren(...kids);
  }).catch(oops);
}

function stop() { clearInterval(timer); timer = null; $("play").textContent = "Play"; }
$("prev").onclick = () => { stop(); go(whole ? step : step - 1); };
$("next").onclick = () => { stop(); go(step + 1, { animate: true }); };
$("step").oninput = (e) => { stop(); go(+e.target.value - 1); };
$("play").onclick = () => {
  if (timer) return stop();
  $("play").textContent = "Pause";
  go(step >= model.steps.length - 1 ? 0 : step + 1, { animate: true });
  timer = setInterval(() => { if (step >= model.steps.length - 1) { stop(); go(step, { done: true }); } else go(step + 1, { animate: true }); }, 1100);
};
addEventListener("keydown", (e) => {
  if ($("build").hidden || !model || e.target.closest("input,select,textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === "ArrowRight" && !$("next").disabled) $("next").click();
  if (e.key === "ArrowLeft" && !$("prev").disabled) $("prev").click();
});

// ---------------------------------------------------------------- saving and printing
function save(name, text) {
  const a = el("a", { href: URL.createObjectURL(new Blob([text], { type: "text/csv" })), download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
const slug = () => model.name.toLowerCase().replace(/♥/g, "heart").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "build";
const asStock = (field) => new Map(model.parts.filter((p) => p[field]).map((p) => [`${p.part}|${p.colour}`, p[field]]));
$("saveParts").onclick = () => save(`${slug()}-parts.csv`, writeBricks(asStock("count")));
$("saveMissing").onclick = () => save(`${slug()}-to-buy.csv`, writeBricks(asStock("missing")));
function printout() {
  if (!model || $("build").hidden) return $("printout").replaceChildren();
  const list = (ps) => ps.map((p) => `${p.count} × ${PARTS.get(p.part).name}, ${colourName(p.colour)}`);
  const only = (st) => (st.letter === undefined ? model.pieces.map((_, i) => i) : model.pieces.flatMap((p, i) => (p.letter === model.pieces[st.pieces[0]].letter ? [i] : [])));
  $("printout").replaceChildren(
    el("div", { className: "top" }, draw(el("canvas", { width: 840, height: 630 }), model.pieces), el("div", {}, el("h1", { textContent: model.name }), el("p", { textContent: $("facts").textContent }))),
    el("h2", { textContent: "Parts" }), el("ul", { className: "plist" }, ...list(model.parts).map((t) => el("li", { textContent: t }))),
    el("h2", { textContent: "Steps" }), el("div", { className: "psteps" }, ...model.steps.map((st, k) => {
      const ids = only(st), placed = placedAt(k), pieces = ids.map((i) => model.pieces[i]);
      const c = draw(el("canvas", { width: 600, height: 480 }), pieces, { placed: new Set(ids.flatMap((i, j) => (placed.has(i) ? [j] : []))), fresh: new Set(ids.flatMap((i, j) => (st.pieces.includes(i) ? [j] : []))) });
      return el("div", { className: "pstep" }, el("b", { textContent: `${k + 1}` }), st.letter ? ` Letter ${st.letter}` : "", el("div", { className: "pics" }, c, plan(k)), el("div", { textContent: list(tally(st)).join("; ") }), st.note ? el("i", { textContent: st.note }) : "");
    })));
}
addEventListener("beforeprint", printout);
$("print").onclick = () => print();

// ---------------------------------------------------------------- my bricks
let colour = 4, every = false;
function say(text, action) {
  $("message").hidden = !text;
  $("message").replaceChildren(text ?? "");
  if (action) $("message").append(" ", el("button", { className: "link", textContent: "Undo", onclick: () => { unread = undo.unread; setMine(undo.stock); undo = null; say(""); bricks(); } }));
}
function countText() {
  const n = total(mine), extra = entries(mine).filter((e) => !PARTS.has(e.part)).reduce((a, e) => a + e.count, 0);
  $("bricksCount").textContent = n ? `${many(n, "piece")} in ${many(new Set(entries(mine).map((e) => e.colour)).size, "colour")}${extra ? `. ${extra} of them are parts the ideas do not use yet.` : ""}`
    : "Nothing here yet, so the ideas use a sample set.";
  $("clear").hidden = $("export").hidden = !n;
}
function swatches() {
  const have = new Map();
  for (const e of entries(mine)) have.set(e.colour, (have.get(e.colour) ?? 0) + e.count);
  const shown = COLOUR_LIST.filter((c, i) => every || (i < 46 && !c.clear) || have.has(c.id) || c.id === colour);
  $("swatches").replaceChildren(...shown.map((c) => {
    const b = el("button", { className: "swatch", title: c.name, onclick: () => { colour = c.id; swatches(); counts(); $("swatches").querySelector("[aria-checked=true]").focus(); } });
    b.style.background = c.hex;
    b.setAttribute("role", "radio");
    b.setAttribute("aria-checked", c.id === colour);
    b.setAttribute("aria-label", c.name + (have.has(c.id) ? `, ${have.get(c.id)} pieces` : ""));
    b.tabIndex = c.id === colour ? 0 : -1;
    if (have.has(c.id)) b.append(el("em", { textContent: have.get(c.id) }));
    return b;
  }));
  $("moreColours").textContent = every ? "Show fewer colours" : "Show all colours, including see-through ones";
}
$("swatches").onkeydown = (e) => {
  const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
  if (!d) return;
  e.preventDefault();
  const all = [...$("swatches").children], i = all.findIndex((b) => b.getAttribute("aria-checked") === "true");
  all[(i + d + all.length) % all.length].click();
};
$("moreColours").onclick = () => { every = !every; swatches(); };
function counts() {
  $("partsIn").textContent = `${colourName(colour)} pieces`;
  const ids = [...PARTS.keys()].filter((p) => wasMade(p, colour) || mine.has(`${p}|${colour}`));
  const first = [...ids.filter((p) => PARTS.get(p).w <= 8 && PARTS.get(p).d <= 2), ...ids.filter((p) => PARTS.get(p).d > 2)];
  $("counts").replaceChildren(...first.map((part) => {
    const k = `${part}|${colour}`, p = PARTS.get(part), n = mine.get(k) ?? 0, here = colour;
    const input = el("input", { type: "number", min: 0, max: 9999, inputMode: "numeric", value: n });
    input.setAttribute("aria-label", `${p.name}, how many`);
    const box = el("div", { className: "count" + (n ? " have" : "") });
    const set = (v) => {
      v = Math.max(0, Math.min(9999, Math.floor(+v) || 0));
      setMine(new Map(mine).set(`${part}|${here}`, v));
      input.value = v;
      box.classList.toggle("have", v > 0);
      countText();
      swatches();
    };
    input.onchange = () => set(input.value);
    input.onfocus = () => input.select();
    const less = el("button", { textContent: "−", onclick: () => set(+input.value - 1) }), more = el("button", { textContent: "+", onclick: () => set(+input.value + 1) });
    less.setAttribute("aria-label", `One fewer ${p.name}`);
    more.setAttribute("aria-label", `One more ${p.name}`);
    box.append(icon(part, colour, 264, 176), el("p", { textContent: p.name }), el("div", {}, less, input, more));
    return box;
  }));
  if (!first.length) $("counts").replaceChildren(el("p", { textContent: "None of the parts these ideas use were made in this colour." }));
}
function addList(text) {
  try {
    const { stock: more, problems } = readBricks(text);
    if (!more.size) return say(problems[0] ?? "That list has no bricks in it.");
    undo = { stock: mine, unread };
    setMine(merge(mine, more));
    const unknown = entries(more).filter((e) => !PARTS.has(e.part)).reduce((a, e) => a + e.count, 0);
    bricks();
    say(`Added ${many(total(more), "piece")}.${unknown ? ` ${unknown} are parts the ideas do not use yet; they stay on your list.` : ""}${problems.length ? ` Skipped ${many(problems.length, "line")}. ${problems.slice(0, 3).join(" ")}` : ""}`, true);
    return true;
  } catch (e) { say(e.message); }
}
$("file").onchange = async (e) => { const f = e.target.files[0]; if (f) addList(await f.text()); e.target.value = ""; };
$("pasteAdd").onclick = () => { if (addList($("paste").value)) $("paste").value = ""; scrollTo({ top: 0, behavior: "smooth" }); };
$("export").onclick = () => save("my-bricks.csv", writeBricks(mine, unread));
$("clear").onclick = () => { undo = { stock: mine, unread }; unread = []; setMine(new Map()); bricks(); say("Your list is empty now.", true); };
function bricks() { countText(); swatches(); counts(); }

// ---------------------------------------------------------------- pages
function route() {
  const [page, a, b, c] = location.hash.slice(1).split("/"), idea = DESIGNS.find((d) => d.id === a);
  const show = page === "bricks" ? "bricks" : (page === "build" && idea) || (page === "word" && c) ? "build" : "ideas";
  for (const m of ["ideas", "build", "bricks"]) $(m).hidden = m !== show;
  for (const n of ["ideas", "bricks"]) show === n ? $(`n-${n}`).setAttribute("aria-current", "page") : $(`n-${n}`).removeAttribute("aria-current");
  stop();
  model = null;
  if (show === "ideas") return ideas();
  if (show === "bricks") { say(""); bricks(); return scrollTo(0, 0); }
  stageIn($("stageShow"));
  $("name").textContent = idea?.name ?? decodeURIComponent(c);
  $("facts").textContent = "Working it out…";
  $("make").replaceChildren();
  if (idea) return makeIdea(idea, undefined, {});
  const text = decodeURIComponent(c), here = location.hash;
  ask("word", { text, style: STYLES[a] ? a : "stand", colour: b === "each" ? null : b === "same" ? "same" : colourId(b) }).then((r) => {
    if (location.hash === here) open(r, spell(text).join(""), "Letters are built one at a time, left to right.");
  }).catch(oops);
}
addEventListener("hashchange", () => { route(); if (!$("build").hidden) scrollTo(0, 0); });

fetch("sample.csv").then((r) => { if (!r.ok) throw new Error(`sample.csv: ${r.status}`); return r.text(); })
  .then((t) => (sample = readBricks(t).stock)).catch(oops).finally(route);
