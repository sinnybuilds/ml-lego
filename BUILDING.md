# What can I build?

The page at `site/build/` (online: <https://sinnybuilds.github.io/ml-lego/build/>) takes the bricks and colours you own
and shows what you can build: any letter or word, mini flowers, and small models, each with steps, a parts list and a
strength check. It is plain HTML and JavaScript. There is no account, server, paid service or AI behind it, and it needs
no build step.

Try it on your computer from the repository folder, then open <http://localhost:8000/build/>:

```
python -m http.server -d site
```

## Your brick list

A CSV file with the columns `Part,Color,Quantity`, the same as Rebrickable's. `Part` is the LEGO design number, and
`Color` is a Rebrickable colour id or name:

```
Part,Color,Quantity
3001,4,12
24866,Bright Pink,20
```

You can enter bricks by tapping on **My bricks**, or import a file. The list is saved only in your browser, under
`brickfig.stock`, and the figurine builder uses the same one. Use **Save a copy** to back it up or to move it to another device.
Until you add bricks, the page uses `site/build/sample.csv`.

## Where things are

| To change | Look in `site/build/` |
|---|---|
| Add or change something to build | `designs.js` |
| The shape of a letter | `letters.js` |
| The parts it knows, and other numbers for the same part | `catalog.js` |
| Colours, and which colours each part was made in | `data.js`, made by `tools/update_bricks.py` |
| How bricks and colours are chosen | `solver.js` (the score is `cost` in `fillShape`) |
| Does it hold together and stand up | `stability.js` |
| Step order | `steps.js` |
| Reading and writing brick lists | `bricks.js` |
| The page, 3D view and looks | `app.js`, `scene.js`, `index.html`, `build.css` |
| Running the solver in the background | `worker.js` |

## Add something to build

Draw it with letters in `designs.js`. This is the whole heart:

```js
{ id: "heart", name: "Heart", group: "things", about: "A standing heart.",
  roles: { X: role("Heart", "red"), "#": role("Stand", "any") },
  sizes: { "One size": () => front([
    ".XX.XX.",
    "XXXXXXX",
    "XXXXXXX",
    ".XXXXX.",
    "..XXX..",
  ], { foot: [5, 4] }) } },
```

- `front` is a picture seen from the front, one brick high per row and two studs thick. `plan` is a stack of layers seen from above.
- Each letter is a role. `"red"` names a list of colours in `LIKE`, best first.
- `cover` puts a flower on every stud; `plant` adds flowers on stalks.
- Studs only join a piece to what is directly above or below it, so each row must overlap the next, and a colour must
  not float beside another with nothing above or below it.

Then run the tests. They build every design and letter and fail if one is loose or falls over:

```
node --test tests/build.test.mjs
```

This needs only [Node](https://nodejs.org) 20 or newer, nothing else to install. GitHub also runs them on every push.

## What it knows about flower parts

- Flowers 24866 and 33291 press onto a stud, and a small hole underneath fits the tips of a flower stem.
- Stem 3741 presses onto a stud. Stem 24855 has a bar, so it needs a hollow stud: 85861 or 3062b.
- Leaves 32607 press onto a stud.

Other flower parts stay on your list but are not used yet. Sources: [BrickNerd](https://bricknerd.com/home/lush-landscaping-a-builders-guide-to-lego-foliage-3-20-25),
[New Elementary](https://www.newelementary.com/2017/12/new-2018-lego-flower-24866-plant-leaf-32607.html),
[The Rambling Brick](https://ramblingbrick.com/2024/10/27/what-plant-is-that-flower-history/) and the LDraw file of 3741.

## Limits

- It finds good answers, not always the best one. "2 pieces short" means it found no way, not that none exists.
- Ordinary bricks, plates, corners, 1 × 1 round parts and the flower parts above. No slopes, tiles or hinges yet.
- Brick weight and grip are typical values, so the strength check is a guide. None of the designs has been built by hand yet.
- Part and colour data come from [Rebrickable](https://rebrickable.com/downloads/).
