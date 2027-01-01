"""Command line.

    brickfig scan figure.glb -o out/
    brickfig photos front.jpg right.jpg back.jpg left.jpg -o out/
    brickfig photos --any-order *.jpg -o out/
    brickfig photos --view 0 a.jpg --view 45 b.jpg -o out/
"""
import argparse
import os
import sys
from . import pipeline, plan, sides
from .palette import default_palette, load_palette
from .parts import SYSTEMS
from .stock import Stock, read_stock


def parser():
    ap = argparse.ArgumentParser(prog="brickfig", description="Turn a 3D scan or photos of a figurine into a brick model with instructions.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-o", "--out", default="brickfig-out", help="output folder")
    common.add_argument("--name", help="name printed on the instructions")
    common.add_argument("--system", choices=list(SYSTEMS), default="nano")
    common.add_argument("--layers", type=int, default=24, help="height in layers (default 24)")
    common.add_argument("--wall", type=int, default=2, help="shell thickness in studs, 0 for solid")
    common.add_argument("--colours", type=int, default=10, help="most colours to use")
    common.add_argument("--stand", choices=["auto", "always", "never"], default="auto")
    common.add_argument("--effort", type=int, default=900, help="improvement rounds; more is slower and stronger")
    common.add_argument("--palette", help='JSON file of colours you can use: {"Red": "#C91A09", ...}')
    common.add_argument("--stock", help="CSV of bricks you own (Part,Color,Quantity); they are used first, and to-buy.csv lists the rest")
    common.add_argument("--only-stock", action="store_true",
                        help="use nothing but the bricks in --stock: colours are swapped and the model shrinks if needed")
    s = sub.add_parser("scan", parents=[common], help="start from .obj, .stl, .ply, .glb, or a .zip with textures")
    s.add_argument("file")
    s.add_argument("--up", choices=["y", "z"], help="which axis points up in the file")
    s.add_argument("--turn", type=float, default=0, help="degrees to turn the model so that it faces the front")
    p = sub.add_parser("photos", parents=[common], help="start from photos: front, right, back, left in that order")
    p.add_argument("files", nargs="*", help="up to four photos, in the order front, right side, back, left side")
    p.add_argument("--view", nargs=2, action="append", metavar=("DEGREES", "FILE"), default=[],
                   help="a photo from any direction: 0 front, 90 right, 180 back, 270 left")
    p.add_argument("--any-order", nargs="+", metavar="FILE", default=[],
                   help="photos in any order; the side each one shows is guessed and printed so you can check it")
    p.add_argument("--no-net", action="store_true", help="use outlines only, without the neural network")
    p.add_argument("--rembg", action="store_true", help="cut out the figure with the optional rembg package")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    if not 4 <= a.layers <= 80:
        sys.exit("--layers must be between 4 and 80")
    o = plan.Options(a.system, a.layers, a.wall, a.colours, stand=a.stand, effort=a.effort)
    say = lambda text, share: print(f"{text}...", file=sys.stderr)
    try:
        pal = load_palette(a.palette) if a.palette else default_palette()
        stock = None
        if a.stock:
            with open(a.stock, encoding="utf-8-sig") as f:
                stock = Stock(read_stock(f.read()), a.system, pal, a.only_stock)
            if not stock.start:
                sys.exit(f"none of the bricks in {a.stock} can be used with --system {a.system}")
        elif a.only_stock:
            sys.exit("--only-stock needs --stock")
        if a.cmd == "scan":
            folder = os.path.dirname(os.path.abspath(a.file))

            def read(n):
                path = os.path.join(folder, os.path.basename(n.replace("\\", "/")))
                return open(path, "rb").read() if os.path.isfile(path) else None

            with open(a.file, "rb") as f:
                data, name = f.read(), a.file
            if name.lower().endswith(".zip"):
                name, data, read = pipeline.zip_reader(data)
            model = pipeline.from_scan(name, data, o, pal, a.up, a.turn, read, say, stock)
            title = a.name or os.path.splitext(os.path.basename(a.file))[0]
        else:
            if len(a.files) > 4:
                sys.exit("give at most four photos in order, or use --view DEGREES FILE for each one")
            views = list(zip((0, 90, 180, 270), a.files)) + [(float(d), f) for d, f in a.view] + [(None, f) for f in a.any_order]
            if not views:
                sys.exit("give at least one photo")
            items = []
            for az, path in views:
                with open(path, "rb") as f:
                    data = f.read()
                if a.rembg:
                    from rembg import remove
                    data = remove(data)
                items.append((data, az, None))
            if a.any_order:
                items = pipeline.find_sides(items)
                print("sides: " + ", ".join(f"{os.path.basename(f)} = {sides.NAMES[round(az / 45) % 8]}"
                                            for (_, f), (_, az, _) in zip(views, items)))
                print("If one is wrong, give the right angles with --view.")
            model = pipeline.from_photos(items, o, pal, not a.no_net, say, stock)
            title = a.name or "Figurine"
    except (OSError, ValueError) as e:
        sys.exit(f"brickfig: {e}")
    os.makedirs(a.out, exist_ok=True)
    for fn, text in pipeline.outputs(model, title, stock).items():
        with open(os.path.join(a.out, fn), "w", encoding="utf-8") as f:
            f.write(text)
    r = model.report
    print(f"{r['bricks']} bricks, {r['size_mm'][0] / 10:.1f} x {r['size_mm'][1] / 10:.1f} x {r['size_mm'][2] / 10:.1f} cm, "
          f"shape match {r['shape_match']:.0%}")
    print(f"in one piece: {'yes' if r['connected'] else 'NO'}; stands: {'yes' if r['stands'] else 'NO'} "
          f"(tips at {r['balance']['tip_degrees']} degrees); held by one brick only: {r['weak']}")
    if stock:
        k = r["stock"]
        print(f"bricks you own: {k['used']}; to buy: {k['missing']}"
              + "".join(f"; {a} became {b}" for a, b in k["swaps"]))
        if "layers_wanted" in k:
            print(f"made {model.options.layers} layers tall instead of {k['layers_wanted']} to suit your bricks")
    print(f"open {os.path.join(a.out, 'instructions.html')}")


if __name__ == "__main__":
    main()
