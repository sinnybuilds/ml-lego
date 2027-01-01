// Every part the builds can use. To add one, add a line here and run tools/update_bricks.py.
import { COLOURS, MADE } from "./data.js";

// [Rebrickable part number, name, kind, short side, long side, height in plates]
const TABLE = [
  ["3005", "Brick 1 × 1", "box", 1, 1, 3],
  ["3004", "Brick 1 × 2", "box", 1, 2, 3],
  ["3622", "Brick 1 × 3", "box", 1, 3, 3],
  ["3010", "Brick 1 × 4", "box", 1, 4, 3],
  ["3009", "Brick 1 × 6", "box", 1, 6, 3],
  ["3008", "Brick 1 × 8", "box", 1, 8, 3],
  ["3003", "Brick 2 × 2", "box", 2, 2, 3],
  ["3002", "Brick 2 × 3", "box", 2, 3, 3],
  ["3001", "Brick 2 × 4", "box", 2, 4, 3],
  ["2456", "Brick 2 × 6", "box", 2, 6, 3],
  ["3007", "Brick 2 × 8", "box", 2, 8, 3],
  ["2357", "Corner brick 2 × 2", "corner", 2, 2, 3],
  ["3024", "Plate 1 × 1", "box", 1, 1, 1],
  ["3023", "Plate 1 × 2", "box", 1, 2, 1],
  ["3623", "Plate 1 × 3", "box", 1, 3, 1],
  ["3710", "Plate 1 × 4", "box", 1, 4, 1],
  ["3666", "Plate 1 × 6", "box", 1, 6, 1],
  ["3460", "Plate 1 × 8", "box", 1, 8, 1],
  ["3022", "Plate 2 × 2", "box", 2, 2, 1],
  ["3021", "Plate 2 × 3", "box", 2, 3, 1],
  ["3020", "Plate 2 × 4", "box", 2, 4, 1],
  ["3795", "Plate 2 × 6", "box", 2, 6, 1],
  ["3034", "Plate 2 × 8", "box", 2, 8, 1],
  ["2420", "Corner plate 2 × 2", "corner", 2, 2, 1],
  ["11212", "Plate 3 × 3", "box", 3, 3, 1],
  ["3031", "Plate 4 × 4", "box", 4, 4, 1],
  ["3032", "Plate 4 × 6", "box", 4, 6, 1],
  ["3035", "Plate 4 × 8", "box", 4, 8, 1],
  ["3958", "Plate 6 × 6", "box", 6, 6, 1],
  ["3036", "Plate 6 × 8", "box", 6, 8, 1],
  ["41539", "Plate 8 × 8", "box", 8, 8, 1],
  ["3062b", "Round brick 1 × 1", "round", 1, 1, 3],
  ["6141", "Round plate 1 × 1", "round", 1, 1, 1],
  ["85861", "Round plate 1 × 1, open stud", "round", 1, 1, 1],
  ["24866", "Flower, 5 petals", "flower", 1, 1, 1],
  ["33291", "Flower, 4 petals", "flower", 1, 1, 1],
  ["3742", "Small flower for stems", "head", 1, 1, 1],
  ["32607", "Plate with 3 leaves", "leaf", 1, 1, 1],
  ["3741", "Flower stem with stud", "stem", 1, 1, 1],
  ["24855", "Flower stem with bar", "stem", 1, 1, 1],
];
export const PARTS = new Map(TABLE.map(([id, name, kind, d, w, h]) => [id, { id, name, kind, d, w, h }]));

// The same brick under another number (older or newer mould).
const SAME = {
  3004: ["3065", "3065a", "3065b"], 3010: ["3066"], 3008: ["3008b"], 3009: ["3009b"], 3003: ["3003a", "3003b", "6223"],
  3002: ["3002a", "3002c"], 3001: ["3001a", "3001b", "3001c", "3001d", "3001e", "3556"], 3007: ["3007b", "3007c"],
  3023: ["3023a", "3023b"], 3020: ["3020a"], 3034: ["3034a"], 3035: ["3035a"], "3062b": ["3062"],
  6141: ["4073", "30057"], 33291: ["28573"], 3741: ["3741a"],
};
const ALIAS = new Map(Object.entries(SAME).flatMap(([to, from]) => from.map((f) => [f, to])));
export const canonical = (part) => ALIAS.get(part) ?? part;

export const COLOUR = new Map(COLOURS.map(([id, name, hex, clear]) => [id, { id, name, hex, clear: !!clear }]));
export const COLOUR_LIST = [...COLOUR.values()];
export const wasMade = (part, colour) => MADE[part]?.includes(colour) ?? false;
export const madeIn = (part) => MADE[part] ?? [];

// LDraw numbers these two colours differently.
const LDRAW = new Map([[330, 326], [353, 1050]]);
const tidy = (s) => s.toLowerCase().replace(/grey/g, "gray").replace(/[^a-z0-9]+/g, " ").trim();
const BY_NAME = new Map(COLOUR_LIST.map((c) => [tidy(c.name), c.id]));
/** Colour id from an id or a name, or null. */
export function colourId(text) {
  const t = String(text).trim();
  if (/^\d+$/.test(t)) return LDRAW.get(+t) ?? +t;
  return BY_NAME.get(tidy(t)) ?? null;
}
