import { Viewer } from "./viewer.js";

const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const label = (s) => (s === "corner" ? "Corner" : s.replace("x", " × "));
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

let viewer = null, model = null, step = 0, timer = null, links = [];
try { viewer = new Viewer($("view")); } catch (e) {
  console.error(e);
  $("facts").textContent = "This browser cannot show 3D graphics. The steps and parts still work.";
}

// ---------------------------------------------------------------- drawings
const NS = "http://www.w3.org/2000/svg";
const svg = (tag, attrs, ...kids) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); e.append(...kids); return e; };
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const ink = (h) => { const [r, g, b] = rgb(h); return 0.3 * r + 0.59 * g + 0.11 * b > 120 ? "#000" : "#fff"; };
const pale = (h) => `rgb(${rgb(h).map((v) => Math.round(v * 0.32 + 255 * 0.68)).join()})`;

function outline(cells, put) {
  const s = new Set(cells.map(String));
  let d = "";
  for (const [x, y] of cells)
    for (const [dx, dy, a, b] of [[-1, 0, [0, 0], [0, 1]], [1, 0, [1, 0], [1, 1]], [0, -1, [0, 0], [1, 0]], [0, 1, [0, 1], [1, 1]]])
      if (!s.has(`${x + dx},${y + dy}`)) d += `M${put(x + a[0], y + a[1])}L${put(x + b[0], y + b[1])}`;
  return d;
}

function chip(shape, hex, k = 11) {
  let cells = [[0, 0], [1, 0], [0, 1]], w = 2, h = 2;
  if (shape !== "corner") {
    [h, w] = shape.split("x").map(Number);
    cells = Array.from({ length: w * h }, (_, i) => [i % w, Math.floor(i / w)]);
  }
  const put = (x, y) => `${x * k} ${y * k}`;
  return svg("svg", { width: w * k + 2, height: h * k + 2, viewBox: `-1 -1 ${w * k + 2} ${h * k + 2}`, "aria-hidden": "true" },
    svg("path", { fill: hex, d: cells.map(([x, y]) => `M${put(x, y)}h${k}v${k}h${-k}z`).join("") }),
    ...cells.map(([x, y]) => svg("circle", { cx: (x + 0.5) * k, cy: (y + 0.5) * k, r: k * 0.28, fill: "none", stroke: ink(hex), "stroke-opacity": 0.4 })),
    svg("path", { fill: "none", stroke: "#666a72", "stroke-linecap": "round", d: outline(cells, put) }));
}

function plan(k) {
  const st = model.steps[k], [nx, ny] = model.size, u = 16, fresh = new Set(st.bricks);
  const put = (x, y) => `${x * u} ${(ny - y) * u}`;
  const box = (cells) => cells.map(([x, y]) => `M${put(x, y)}h${u}v${-u}h${-u}z`).join("");
  const cellsOf = (b) => model.shapes[b[3]].cells.map(([a, c]) => [b[0] + a, b[1] + c]);
  const placed = placedAt(k), under = [], now = [], then = [];
  for (const i of placed) {
    const b = model.bricks[i];
    if (b[2] === st.layer - 1) under.push(...cellsOf(b));
    if (b[2] === st.layer) (fresh.has(i) ? now : then).push(i);
  }
  const out = svg("svg", { viewBox: `-2 -2 ${nx * u + 4} ${ny * u + 4}`, role: "img", "aria-label": `Layer ${st.layer + 1} from above` });
  out.append(svg("path", { d: box(under), fill: "var(--fill)", stroke: "var(--panel)" }));
  for (const [ids, isNew] of [[then, false], [now, true]])
    for (const i of ids) {
      const b = model.bricks[i], c = model.colours[b[4]], cells = cellsOf(b), s = model.shapes[b[3]];
      out.append(svg("path", { d: box(cells), fill: isNew ? c.hex : pale(c.hex) }));
      out.append(svg("path", { d: outline(cells, put), fill: "none", stroke: isNew ? "#111" : "#8b8f97", "stroke-width": isNew ? 1.8 : 0.6, "stroke-linecap": "round" }));
      if (isNew) {
        const near = (p) => cells.filter((q) => Math.abs(p[0] - q[0]) + Math.abs(p[1] - q[1]) === 1).length;
        const [tx, ty] = s.name === "corner" ? cells.find((p) => near(p) === 2) : [b[0] + (s.w - 1) / 2, b[1] + (s.d - 1) / 2];
        out.append(svg("text", { x: (tx + 0.5) * u, y: (ny - ty - 0.5) * u + 3.4, "text-anchor": "middle", "font-size": 9.5, "font-weight": 700, fill: ink(c.hex) }, c.code));
      }
    }
  return out;
}

// ---------------------------------------------------------------- showing a model
const placedAt = (k) => new Set(model.steps.slice(0, k + 1).flatMap((s) => s.bricks));

function open(m, files) {
  stop();
  model = m;
  $("name").textContent = m.name;
  const r = m.report, cm = r.size_mm.map((v) => (v / 10).toFixed(1));
  $("facts").textContent = `${r.bricks} bricks, ${cm[2]} cm tall, ${plural(m.steps.length, "step")}`;
  $("step").max = m.steps.length;
  viewer?.load(m);
  showParts();
  showChecks();
  showDownloads(files);
  go(m.steps.length - 1, { whole: true });
}

function go(k, { whole = false, animate = false } = {}) {
  step = Math.max(0, Math.min(model.steps.length - 1, k));
  const st = model.steps[step], last = step === model.steps.length - 1;
  viewer?.show(placedAt(step), whole ? null : new Set(st.bricks), animate);
  $("step").value = step + 1;
  $("stepLabel").textContent = whole ? "Finished model" : `Step ${step + 1} of ${model.steps.length}`;
  $("prev").disabled = step === 0;
  $("next").disabled = last;
  $("stepTitle").textContent = `Step ${step + 1}`;
  $("stepLayer").textContent = `Layer ${st.layer + 1} of ${model.size[2]}`;
  $("stepNote").textContent = st.note;
  const n = new Map();
  for (const i of st.bricks) { const [, , , s, c] = model.bricks[i], key = `${model.shapes[s].name}|${c}`; n.set(key, (n.get(key) || 0) + 1); }
  $("stepParts").replaceChildren(...[...n].sort().map(([key, count]) => {
    const [s, c] = key.split("|"), col = model.colours[c];
    return el("div", { className: "chip" }, chip(s, col.hex), el("span", {}, `${count}× ${label(s)} `, el("small", { textContent: `${col.code}: ${col.name}` })));
  }));
  $("plan").replaceChildren(plan(step));
}

function showParts() {
  const by = new Map();
  for (const p of model.parts) by.set(p.colour, [...(by.get(p.colour) || []), p]);
  $("partsTitle").textContent = `${model.report.bricks} bricks in ${plural(by.size, "colour")}`;
  $("partsList").replaceChildren(...[...by].flatMap(([colour, ps]) => {
    const dot = el("i");
    dot.style.background = ps[0].hex;
    return [el("h3", {}, dot, `${ps[0].code}: ${colour}`, el("span", { textContent: ps.reduce((a, p) => a + p.count, 0) })),
      el("div", { className: "chips" }, ...ps.map((p) => el("div", { className: "chip" }, chip(p.shape, p.hex),
        el("span", {}, `${p.count}× ${label(p.shape)} `, el("small", { textContent: [p.part && `no. ${p.part}`, p.missing && `need ${p.missing}`].filter(Boolean).join(", ") })))))];
  }));
}

function showChecks() {
  const r = model.report, good = r.connected && r.stands;
  $("checkTitle").textContent = good ? "Holds together and stands up" : r.connected ? "It will fall over" : "Some bricks are loose";
  const rows = [
    ["In one piece", r.connected ? "Yes" : `${r.loose} loose`, r.connected, "Every brick is joined to the rest through its studs."],
    ["Stands on its own", r.stands ? "Yes" : "No", r.stands, `It tips over when leaned more than ${Math.max(0, r.balance.tip_degrees)}°.${r.stand ? " A small stand was added to keep it steady." : ""}`],
    ["Matches the 3D shape", `${Math.round(r.shape_match * 100)}%`, null, "How closely the bricks follow the shape worked out from your photos or scan."],
    ["Bricks held at one point", String(r.weak), null, "These touch only one other brick, so press them on firmly."],
    ["Thinnest joint", r.thinnest_joint_studs == null ? "None" : plural(r.thinnest_joint_studs, "stud"), null, "The fewest studs that hold any larger part, such as an arm or the head."],
    ["Size", r.size_mm.map((v) => (v / 10).toFixed(1)).join(" × ") + " cm", null, `Width, depth and height. About ${Math.round(r.weight_g)} g.`],
  ];
  if (r.fragile_spots.length)
    rows.push(["Handle with care", plural(r.fragile_spots.length, "spot"), null,
      `Around ${plural(new Set(r.fragile_spots.map((f) => f.layer)).size, "layer").replace(/^\d+ /, "")} ${[...new Set(r.fragile_spots.map((f) => f.layer))].sort((a, b) => a - b).join(", ")}, a light push could loosen a small part. A drop of glue helps.`]);
  $("checks").replaceChildren(...rows.map(([t, v, ok, d]) => el("div", {}, el("dt", { textContent: t }),
    el("dd", { className: "v" + (ok == null ? "" : ok ? " ok" : " no"), textContent: v }), el("dd", { className: "d", textContent: d }))));
}

const FILES = { "instructions.html": ["Printable instructions", "text/html"], "parts.csv": ["Parts list", "text/csv"],
  "model.ldr": ["LDraw file (BrickLink Studio)", "text/plain"], "model.json": ["Model data", "application/json"] };

// Inside a claude.ai artifact, downloads go through the host page.
let saver = null;
window.claude?.use?.("downloads").then((d) => (saver = d));

function showDownloads(files) {
  links.forEach((u) => URL.revokeObjectURL(u));
  links = [];
  const slug = model.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "model";
  $("downloads").replaceChildren(...Object.entries(FILES).filter(([f]) => f in files).map(([f, [text, type]]) => {
    let href = files[f].url;
    if (!href) links.push((href = URL.createObjectURL(new Blob([files[f].text], { type }))));
    const onclick = async (e) => {
      if (!saver) return;                                      // a normal website: the link does the work
      e.preventDefault();
      const data = files[f].text ?? await (await fetch(files[f].url)).text();
      saver.save({ filename: `${slug}-${f}`, data }).catch(() => {});       // the viewer may say no
    };
    return el("a", { href, onclick, textContent: text, ...(f === "instructions.html" ? { target: "_blank" } : { download: `${slug}-${f}` }) });
  }));
}

// ---------------------------------------------------------------- player and tabs
function stop() { clearInterval(timer); timer = null; $("play").textContent = "Play"; }
$("prev").onclick = () => { stop(); go(step - 1); tab("steps"); };
$("next").onclick = () => { stop(); go(step + 1, { animate: true }); tab("steps"); };
$("step").oninput = (e) => { stop(); go(+e.target.value - 1); tab("steps"); };
$("play").onclick = () => {
  if (timer) return stop();
  $("play").textContent = "Pause";
  go(step >= model.steps.length - 1 ? 0 : step + 1, { animate: true });
  timer = setInterval(() => {
    if (step >= model.steps.length - 1) { stop(); go(step, { whole: true }); } else go(step + 1, { animate: true });
  }, 750);
};
addEventListener("keydown", (e) => {
  if (!model || e.target.closest("input,select,[role=tab]") || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === "ArrowRight" && step < model.steps.length - 1) $("next").click();
  if (e.key === "ArrowLeft" && step > 0) $("prev").click();
});

const TABS = ["make", "steps", "parts", "check"];
function tab(name, focus) {
  for (const t of TABS) {
    const on = t === name;
    $("t-" + t).setAttribute("aria-selected", on);
    $("t-" + t).tabIndex = on ? 0 : -1;
    $("p-" + t).hidden = !on;
  }
  if (focus) $("t-" + name).focus();
}
TABS.forEach((t, i) => {
  $("t-" + t).onclick = () => tab(t);
  $("t-" + t).onkeydown = (e) => { const d = { ArrowRight: 1, ArrowLeft: 3 }[e.key]; if (d) tab(TABS[(i + d) % 4], true); };
});

// ---------------------------------------------------------------- inputs
const photos = [
  { name: "Front", azimuth: 0, tip: "Facing the camera" }, { name: "Right side", azimuth: 90, tip: "Its nose points left" },
  { name: "Back", azimuth: 180, tip: "Facing away" }, { name: "Left side", azimuth: 270, tip: "Its nose points right" }];

function drawSlots() {
  $("slots").replaceChildren(...photos.map((p, i) => {
    const input = el("input", { type: "file", accept: "image/*" });
    input.setAttribute("aria-label", `${p.name} photo`);
    input.onchange = () => input.files[0] && setPhoto(p, input.files[0]);
    const box = el("label", { className: "slot" + (p.data ? " has" : "") + (p.error ? " bad" : "") }, input);
    if (p.url) box.append(el("img", { src: p.url, alt: "" }));
    box.append(el("b", { textContent: p.name }), el("span", { textContent: p.error || (p.data ? (p.cut ? "" : "Cutting out…") : p.tip) }));
    if (p.extra) {
      const a = el("input", { type: "number", className: "angle", min: 0, max: 359, value: p.azimuth, title: "Angle: 0 front, 90 right side, 180 back, 270 left side" });
      a.setAttribute("aria-label", "Angle in degrees: 0 front, 90 right side, 180 back, 270 left side");
      a.onchange = () => (p.azimuth = ((+a.value % 360) + 360) % 360);
      a.onclick = (e) => e.preventDefault();
      box.append(a);
    }
    if (p.data || p.extra) {
      const x = el("button", { type: "button", className: "x", textContent: "×" });
      x.setAttribute("aria-label", `Remove ${p.name} photo`);
      x.onclick = (e) => { e.preventDefault(); p.extra ? photos.splice(i, 1) : clearPhoto(p); drawSlots(); };
      box.append(x);
    }
    dropOn(box, (f) => setPhoto(p, f));
    return box;
  }));
}
function clearPhoto(p) { if (p.url) URL.revokeObjectURL(p.url); p.data = p.url = p.error = p.cut = p.job = null; }

/** Phone photos are huge and may be HEIC: let the browser decode them, keep the rotation, and shrink. */
async function shrink(file) {
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
    const k = Math.min(1, 900 / Math.max(bmp.width, bmp.height));
    const c = el("canvas", { width: Math.round(bmp.width * k), height: Math.round(bmp.height * k) });
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    return new Uint8Array(await (await new Promise((ok) => c.toBlob(ok, "image/png"))).arrayBuffer());
  } catch { return null; }
}
async function setPhoto(p, file) {
  clearPhoto(p);
  const data = await shrink(file);
  if (!data) { p.error = "This is not an image the browser can open"; return drawSlots(); }
  p.data = data;
  p.url = URL.createObjectURL(new Blob([data]));
  p.job = ++jobs;
  ask({ type: "cutout", id: p.job, data });
  drawSlots();
}
function dropOn(box, use) {
  box.ondragover = (e) => { e.preventDefault(); box.classList.add("over"); };
  box.ondragleave = () => box.classList.remove("over");
  box.ondrop = (e) => { e.preventDefault(); box.classList.remove("over"); if (e.dataTransfer.files[0]) use(e.dataTransfer.files[0]); };
}
$("addView").onclick = () => { photos.push({ name: "Angle", azimuth: 45, tip: "Degrees from the front", extra: true }); drawSlots(); };
drawSlots();

let scan = null;
const setScan = (f) => { scan = f; $("scanName").textContent = f.name; };
$("scanFile").onchange = (e) => e.target.files[0] && setScan(e.target.files[0]);
dropOn($("scanDrop"), setScan);
document.querySelectorAll("[name=kind]").forEach((r) => (r.onchange = () => { $("photos").hidden = r.value !== "photos"; $("scan").hidden = r.value === "photos"; }));

const MM = { nano: 4, lego: 9.6, "lego-plates": 3.2 };
function sizes() {
  $("layersOut").textContent = `${$("layers").value} layers, about ${((MM[$("system").value] * $("layers").value) / 10).toFixed(0)} cm`;
  $("coloursOut").textContent = `up to ${$("colours").value}`;
}
$("layers").oninput = $("colours").oninput = sizes;
$("system").onchange = () => {
  const plates = $("system").value === "lego-plates";
  $("layers").max = plates ? 80 : 48;
  $("layers").value = plates ? 48 : 24;
  sizes();
};
sizes();

// ---------------------------------------------------------------- building
let worker = null, jobs = 0, title = "";
const PY = "vendor/pyodide/";
const RUNTIME = [PY + "python_stdlib.zip", "brickfig.zip", PY + "numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl",
  PY + "pillow-12.2.0-cp314-cp314-pyemscripten_2026_0_wasm32.whl"];

async function startWorker() {
  const [stdlib, app, ...wheels] = await Promise.all(RUNTIME.map(async (u) => {
    const r = await fetch(u);
    if (!r.ok) throw new Error(`${u}: ${r.status}`);
    return r.arrayBuffer();
  }));
  const w = new Worker("worker.js", { type: "module" });
  w.onmessage = ({ data }) => answer(data);
  w.onerror = (e) => failed(e);
  w.postMessage({ type: "start", stdlib, app, wheels }, [stdlib, app, ...wheels]);
  return w;
}
function failed(e) {
  console.error(e);
  worker = null;
  busy(false);
  status("The builder could not start. Check your connection, reload the page and try again.", true);
}
function ask(msg) {
  worker ??= startWorker();
  worker.then((w) => w.postMessage(msg), failed);
}
let building = false;
const busy = (on) => { building = on; $("build").disabled = on; $("build").textContent = on ? "Building…" : "Build model"; };
function status(text, bad, share) {
  const s = $("status");
  s.className = bad ? "err" : "";
  s.replaceChildren(text);
  if (building && !bad) { const p = el("progress", share == null ? {} : { value: share, max: 1 }); p.setAttribute("aria-label", "Progress"); s.append(p); }
}
function answer(m) {
  if (m.type === "progress" && building) status(m.text + "…", false, m.share);
  if (m.type === "error") { busy(false); status(m.error, true); }
  if (m.type === "cutout") {
    const p = photos.find((q) => q.job === m.id);
    if (!p) return;
    if (m.error) p.error = "Could not find the figurine. Use a plainer backdrop.";
    else { URL.revokeObjectURL(p.url); p.url = URL.createObjectURL(new Blob([m.png], { type: "image/png" })); p.cut = true; }
    drawSlots();
  }
  if (m.type === "done") {
    busy(false);
    status("Done.");
    markExample(null);
    open(JSON.parse(m.files["model.json"]), Object.fromEntries(Object.entries(m.files).map(([k, text]) => [k, { text }])));
    tab("check");
    if (innerWidth <= 900) scrollTo({ top: 0, behavior: "smooth" });
  }
}
$("build").onclick = async () => {
  const kind = document.querySelector("[name=kind]:checked").value;
  const job = { type: "build", kind, options: { system: $("system").value, layers: +$("layers").value, max_colours: +$("colours").value, stand: $("stand").value, effort: 500 } };
  if (kind === "photos") {
    const use = photos.filter((p) => p.data && !p.error);
    if (!use.length) return status("Add at least one photo first.", true);
    if (photos.some((p) => p.error)) return status("Replace or remove the photo that could not be read.", true);
    Object.assign(job, { photos: use.map(({ data, azimuth }) => ({ data, azimuth })), title: "My figurine" });
  } else {
    if (!scan) return status("Choose a 3D file first.", true);
    Object.assign(job, { name: scan.name, data: new Uint8Array(await scan.arrayBuffer()), up: $("up").value, turn: +$("turn").value,
      title: scan.name.replace(/\.[^.]+$/, "").replace(/[-_]+/g, " ") });
  }
  job.stock = $("stock").files[0] ? await $("stock").files[0].text() : null;
  busy(true);
  status("Starting…");
  ask(job);
};

// ---------------------------------------------------------------- examples
const markExample = (id) => document.querySelectorAll("#examples button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.id === id));
async function example(id) {
  const r = await fetch(`examples/${id}/model.json`);
  if (!r.ok) throw new Error(`example ${id}: ${r.status}`);
  const m = await r.json();
  open(m, Object.fromEntries(["instructions.html", "parts.csv", ...(m.system.key === "nano" ? [] : ["model.ldr"]), "model.json"].map((f) => [f, { url: `examples/${id}/${f}` }])));
  markExample(id);
}
for (const [id, name] of [["penguin", "Penguin"], ["bunny", "Bunny"], ["robot", "Robot"]]) {
  const b = el("button", { textContent: name, onclick: () => example(id) });
  b.dataset.id = id;
  $("examples").append(b);
}
example("penguin").catch((e) => { console.error(e); $("name").textContent = "Brickfig"; $("facts").textContent = "Upload photos or a 3D scan to begin."; });
