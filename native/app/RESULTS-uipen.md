# Pen and knife on the canvas: results (branch `native/uipen`, 2026-11-23)

The pen and knife part of Ian's UI decisions of 2026-11-23 (`docs/design/2026-11-23-native-ui-ideas.md`, "Tools and
pen"). Document mode. **Nothing here has been tried by hand**: all input in the check is synthetic, on a window in the
back. The pinned Craft pen is not patched; everything is this app's own handling around it, as the close ring was
(`PEN-RESULTS.md`, `HAND-FIXES.md` job B1).

## What was built, per handle

- **Q1, editing with a key held; a click on a point no longer removes it.**
  - With the Pen on a pen layer, no path being drawn and no key held, a click on an inner point **selects** it, as the
    status bar says ("point selected: Delete removes it, Cmd-drag moves it, double click makes it corner or smooth").
    ⇧-click adds a point to the selection or takes it out. Delete or Backspace removes the selected points (one undo
    step). A click on a line still adds a point; a click on an open end still continues the line. ⌘ (Direct
    Selection) is unchanged: it drags points, arms and segments.
  - How: before the overlay and the pen see a press, the pass looks at what is under the pointer
    (`Scene::pen_under`, Craft's own `BezierOverlay::hit_test`). Over an inner point the overlay only draws for that
    pass, and the pen's host takes the press and selects. As a safety net, if Craft's Auto Delete still catches a click
    on a point (its reach can differ from the click slop used here), the delete is turned into the same selection.
  - While a path is being drawn, a plain click on one of its inner points removes nothing either (Craft's Auto Delete
    on the draft is off over those points, so no delete mark shows). The status says to Cmd-drag a point to move it.
    A click on the draft's line still adds a point.
- **(2) Option-drag on an arm moves that arm alone and breaks the pair; Control the same.**
  - ⌥ already did this through Craft: ⌥ on a shown arm is Convert Point (the arm alone), ⌘⌥ is Direct Selection's "arm
    alone", ⌥ on the last point's arm while drawing grabs it alone, and ⌥ held during a pull breaks the pair.
  - Control is new and is this app's: ⌃ or ⌘⌃ on a shown arm of the layer, or on an arm of the last point while
    drawing, drags that arm alone. The point becomes a corner, and the drag is one coalesced run (one undo step). ⌃
    held during a pull breaks the pair, as ⌥ does. On macOS a ⌃-click is a right click (Craft turns it into the
    secondary button); on an arm the press is taken as the arm's, so no menu opens there. Off an arm, ⌃-click stays a
    right click.
- **Q3, ⇧ snaps to 15°.** A new point goes on a 15° ray from the last one, at the same distance. A pulled arm goes on
  a 15° ray from its point, and so do ⌃ arm drags. Craft's own 45° is kept out by letting ⇧ go before Craft sees the
  press. Not changed: ⌘⇧ point moves (Direct Selection's axis or diagonal) and the Line shape's 45°.
- **Q4, rubber band.** A dashed accent line runs from the last point to where a click would put the next one: on the
  15° ray with ⇧, to the first point when the pointer is inside the close ring. It is hidden where a press edits the
  draft instead (Craft's Auto Add mark on the line, the last point and its arms), while a button is down, with ⌘,
  and in Curvature mode, which draws its own preview. Craft's own band (a Path Options setting) stays off.
- **Q6 C, corner or smooth: double click, Option still works.** A double click on a point of the layer flips it, as
  the web pen's `flipCornerSmooth` does. A corner gets the curvature rule's arms (tangent along next − previous, a
  third of each side's chord; an open end gets one arm along its chord). A smooth point becomes a corner with its arms
  kept, so the drawing does not change. Each flip is one undo step. A double click on an open end flips it too: the
  first click had started continuing the line, and that continuation is dropped. Only a double click whose two clicks
  both land on the point flips it; a click that adds a point and a quick click on it are not one. ⌥-click and ⌥-drag
  (Convert Point) are unchanged.
- **(6) Unchanged, now covered by the check:**
  - Q2 A: a ⌘-drag on a straight segment moves it with both its points, and no arms grow.
  - Q5 A: a point placed off the bed (at 150, 224 mm in the check) is kept where it was put.
  - Q7 A: Enter goes back to Select (Repeat was already covered in 14e).
  - Q13: V, P, N, U, K and G each take their tool.
- **Q12, the knife (K) shows what it does.**
  - **The layer it works on**: the selected pen layer, else the topmost pen layer under the pointer, else (for a cut
    dragged from empty paper) the topmost pen layer the cut crosses. Its lines are traced in the accent and its points
    drawn as hollow squares, before any press. Before, the knife needed a selected pen layer and showed nothing.
  - **While dragging**: the dashed cut, a dot where it crosses, and the pieces the release will leave, each traced
    thick in turn in the accent and the theme's guide colour (cyan).
  - **On release**: the same cut as before (one undo step). A cut across no pen layer says so in the status bar and
    stores nothing.

## Files

- `native/app/src/pen_hand.rs` (new, a child module of `pen`): the pre-press lookup (`pen_under`), point selection,
  the corner/smooth flip (`flip_join`, after `flipCornerSmooth`), the ⌃ arm drag (`arm_step`), the 15° turn, the
  rubber band. 2 unit tests: `shift_turns_onto_fifteen_degree_rays`,
  `a_corner_gets_curvature_arms_and_a_smooth_point_keeps_its_arms`.
- `native/app/src/pen.rs`:
  - `PenHost` routes presses: an arm under ⌃, a point to select, a double click on a just-continued end, an inner
    point of the draft, then the close ring and ⇧.
  - `pen_pass` picks the overlay's tool from what is under the pointer.
  - New state: `PenState`'s hold, arm run, last clicked point, counters, and `Resumed::end`.
  - `KnifeTool` rewritten for the target layer, the preview and the pieces; `knife_layers`; `store_cut` takes the
    layer.
  - `ui.inspect`'s `canvas.tool.pen` adds `selected`, `smooth`, `flips`, `arms` and `hold`.
- `native/app/src/main.rs`: one line, `canvas.tool.knife` in `ui.inspect`.
- `native/app/tools/check_uipen.py` (new) and a wrapper in `check.py`: step **14w**, the last of the document steps.
  It starts a new document.
- `native/app/tools/check_toolsmore.py`, **an expectation changed because the design changed**. 14t's "Auto Delete:
  a click on that inner anchor removes it" is now "a click selects it (no step), Delete removes it (one step)".
- No document operation, engine or Python change; no parity rows needed (every edit is the existing `regenerate`,
  coalesced for drags as before).

## Commands run, with real results

All from the worktree, `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`, machine load 25 to 38 (other helpers building).

| # | command | result |
|---|---|---|
| 1 | `cargo build --release` (native/app), first | one error: `HandleSide` is non-exhaustive (a `match` without `_`); fixed |
| 2 | `cargo build --release` | clean, no warnings from this code (22 min, then about 15 min each) |
| 3 | `check.py --shots`, run 1 | 24 passed, 1 failed: 14t "a click on the inner anchor changed the path". Its Auto Add click and the next click on the new point counted as a double click, so the point flipped. Fixed in the app: a flip needs both clicks on the point |
| 4 | 14t + 14w alone (a scratch driver over check.py's `Run`) | 14t PASS; 14w FAIL: "Option-drag ... stored 11 checkpoints, not one". The check was wrong: a drag is a coalesced run of revisions with one undo step. The check now proves one step by one undo |
| 5 | 14w alone | FAIL: the second double click did not flip. A press taken here could stay marked as held when its release did not reach the host, and then the pre-press lookup was skipped. It now also runs after such a press |
| 6 | 14w alone, after a first fix | FAIL: the ⇧ arm came out at 0°. That first fix cleared the hold when egui saw no button down, and synthetic input reaches Craft without egui seeing the button held, so the hold was cleared mid-drag. Replaced by the fix in row 5 |
| 7 | 14w alone | PASS |
| 8 | `check.py --shots`, runs 1 to 4 on commit c199347 | 34/34 (195 s); 28/34, 14s failed ("the hand_drift add stored 2 checkpoints, not one"; Gesture Studies, not this area; see below); then 34/34 and 34/34 in a row |
| 9 | `pytest -q tests/test_mcp_*.py` | 136 passed |
| 10 | `cargo test --release` in native/document | 75 passed (+1 passed, 1 ignored in the second test binary) |
| 11 | `cargo test --release` in native/app | 47 passed (2 of them new, `pen::hand::tests`) |
| 12 | `docops.py`, the 14 synthetic-fixture scripts | all PASS, "all scripts identical" (fill-face within 1e-6 mm, as before). The scripts on real projects were not run: they copy from `~/AxidrawProjects`, which this brief forbids reading |
| 13 | `door.py` | 11 PASS, "door layers identical to Python's" |

The one 14s failure: right after a bench Close, an agent's `add_generator_layer` showed two revisions. None of this
branch's code runs there (the Pen and knife passes run only under their tools), and it passed in the three other
runs. Load is the likely cause; it is noted for the lead, not fixed.

## Pictures (`native/app/shots-uipen/`, from the last green run; I looked at each)

`uipen-point-selected`, `uipen-double-click-smooth` (the smooth point's arms on one line, the point filled),
`uipen-control-arm` (one arm moved, the other kept), `uipen-rubber-band` (dashed from the first point to the pointer),
`uipen-placed`, `uipen-knife-hover` (the square's outline and points under the knife, nothing selected),
`uipen-knife-preview` (two pieces in accent and cyan, the dashed cut, two dots), `uipen-knife-cut`. Nothing clipped
or misaligned in them.

## What Ian should try by hand

1. Select a pen layer, P. Click an inner point: it fills and the status says what Delete does. Press Delete, then
   Backspace on another. Click a line: a point is added.
2. Double click a corner point: it turns smooth with arms. Double click again: a corner, the shape unchanged. Try it
   on an open end as well.
3. With a smooth point selected: ⌥-drag one arm, then ⌃-drag, then ⌘⌃-drag. Each should move one arm only. Does ⌃
   feel right, given that ⌃-click is a right click everywhere else on macOS?
4. Place points with ⇧ held: 15° steps. Pull an arm with ⇧. Watch the rubber band follow the pointer, and snap to the
   first point inside the ring.
5. With nothing selected, K and move over a pen drawing: its points show. Drag a cut across it: the pieces light up in
   two colours before you let go.
6. ⌘-drag a straight segment (it moves), and place a point off the paper (it stays there).

## Not done, and why

- **⌃ alone on a point or a line does nothing new.** macOS makes a plain ⌃-click a right click, so ⌃ stands in for ⌥
  only on arms (and during a pull). Elsewhere ⌥ is the key.
- **No double click under ⌘** (Direct Selection keeps Craft's own behaviour); a plain double click is enough.
- **The options bar** (where Repeat, Subtract and the shape kinds go) is uiwindow's. The rail and the strip are as
  they were.
- The knife's points are drawn as plain squares, not through Craft's overlay, so they take no presses.

## Unverified

- Nothing was tried by hand, and the pictures are synthetic input.
- A real ⌃-click from a mouse or trackpad on an arm: the check's ⌃-press went through the same Control-click remap
  real input does, but a real trackpad was not used.
- Engine mode (`--engine`) and `--deep` were not run.
- Arm drags inside a moved group and on a rotated layer (the edits go through the same placement code as every pen
  edit, which 14t covers for points).

## Borders with other helpers

- uiwindow: the options bar will hold Repeat and Subtract. This branch did not touch `tool_options.rs`, the rail or
  `main.rs`'s layout. The knife and pen hints are in the status bar for now.
- uilook: colours come from the theme tokens (accent `overlay.line`, `overlay.guide`, the handle look). If the look
  pass changes those tokens, the knife's two piece colours follow.
