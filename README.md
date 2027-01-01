# Brickfig

Turn a figurine into a brick model you can build. Give it **photos** (front, right, back, left) or a **3D scan**
(`.glb`, `.ply`, `.obj`, `.stl`). It rebuilds the 3D shape, chooses bricks and colours, makes sure the model holds
together and stands up, and writes step-by-step instructions with a parts list.

It works with nano bricks (4 mm), LEGO bricks and LEGO plates, and follows the building rules in
[LEGO_RULES.md](LEGO_RULES.md).

## Use it in the browser

```
pip install -e .
python tools/build_site.py
python -m http.server -d dist
```

Open <http://localhost:8000>, then drop a bunch of photos or one 3D file anywhere on the page. The side each photo shows
is guessed, or read from file names such as `cat-back-left.jpg`. Check the guesses: a wrong side spoils the shape. One
photo is used for each of the eight sides.

Photos and scans stay on your device: the Python package itself runs inside the page.

### Put it online with GitHub Pages

1. **Settings > General > Change visibility**: make the repository public (free accounts cannot publish private ones).
2. **Settings > Pages > Source**: choose **GitHub Actions**.
3. **Settings > Secrets and variables > Actions > Variables**: add `PUBLISH_SITE` with the value `true`.
4. **Actions > Test and publish > Run workflow**.

## Use it from the command line

```
brickfig photos front.jpg right.jpg back.jpg left.jpg -o penguin/
brickfig photos --any-order *.jpg -o penguin/                     # works out the sides, then prints them
brickfig photos --view 0 a.jpg --view 45 b.jpg -o penguin/        # any angles
brickfig scan figure.glb --system lego --layers 30 -o figure/
```

The output folder holds:

| File | What it is |
|---|---|
| `instructions.html` | printable instructions: views, parts, and every step |
| `parts.csv` | shape, part number, colour and count |
| `model.ldr` | opens in BrickLink Studio and other LDraw programs (LEGO systems only) |
| `model.json` | the model as data, used by the web viewer |

Useful options: `--colours 6` for fewer colours, `--stock bricks.csv` to design with the bricks you own (see below),
`--palette mine.json` to use only colours you own, `--stand always`. See `brickfig photos --help`.

### Using the bricks you own

Give it a CSV with the columns `Part`, `Color` and `Quantity`, which is what Rebrickable exports. Colours can be numbers or
names. For nano bricks, which have no part numbers, write the shape, such as `2x4` or `corner`. An example is
[site/sample-bricks.csv](site/sample-bricks.csv).

- **Mine first** (`--stock bricks.csv`) uses your bricks where they fit, keeps the true colours, and writes the rest to
  `to-buy.csv`, in the same format.
- **Only mine** (`--stock bricks.csv --only-stock`) uses nothing else. Colours become the closest ones you own, with
  different areas kept apart. Hidden bricks take whatever colour is spare. If there are still too few bricks, the model is
  made smaller until it fits.

On the website the list is kept in your browser, not sent anywhere. Only plain bricks (or plates, for the plates setting)
are used; slopes, tiles and special parts in the list are ignored.

### Taking good photos

- Plain backdrop that differs from the figurine, soft light, space on all sides.
- Camera level with the middle of the figurine, a step back rather than close up.
- "Right" is the side where the figurine's nose points **left** in the picture.
- If the cut-out is wrong, use a PNG with the background removed, or `--rembg` (`pip install rembg`).

## How it works

1. **Shape.** Scans are filled by casting rays along three axes, which copes with open bases, hollow prints and
   flipped triangles. Photos go through **PhotoNet**, a small neural network (`brickfig/net.py`) that reads features
   from every photo and predicts which points in space are inside the figure. The outlines then trim the result.
2. **Colour.** Shading is separated from paint, matched to real brick colours in a perceptual colour space, and
   smoothed while keeping small details such as eyes.
3. **Bricks.** The figure becomes a hollow shell two studs thick. Each layer is tiled so that bricks overlap the
   seams below, then a local search rebuilds small patches wherever that makes the model stronger.
4. **Strength.** Loose pieces are bridged, thin necks are thickened, and a stand is added if it would tip over. The
   report lists the weak spots that remain.
5. **Instructions.** Bricks are ordered so that each one grips something already placed.

### How good is it?

Tested on four well-known 3D models that PhotoNet never saw, photographed by a virtual camera, rebuilt 24 layers tall
and compared with the original (overlap, where 1.00 is a perfect match):

| Model | 1 photo: outlines only | 1 photo: PhotoNet | 4 photos: outlines only | 4 photos: PhotoNet |
|---|---|---|---|---|
| Stanford bunny | 0.43 | **0.63** | 0.65 | **0.75** |
| Teapot | 0.55 | **0.86** | 0.62 | **0.80** |
| Bust | 0.47 | **0.63** | 0.65 | **0.76** |
| Dragon | 0.28 | **0.48** | 0.44 | **0.52** |

Rounded, chunky figures work best. Thin or tangled shapes such as the dragon lose detail, so use a scan for those.
One photo leaves the depth to guesswork: the example penguin comes out well, the example bunny does not (0.43).
Boxy figures gain nothing over plain outlines (the example robot scores 0.74 against 0.78). These tests used rendered
pictures, not real phone photos.

### How good are the side guesses?

With all four sides given, 98% of photos of unseen made-up figures get the right side (87% with seven photos from random
angles). On two real 3D models in plain grey or one colour, it is much less sure: nearly always right for four photos of
the bunny, about half right for the bust. Clear eyes and a coloured face help. Real phone photos are untested, so check.

### For harder figures: large 3D models

PhotoNet is small enough to run in a browser and was trained only on simple procedural figures, so fine detail and
unusual poses come out simplified. For more detail, make a 3D file with a large image-to-3D model and give that to
`brickfig scan`. These need an NVIDIA GPU or their online demo:

- [Pixal3D](https://github.com/TencentARC/Pixal3D) (MIT licence; accepts one or several views; writes `.glb`)
- [Hunyuan3D-2](https://github.com/Tencent/Hunyuan3D-2) (has a multi-view model; about 6 GB of GPU memory for shape
  and 16 GB with textures; check its licence)

A phone scanning app that exports `.glb`, `.ply` or `.obj` also works well.

## Known limits

- Bricks only: no slopes, sideways studs or hinges yet.
- LEGO part numbers are real, but not every part is made in every colour. Check before ordering.
- Nano brick colours are approximated with LEGO colour names.
- Strength figures use typical brick weight and grip, not measurements.

## Development

```
pip install -e ".[dev]" && pytest
```

Retrain the network (needs PyTorch; about 50 minutes on a 4-core CPU):

```
python training/make_data.py --out /tmp/photonet --count 8000
python training/train.py --data /tmp/photonet --steps 7000 --batch 16 --points 768
python training/make_data.py --out /tmp/sidenet --count 10000 --faces
python training/train_sides.py --data /tmp/sidenet
python training/evaluate.py some-model.obj
```

No computer for that? GitHub can do it: see [MAINTAINING.md](MAINTAINING.md), which also explains where everything is.

LEGO is a trademark of the LEGO Group, which does not sponsor or endorse this project.
