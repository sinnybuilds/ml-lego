// The brick list: reading and writing the CSV that every tool on this site shares.
// Format: Part,Color,Quantity, the same columns Rebrickable uses. Colours are Rebrickable ids (names work too).
import { PARTS, canonical, colourId } from "./catalog.js";

const HEAD = {
  part: ["part", "part_num", "part num", "part number", "design id", "design_id", "shape"],
  colour: ["color", "colour", "color_id", "colour_id", "color id", "colour id"],
  count: ["quantity", "qty", "count", "amount"],
};

/** Split CSV text into rows. Handles quotes, and the tabs or semicolons some spreadsheets use. */
export function parseCsv(text) {
  text = text.replace(/^\ufeff/, "");
  const first = text.split(/\r?\n/, 1)[0];
  const sep = [",", "\t", ";"].reduce((a, b) => (first.split(b).length > first.split(a).length ? b : a));
  const rows = [];
  let row = [], cell = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c !== '"') cell += c;
      else if (text[i + 1] === '"') { cell += '"'; i++; } else quoted = false;
    } else if (c === '"' && !cell) quoted = true;
    else if (c === sep) { row.push(cell); cell = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(cell); rows.push(row); row = []; cell = "";
    } else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows.map((r) => r.map((c) => c.trim())).filter((r) => r.some(Boolean));
}

const key = (part, colour) => `${part}|${colour}`;

/** Read a list. Returns {stock: Map("part|colour" -> count), problems: [text], unread: [[part, colour, count]]}.
 *  Unknown parts are kept in stock. Rows with a colour this page does not know go in unread. */
export function readBricks(text) {
  const [head = [], ...rows] = parseCsv(text);
  const names = head.map((h) => h.toLowerCase());
  const at = Object.fromEntries(Object.entries(HEAD).map(([k, v]) => [k, names.findIndex((n) => v.includes(n))]));
  if (at.part < 0 || at.colour < 0 || at.count < 0)
    throw new Error("The first line must name the columns Part, Color and Quantity.");
  const stock = new Map(), problems = [], unread = [];
  rows.forEach((r, i) => {
    const part = canonical(r[at.part] ?? ""), colour = colourId(r[at.colour] ?? ""), n = Number(r[at.count]);
    if (!part) problems.push(`Line ${i + 2}: no part number.`);
    else if (colour == null) {
      problems.push(`Line ${i + 2}: “${r[at.colour] ?? ""}” is not a colour I know.`);
      unread.push([part, r[at.colour] ?? "", r[at.count] ?? ""]);
    }
    else if (!Number.isInteger(n) || n < 0) problems.push(`Line ${i + 2}: “${r[at.count] ?? ""}” is not a whole number.`);
    else if (n > 0) stock.set(key(part, colour), (stock.get(key(part, colour)) ?? 0) + n);
  });
  return { stock, problems, unread };
}

export const entries = (stock) => [...stock].map(([k, count]) => {
  const cut = k.lastIndexOf("|");
  return { part: k.slice(0, cut), colour: +k.slice(cut + 1), count };
});

const quote = (s) => (/[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
/** unread: rows from readBricks to keep as they were. */
export function writeBricks(stock, unread = []) {
  return "Part,Color,Quantity\n" + entries(stock).filter((e) => e.count > 0)
    .map((e) => `${quote(e.part)},${e.colour},${e.count}\n`).join("") + unread.map((r) => r.map(quote).join(",") + "\n").join("");
}

export function merge(a, b) {
  const out = new Map(a);
  for (const [k, n] of b) out.set(k, (out.get(k) ?? 0) + n);
  return out;
}

export const total = (stock) => [...stock.values()].reduce((a, n) => a + n, 0);
export const isUsable = (part) => PARTS.has(part);
