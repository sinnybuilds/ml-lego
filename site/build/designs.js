// The things you can build. Each design is a drawing in letters; the solver works out which bricks fill it.
//
// front([...rows])  a picture seen from the front. Every row is one brick high, the last row is the bottom.
// plan([...])       a stack of layers seen from above, bottom layer first. The last row of a layer is its front.
//                   layer(h, [...rows]) is h plates high (3 plates = 1 brick).
//
// A letter stands for a role (see `roles` in each design); "." is empty. A role says which colours suit it. The
// solver picks a colour you own, so a red heart can come out pink. BUILDING.md explains how to add a design.
import { GLYPHS } from "./letters.js";

// ------------------------------------------------------------ colours that suit a role, best first
export const LIKE = {
  green: [10, 2, 288, 27, 326, 378, 158],
  wood: [70, 308, 484, 28, 84, 19, 6, 92],
  pot: [484, 70, 84, 15, 19, 28, 72, 71, 1, 73],
  petal: [29, 5, 30, 31, 15, 191, 226, 14, 4, 25, 26, 85, 212, 322, 1050, 351, 73, 320, 78, 323],
  red: [4, 320, 29, 5, 26, 1050, 25],
  pink: [29, 5, 351, 1050, 26, 30, 31, 4],
  yellow: [14, 191, 226, 25, 1062],
  orange: [25, 191, 484, 14, 1136],
  white: [15, 19, 78, 71, 226, 31],
  dark: [0, 72, 308, 272, 70],
  grey: [71, 72, 7, 15, 8],
  blue: [1, 73, 322, 321, 272, 212, 3],
  brown: [70, 84, 28, 484, 19, 308, 92],
  any: [],
};
const ROUND = ["3062b", "6141", "85861"];
const STALK = [...ROUND, "3005", "3024"];
const BLOOM = ["24866", "33291"];

/** role(label, colours, extras). extras.parts: only these parts; optional: leave out if you have none;
 *  mix: several colours at once; not: never the same colour as that role. */
const role = (label, like, extras = {}) => ({ label, like, ...extras });
const stalk = role("Stalks", "green", { parts: STALK });
const leafy = role("Leaves", "green", { parts: ["32607", ...ROUND, "3024"], prefer: "32607" });
const bloom = role("Flowers", "petal", { parts: BLOOM, mix: true });

// ------------------------------------------------------------ drawing helpers
const layer = (h, rows) => ({ h, rows });
const fill = (ch, w, d) => Array.from({ length: d }, () => ch.repeat(w));

export function plan(layers) {
  const cells = [];
  let z = 0;
  for (const { h, rows } of layers) {
    rows.forEach((row, j) => [...row].forEach((ch, x) => {
      if (ch !== ".") for (let k = 0; k < h; k++) cells.push({ x, y: rows.length - 1 - j, z: z + k, r: ch });
    }));
    z += h;
  }
  return cells;
}

/** face: {E: "Y"} paints E on the front only, with Y behind it. foot: [width, depth] adds a base under it. */
export function front(rows, { depth = 2, face = {}, foot = null, footRole = "#" } = {}) {
  const cells = [], w = Math.max(...rows.map((r) => r.length));
  const base = foot ? 2 : 0, fx = foot ? Math.floor((w - foot[0]) / 2) : 0, fy = foot ? Math.floor((foot[1] - depth) / 2) : 0;
  if (foot) for (let x = 0; x < foot[0]; x++) for (let y = 0; y < foot[1]; y++)
    for (let z = 0; z < 2; z++) cells.push({ x: x + fx, y: y - fy, z, r: footRole });
  rows.forEach((row, j) => [...row].forEach((ch, x) => {
    if (ch === ".") return;
    for (let y = 0; y < depth; y++) for (let k = 0; k < 3; k++)
      cells.push({ x, y, z: base + (rows.length - 1 - j) * 3 + k, r: y > 0 && face[ch] ? face[ch] : ch });
  }));
  return cells;
}

const topOf = (cells) => {
  const top = new Map();
  for (const c of cells) top.set(`${c.x},${c.y}`, Math.max(top.get(`${c.x},${c.y}`) ?? 0, c.z + 1));
  return (x, y) => top.get(`${x},${y}`) ?? 0;
};

/** Plant flowers on the studs of a base. each: [x, y, stalk height in plates, leaf on the stalk?] */
function plant(cells, flowers) {
  const top = topOf(cells), out = [...cells];
  for (const [x, y, h, leaf] of flowers) {
    const z0 = top(x, y);
    for (let k = 0; k < h; k++) out.push({ x, y, z: z0 + k, r: leaf && k === h - 1 ? "l" : "s" });
    out.push({ x, y, z: z0 + h, r: "f" });
  }
  return out;
}
/** A flower on every stud where test(x, y) holds. */
function cover(cells, test = () => true) {
  const seen = new Set(), at = [];
  for (const c of cells) if (!seen.has(`${c.x},${c.y}`)) { seen.add(`${c.x},${c.y}`); if (test(c.x, c.y)) at.push([c.x, c.y, 0]); }
  return plant(cells, at);
}
const round = (ch, n) => fill(ch, n, n).map((r, j) => (j === 0 || j === n - 1 ? "." + r.slice(2) + "." : r));
const pad = (rows, n, w) => [...fill(".", w, n), ...rows.map((r) => ".".repeat(n) + r + ".".repeat(w - r.length - n)), ...fill(".", w, n)];

// ------------------------------------------------------------ the builds
const FLOWERS = { f: bloom, s: stalk, l: leafy };
const potRoles = { O: role("Pot", "pot"), D: role("Soil", "wood"), ...FLOWERS };

const pots = {
  Small: () => plant(plan([layer(3, fill("O", 2, 2)), layer(1, fill("D", 2, 2))]), [[0, 0, 3], [1, 1, 6]]),
  Medium: () => plant(plan([layer(3, fill("O", 3, 3)), layer(1, fill("D", 3, 3))]), [[0, 0, 3], [2, 0, 4], [1, 1, 7], [0, 2, 9, true], [2, 2, 6]]),
  Large: () => plant(plan([layer(3, fill("O", 4, 4)), layer(1, fill("D", 4, 4))]),
    [[0, 0, 1], [1, 0, 3], [3, 0, 2], [0, 2, 6], [2, 1, 5], [3, 2, 7], [1, 3, 9], [3, 3, 11, true], [0, 3, 12, true]]),
};
const box = (n) => () => plant(plan([layer(3, fill("O", n, 2)), layer(1, fill("D", n, 2))]),
  Array.from({ length: n }, (_, x) => (x % 2 ? [x, 0, 1 + (x % 4)] : [x, 1, 4 + (x % 3) * 2])));
const meadow = (w, d) => () => {
  const flowers = [], lift = [0, 3, 1, 0, 4, 1, 0, 3];
  for (let y = 0; y < d; y++) for (let x = 0; x < w; x++) if ((x + y) % 2 === 0) flowers.push([x, y, lift[(x * 5 + y * 3) % 8]]);
  return plant(plan([layer(2, fill("G", w, d))]), flowers);
};
const ring = (n, hole) => layer(2, (n > 4 ? round("G", n) : fill("G", n, n)).map((r, j) => [...r].map((c, x) => {
  const a = (n - hole) / 2;
  return x >= a && x < n - a && j >= a && j < n - a ? "." : c;
}).join("")));
const sprays = (w, d, at) => () => {
  const base = plan([layer(3, fill("O", w, d)), layer(1, fill("D", w, d))]);
  return { cells: base, sprays: at.map(([x, y]) => ({ x, y, z: 4 })) };
};
const HEART = [".XX.XX.", "XXXXXXX", "XXXXXXX", ".XXXXX.", "..XXX.."];

export const DESIGNS = [
  // ---- flower parts
  { id: "flower-pot", name: "Flower pot", group: "flowers", about: "Flowers on stalks of different heights, planted in a little pot.",
    roles: potRoles, sizes: pots },
  { id: "stem-posy", name: "Stem posy", group: "flowers", about: "Uses up flower stems: each one holds three flowers.",
    roles: { O: role("Pot", "pot"), D: role("Soil", "wood") }, heads: role("Flowers", "petal", { mix: true }), stems: role("Stems", "green"),
    sizes: { "1 stem": sprays(2, 2, [[0, 0]]), "2 stems": sprays(4, 2, [[0, 0], [3, 1]]), "4 stems": sprays(4, 4, [[0, 0], [3, 0], [0, 3], [3, 3]]) } },
  { id: "window-box", name: "Window box", group: "flowers", about: "A row of flowers for a shelf or a windowsill.",
    roles: potRoles, sizes: { Short: box(4), Medium: box(6), Long: box(8) } },
  { id: "meadow", name: "Flower meadow", group: "flowers", about: "A patch of grass full of flowers. Good for using up a lot of them.",
    roles: { G: role("Grass", "green"), ...FLOWERS }, sizes: { Small: meadow(4, 4), Medium: meadow(6, 6), Large: meadow(8, 8) } },
  { id: "flower-heart", name: "Flower heart", group: "flowers", about: "A flat heart with a flower on every stud.",
    roles: { X: role("Heart", "any"), ...FLOWERS },
    sizes: { Small: () => cover(plan([layer(2, GLYPHS["♥"])])), Large: () => cover(plan([layer(2, HEART)])) } },
  { id: "wreath", name: "Flower wreath", group: "flowers", about: "A ring of flowers to hang up or lay around a candle holder.",
    roles: { G: role("Ring", "green"), ...FLOWERS },
    sizes: { Small: () => cover(plan([ring(4, 2)])), Medium: () => cover(plan([ring(6, 2)]), (x, y) => (x + y) % 2 === 0), "Medium, full": () => cover(plan([ring(6, 2)])) } },
  { id: "flower-cake", name: "Flower cake", group: "flowers", about: "A cake with icing and flowers around the edge.",
    roles: { C: role("Cake", "brown"), I: role("Icing", "pink", { not: "C" }), ...FLOWERS },
    sizes: {
      "One tier": () => cover(plan([layer(3, round("C", 4)), layer(1, round("I", 4))]), (x, y) => x % 3 === 0 || y % 3 === 0),
      "Two tiers": () => cover(plan([layer(3, round("C", 6)), layer(1, round("I", 6)), layer(3, pad(round("C", 4), 1, 6)), layer(1, pad(round("I", 4), 1, 6))]),
        (x, y) => (x + y) % 2 === 0),
    } },
  { id: "blossom-tree", name: "Blossom tree", group: "flowers", about: "A clipped round tree in bloom.",
    roles: { O: role("Pot", "pot"), W: role("Trunk", "wood"), G: role("Leaves", "green"), ...FLOWERS },
    sizes: { "One size": () => cover(plan([layer(3, fill("O", 4, 4)), layer(1, fill("O", 4, 4)), layer(6, pad(fill("W", 2, 2), 1, 4)),
      layer(3, round("G", 4)), layer(3, fill("G", 4, 4)), layer(3, round("G", 4))])) } },
  { id: "flower-arch", name: "Flower arch", group: "flowers", about: "A garden arch with flowers along the top.",
    roles: { B: role("Arch", "white"), ...FLOWERS },
    sizes: {
      Small: () => cover(front(["BBBBBB", "BBBBBB", "BB..BB", "BB..BB", "BB..BB"]), (x, y) => (x + y) % 2 === 0),
      Large: () => cover(front(["BBBBBBBB", "BBBBBBBB", "BB....BB", "BB....BB", "BB....BB", "BB....BB"])),
    } },
  // ---- flowers from ordinary bricks
  { id: "tulip", name: "Brick tulip", group: "flowers", about: "No flower parts needed, only ordinary bricks.",
    roles: { P: role("Petals", "petal"), G: role("Stalk", "green"), O: role("Pot", "pot") },
    sizes: { "One size": () => front(["P.P.P", "PPPPP", "PPPPP", ".PPP.", "..G..", ".GGG.", "..G..", ".OOO.", ".OOO."], { foot: [5, 4], footRole: "O" }) } },
  { id: "daisy", name: "Brick daisy", group: "flowers", about: "A big round flower from ordinary bricks.",
    roles: { P: role("Petals", "white"), Y: role("Centre", "yellow", { not: "P" }), G: role("Stalk", "green"), O: role("Pot", "pot") },
    sizes: { "One size": () => front(["..PPP..", ".PPPPP.", "PPYYYPP", "PPYYYPP", ".PPPPP.", "..PPP..", "...G...", "..GGG..", "..OOO..", "..OOO.."], { foot: [5, 4], footRole: "O" }) } },
  { id: "cactus", name: "Cactus", group: "flowers", about: "Hard to kill.",
    roles: { P: role("Flower", "pink"), G: role("Cactus", "green"), O: role("Pot", "pot") },
    sizes: { "One size": () => front(["...P...", "..GGG..", "G.GGG.G", "G.GGG.G", "GGGGGGG", "..GGG..", ".OOOOO.", "..OOO.."], { foot: [5, 4], footRole: "O" }) } },
  // ---- other small things
  { id: "heart", name: "Heart", group: "things", about: "A standing heart.",
    roles: { X: role("Heart", "red"), "#": role("Stand", "any") }, sizes: { "One size": () => front(HEART, { foot: [5, 4] }) } },
  { id: "penguin", name: "Little penguin", group: "things", about: "A small standing penguin.",
    roles: { K: role("Body", "dark"), W: role("Belly", "white", { not: "K" }), E: role("Eyes", "dark", { not: "W" }), O: role("Beak and feet", "orange", { not: "W" }) },
    sizes: { "One size": () => front(["..KKKK..", ".KWWWWK.", ".KEWWEK.", ".KWOOWK.", "KKKWWKKK", "K.KWWK.K", ".KKWWKK.", ".OO..OO."], { depth: 3, face: { W: "K", E: "K" } }).map((c) => (c.r === "O" && c.z > 2 && c.y > 0 ? { ...c, r: "K" } : c)) } },
  { id: "duck", name: "Duck", group: "things", about: "A rubber duck for a desk.",
    roles: { Y: role("Duck", "yellow"), E: role("Eye", "dark", { not: "Y" }), O: role("Beak", "orange", { not: "Y" }) },
    sizes: { "One size": () => front(["..YYY....", "..YEY...Y", "OOYYY..YY", ".YYYYYYYY", ".YYYYYYYY", "..YYYYYY."]) } },
  { id: "cat", name: "Cat", group: "things", about: "A cat face that stands on its own.",
    roles: { X: role("Cat", "orange"), E: role("Eyes", "dark", { not: "X" }), N: role("Nose", "pink", { not: "X" }) },
    sizes: { "One size": () => front(["X......X", "XX....XX", "XXXXXXXX", "XXEXXEXX", "XXXNNXXX", "XXXXXXXX", ".XXXXXX."], { face: { E: "X", N: "X" } }) } },
  { id: "bunny", name: "Bunny", group: "things", about: "Long ears, small nose.",
    roles: { X: role("Bunny", "white"), E: role("Eyes", "dark", { not: "X" }), N: role("Nose", "pink", { not: "X" }) },
    sizes: { "One size": () => front([".X..X.", ".X..X.", "XXXXXX", "XEXXEX", "XXNNXX", "XXXXXX", ".XXXX."], { face: { E: "X", N: "X" } }) } },
  { id: "mushroom", name: "Mushroom", group: "things", about: "A spotty toadstool with a face.",
    roles: { R: role("Cap", "red"), W: role("Spots", "white", { not: "R" }), C: role("Stem", "white", { not: "R" }), E: role("Eyes", "dark", { not: "C" }) },
    sizes: { "One size": () => front(["..RRRR..", ".RWRRWR.", "RRRRRRRR", "..CCCC..", "..ECCE..", "..CCCC.."], { face: { E: "C", W: "R" } }) } },
  { id: "house", name: "Tiny house", group: "things", about: "A house with a door and a window.",
    roles: { R: role("Roof", "red"), W: role("Walls", "white", { not: "R" }), B: role("Window", "blue", { not: "W" }), D: role("Door", "wood", { not: "W" }) },
    sizes: { "One size": () => front(["...RR...", "..RRRR..", ".RRRRRR.", "RRRRRRRR", ".WWWWWW.", ".WBWWDW.", ".WWWWDW."], { depth: 3, face: { B: "W", D: "W" } }) } },
  { id: "christmas-tree", name: "Christmas tree", group: "things", about: "A little tree with a star on top.",
    roles: { S: role("Star", "yellow"), G: role("Tree", "green"), W: role("Trunk", "wood") },
    sizes: { "One size": () => front(["...S...", "..GGG..", ".GGGGG.", "..GGG..", ".GGGGG.", "GGGGGGG", "..WWW.."], { foot: [5, 4], footRole: "W" }) } },
  { id: "rainbow", name: "Rainbow", group: "things", about: "Four colours with a cloud at each end.",
    roles: { R: role("Outside", "red"), O: role("Second", "orange", { not: "R" }), Y: role("Third", "yellow", { not: "O" }), G: role("Inside", "green"), W: role("Clouds", "white") },
    sizes: { "One size": () => front(["RRRRRRRR", "ROOOOOOR", "ROYYYYOR", "ROYGGYOR", "ROYGGYOR", "WWW..WWW"]) } },
];

// ------------------------------------------------------------ letters
const letterRoles = { X: role("Letter", "any"), "#": role("Stand", "any"), ...FLOWERS };
/** Does a picture of this shape stand up by itself? Its middle must be well inside its bottom row. */
function steady(rows) {
  const xs = (r) => [...r].flatMap((c, x) => (c === "." ? [] : [x + 0.5]));
  const all = rows.flatMap(xs), mid = all.reduce((a, b) => a + b, 0) / all.length, foot = xs(rows.at(-1));
  return Math.min(mid - foot[0] + 0.5, foot.at(-1) + 0.5 - mid) >= 0.8;
}
export const STYLES = {
  stand: { name: "Standing", about: "Two studs thick", make: (g) => front(g, { foot: steady(g) ? null : [Math.max(4, g[0].length), 2] }) },
  slim: { name: "Slim", about: "One stud thick, on a stand", make: (g) => front(g, { depth: 1, foot: [Math.max(4, g[0].length), 3] }) },
  flat: { name: "Flat", about: "Lies down, two plates thick", make: (g) => plan([layer(2, g)]) },
  bloom: { name: "In bloom", about: "Flat, with a flower on every stud", make: (g) => cover(plan([layer(2, g)])) },
};
export const letter = (ch, style) => ({ id: `letter-${ch}`, name: ch, group: "letters", roles: letterRoles,
  sizes: { "One size": () => STYLES[style].make(GLYPHS[ch]) } });
