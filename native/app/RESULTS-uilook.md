# The look and the bench shell: results (branch `native/uilook`, 2026-11-23)

The brief: the UI decisions of 2026-11-23 (`docs/design/2026-11-23-native-ui-ideas.md`) for "the look, everywhere"
and the bench shell. Handles are the design note's.

**State:** all green on the last build (`17a6830`): `check.py` (document mode, background) **34 of 34, twice in a
row** (runs 11 and 12, 185 s and 186 s; also runs 9 and 10 on the build before the last fix); `cargo test --release`
native/app **47 passed**, native/document **76 passed** (1 ignored, as before); `door.py` **13 PASS**, "door layers
identical to Python's"; `docops.py --catalog` fresh; `docops.py` synthetic scripts (pen-gestures, shape-ops,
show-only, gallery-insert, separate, fill-face, family-*, animate, animate-grouped, manual-tween,
manual-tween-grouped) **all identical**; `pytest -q tests/test_mcp_*.py` **136 passed**. Not tried by hand.

## What was built, per handle

### The look (every surface)

- **Buttons: no pills, low radius (J4, W4).** One line of theme, not a widget per surface: the root's size overrides
  (`look::sizes()`, read by `main.rs`'s `RootEnv`) set `radius.button` to 3 points, so every Craft push button, the
  dialogs' footers included, loses its pill. Craft accepts only Secondary (outline), Primary (filled), Ghost and
  Danger on a push button, so "less empty" comes from the second rule:
- **One main action per surface, filled.** `look::main_button(label)` (Craft's Primary variant). Used on the surfaces
  of this area: the bench's Keep (or Update, or Update group). **Not applied to other areas' surfaces** (Plot dialog,
  Pens, Sheets, Gallery, the browser): those belong to uiplot and uiwindow, who can call `look::main_button`.
- **Labels beside their controls, no colon (J2 B, J6).** Craft has an inspector label scheme (label at the row's
  start, no colon, the control filling the rest of the row). `look::beside` sets it for a subtree; the Inspector's body
  and the bench's column run under it, so every `ParamRows` there inherits it. Sliders sit on their label's line
  (`look::SLIDERS`, Inline) in the benches and the instruments (Gesture Studies, Hand Drift, Mosca, Second Reading,
  Magnetic field, Measure). Gesture's toggles lost their colon ("Show · grid").
- **Number fields never past the panel's edge (W10).** Two causes, both fixed: the form label scheme put a label and
  its control in fixed columns and pushed the field out of a narrow Inspector; and Craft stacks a label above its
  control unless label + track + number cell fit, which the presets' 128-pt track and 72-pt cell never did in a
  267-pt Inspector row. `look::sizes()` sets the track's least length to 56 and the number cell to 60 (a slider still
  stretches over its row). The bench column's scroll bar is solid (beside the rows, never over the values).
- **A bench uses the main window's colours and paper (J14).** `look::Surfaces` reads the theme's canvas surround,
  panel and rule colours; the bench paints its stage, tries column and controls column with them, and its paper and
  default ink are the document canvas's (`canvas::PAPER`, `#26241f`), not its own cream and black. Title in Craft's
  Title role; group headers as the inspector's; the badge on the panel colour with a low radius.

### The bench shell (every bench; the instruments "with discretion", J13)

- **Dials in groups (J7 B).** Territory gets the web bench's two groups: Drawing (seven dials) and Density (Density,
  then the Fill style on its own line aligned with the dials, then the seven dials under it). A group folds.
  The generic bench reads groups from the module: a schema lists `bench_groups` in order (`[{"name", "open"?}]`) and
  each field names its `bench_group`; `bench_generic::grouped` orders the rows by them. Added to **Flow field**
  (Field, Lines, Frame folded), **Lissajous** (Figure, Trace, Frame folded) and **Venation** (Growth, Frame folded),
  as `json_schema_extra` (Python, additive; the inspector and the web app do not read them);
  `native/document/data/modules.json` regenerated (68 lines, nothing else changed). Gesture's study groups now use the
  same header. Homeostat keeps its web groups.
- **Keep is the main action (J8 B).** Top of the column: title and a close icon (×); the seed in one row: −, the seed
  field (typed: a jump), +, the seed's lock, Surprise; then Keep (filled) and Back. The column scrolls; nothing sits
  under the dials.
- **A lock on each dial (J9 B); the Locks section is gone.** `bench_dial.rs`: a row that draws its label (beside),
  its lock, and its control on one line. Territory: every dial and the seed. Generic: every bounded number (the
  frame of the drawing starts locked, as before) and the seed. Gesture Studies: dials, switches and choices, a route's
  lock on its first slot. The lock lives in the rows' own values (`lock:{key}`) and the bench reads it back for
  Surprise. Not locked: Gesture's hand pools and toggles (Surprise rolls them; there was a box in Locks before).
- **Tries in a collapsible column beside the paper (J10 B, J5).** 150 points between the paper and the controls,
  newest first, the current one outlined in the accent; a chevron folds it to a 30-point strip (the paper grows).
- **The document faintly under the try (J11 B).** "Show the document" in the column draws the document's resolved
  lines at 28 % toward the paper under the try, where Keep would put it; a layer the bench was reopened from is left
  out (Update replaces it). A large document is thinned for this view.
- **Reopening a kept layer, and Update (J12 B).** Three ways in: a **double click** on a generator's row in Layers
  (other rows still rename on a double click; a generator's row renames from its menu's Rename…), **Open in Bench** in
  its **row menu**, and **Open in Bench** beside Regenerate in the **Inspector**. Reopened, **Update** is the main
  action and **Keep as new** stands beside it. Update is the existing `POST /api/layers/{id}/regenerate` with the
  try's params (one undo step; no new document operation, so no parity change). Offered when Keep would make one
  plain layer of the same generator; a group keep (Gesture devices or voices) keeps only Keep as group, and an
  instrument's keep with assets (Mosca) only Keep. Synthesis's Replace group became **Update group** (main) with
  **Keep as new group** beside it.
- **Instruments (J13, with discretion).** They get the shell (title, seed row, Keep, Back, tries column, document
  switch, colours) and labels beside their sliders. Their own controls are not regrouped or relocked: Magnetic's
  magnets and corners, Synthesis's score rows (their own Locked boxes stay), Mosca, Second Reading, Hand Drift.

## The check

`check.py` step **14x** (`step_uilook`; 14w is uipen's, renamed at the merge): the Inspector has no label ending in a colon and no text past its edge, and
Open in Bench under a generator's rows; the bench's stage and paper are the main window's canvas surround and paper
(pixels); Keep is filled with the accent and its corner is filled (low radius), Back is not; Density folds and opens;
Drift locked holds through three Surprises while Complexity moves; the tries column is beside the paper and folds;
Show the document draws faint lines where the try leaves paper; Keep, a double click on the kept row reopens it with
Update and Keep as new, Update changes that layer in place (same id, one step), the row menu and the Inspector reopen
it; undone; Flow field's groups in the module's order with Frame folded and no seed row.

Steps changed because the design changed (each says so in a comment): **3 and 9** (and the deep twins) expect the
slider on its label's line and press just after the label column; **13** renames through the row menu (a double click
on a generator's row opens its bench); **14f** finds the Chart rows lock on its line and no Locks section, and the
reopened bench's Update and Keep as new; **14k** reads the new reopened note and clicks Update group. The bench
helpers click Close and the seed's steps where `workbench.controls` reports them (they are icons now) and drag a dial
from just after its lock. `ui.inspect`'s `workbench` gained `controls`, `locks`, `tries_open`, `ghost`, `reopened`,
`update`.

## Where this area borders the others (left alone)

- **uiwindow:** where the bench sits. `bench::show` still draws into the rect `main.rs`'s body gives it; the takeover
  that keeps the layer list is theirs. `main.rs` got two lines (the root's sizes) and `mod look`. The double click on
  an effect row (W9) is theirs; the layer row's double click (J12) is in `layers.rs`'s `Activate` arm.
- **uiplot:** Plot, Pens, Versions, Sheets, Gallery keep their layout; they inherit the low radius and can mark their
  main action with `look::main_button`. `sheets.rs` still stacks its sliders (its form is theirs).
- **uipen:** nothing shared.

## What Ian should try by hand

1. The buttons everywhere: is 3 points of radius right, and is one filled button per surface the right weight? The
   Plot dialog, Pens and Sheets still have no filled main action (their helpers decide which one).
2. The Inspector: labels beside every slider; does any long label now crowd its slider? (The track's least length is
   56 points; a slider still fills its row, but a long label leaves it short.)
3. Territory: fold Density, lock two dials, Surprise a few times; fold the tries column; Show the document over a busy
   document. Does the faint document read as "where Keep would put it"?
4. Reopen a kept layer three ways (double click its row, its row menu, the Inspector's Open in Bench); Update, then
   Cmd+Z: one step back to the old layer. Keep as new beside it.
5. A double click on a generator's row now opens its bench instead of renaming: rename is in the row menu. Is that
   trade the one you want?
6. Flow field, Lissajous and Venation in the generic bench: are the groups and their names right? Other modules
   need `bench_group` added one by one.
7. Gesture Studies with a study that has many controls: every row carries a lock now (dials, choices, switches).

Screenshots of every surface the check walks, this run's: `native/app/shots-uilook/` in this worktree (129 pictures,
not committed). The ones of this area: 110 to 117 (Inspector, Territory, locked, folded tries, the document under the
try, reopened with Update, Flow field's groups), 33 to 41 (Territory and Gesture Studies), 74 to 82 (generic, Homeostat,
Magnetic field, Synthesis with Update group), 90 to 102 (Mosca, Second Reading, Gesture in Rust, Hand Drift), and 04,
05 (the Inspector's rows).

## Not verified

- By hand: nothing. All input was the check's synthetic input; the look is judged from the check's pictures, which I
  looked at (alignment, clipping, colours) and fixed where wrong (the seed field cut a ten-digit seed; a route's later
  slots did not line up with the locked rows).
- The low radius and the smaller track and number cell apply to every Craft surface, also ones the check pictures
  only in passing (the timeline, the Pens dialog's rows, Sheets, the Gallery). I saw no clipping in those pictures,
  but a dense dialog elsewhere could lay out differently with a 60-point number cell.
- `docops.py`'s scripts over copies of `~/AxidrawProjects` were not run (the brief forbids reading it); the synthetic
  scripts and `--catalog` were.
- The Plot dialog and the other areas' surfaces were not given a main action (their areas).
