// Letters and numbers, five rows high. When one stands up, a piece only holds on to what is directly above or
// below it, so every row must share at least one column with the next. tests/build.test.mjs checks that each one
// holds together in every style.
const draw = (s) => s.trim().split(/\s+/);
export const GLYPHS = {
  A: draw(".XX. XXXX X..X XXXX X..X"), B: draw("XXX. X.XX XXX. X.XX XXX."), C: draw(".XXX XX.. X... XX.. .XXX"),
  D: draw("XXX. X.XX X..X X.XX XXX."), E: draw("XXXX X... XXX. X... XXXX"), F: draw("XXXX X... XXX. X... X..."),
  G: draw("XXXX X... X.XX X..X XXXX"), H: draw("X..X X..X XXXX X..X X..X"), I: draw("XXX .X. .X. .X. XXX"),
  J: draw("XXXX ..X. ..X. X.X. XXX."), K: draw("X..X X.XX XXX. X.XX X..X"), L: draw("X... X... X... X... XXXX"),
  M: draw("X...X XX.XX XXXXX X.X.X X...X"), N: draw("X..X XX.X XXXX X.XX X..X"), O: draw("XXXX X..X X..X X..X XXXX"),
  P: draw("XXX. X.XX XXX. X... X..."), Q: draw("XXXX X..X X..X XXXX ..XX"), R: draw("XXX. X.XX XXX. X.XX X..X"),
  S: draw(".XXX XX.. .XX. ..XX XXX."), T: draw("XXX .X. .X. .X. .X."), U: draw("X..X X..X X..X X..X XXXX"),
  V: draw("X...X XX.XX .X.X. .XXX. ..X.."), W: draw("X...X X.X.X XXXXX XX.XX X...X"), X: draw("X...X XX.XX .XXX. XX.XX X...X"),
  Y: draw("X...X XX.XX .XXX. ..X.. ..X.."), Z: draw("XXXX ..XX .XX. XX.. XXXX"),
  0: draw("XXX X.X X.X X.X XXX"), 1: draw(".X. XX. .X. .X. XXX"), 2: draw("XXX. ..XX .XX. XX.. XXXX"),
  3: draw("XXX. ..XX .XX. ..XX XXX."), 4: draw("X.X. X.X. XXXX ..X. ..X."), 5: draw("XXXX X... XXX. ..XX XXX."),
  6: draw(".XXX XX.. XXXX X..X XXXX"), 7: draw("XXXX ..XX .XX. .X.. .X.."), 8: draw("XXXX X..X XXXX X..X XXXX"),
  9: draw("XXXX X..X XXXX ..XX XXX."), "♥": draw(".X.X. XXXXX XXXXX .XXX. ..X.."),
};
/** Letters that can be built from this text, in order. */
export const spell = (text) => [...text.toUpperCase().replace(/<3|❤️?|♡/g, "♥")].filter((c) => GLYPHS[c]);
