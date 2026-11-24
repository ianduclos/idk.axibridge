# The window (uiwindow): results (branch `native/uiwindow`, 2026-11-23)

The window part of Ian's decisions of 2026-11-23 (`docs/design/2026-11-23-native-ui-ideas.md`; handles are that
note's). Nothing here changes the document: no document op was added or changed. Nothing moves the machine.

## State

Green and committed on `native/uiwindow` (`4819901`, this report after it). `check.py` (document mode, the path)
**34 of 34, twice in a row** (185 s each), with the new step **14w**; `cargo test --release` in `native/app` **48 passed** (3 new, `window.rs`), in `native/document` **75 passed** (+1, 1 ignored); `docops.py` **all scripts identical**; `door.py`
**identical**; `tests/test_mcp_*.py` **136 passed**. No document op was added or changed. **Nothing was tried by hand**: every input in
the check is synthetic, so the look and feel are Ian's to judge.

## The merge into main (2026-11-23, after uipen, uilook and uiplot)

**State of the merged tree (staged, not committed):** `check.py` **37 of 37, twice in a row** (234 s, 233 s; steps
14w uipen, 14x uilook, 14y window, 15d uiplot included); `cargo test --release` `native/app` **53 passed**,
`native/document` **75 passed** (+1, 1 ignored); `docops.py` **all scripts identical**; `door.py` **identical**;
`tests/test_mcp_*.py` **136 passed**. Fresh pictures of the merged build in `native/app/shots-uiwindow/` (untracked):
126-134 the window, 118-125 uilook's bench and Inspector, 110-117 uipen, 135-153 uiplot, 54 the timeline whole.

Resolved in the main checkout, keeping both sides:

- **Sheets and Versions** (uiplot's tabs) live in the Layers group, so they go wherever Layers goes: beside the rail,
  or under the Inspector. Under the Inspector the Inspector folds while Sheets is in front (uiplot's rule); beside the
  rail it stays (the Sheets tab has its own column). F7 hides the whole group; the switcher's Sheets shows it again.
- **The old Sheets takeover is gone**: Sheets is a tab and the canvas shows the sheet while it is in front
  (`sheets::stage` in the canvas group, after the bench's takeover). `window::takeover_in` draws only a bench now, and
  `taken_over` means a bench. `takeover_split` is used by the bench alone.
- **The switcher**: Sheets brings the Sheets tab to the front (the sheet on the canvas); Compose brings Layers back to
  the front; Plot opens **uiplot's Plot workspace** (over the whole body, the rail dimmed), which closes by its own
  Close (the switcher says so while it is open, since Close refuses mid-job). The title reads `name · Plot`.
- **The bench** is my takeover with **uilook's shell** inside it: the tries column sits between the stage and the
  controls' column, which is the Inspector's place (`takeover_split`); groups, locks, Keep as the main action, the
  document under the try, Update all as uilook built them.
- **Labels beside again**: my stacked-slider fallback is dropped; uilook's sizes and label scheme hold in the
  Inspector, and the palette runs under `look::beside` too.
- **The Layers footer** (uiplot's Library… and the + that makes an empty drawing layer): in the 240-point column
  Library… overlapped the framework's four dead buttons (W7), so they are painted over in the footer's start; the
  working group, new layer and delete stay at the end.
- **Double click** in Layers: on a generator's row it reopens its bench (uilook, J12), on an effect row it opens that
  step (W9), on any other row it renames.
- `check.py`: uipen's 14w, uilook's 14x, the window's step is **14y**. Steps 3 and 9 are uilook's (labels beside).
  14y now expects the Sheets tab (the sheet on the canvas) and the Plot workspace from the switcher, and drags the
  palette's Amplitude on its label's line.

## What was built, per handle

### W1 B: the split, with the switch to judge both

- **New `native/app/src/window.rs`** owns the arrangement. The tool rail is now a shell start slot at the window's
  start, under the options bar; the dock holds Layers (a start dock, 240 pt) beside it, the canvas, and the
  Inspector full height in an end dock (320 pt). Both columns keep the dock's collapse arrows.
- **View › Layers Under the Inspector** (toggle) rebuilds the dock with Layers under the Inspector in one column; the
  Inspector asks for 420 pt, so Layers takes the rest (about 300 pt in the default window: shorter, as asked). **View › Show Layers** (toggle, F7, Photoshop's key) hides and shows
  the panel; the canvas takes its room. Both persist in `CONFIG_DIR/native-window.json` (`layers`, `layers_hidden`),
  next to `recent.json`: they are the window's, not the document's.
- Hiding uses the dock's own `HidePanels`, so the panels keep the widths you drag them to while hidden and shown.
  Switching the arrangement rebuilds the dock (widths reset to the defaults).

### W2 B: a takeover replaces the canvas and the Inspector only

- A bench or the Sheets workspace now draws in the canvas group's room with the Inspector hidden by the dock: the
  Layers list stays where it was. Its column stands where the Inspector stood.
- While a bench is open the list's top row is the try, named `Territory (try)` (the bench's title), selected; it is
  not a document layer and nothing done to it reaches the document (no menu, no drag, no eye). Keep makes the new
  layer at the top, so that is where the row stands.
- **A click on any layer leaves the takeover** (as the takeover's own Close does) and selects that layer. Eyes,
  group disclosure and row menus on document layers still work while in the takeover; drags are refused there.
- Under the Inspector: the takeover's column is shortened (`window::takeover_split`, two lines changed in
  `bench.rs` and `sheets.rs`) and the Layers list keeps the column's foot, at the height it had in Compose.
- The rail is dimmed while a takeover has the canvas; the options bar names the bench (or Sheets) and says a click
  on a layer goes back.

### W3 B, W8: the switcher in the title bar

- Compose, Bench, Sheets, Plot as a segmented row at the title bar's start, after the traffic lights; the lit word
  is where the window is. Compose leaves a takeover; Bench opens the selected layer's bench when it was kept from
  one, else Territory (as Cmd+B); Sheets opens the workspace (closing a bench first); **Plot opens today's Plot
  dialog** over whatever is shown (uiplot's workspace replaces it when merged). Sheets and Plot are dimmed in
  engine mode, where they never worked.
- The title also says it: `name · Territory bench`, `name · Sheets`.

### Q8, Q9 B, Q10 B, Q11: the options bar

- `tool_options.rs` rewritten: the shell's options slot, always there, a solid bar (Craft's `Bar`, `Options` kind).
  The canvas no longer moves when the tool changes and nothing floats over the paper (the floating strip and its three
  calls in `canvas.rs` are gone).
- Every tool shows its name first, quiet. Select: a hint line. Pen: Mode (Bézier, Curvature, Sketch, Detail),
  Repeat. Freehand: Brush (and the replace offer), Repeat. Shapes: **Rectangle, Ellipse, Line as words**, Subtract,
  Repeat. Knife: a hint, Repeat. Fill: its own controls, as before.
- Repeat and Subtract left the rail (they stay in the Tools menu, and E still flips Subtract). Subtract shows only
  with Shapes; the Pen still subtracts with E (its behaviour is uipen's), so while it is on the Pen's bar says
  "Subtracting (E)" rather than hiding a live state.
- The rail keeps the Shapes slot with its flyout (Q10 picked B, the flyout was not dropped; the bar's words and the
  flyout pick the same tool).

### W9: double click on an effect row opens that step

- In the Layers panel a double click on an effect row selects the layer and opens that step in the Inspector (in the
  palette while the palette is on); on the Effects header row, the first step.

### J1 D: the step palette (tentative, a setting)

- **View › Step Parameters in a Palette** (on by default, persisted as `palette`). The open step's controls (the
  generator's or an effect's) show in a floating palette beside the selection's box on the canvas, inside the
  canvas, to its right or else its left; the Inspector stays one-line rows, the open row's disclosure saying which
  step the palette shows. The palette is titled with the step and its layer and has a close button; it holds still
  while a pointer is held (a slider dragged in it may change the selection's bounds). Off, every row opens in the
  list as before (J1 A).
- The layer's own rows (Layer, Placement, Pen & occlusion) still open in the list: they are the layer's, not a
  step's.

## Not built, or built differently, and why

- **Inspector sliders were stacked on the branch** (see the framework quirk below); the merge dropped that for
  uilook's sizes, which fix the cause.
- **The timeline bar** (held for later) is narrower under the narrower canvas. On the branch its last button read
  `Un-…` at 1440 pt; after the merge uilook's tighter buttons fit it whole (picture 54). The check still accepts an
  elided last word (step 14i), for a narrower window.
- **Repeat's menu label** stays "Keep the Pen After a Path" (the Tools menu), though Repeat now also shows with
  Freehand, Shapes and Knife: what Repeat does per tool is uipen's.
- **The step palette is not movable** and has no keyboard shortcut; it follows the selection and stands still while
  a pointer is held. Ian called J1 D tentative, so it stayed minimal.
- **Switching arrangement resets the dock's widths** (the dock is rebuilt); hiding Layers does not.

## Borders with the other helpers (left alone)

- **uilook**: the switcher, options bar words and palette use Craft's stock Segmented, ToggleButton and popup frame;
  their radius and colour are uilook's. The bench shell (groups, Keep, locks, tries column) is untouched; the only
  lines changed in `bench.rs`/`sheets.rs` are the two that split the stage from the column.
- **uipen**: tool behaviour untouched. `canvas.rs` lost only the three overlay calls. Fill's controls (`fill.rs`)
  are shown as they were.
- **uiplot**: the Plot dialog and Sheets are unchanged; the switcher's Plot opens the dialog until the Plot
  workspace lands; Sheets as a panel tab (Z5) will replace the Sheets takeover, and the switcher's word should then
  bring that tab forward (`window::go`).
- The Layers footer's dead Photoshop buttons (W7) need the framework; untouched.

## Framework quirk found

Craft (pinned rev) lays a slider row's label beside the slider once label, track (128 pt least) and number cell
(72 pt) fit the row, and in that case the row draws without its slider, a few points tall: Amplitude, X frequency and
Y frequency showed only a sliver of their number field, and a drag landed on the next row. Whether the row "fits"
moved with the Inspector's width and even with the canvas's width (measured, 2026-11-23: Layers over the Inspector at
300 pt was fine; the same at 320, the stacked arrangement at 320, or any arrangement with Layers on the left were
not). Main never hit it only because its Inspector row was 267 pt. Workaround here: stacked sliders, which never
take that path. uilook found the same rule (their RESULTS, W10) and fixes it with smaller least sizes; that is the
real fix.

## What to try by hand

1. The split: drag the Layers and Inspector widths; F7 hides and shows Layers; View › Layers Under the Inspector,
   and back. Quit and relaunch: the arrangement is kept.
2. Change tools with V, P, N, U, K, G and watch the canvas stay put; with U, pick Ellipse and Line from the bar;
   Subtract and Repeat as words.
3. Cmd+B, then click a layer in the list: the bench goes. The switcher: Bench, Sheets, Compose, Plot.
4. In Layers, open a layer's effects and double click one: it opens. With the palette on, drag a slider in the
   palette; close it with its button. Judge palette vs list (View › Step Parameters in a Palette).
5. Both arrangements with a bench open.

## Check changes (design changed, so the steps changed)

- `panel_texts`, `drop_focus`, `footer_button` read the panels' rects from `ui.inspect`'s new `layout` (the old
  arithmetic assumed Layers over the Inspector at the window's right).
- The walk runs with the palette off (the isolated `native-window.json`), so steps 3-10 edit in the list as before;
  14w turns it on and judges it. Steps 3 and 9 (and the deep scenarios) expect stacked sliders.
- After a bench's Close, "the document's panels back" now also waits for the bench to be gone: the Layers list never
  leaves, so the old wait returned at once and read a revision too early (14s).
- `bench_dial` scrolls the bench column when a dial's slider is under the window's foot (the options bar took 36 pt),
  waits for the scroll to stop, and scrolls back after.
- 14i accepts the timeline's elided `Un-…`.
- New **14w window**: builds its own two-layer document; the split's order and heights; the options bar for all six
  tools (fixed height, the canvas never moves; Repeat, Subtract and the shape words where they belong, clicked);
  Layers hidden and shown (kept in the file); a bench taking over with its try row, a layer click leaving it; the
  switcher to Bench, Sheets, Compose and Plot (today's dialog, closed); Layers under the Inspector (kept), a bench
  there with Layers at its column's foot; a double click on an effect row opening the step; the palette beside the
  selection (inside the canvas, not over the selection's box), its Amplitude dragged there and stored as one step,
  its close button.

## Pictures

`native/app/shots-uiwindow/` (the whole walk, not committed, as no native shots folder is): 110 the split, 111 the
Shapes options bar, 112 Layers hidden, 113 a bench beside the list with its try row, 114 Sheets beside the list,
115 Plot from the switcher, 116 Layers under the Inspector, 117 a bench with Layers at its column's foot, 118 the
step palette. Every other picture of the walk also shows the new window (benches 33-102, Sheets 125-130).

## Not verified

- All input in the check is synthetic; nothing was tried by hand. The look is Ian's to judge from the pictures.
- Resizing the window, dragging the dock's widths, the dock's own collapse arrows and the F7 key were not driven by
  the check (F7 is a command default; the menu row and the command were).
- The palette at small zoom or with a selection at the canvas's edge, and with a Select popup open inside it.

## The ways in (2026-11-24, on main)

Ian, after a hand test: "not clear about opening a specific type of layer or the generator gallery. when i open the
bench window i cant change the bench." Four changes; no document op was added or changed; nothing moves the machine.

- **The bench's name is a picker** (`bench.rs`). The generator's name at the top of the bench's column is the
  framework's `Select`: a field with the name and a chevron. It lists every generator that has a bench. Starred ones
  come first, then the catalogue's groups (Procedural, Image, Bench, Other), each by name and each generator once.
  Unlisted ones (Hand Drift) are left out, as in the catalogue. A search field at the top narrows the list as you
  type. Picking one switches the takeover in place; the try row in Layers and the title bar follow (`library::bench_entries`,
  `Scene::switch_bench`).
- **Tries are kept per generator for the session.** A bench of a new drawing that you leave (another generator
  picked, Close, Escape, a click on a layer, Compose) is parked in memory with its tries and seed. Coming back to that
  generator shows it as you left it. A drawing in progress is cancelled when it is parked. Nothing is written to
  disk.
- **A bench reopened from a kept layer (Update mode) keeps the picker.** Leaving it asks nothing and abandons the edit,
  as Close does. Update was never pressed, so the layer is unchanged, and the new bench says so on its note line
  ("Left the Polygon / star edit: its layer is unchanged"). Its tries are dropped, not parked: they belong to that
  layer. I chose this over hiding the picker so a reopened layer is never a dead end.
- **Title bar Bench** (`Scene::bench_from_switcher`):
  - A selected layer with a bench: opens that layer's bench, one click, as before.
  - Otherwise: the generator benched last this session, with its kept tries.
  - With nothing benched yet: the catalogue narrowed to generators, titled **Open a Bench**. It drops the drawn kinds
    and the generators without a bench, its main button reads Open in Bench, and picking one (with a preset, if one
    is chosen) opens its bench without adding a layer.
  - Engine mode has no catalogue, so there it still opens Territory.
- **New layer in the Layers footer** (`layers.rs`). The small `Library…` text button is now a drawn button,
  `New layer` with a chevron: the stock Button, low radius, like the others. It opens a menu: Pen, Freehand, Shape,
  then Generator… (the catalogue as New Layer) and Gallery… (the Gallery). The framework's + still makes an empty
  drawing layer at once. A drawn kind picked while a bench has the window leaves the bench first.
- **Empty places**: an empty Layers list shows one quiet line at its top, wrapped to the column ("No layers yet: New
  layer, below, adds one"). With no layers the Inspector reads "No layers yet: New layer, under Layers, adds one"
  instead of "Select a layer".

**Left out.** Cmd+B (Layer › Open in Bench) is unchanged: it still opens Territory when nothing benched is selected.
The brief named the title bar. Making Cmd+B follow the same rule is one line in `main.rs` (`bench_from_switcher`)
if wanted. The picker has no
tooltip, because the framework shows it over the open list. The "drawn by" note moved to the line under the picker
(and stays in the status bar). The framework's `Select` keeps its typed filter between openings, so the picker takes
a fresh id each time the bench changes; a filter typed and then dismissed with Escape stays until the next switch.
The pinned Craft framework and the frozen kit files were not touched.

**Check.** New steps in `tools/check_entry.py`:
- **1b**, right after step 1: before any bench this session, the title bar's Bench with nothing selected opens Open
  a Bench (no drawn kinds); Enter on Territory opens its bench and adds nothing; Close parks it.
- **14ze**:
  - An empty document's two hints.
  - The New layer menu: its order; Pen, Freehand and Shape each one undo step with the tool taken; Generator… opens
    New Layer with the drawn kinds first; Gallery… opens the Gallery.
  - A reopened polygon left through the picker: nothing asked, the document's revision unchanged, the note shown.
  - Territory → Grid → Territory by the picker, with the try row and the title following, and Territory's tries and
    seed kept.
  - The title bar's Bench going back to the last generator benched, with its tries.

`open_catalogue` and `check_uiplot.py` now go through New layer › Generator…. After a pick they wait for the menu's
rows to leave the footer: the menu fades out over a few passes, and its `Pen` row was being taken for the
catalogue's. Pictures are in `native/app/shots-entry/runD/` (untracked): 02-03 Open a Bench, 147-156 the 14ze walk.

**State.** `check.py` (document mode, the path) **40 of 40, twice in a row** (287 s, 295 s). The earlier 38 steps
are unchanged, plus 1b and 14ze. `cargo test --release` in `native/app`: **62 passed** (one new,
`the_bench_picker_lists_each_benched_generator_once_starred_first`). One walk before those two hit the known
intermittent 14d timeout ("waiting for the recovery offer", the kill -9 recovery; RESULTS-benches.md row 13), in code
this change does not touch. Every input in the check is synthetic: the look and the feel of the picker and the menu
are Ian's to judge by hand.
