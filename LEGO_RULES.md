# LEGO_RULES.md — Brick-building rules for photo-to-build-plan software

Reference for software that turns a photo of a figurine into a brick build plan
(parts list + layer-by-layer instructions). Each rule is tagged with where it came from.

## Source tags

| Tag | Meaning |
|---|---|
| **[PENPEN]** | Worked out and tested in the Penpen project: a series of nano-brick penguin figurines (15 designs, each in a big ~12 cm and a mini ~7 cm version) with voxel generators, a brick tiler, stability checks and kit-style instructions. |
| **[PENPEN-CODE]** | Implemented in the Penpen tiler/generator code (`reference/microbrick_tiler.py`). |
| **[PHOTO]** | Observed on a photo of a finished kit-built nano figurine from the same instruction-PDF collection (see `reference/kit_collection_index.csv`). |
| **[GENERAL]** | Standard brick-building / kit-instruction convention, or standard LEGO part data from the public part catalogue. **Not** taken from the instruction PDFs — verify before relying on it. |

> **Status of the minifigure instruction PDFs:** the collection index (which PDF covers which figure,
> and on which pages) is in `reference/kit_collection_index.csv`, but the PDF files themselves could not be
> opened when this file was written, so no rule below is tagged as coming from a specific PDF yet.
> Where a PDF-derived rule is expected, a **TODO(PDF)** note marks it. When the PDFs are added, replace
> the matching [GENERAL] rules with rules tagged `[PDF: <file name> p<n>]`.

---

## 1. Two brick systems — pick one per build

| Property | Nano / micro brick (Penpen) | LEGO System |
|---|---|---|
| Stud pitch | 4 mm [PENPEN] | 8.0 mm [GENERAL] |
| Brick height | 4 mm = 1 stud pitch, i.e. each brick cell is a cube [PENPEN] | 9.6 mm = 1.2 × pitch [GENERAL] |
| Plate height | none used in Penpen | 3.2 mm (3 plates = 1 brick) [GENERAL] |
| Stud | Ø ~2.5 mm, ~1.5 mm tall [PENPEN] | Ø 4.8 mm, 1.7 mm tall [GENERAL] |
| Part numbering | no universal numbers; parts are named by footprint (1×2, L corner…) [PENPEN] | design IDs, e.g. 3004 [GENERAL] |

- **Voxel aspect ratio matters.** Penpen layers were first designed for 4.8 mm layers (H = 1.2 × pitch, LEGO-like), then the real nano bricks were measured as cubes (H = 1.0). Designs made at H = 1.2 had to be regenerated with ~1.2× more layers. The software must take layer height as a parameter and resample the voxel grid to it before tiling. [PENPEN]
- Finished height = layers × layer height + one stud height on top (e.g. 29 layers × 4 mm + 1.5 mm = 117.5 mm). [PENPEN]
- Different nano brands may not inter-fit; test one piece from each new source against a known brick before mixing. [PENPEN]

## 2. Parts that get used

### 2.1 Nano parts (Penpen piece set) [PENPEN] [PENPEN-CODE]

| Part | Footprint | Notes |
|---|---|---|
| Brick 1×1 | 1 stud | Fills single cells; eyes, blush, mouth, other 1-stud details. |
| Brick 1×2, 1×3, 1×4 … 1×8 | 1 × n | Workhorse for walls/shells; tiler allows either orientation. |
| Brick 2×2, 2×3 … 2×8 | 2 × n | Bases, floors, bracing across a wall. |
| L corner (3 studs) | 2×2 minus one cell | Fits an 8 × 8 mm square. Best piece for turning corners and locking two walls together; tiler gives it a small bonus. |
| Side-stud 1×1 | 1 stud + 1 stud on one side | Side stud protrudes 1.5 mm; used to attach details sideways (SNOT). |
| Slopes | various | Use for curved tops (heads, hoods) only if available; otherwise stair-step with plain bricks. |
| Custom printed panel | e.g. 2 wide × 4 layers | Only for a detail that cannot be made cleanly from bricks (Penpen: a zigzag face marking). Two-colour print with the detail inlaid flush, studs on top and stud holes underneath so it stacks like normal bricks. |

Rules:
- Build everything from standard bricks (halos, horns, crowns, hearts, beaks, cape edges). Print a custom part only for a missing shape or one detail that bricks cannot render cleanly. Do not 3D-print ordinary bricks — buying them is cheaper and they fit better. [PENPEN]
- If printing a nano part: 0.2 mm nozzle, 100 % infill, print one fit-test piece first. [PENPEN]
- One brick = one colour. The tiler never merges cells of different visible colours into one brick. [PENPEN-CODE]
- Hidden interior bricks may be any colour ("filler"). Do not let a visible coloured brick extend into hidden cells if that wastes a scarce colour. [PENPEN-CODE]

### 2.2 LEGO System equivalents [GENERAL]

| Part | Design ID | Typical figurine use |
|---|---|---|
| Brick 1×1 | 3005 | details, fill |
| Brick 1×2 | 3004 | walls |
| Brick 1×3 | 3622 | walls |
| Brick 1×4 | 3010 | walls |
| Brick 2×2 | 3003 | core, legs |
| Brick 2×4 | 3001 | base, torso core |
| Brick 2×2 corner | 2357 | equivalent of the nano L corner |
| Plate 1×1 / 1×2 / 2×2 | 3024 / 3023 / 3022 | fine height steps |
| Plate 2×2 corner | 2420 | corner locking at plate height |
| Jumper plate 1×2 | 3794 (15573) | half-stud offset (centre a nose/beak) |
| Tile 1×1 / 1×2 | 3070b / 3069b | smooth studless tops and faces |
| Round plate 1×1 | 4073 | eyes, buttons |
| Round tile 1×1 | 98138 | eyes on a SNOT face |
| Round brick 1×1 | 3062 | antennae, limbs |
| Brick 1×1 with stud on side | 87087 | SNOT details |
| Headlight brick 1×1 | 4070 | SNOT, recessed eyes |
| Bracket 1×2 – 1×2 | 99780 (down) / 99781 (up) | turn a face sideways |
| Slope 30° 1×1×2/3 ("cheese") | 54200 | ears, beaks, sculpted surfaces |
| Slope 45° 2×1 | 3040 | rounded shoulders, roofs |
| Slope 45° 2×2 | 3039 | heads, hoods |
| Hinge brick 1×2 base + top | 3937 + 3938 | angled wings, flippers |
| Hinge plate 1×2 locking | 44301 + 44302 | angled parts that must hold position |

Part availability by colour varies; the planner must check colour × part availability before choosing a part. [GENERAL]

## 3. Connection rules

### 3.1 Studs and anti-studs [GENERAL] [PENPEN-CODE]
- A connection exists only where a stud of the lower brick enters the underside (anti-stud) of the brick directly above it. Bricks side by side in the same layer are **not** connected to each other.
- So connectivity is a vertical graph: two bricks are linked if they share at least one (x, y) cell in adjacent layers. [PENPEN-CODE]
- Every brick above the bottom layer must be linked, through some chain, to the bottom layer. A brick with no path to the floor is **loose**. [PENPEN-CODE]
- A brick with nothing directly under any of its cells is **hanging**: it is held only from above, which works for a short overhang but is weak. [PENPEN-CODE]
- A brick linked to only one other brick is **weak**: it acts as a hinge and pops off easily. [PENPEN-CODE]
- Exposed studs on the top layer are fine and are normal on nano figures (heads, shoulders, hat brims). [PHOTO] Use tiles (LEGO) where a smooth top is wanted. [GENERAL]

### 3.2 SNOT (Studs Not On Top)
- Nano: the side-stud 1×1 lets one detail brick mount sideways; the stud sticks out 1.5 mm, so anything mounted on it stands proud of the surface by that amount. [PENPEN]
- Keep sideways details flush or nearly flush unless the design calls for a protrusion (see §6). [PENPEN]
- LEGO: use 87087, 4070, 99780/99781 brackets, or 1×1 headlight bricks; account for the half-plate offset (a SNOT face is 0.5 plate off the main grid). [GENERAL]
- Prefer building details into the voxel grid (flush coloured cells) over SNOT where the resolution allows; SNOT adds parts and fragility. [PENPEN]

### 3.3 Hinges and angled parts [GENERAL]
- Use hinges only where an angle cannot be stair-stepped; friction hinges for parts that carry weight, click hinges for fixed angles.
- Penpen deliberately avoided hinges: flippers and wings are built into the shell, flippers pointing down, wings only on the back. [PENPEN]

### 3.4 Offsets
- Half-stud offsets (jumper plates) centre a single feature on an even-width face. [GENERAL]
- On nano bricks there is no jumper; for a 2-stud-wide centred beak, use an even-width face or a 2-cell feature. [PENPEN]

## 4. Stability practices

### 4.1 Overlap seams (running bond) [PENPEN-CODE] [PENPEN]
- Never stack a brick exactly on top of a brick with the same footprint; it locks to nothing new. The tiler penalises this. [PENPEN-CODE]
- Alternate the long-axis direction of bricks layer by layer (even layers prefer bricks along x, odd layers along y). [PENPEN-CODE]
- Score each brick by how many *different* bricks it touches above and below; bricks bridging a seam below score higher. Prefer longer bricks (fewer pieces, more bridging). [PENPEN-CODE]
- Tile each layer in two passes: first bottom-up seeing only the layer below, then refine every layer seeing both neighbours (2 refinement sweeps were enough). [PENPEN-CODE]
- Use L corners at wall corners so the two walls lock together. [PENPEN-CODE]

### 4.2 Hollow shells and bracing [PENPEN] [PENPEN-CODE]
- Build hollow: keep an outer shell, empty inside. Penpen shell thickness: 2 studs. Hollow saves parts and weight. [PENPEN]
- Shell = solid volume minus the solid volume eroded inward by the wall thickness (6-neighbour erosion). [PENPEN-CODE]
- After tiling, run the connectivity check (§3.1). For each problem brick, add one support cell directly below it, preferring a cell inside the hollow and near the figure's centre (colour: filler); if no interior cell is available, extend the layer below in the brick's own colour. Re-tile and repeat (up to 40 rounds) until clean. The first tiler fixed both loose and hanging bricks; the later figure generators fixed only loose bricks and accepted short overhangs held from above, which needed fewer extra parts. [PENPEN-CODE]
- Visible surface details (stripes, sashes) go on the outer skin only (cells next to empty space), never inside the wall. [PENPEN-CODE]
- Overhangs (ears, petals, hood rims) need a brick beneath or a brick above that bridges back onto the shell; a cantilever of more than ~2 studs needs support. [GENERAL]

### 4.3 Weight balance [PENPEN]
- Every figure must stand on its own feet. Check the centre of mass (all bricks equal weight per cell) lies inside the footprint of the bottom layer. [PENPEN]
- Large heads on small bodies (chibi proportions) are top-heavy: keep the head hollow, widen the feet/base, or add a hidden counterweight of filler low down. [PENPEN] [PHOTO]
- Figures meant to lie or sit (plush versions) skip the standing requirement and have no stand. [PENPEN]

### 4.4 What makes builds fragile
- Bricks connected by a single stud (thin necks, 1×1 towers, isolated 1×1 details). [PENPEN-CODE] [GENERAL]
- Straight vertical seams running through several layers. [PENPEN-CODE]
- Hanging bricks held only from above. [PENPEN-CODE]
- Protrusions sticking out more than 1 stud (snag and snap off). Penpen limits strings/knots to 1 stud and keeps most details flush. [PENPEN]
- Wide flat plates spanning a hollow with no support underneath. [GENERAL]

## 5. Proportions and scale for figurines

### 5.1 Sizes used [PENPEN]
| Version | Grid (W × D studs, layers) | Approx. size |
|---|---|---|
| Big | 25–35 × 15–23, 29–37 layers | 100–140 mm wide, 117–150 mm tall |
| Mini | ~17 × 9, ~18 layers | ~68 × 36 × 74 mm |
| Small round figure (no stand) | 21 × 15, 22 layers | 84 × 60 × 90 mm |

Rough part budget: a big figure ≈ 1,650 studs of its main colour; a mini ≈ 500–640. [PENPEN]

### 5.2 Shape conventions [PENPEN]
- Build the volume from superellipsoids/ellipsoids per body part (head, body, flippers/arms, feet, accessories), union them, then voxelise.
- Big version: narrower body, limbs down against the body, rounded protruding rear for balance.
- Mini version: every mini uses the same face width (10 studs) with a 1-stud body-colour border around it; limbs joined at the shoulder with a 1-stud gap.
- A figure series should share one body and swap outfits/accessories, so variants differ only in colour or add-ons (e.g. two variants identical except colour).
- Face and belly may be one continuous light area; let the head silhouette, not a colour line, separate head from body.

### 5.3 Kit-figure proportions [PHOTO] [GENERAL]
- Chibi style: head as tall as or taller than the body; head wider than the body; ears/hair can extend well past the head width.
- Facial features are single 1×1 cells set flush into the face (eyes, blush, mouth).
- Feet: 1–2 layers, often in a contrasting colour, slightly separated left/right.
- Arms: short, often a single brick sticking out sideways at the shoulder.
- TODO(PDF): measure head:body:leg layer ratios across several kit PDFs and record them here.

## 6. Detail and protrusion rules [PENPEN]
- Default: details are flush with the surface (painted into the voxel grid as coloured cells).
- Allow a protruding detail only where it defines the character (e.g. a held object, a heart on one design); state it explicitly per design.
- Strings, knots, tassels: max 1 stud out.
- Hoods/hats: model as a separate shell layer over the head; a hood may show only the top of the head beneath.
- A one-stud mark (e.g. a star) = one dark 1×1; a multi-cell graphic that cannot be rendered cleanly = custom printed panel (§2.1).

## 7. Colour conventions

### 7.1 Palette handling [PENPEN]
- Keep a named palette with hex values per colour, plus "filler" for hidden cells.
- Maintain a reduced-palette option (Penpen: 30-colour full set vs a 15-colour shared set) with an explicit mapping from full to reduced colours, so a design can be built from fewer colours.
- Colour choice must follow the bricks actually owned: use owned bricks first, then list what is missing per colour and size.
- Substitutions when a part is missing: split a long brick into shorter ones (1×2 → 2 × 1×1) at the cost of strength, or swap to the nearest available colour; re-run the stability check after any substitution.
- Use metallic/gold sparingly for halos, crowns, centres of flowers.

### 7.2 Readability [PENPEN]
- Instructions must stay readable printed in black and white: every colour also gets a letter code and/or hatch/dot pattern, shown in a legend.
- Every brick is drawn with a dark outline so its shape and boundaries are visible.

## 8. How instructions are ordered

### 8.1 Penpen kit-style format [PENPEN]
1. Cover with the finished figure (front/left/right/back views).
2. Parts list at the top: shape × colour × count, per figure and in total, plus "missing" counts against owned stock.
3. Layer-by-layer steps from the bottom layer up; each step shows the new bricks highlighted and previous layers greyed/faded.
4. Each step lists the parts used in that step.
5. Stability check passed before instructions are generated.
6. Design approval (views/plans) comes before producing instructions.

### 8.2 Commercial nano kit conventions [GENERAL]
- Steps are numbered; each step shows a parts call-out box (part image, colour, quantity).
- Build bottom-up; usually 1–2 layers per step on small figures.
- Sub-assemblies (ears, arms, tails, accessories) are built in a separate boxed sequence, then attached in a later step.
- Several figures share one PDF, each on 1–8 pages; the finished figure is shown at the end.
- TODO(PDF): confirm step size, call-out style and sub-assembly handling from the kit PDFs (`reference/kit_collection_index.csv` lists which PDF and pages cover each figure).

## 9. Pipeline summary for the software [PENPEN-CODE]
1. Segment the photo into body parts → fit ellipsoid/superellipsoid primitives with proportions (§5).
2. Voxelise at the chosen grid size and layer height (§1).
3. Hollow to a 2-stud shell (§4.2); paint colours onto the outer skin (§7).
4. Tile each layer with the piece catalogue (§2), alternating direction and rewarding seam overlap (§4.1); refine with 2 up/down sweeps.
5. Connectivity check: loose / hanging / weak; add hidden supports until no loose bricks remain (§3.1, §4.2).
6. Balance check: centre of mass over the base (§4.3).
7. Count parts per shape × colour; compare to owned stock; propose substitutions (§7.1).
8. Render instructions (§8): parts list, layer steps, colour codes + patterns, outlines.

---

## Reference files in this repo
- `reference/penpen_sizes.md` — per-figure grid sizes and finished dimensions.
- `reference/microbrick_tiler.py` — the Penpen hollow-shell generator, tiler and stability analysis.
- `reference/kit_collection_index.csv` — index of the kit instruction PDFs: which figure is in which PDF, on which pages.
