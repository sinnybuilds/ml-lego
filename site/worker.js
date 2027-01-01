// Runs the same Python package as the command line, inside the browser.
import { loadPyodide } from "./vendor/pyodide/pyodide.mjs";

let ready;
const say = (text, share) => postMessage({ type: "progress", text, share });

// The page fetches the archives and hands them over: some hosts serve those to pages but not to workers.
async function start({ stdlib, app, wheels }) {
  say("Starting (first time only)", null);
  const stdLibURL = URL.createObjectURL(new Blob([stdlib]));
  const py = await loadPyodide({ indexURL: new URL("./vendor/pyodide/", import.meta.url).href, stdLibURL });
  URL.revokeObjectURL(stdLibURL);
  for (const w of wheels) py.unpackArchive(w, "wheel");
  py.unpackArchive(app, "zip", { extractDir: "/app" });
  py.globals.set("say", say);
  py.runPython(`
import sys, io, json
sys.path.insert(0, "/app")
import numpy as np
from PIL import Image
from brickfig import pipeline, plan, photos, sides
from brickfig.palette import default_palette
from brickfig.stock import Stock, read_stock

views = {}

def cutout(id, data):
    v = views[id] = photos.make_view(data.to_bytes(), 0)
    ys, xs = np.nonzero(v.mask)
    a = np.dstack([v.rgb, v.mask.astype(np.uint8) * 255])[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    f = io.BytesIO()
    Image.fromarray(a).save(f, "PNG")
    return f.getvalue()

def find_sides(items):
    """[{id, side or -1}] -> {id: side 0 to 7}, judging all photos of the set together."""
    items = items.to_py()
    ids = [p["id"] for p in items]
    for old in set(views) - set(ids):
        del views[old]
    known = {i: p["side"] * 45 for i, p in enumerate(items) if p["side"] >= 0}
    return json.dumps({i: a // 45 for i, a in zip(ids, sides.guess([views[i] for i in ids], known))})

def build(job):
    job = job.to_py()
    o = plan.Options(**job["options"])
    stock = None
    if job["stock"]:
        stock = Stock(read_stock(job["stock"]), o.system, default_palette(), job["only"])
        if not stock.start:
            raise ValueError("None of your bricks fit the kind chosen under Bricks. Choose another kind, or remove your list.")
    tell = lambda text, share: say(text, share)
    b = lambda x: bytes(x)
    if job["kind"] == "photos":
        m = pipeline.from_photos([(b(p["data"]), p["azimuth"], None) for p in job["photos"]], o, progress=tell, stock=stock)
    else:
        name, data, read = job["name"], b(job["data"]), (lambda n: None)
        if name.lower().endswith(".zip"):
            name, data, read = pipeline.zip_reader(data)
        m = pipeline.from_scan(name, data, o, up=job["up"] or None, turn=job["turn"], read=read, progress=tell, stock=stock)
    say("Drawing the instructions", 0.97)
    return json.dumps(pipeline.outputs(m, job["title"], stock))
`);
  return py;
}

const plain = (e) => {
  const last = String(e.message || e).trim().split("\n").pop();
  const m = last.match(/^(ValueError|MemoryError): ?(.*)$/);
  if (m) return m[1] === "MemoryError" ? "This file is too large for the browser. Try the command line version." : m[2];
  console.error(e);
  return "Something went wrong while building: " + last;
};

let queue = Promise.resolve();
onmessage = ({ data: job }) => {
  if (job.type === "start") { ready = start(job); ready.catch(() => {}); return; }
  queue = queue.then(async () => {
    try {
      const py = await ready;
      if (job.type === "cutout") {
        const r = py.globals.get("cutout")(job.id, new Uint8Array(job.data));
        const png = r.toJs();
        r.destroy();
        postMessage({ type: "cutout", id: job.id, png });
      } else if (job.type === "sides") {
        postMessage({ type: "sides", id: job.id, sides: JSON.parse(py.globals.get("find_sides")(job.photos)) });
      } else {
        postMessage({ type: "done", files: JSON.parse(py.globals.get("build")(job)) });
      }
    } catch (e) {
      postMessage({ type: job.type === "build" ? "error" : job.type, id: job.id, error: plain(e) });
    }
  });
};
