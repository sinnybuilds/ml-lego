import * as T from "three";

const GAP = 0.035;
const still = matchMedia("(prefers-reduced-motion: reduce)");

/** 3D view of a brick model. Model axes: x right, y away from the viewer, z up (in layers). */
export class Viewer {
  constructor(canvas) {
    this.canvas = canvas;
    this.gl = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
    this.gl.shadowMap.enabled = true;
    this.gl.shadowMap.type = T.PCFShadowMap;
    this.scene = new T.Scene();
    this.cam = new T.PerspectiveCamera(30, 1, 0.1, 2000);
    this.scene.add(new T.HemisphereLight(0xffffff, 0xc9ccd4, 2.1));
    this.sun = new T.DirectionalLight(0xffffff, 2.2);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.normalBias = 0.06;
    this.scene.add(this.sun, this.sun.target);
    this.floor = new T.Mesh(new T.CircleGeometry(1, 48), new T.ShadowMaterial({ opacity: 0.16 }));
    this.floor.rotation.x = -Math.PI / 2;
    this.floor.receiveShadow = true;
    this.scene.add(this.floor);
    this.orbit = new T.OrbitControls(this.cam, canvas);
    this.orbit.enableDamping = !still.matches;
    this.orbit.enablePan = false;
    this.orbit.enableZoom = matchMedia("(pointer: fine)").matches;   // on phones the page must still scroll
    this.orbit.maxPolarAngle = Math.PI * 0.53;
    canvas.style.touchAction = "pan-y";
    this.orbit.addEventListener("change", () => this.wake());
    this.meshes = [];
    this.fall = null;
    new ResizeObserver(() => { this.resize(); this.wake(); }).observe(canvas);
    this.resize();
  }

  resize() {
    const { clientWidth: w, clientHeight: h } = this.canvas;
    if (!w || !h) return;
    this.gl.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.gl.setSize(w, h, false);
    this.cam.aspect = w / h;
    this.cam.setViewOffset(w, h, 0, h * 0.02, w, h);           // sit between the title and the player
    if (this.model) this.fit(false);
  }

  /** One geometry per brick shape: body plus studs, origin at the brick's low corner. */
  geometry(s, h, stud) {
    const r = 0.3;
    let body;
    if (s.name === "corner") {
      const at = new Set(s.cells.map(String)), g = GAP;
      const gap = [[0, 0], [1, 0], [0, 1], [1, 1]].find((c) => !at.has(String(c)));
      // Outline of the L with its missing cell at (1, 1), then mirrored into place.
      const p = [[g, g], [2 - g, g], [2 - g, 1 - g], [1 - g, 1 - g], [1 - g, 2 - g], [g, 2 - g]]
        .map(([x, y]) => [gap[0] ? x : 2 - x, gap[1] ? y : 2 - y]);
      const shape = new T.Shape();
      p.forEach(([x, y], i) => (i ? shape.lineTo(x, y) : shape.moveTo(x, y)));
      body = new T.ExtrudeGeometry(shape, { depth: h - GAP, bevelEnabled: false });
      body.rotateX(-Math.PI / 2);                              // (x, y, up) -> (x, up, -y)
    } else {
      body = new T.BoxGeometry(s.w - 2 * GAP, h - GAP, s.d - 2 * GAP).toNonIndexed();
      body.translate(s.w / 2, (h - GAP) / 2, -s.d / 2);
    }
    const studs = s.cells.map(([x, y]) => {
      const c = new T.CylinderGeometry(r, r, stud, 18).toNonIndexed();
      c.translate(x + 0.5, h + stud / 2 - GAP, -y - 0.5);
      return c;
    });
    return T.mergeGeometries([body, ...studs]);
  }

  load(model) {
    for (const m of this.meshes) { this.scene.remove(m); m.geometry.dispose(); m.material.dispose(); m.dispose(); }
    this.model = model;
    const h = (this.h = model.system.layer_mm / model.system.pitch_mm);
    const stud = model.system.stud_mm / model.system.pitch_mm;
    const [nx, ny, nz] = model.size;
    this.colours = model.colours.map((c) => new T.Color().setStyle(c.hex, T.SRGBColorSpace));
    this.slot = [];                                            // brick -> [mesh, index]
    this.meshes = model.shapes.map((s, k) => {
      const mine = model.bricks.map((b, i) => i).filter((i) => model.bricks[i][3] === k);
      const m = new T.InstancedMesh(this.geometry(s, h, stud), new T.MeshStandardMaterial({ roughness: 0.42 }), mine.length);
      m.castShadow = m.receiveShadow = true;
      m.frustumCulled = false;
      mine.forEach((i, j) => (this.slot[i] = [m, j]));
      this.scene.add(m);
      return m;
    });
    this.centre = new T.Vector3(nx / 2, (nz * h) / 2, -ny / 2);
    this.radius = Math.hypot(nx, ny, nz * h) / 2;
    const R = this.radius;
    this.sun.position.copy(this.centre).add(new T.Vector3(-1.1 * R, 2.2 * R, 1.5 * R));
    this.sun.target.position.copy(this.centre);
    Object.assign(this.sun.shadow.camera, { left: -1.3 * R, right: 1.3 * R, top: 1.3 * R, bottom: -1.3 * R, near: 0.1, far: 6 * R });
    this.sun.shadow.camera.updateProjectionMatrix();
    this.floor.position.set(nx / 2, -0.01, -ny / 2);
    this.floor.scale.setScalar(R * 4);
    this.fit(true);
  }

  fit(turn) {
    const v = this.cam.fov * Math.PI / 360;
    const dist = this.radius / Math.sin(Math.min(v, Math.atan(Math.tan(v) * this.cam.aspect))) * 1.2;
    const dir = turn ? new T.Vector3(0.55, 0.32, 1) : this.cam.position.clone().sub(this.orbit.target);
    this.orbit.target.copy(this.centre);
    this.cam.position.copy(this.centre).add(dir.normalize().multiplyScalar(dist));
    this.orbit.minDistance = this.radius * 1.2;
    this.orbit.maxDistance = dist * 2.5;
    this.orbit.update();
  }

  /** Show the model as it is after the given step. Earlier bricks fade unless the model is finished. */
  show(placed, fresh, animate) {
    const M = new T.Matrix4(), pale = new T.Color(0xffffff), c = new T.Color();
    const done = placed.size === this.model.bricks.length && !fresh;
    this.model.bricks.forEach(([x, y, z, , col], i) => {
      const [m, j] = this.slot[i];
      if (placed.has(i)) M.makeTranslation(x, z * this.h, -y);
      else M.makeScale(0, 0, 0);
      m.setMatrixAt(j, M);
      c.copy(this.colours[col]);
      if (!done && !fresh.has(i)) c.lerp(pale, 0.62);
      m.setColorAt(j, c);
    });
    for (const m of this.meshes) { m.instanceMatrix.needsUpdate = true; m.instanceColor.needsUpdate = true; }
    this.fall = animate && fresh && !still.matches ? { ids: [...fresh], t0: performance.now() } : null;
    this.wake();
  }

  wake() {
    if (!this.pending) this.pending = requestAnimationFrame((t) => { this.pending = 0; this.frame(t); });
  }

  frame(now) {
    if (this.fall) {
      const k = Math.min(1, (now - this.fall.t0) / 320), lift = (1 - k) ** 3 * 2.2, M = new T.Matrix4();
      for (const i of this.fall.ids) {
        const [x, y, z] = this.model.bricks[i], [m, j] = this.slot[i];
        m.setMatrixAt(j, M.makeTranslation(x, z * this.h + Math.max(0, lift), -y));
        m.instanceMatrix.needsUpdate = true;
      }
      if (k >= 1) this.fall = null;
      this.wake();
    }
    this.orbit.update();                                       // keeps waking itself while it glides
    this.gl.render(this.scene, this.cam);
  }
}
