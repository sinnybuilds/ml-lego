// 3D drawing of a model: bricks, plates, round parts, flowers, leaves and stems.
// Model axes: x right, y away from you, z up in plates. One stud is 1 unit, one plate 0.4.
import * as T from "three";
import { PARTS, COLOUR } from "./catalog.js";

const P = 0.4, GAP = 0.03, STUD = 0.21;
const still = matchMedia("(prefers-reduced-motion: reduce)");
// Tips of a flower stem, measured from the LDraw file of part 3741: [x, y, height], and the tilt direction.
const TIPS = [[0, -0.72, 1.39], [-0.68, 0.39, 1.63], [0.74, 0.43, 1.87]];

const cylinder = (r0, r1, h, x, y, z, n = 20) => { const g = new T.CylinderGeometry(r0, r1, h, n).toNonIndexed(); g.translate(x, y + h / 2, z); return g; };
const stud = (x, top, y) => cylinder(0.3, 0.3, STUD, x + 0.5, top - GAP, -y - 0.5);

/** A flat shape given by its radius at each angle, thickened upwards. */
function petals(radius, h, steps = 60) {
  const s = new T.Shape();
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * Math.PI * 2, r = radius(a);
    if (i) s.lineTo(r * Math.cos(a), r * Math.sin(a)); else s.moveTo(r * Math.cos(a), r * Math.sin(a));
  }
  const g = new T.ExtrudeGeometry(s, { depth: h, bevelEnabled: false });
  g.rotateX(-Math.PI / 2);
  return g;
}
const flower = (n) => T.mergeGeometries([petals((a) => 0.37 + 0.115 * Math.abs(Math.cos(a * n / 2)) ** 0.7, 0.24), cylinder(0.24, 0.3, 0.16, 0, 0.24, 0), cylinder(0.24, 0.24, 0.12, 0, 0.4, 0)]);

function leafGeometry() {
  const s = new T.Shape();
  [[0, -0.16], [0.35, -0.3], [0.75, -0.22], [1.02, 0], [0.75, 0.22], [0.35, 0.3], [0, 0.16]].forEach(([x, y], i) => (i ? s.lineTo(x, y) : s.moveTo(x, y)));
  const blades = [-1, 0, 1].map((k) => {
    const g = new T.ExtrudeGeometry(s, { depth: 0.1, bevelEnabled: false });
    g.scale(k ? 0.85 : 0.95, 0.8, 1);
    g.rotateX(-Math.PI / 2);
    g.rotateZ(0.22);
    g.translate(0.12, 0.12, 0);
    g.rotateY(Math.PI / 4 + k * 0.72);
    return g;
  });
  return T.mergeGeometries([...blades, cylinder(0.4, 0.4, 0.37, 0, 0, 0), cylinder(0.27, 0.27, STUD, 0, 0.37, 0)]);
}

function stemGeometry(bar) {
  const up = new T.Vector3(0, 1, 0), parts = [cylinder(0.3, 0.38, 0.5, 0, 0, 0)];
  if (bar) parts.push(cylinder(0.18, 0.18, 0.35, 0, -0.3, 0));
  for (const [x, y, h] of TIPS) {
    const a = new T.Vector3(x * 0.15, 0.3, -y * 0.15), b = new T.Vector3(x * 0.92, h * 0.72, -y * 0.92), c = new T.Vector3(x, h + 0.1, -y);
    for (const [p, q] of [[a, b], [b, c]]) {
      const d = q.clone().sub(p), g = new T.CylinderGeometry(0.075, 0.1, d.length(), 8).toNonIndexed();
      // Tilt an upright rod onto the line from p to q.
      const t = d.clone().normalize(), angle = Math.acos(t.dot(up)), axis = up.clone().cross(t).normalize();
      g.applyMatrix4(new T.Matrix4().makeRotationAxis(axis, angle));
      g.translate((p.x + q.x) / 2, (p.y + q.y) / 2, (p.z + q.z) / 2);
      parts.push(g);
    }
  }
  return T.mergeGeometries(parts);
}

const cache = new Map();
function geometry(piece) {
  const part = PARTS.get(piece.part), k = `${piece.part}/${part.kind === "leaf" ? 0 : piece.turn}`;
  if (cache.has(k)) return cache.get(k);
  const h = part.h * P;
  let g;
  if (part.kind === "box") {
    const body = new T.BoxGeometry(piece.w - 2 * GAP, h - GAP, piece.d - 2 * GAP).toNonIndexed();
    body.translate(piece.w / 2, (h - GAP) / 2, -piece.d / 2);
    g = T.mergeGeometries([body, ...piece.cells.map(([a, b]) => stud(a, h, b))]);
  } else if (part.kind === "corner") {
    const has = new Set(piece.cells.map(String)), gap = [[0, 0], [1, 0], [0, 1], [1, 1]].find((c) => !has.has(String(c))), s = new T.Shape();
    [[GAP, GAP], [2 - GAP, GAP], [2 - GAP, 1 - GAP], [1 - GAP, 1 - GAP], [1 - GAP, 2 - GAP], [GAP, 2 - GAP]]
      .map(([x, y]) => [gap[0] ? x : 2 - x, gap[1] ? y : 2 - y]).forEach(([x, y], i) => (i ? s.lineTo(x, y) : s.moveTo(x, y)));
    const body = new T.ExtrudeGeometry(s, { depth: h - GAP, bevelEnabled: false });
    body.rotateX(-Math.PI / 2);
    g = T.mergeGeometries([body, ...piece.cells.map(([a, b]) => stud(a, h, b))]);
  } else if (part.kind === "round") {
    g = T.mergeGeometries([cylinder(0.34, 0.34, 0.14, 0.5, 0, -0.5), cylinder(0.47, 0.47, h - 0.14 - GAP, 0.5, 0.14, -0.5), stud(0, h, 0)]);
  } else {
    g = part.kind === "leaf" ? leafGeometry() : part.kind === "stem" ? stemGeometry(piece.part === "24855") : flower(piece.part === "24866" ? 5 : 4);
  }
  g.computeVertexNormals?.();
  cache.set(k, g);
  return g;
}
const CENTRED = new Set(["leaf", "stem", "flower", "head"]);

const materials = new Map();
function material(colour, faded) {
  const k = `${colour}/${faded}`;
  if (!materials.has(k)) {
    const c = COLOUR.get(colour) ?? { hex: "#999999" }, col = new T.Color().setStyle(c.hex, T.SRGBColorSpace);
    if (faded) col.lerp(new T.Color(0xffffff), 0.66);
    materials.set(k, new T.MeshStandardMaterial({ color: col, roughness: 0.42, transparent: !!c.clear, opacity: c.clear ? 0.62 : 1 }));
  }
  return materials.get(k);
}

function mesh(piece) {
  const m = new T.Mesh(geometry(piece), material(piece.colour, false)), kind = PARTS.get(piece.part).kind;
  let x = piece.x, y = piece.z * P, z = -piece.y;
  if (CENTRED.has(kind)) { x += 0.5; z -= 0.5; }
  if (kind === "leaf") m.rotation.y = [0, Math.PI / 2, Math.PI, -Math.PI / 2][piece.turn];
  if (piece.slot !== undefined) {
    const [tx, ty, th] = TIPS[piece.slot];
    x += tx; y += th; z -= ty;
    m.rotation.x = -ty * 0.36;
    m.rotation.z = -tx * 0.36;
  }
  m.position.set(x, y, z);
  m.userData.y = y;
  m.castShadow = m.receiveShadow = true;
  return m;
}

export class Scene {
  constructor(canvas, { orbit = true, shadow = 2048 } = {}) {
    this.canvas = canvas;
    this.gl = new T.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: !orbit });
    this.gl.shadowMap.enabled = true;
    this.gl.shadowMap.type = T.PCFShadowMap;
    this.scene = new T.Scene();
    this.cam = new T.PerspectiveCamera(26, 1, 0.1, 2000);
    this.scene.add(new T.HemisphereLight(0xffffff, 0xc9ccd4, 2.1));
    this.sun = new T.DirectionalLight(0xffffff, 2.2);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(shadow, shadow);
    this.sun.shadow.normalBias = 0.05;
    this.floor = new T.Mesh(new T.CircleGeometry(1, 48), new T.ShadowMaterial({ opacity: 0.16 }));
    this.floor.rotation.x = -Math.PI / 2;
    this.floor.receiveShadow = true;
    this.scene.add(this.sun, this.sun.target, this.floor);
    this.meshes = [];
    this.box = null;
    if (!orbit) return;
    this.orbit = new T.OrbitControls(this.cam, canvas);
    this.orbit.enablePan = false;
    this.orbit.enableDamping = !still.matches;
    this.orbit.enableZoom = matchMedia("(pointer: fine)").matches;
    this.orbit.maxPolarAngle = Math.PI * 0.53;
    canvas.style.touchAction = "pan-y";
    this.orbit.addEventListener("change", () => this.wake());
    new ResizeObserver(() => this.resize()).observe(canvas);
  }

  resize() {
    const { clientWidth: w, clientHeight: h } = this.canvas;
    if (!w || !h) return;
    this.gl.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.gl.setSize(w, h, false);
    this.cam.aspect = w / h;
    if (this.box) this.fit(false);
    this.wake();
  }

  load(pieces, { flat = false } = {}) {
    this.meshes.forEach((m) => this.scene.remove(m));
    this.meshes = pieces.map(mesh);
    this.meshes.forEach((m) => this.scene.add(m));
    const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
    for (const p of pieces) {
      const more = p.role === "spray" ? 1.1 : 0, v = [[p.x - more, p.x + p.w + more], [p.y - more, p.y + p.d + more], [p.z * P, (p.z + p.h) * P + 0.2 + (more ? 2 : 0)]];
      v.forEach(([a, b], i) => { lo[i] = Math.min(lo[i], a); hi[i] = Math.max(hi[i], b); });
    }
    this.box = { lo, hi };
    this.centre = new T.Vector3((lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2, -(lo[1] + hi[1]) / 2);
    const R = (this.radius = Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / 2);
    this.flat = flat || hi[2] - lo[2] < 0.45 * Math.min(hi[0] - lo[0], hi[1] - lo[1]);
    this.wide = hi[0] - lo[0] > 3 * (hi[1] - lo[1]);
    this.sun.position.copy(this.centre).add(new T.Vector3(-0.75 * R, 2.6 * R, 1.3 * R));
    this.sun.target.position.copy(this.centre);
    Object.assign(this.sun.shadow.camera, { left: -1.4 * R, right: 1.4 * R, top: 1.4 * R, bottom: -1.4 * R, near: 0.1, far: 7 * R });
    this.sun.shadow.camera.updateProjectionMatrix();
    this.floor.position.set(this.centre.x, -0.01, this.centre.z);
    this.floor.scale.setScalar(R * 4);
    this.fall = null;
    this.fit(true);
    this.wake();
  }

  /** Move the camera just far enough back that every corner of the model is in the picture. */
  fit(turn, margin = 1.12) {
    const dir = (turn ? (this.flat ? new T.Vector3(0.12, 1.15, 1) : new T.Vector3(this.wide ? 0.2 : 0.42, 0.34, 1)) : this.cam.position.clone().sub(this.centre)).normalize();
    const right = new T.Vector3(0, 1, 0).cross(dir).normalize(), up = dir.clone().cross(right), { lo, hi } = this.box;
    const ty = Math.tan(this.cam.fov * Math.PI / 360) / margin, tx = ty * this.cam.aspect;
    let dist = 1;
    for (let i = 0; i < 8; i++) {
      const v = new T.Vector3(i & 1 ? hi[0] : lo[0], i & 2 ? hi[2] : lo[2], -(i & 4 ? hi[1] : lo[1])).sub(this.centre);
      dist = Math.max(dist, v.dot(dir) + Math.max(Math.abs(v.dot(right)) / tx, Math.abs(v.dot(up)) / ty));
    }
    this.cam.position.copy(this.centre).add(dir.multiplyScalar(dist));
    this.cam.lookAt(this.centre);
    this.cam.updateProjectionMatrix();
    if (!this.orbit) return;
    this.orbit.target.copy(this.centre);
    this.orbit.minDistance = this.radius;
    this.orbit.maxDistance = dist * 2.5;
    this.orbit.update();
  }

  /** placed: pieces to show. fresh: the ones in this step (others fade); null shows the finished model. */
  show(placed, fresh, pieces, animate) {
    this.meshes.forEach((m, i) => {
      m.visible = placed.has(i);
      m.material = material(pieces[i].colour, !!fresh && !fresh.has(i));
      m.position.y = m.userData.y;
    });
    this.fall = animate && fresh && !still.matches ? { ids: [...fresh], t0: performance.now() } : null;
    this.wake();
  }

  wake() { if (this.orbit && !this.pending) this.pending = requestAnimationFrame((t) => { this.pending = 0; this.frame(t); }); }

  frame(now) {
    if (this.fall) {
      const k = Math.min(1, Math.max(0, now - this.fall.t0) / 320);
      for (const i of this.fall.ids) this.meshes[i].position.y = this.meshes[i].userData.y + (1 - k) ** 3 * 2;
      if (k >= 1) this.fall = null;
      this.wake();
    }
    this.orbit?.update();
    this.gl.render(this.scene, this.cam);
  }
}

/** Still pictures for the cards, the brick list and the printed steps, all drawn by one hidden renderer. */
let studio = null;
export function picture(target, pieces, { placed, fresh, flat } = {}) {
  studio ??= new Scene(document.createElement("canvas"), { orbit: false, shadow: 1024 });
  const { width: w, height: h } = target;
  studio.gl.setPixelRatio(1);
  studio.gl.setSize(w, h, false);
  studio.cam.aspect = w / h;
  studio.load(pieces, { flat });
  if (placed) studio.show(placed, fresh, pieces, false);
  studio.frame(0);
  const ctx = target.getContext("2d");
  ctx.clearRect(0, 0, w, h);
  ctx.drawImage(studio.canvas, 0, 0);
}
