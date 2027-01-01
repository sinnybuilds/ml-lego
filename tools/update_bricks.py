"""Refresh site/build/data.js: the colour table, and which colours each part was really made in.

Only needed when new LEGO colours come out. Download colors.csv and inventory_parts.csv from
https://rebrickable.com/downloads/ (free, no account), unzip them into one folder, then run:

    python tools/update_bricks.py that-folder
"""
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "site" / "build"


def rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


if __name__ == "__main__":
    src = Path(sys.argv[1])
    wanted = set(re.findall(r'^\s*\["(\w+)"', (OUT / "catalog.js").read_text(encoding="utf-8"), re.M))
    made, used = defaultdict(lambda: defaultdict(int)), defaultdict(int)
    for r in rows(src / "inventory_parts.csv"):
        c, n = int(r["color_id"]), int(r["quantity"])
        used[c] += n
        if r["part_num"] in wanted:
            made[r["part_num"]][c] += n
    skip = re.compile(r"modulex|duplo|fabuland|ho |\[|unknown", re.I)
    colours = [[int(r["id"]), r["name"], "#" + r["rgb"].upper(), int(r["is_trans"].lower() in ("t", "true", "1") or "trans" in r["name"].lower())]
               for r in rows(src / "colors.csv") if 0 <= int(r["id"]) < 9999 and not skip.search(r["name"])]
    colours = sorted((c for c in colours if used[c[0]] > 300), key=lambda c: -used[c[0]])
    keep = {c[0] for c in colours}
    table = {p: sorted(c for c, n in made[p].items() if c in keep and n >= 5) for p in sorted(made)}
    lines = ["// Made by tools/update_bricks.py from Rebrickable's public data. Do not edit by hand.",
             "// [Rebrickable colour id, name, hex, see-through], most common first.",
             "export const COLOURS = [", *(f"  {json.dumps(c)}," for c in colours), "];",
             "// Part number -> colours it was made in.", "export const MADE = {",
             *(f'  "{p}": {json.dumps(c, separators=(",", ":"))},' for p, c in table.items()), "};", ""]
    (OUT / "data.js").write_text("\n".join(lines), encoding="utf-8")
    print(len(colours), "colours,", len(table), "parts; not found:", sorted(wanted - set(table)) or "none")
