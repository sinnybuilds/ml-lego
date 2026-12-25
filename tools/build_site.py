"""Put the website together in dist/: the page, the Python package it runs, and the example models.

    python tools/build_site.py            then: python -m http.server -d dist
"""
import os
import shutil
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from brickfig import pipeline, plan                                            # noqa: E402

DIST = ROOT / "dist"
SIDES = [("front", 0), ("right", 90), ("back", 180), ("left", 270)]


def example(name):
    ex = ROOT / "examples"
    o = lambda system, layers: plan.Options(system=system, layers=layers, effort=1500)
    if name == "penguin":
        m = pipeline.from_photos([((ex / f"penguin-{s}.jpg").read_bytes(), az, None) for s, az in SIDES], o("nano", 28))
    else:
        m = pipeline.from_scan("scan.ply", (ex / f"{name}-scan.ply").read_bytes(), o("lego" if name == "bunny" else "nano", 26))
    out = DIST / "examples" / name
    out.mkdir(parents=True)
    for f, text in pipeline.outputs(m, name.title()).items():
        (out / f).write_text(text, encoding="utf-8")
    return name, m.report


if __name__ == "__main__":
    shutil.rmtree(DIST, ignore_errors=True)
    shutil.copytree(ROOT / "site", DIST)
    with zipfile.ZipFile(DIST / "brickfig.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((ROOT / "brickfig").glob("*")):
            if f.suffix in (".py", ".npz"):
                z.write(f, f"brickfig/{f.name}")
    (DIST / ".nojekyll").touch()
    with ProcessPoolExecutor(min(3, os.cpu_count())) as ex:
        for name, r in ex.map(example, ["penguin", "bunny", "robot"]):
            print(name, r["bricks"], "bricks, one piece:", r["connected"], "stands:", r["stands"])
