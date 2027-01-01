// Tests for the "What can I build?" page. Run: node --test tests/build.test.mjs (needs only Node 20 or newer).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { PARTS, COLOUR, wasMade, canonical, colourId } from "../site/build/catalog.js";
import { readBricks, writeBricks, merge, total } from "../site/build/bricks.js";
import { DESIGNS, STYLES, letter } from "../site/build/designs.js";
import { GLYPHS, spell } from "../site/build/letters.js";
import { solve, plenty, isReady } from "../site/build/solver.js";
import { report } from "../site/build/stability.js";
import { steps, partsList } from "../site/build/steps.js";
import { word } from "../site/build/worker.js";

const PLENTY = plenty();
const SAMPLE = readBricks(readFileSync(new URL("../site/build/sample.csv", import.meta.url), "utf8")).stock;
const cellsOf = (p) => p.cells.flatMap(([a, b]) => Array.from({ length: p.h }, (_, k) => `${p.x + a},${p.y + b},${p.z + k}`));

/** Check a result from its pieces alone, without using the solver's own bookkeeping. */
function check(design, size, r, stock, name) {
  const made = design.sizes[size](), want = Array.isArray(made) ? made : made.cells, sprays = made.sprays ?? [];
  // Every cell filled exactly once, by the right role.
  const filled = new Map();
  for (const p of r.pieces.filter((q) => q.role !== "spray")) for (const c of cellsOf(p)) {
    assert.ok(!filled.has(c), `${name}: two pieces share ${c}`);
    filled.set(c, p.role);
  }
  for (const c of want) {
    const k = `${c.x},${c.y},${c.z}`;
    if (!design.roles[c.r].optional) assert.equal(filled.get(k), c.r, `${name}: ${k}`);
    filled.delete(k);
  }
  assert.equal(filled.size, 0, `${name}: pieces outside the shape`);
  for (const s of sprays) assert.equal(r.pieces.filter((p) => p.x === s.x && p.y === s.y && p.slot !== undefined).length, 3, `${name}: three flowers per stem`);
  // No more pieces than you own.
  const used = new Map();
  for (const p of r.pieces) if (!p.missing) used.set(`${p.part}|${p.colour}`, (used.get(`${p.part}|${p.colour}`) ?? 0) + 1);
  for (const [k, n] of used) assert.ok(n <= (stock.get(k) ?? 0), `${name}: uses ${n} of ${k}`);
  // Pieces to buy must really have been made in that colour.
  for (const p of r.pieces) if (p.missing) assert.ok(wasMade(p.part, p.colour), `${name}: ${p.part} was never made in ${COLOUR.get(p.colour)?.name}`);
  if (!isReady(r)) return;
  // One piece, worked out again from touching studs.
  const solid = r.pieces.filter((p) => p.slot === undefined), at = new Map();
  solid.forEach((p, i) => cellsOf(p).forEach((c) => at.set(c, i)));
  const seen = new Set([0]), todo = [0];
  while (todo.length) {
    const p = solid[todo.pop()];
    for (const [a, b] of p.cells) for (const z of [p.z - 1, p.z + p.h]) {
      const j = at.get(`${p.x + a},${p.y + b},${z}`);
      if (j !== undefined && !seen.has(j)) { seen.add(j); todo.push(j); }
    }
  }
  assert.equal(seen.size, solid.length, `${name}: some pieces are loose`);
  const rep = report(r.pieces);
  assert.ok(rep.onePiece && rep.stands && rep.tipDegrees >= 7, `${name}: tips at ${rep.tipDegrees}`);
  // Steps: every piece once, each gripping something already there.
  const order = steps(r.pieces), all = order.flatMap((s) => s.pieces);
  assert.deepEqual([...all].sort((a, b) => a - b), r.pieces.map((_, i) => i), `${name}: steps`);
  assert.ok(!order.some((s) => /nothing to grip/.test(s.note)), name);
}

test("every build holds together when there are enough bricks", () => {
  for (const d of DESIGNS) for (const size in d.sizes) {
    const r = solve(d, size, PLENTY, { effort: 60 });
    assert.ok(isReady(r), `${d.id} ${size}: ${r.missing} missing, ${r.groups} groups`);
    check(d, size, r, PLENTY, `${d.id} ${size}`);
  }
});

test("every letter holds together in every style", () => {
  for (const style in STYLES) for (const g in GLYPHS) {
    const d = letter(g, style), r = solve(d, "One size", PLENTY, { effort: 60, key: `${style}/${g}` });
    assert.ok(isReady(r), `${g} ${style}: ${r.missing} missing, ${r.groups} groups`);
    check(d, "One size", r, PLENTY, `${g} ${style}`);
  }
});

test("with few bricks it uses only what you own and says what is missing", () => {
  const half = new Map([...SAMPLE].map(([k, n]) => [k, n >> 1])), red = new Map([["3001|4", 3], ["3004|4", 2], ["999xyz|4", 50]]);
  for (const stock of [SAMPLE, half, red, new Map()]) for (const d of DESIGNS) {
    const size = Object.keys(d.sizes)[0], r = solve(d, size, stock, { effort: 15 });
    check(d, size, r, stock, `${d.id} ${size}`);
    if (!stock.size) assert.equal(r.missing, r.pieces.length);
  }
});

test("most ideas can be built from the sample bricks", () => {
  const ok = DESIGNS.filter((d) => Object.keys(d.sizes).some((s) => isReady(solve(d, s, SAMPLE, { effort: 50 }))));
  assert.ok(ok.length >= DESIGNS.length * 0.8, `${ok.length} of ${DESIGNS.length}`);
});

test("both kinds of flower stem work", () => {
  const posy = DESIGNS.find((d) => d.id === "stem-posy"), base = [["3003|70", 1], ["3022|70", 1], ["24866|29", 3]];
  assert.ok(isReady(solve(posy, "1 stem", new Map([...base, ["3741|2", 1]]))));
  assert.ok(isReady(solve(posy, "1 stem", new Map([...base, ["24855|2", 1], ["85861|2", 1]]))));
  assert.ok(isReady(solve(posy, "1 stem", new Map([...base, ["24855|2", 1], ["3062b|2", 1]]))));
  // A bar cannot be pushed into a solid stud, so a stem with a bar needs one of those two.
  assert.equal(solve(posy, "1 stem", new Map([...base, ["24855|2", 1], ["6141|2", 5]])).missing, 1);
});

test("a word never uses the same brick twice", () => {
  for (const colour of [null, "same", 1]) {
    const r = word("ABBA ♥ 2", "stand", SAMPLE, colour, 30), used = partsList(r.pieces);
    assert.deepEqual(r.letters.map((l) => l.char), ["A", "B", "B", "A", "♥", "2"]);
    for (const p of used) assert.ok(p.count - p.missing <= (SAMPLE.get(`${p.part}|${p.colour}`) ?? 0), `${p.part} ${p.colour}`);
    assert.deepEqual(r.steps.flatMap((s) => s.pieces).sort((a, b) => a - b), r.pieces.map((_, i) => i));
  }
  assert.equal(word("?!", "stand", SAMPLE, null).pieces.length, 0);
  assert.deepEqual(spell("i <3 u"), ["I", "♥", "U"]);
});

test("the same bricks always give the same answer", () => {
  const go = () => JSON.stringify(solve(DESIGNS[0], "Large", SAMPLE).pieces);
  assert.equal(go(), go());
});

test("brick lists: names, other moulds, repeats, spreadsheets and mistakes", () => {
  const { stock, problems } = readBricks('\ufeffPart,Color,Quantity,Is Spare\r\n3001,4,2,False\r\n3001a,Red,1,True\r\n3065,light bluish grey,3\r\n3005,330,1\r\n"odd,part",4,2\r\n3005,Blurple,1\r\n3005,4,lots\r\n3005,4,0\r\n');
  assert.deepEqual([...stock], [["3001|4", 3], ["3004|71", 3], ["3005|326", 1], ["odd,part|4", 2]]);
  assert.equal(problems.length, 2);
  assert.deepEqual([...readBricks(writeBricks(stock)).stock], [...stock]);
  assert.equal(total(readBricks("quantity;part_num;colour\n4;3003;Blue").stock), 4);
  assert.equal(total(readBricks("Part\tColour\tQty\n3003\tBlue\t4").stock), 4);
  assert.equal(merge(stock, stock).get("3001|4"), 6);
  // A list saved by the figurine builder may use shape names, or colours this page does not know: nothing is lost.
  const other = readBricks("Shape,Colour,Count\n2x4,Red,5\n3001,Mystery,3\n");
  assert.equal(writeBricks(other.stock, other.unread), "Part,Color,Quantity\n2x4,4,5\n3001,Mystery,3\n");
  assert.throws(() => readBricks("hello"), /columns/);
  assert.equal(canonical("4073"), "6141");
  assert.equal(colourId("353"), 1050);
  assert.ok([...PARTS.keys()].every((p) => canonical(p) === p));
});

test("if your bricks cannot hold a shape together, it asks for a piece that can", () => {
  // Three studs in a row made of 1 x 2 bricks always leave one loose; a longer brick fixes that.
  const r = word("I", "stand", new Map([["3004|4", 40], ["3005|4", 40]]), null);
  assert.ok(r.missing > 0 && r.missing <= 2, `${r.missing} missing`);
  assert.ok(r.letters[0].groups === 1);
});
