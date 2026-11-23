# Plotting and the dialogs, Ian's UI decisions: results (branch `native/uiplot`, 2026-11-23)

The "Dialogs and plotting" block of `docs/design/2026-11-23-native-ui-ideas.md` (Z1 to Z12) in document mode, simulator
only. Nothing here was run against hardware, the Pi, port 2942, AxiBridge.app or "AxiBridge Native".

## State

Green and committed on `native/uiplot` (`7147229` the build, `2ceb3dd` look fixes from the pictures and check
steadiness, this report after them). Final runs, on the last binary:

- `check.py` (document mode, background window): **34 of 34 twice in a row** (235 s, 207 s), new step 15d included.
  Earlier runs of the same binary: one 34/34, then one failure in 14j (the Fill tool's strip read a frame before it
  was painted, with more OS pointer events over the window than usual; a step outside my area, passed in every other
  run).
- `cargo test --release` in `native/app`: **46 passed** (one new: the quiet engine start sets
  `AXIBRIDGE_NO_AUTOCONNECT`). In `native/document`: **75 passed**, and 1 passed + 1 ignored in `versions_property`.
- `native/document/parity/docops.py`: **all scripts identical**. `door.py`: **door layers identical to Python's**.
- `.venv/bin/python -m pytest -q tests/test_mcp_*.py tests/test_backend_select_connect.py`: **138 passed** (136 + the
  2 new).
- **Not tried by hand**: every input in the check is synthetic.

Screenshots of every changed surface: `native/app/shots-uiplot/` (the first of the final pair; not committed, 189 MB
with the rest of the walk's pictures). The ones for this branch: `110`-`115` (the workspace in step 15b: estimate,
running, swap, done, stopped, refused), `116`-`121` (Sheets as a tab), `122`-`130` (15d: not connected, connected,
running with the large time left, one pass done, stopped with Return home, the Pens list, the Versions tab, the
catalogue, the Sheets tab), `uiplot-no-engine.png`, `uiplot-engine-started.png`, `42-pens-editor.png`,
`49`-`51` (Gallery), `61-versions-tab.png`, `11-module-browser.png` (now the catalogue).

## What was built, per handle

- **Z7 B, the Plot workspace** (`plotting.rs`, `main.rs` `body`): File > Plot… no longer opens a dialog; the workspace
  takes over the body as a bench does. The stage shows the paper and the drawing pass by pass in each pen's colour:
  what is still to come faint, what is drawn inked, the stroke being drawn inked up to the pen, the pen a ring at its
  position (from the engine's progress events while a pass runs, else the machine's reported position). The strokes are
  the pen-down moves of each pass's own plan (`/api/plan/document`'s `job.moves`, kept per pass at estimate time), so
  they come in the order the machine draws them after the plot-pass optimiser, and `paths_done` inks exactly those.
  The column: what is plotted (the label is the contract), the machine, the line that matters, the passes, Start,
  Pause or Resume, then Stop set apart under a rule, then Estimate again and Close, then the last log lines. It does
  not close while a job runs (Close and Escape say so), as before.
- **Z6, the line that matters is large**: before start the total time (30 pt), while running "N min left" with a thin
  progress bar under it and Next pen / Paths beside their labels, at the swap "Load <pen>" beside a large swatch of
  its colour. The engine's address is gone from view (it is in `ui.inspect`'s `plot.engine`).
- **Z10 B, the machine on the plot surface**: a Machine select of the engine's backends in Ian's words ("AxiDraw on
  this Mac", "AxiDraw through the Pi", "Simulator", saxi under the engine's label), Connect (the main action while
  nothing is connected) or Disconnect, and the connection line ("Connected · virtual"). Start waits for a connection
  ("Connect the machine to start."). Picking a backend sends `connect: false` (below).
- **Z11 B, no silent engine**: opening Plot only probes the app's port. With nothing there the workspace says "No
  engine is running." and offers Start the engine; that click starts the engine with `AXIBRIDGE_NO_AUTOCONNECT=1`
  (`engine::start_quiet`), so it connects nothing; connecting is the Connect click. Engine mode's own start is
  unchanged (it keeps AxiBridge.app's auto-connect).
- **Z12 B, Stop moves nothing; Return home after**: Stop still sends `{}`. Once a pass was stopped and the machine is
  idle, Return home appears; it sends the existing `POST /api/machine/goto {x: 0, y: 0}` (motion only from that
  click) and goes away once the carriage is home or another pass starts.
- **Z8, the pass choice**: with two passes or more, a "Plot" select: "All pens in order" and "Only N · <pen>". One
  pass alone is plotted and the queue ends after it (Done); the pass list marks the others "skipped". Back to all
  starts again at pass 1.
- **Z9, kept**: every pass is still sent through its `pen:<id>` target, one-pen drawings included, so the pen's own
  heights apply. The check asserts every pass's target.
- **Z1, the Pens list** (`pens.rs`): one row per pen, its parameters in the row under column headings (colour, Name,
  Colour well and hex, Line mm, Opacity, Barrel mm, Down %, Up %), each edited in place and stored as before (typed
  values on commit, a drag once the pointer is up; through the engine when one answers, else the file). A row is
  selected by a press anywhere on it; New pen, Duplicate and Delete (twice) act on the selected row. The file path
  and the two lines about saving are gone; a faint "saved" / "saving…" / the refusal stays under the list.
- **Z2, Versions as a tab beside Layers** (`versions.rs`, `main.rs`): File > Versions… brings the tab to the front;
  the list is read again each time it comes to the front. Keep This Version (the tab's main action), Restore and
  Delete (twice) as before. Undo works while it is in front: the check undoes an edit with Cmd+Z there.
- **Z3, one catalogue** (`library.rs`, `browser.rs`, `layers.rs`): New Layer… (the command, the row menu, Alt+click on
  the footer's +, and a new **Library…** button at the start of the Layers footer) opens the Module Library as
  "New Layer": pictures, stars, ratings, presets, the search field focused. Its first rows are the drawn kinds (Pen,
  Freehand, Shape) with small drawn glyphs; Enter in the search adds the lead row; a double click on a row adds it;
  each generator also has Open in Bench. As New Layer it starts afresh (no search, no category) and on Starred while
  anything is starred, as the quick list did; a typed search looks through every generator and a name match hides
  description-only matches. The footer's **+ makes an empty drawing layer at once** (Freehand, selected, Draw taken,
  one undo step). The old browser dialog is gone.
- **Z5, Sheets as a tab beside Layers** (`sheets.rs`, `main.rs`): while the tab is in front the canvas shows the sheet
  (the label, the paper, the page, the layout badge with Cancel), and File > Plot… or the tab's Plot… plots it; with
  the tab behind, the canvas and Plot are the drawing again. The tab holds what is shown, the page stepper and its
  one main action (Plot…), then the groups Layout, Tray and Export. The Inspector's group folds to its tab while
  Sheets is in front (it has nothing of the sheet to edit) and opens again when the tab goes behind.
- **Z4, Gallery tidied** (`gallery.rs`): the four filters on one line under the search, wider grid, a centred faint
  placeholder in the empty details, the file path gone from the foot, Add as layer the main action (in the details
  and in the corner preview panel), the preview panel's text in two short lines. It is still the large panel that
  folds to the corner while previewing.

## Engine-side change (one, compatible)

`POST /api/backend/select` takes an optional `connect` (default `true`, the web app's behaviour unchanged): with
`false` picking the native backend does not run `auto_connect`. The native app's plot surface always sends `false`,
so even "AxiDraw on this Mac" connects only on Connect. No new route, so `tools_api._MOTION` needed nothing;
`tests/test_backend_select_connect.py` covers both ways (hardware-free, the manager stubbed).

## Check changes (because the design changed)

- New step **15d** (`tools/check_uiplot.py`): the workspace replacing the body, labels of the backend choice,
  Connect from the surface (simulator only), the pass choice plotting pass 2 alone, every pass by its pen, the large
  time-left line (its text height against Next pen's), the pen position while running, Stop leaving the carriage,
  Return home to 0, 0; a second app on a free port with no engine (says so, starts nothing by itself, starts one on a
  click that is not connected, which goes when that app quits); the Pens list (columns, no path, a barrel typed in
  pen B's row stored through the engine); the Versions tab with Cmd+Z in front; the footer's + and the catalogue
  (drawn kinds first, typed search and Enter); the Sheets tab on the canvas and Plot plotting the sheet, then the
  drawing again.
- 13, 14e, 14f, 14k, 14t: New Layer is the catalogue now (opened by Library…; rows read from `ui.inspect`'s
  `library.modules.rows`; the Bench category stands where the Benches heading stood, and the check now asserts the
  named benches rather than a count of ten).
- 11: the lowest Layers row excludes the footer's Library… button.
- 14g: the pen's fields are read by row and column.
- 14j (`check_tools.py`): Versions is a tab; the Layers tab replaces the dialog's Close.
- 15b, 15c: the workspace's buttons are found on any layer, not only a dialog's; Start is clicked from a fresh reading
  and once more when the queue shows nothing 5 s later (Start acts only on a ready queue and an idle machine, so a
  second click never starts a second pass). A click on a workspace that had just opened did not take once.
- 14h: the preset name field is aimed at once the dialog holds still. The dialog grows by the prompt's rows and
  centres itself a pass later; a click from the first reading landed on Save preset (saving the default name) and its
  resend on the second rating star. That was the "14h loses a typed field" flake; pictures of it were taken.
- 14s: the revision is read once it holds still before the Hand Drift add (the documented two-checkpoint flake
  happened twice in a row under today's load; it comes from the bench's close landing late).
- `engine.rs` has a unit test that the quiet start sets `AXIBRIDGE_NO_AUTOCONNECT`.

## Borders with the other helpers

- **uiwindow**: Sheets and Versions are added to the Layers group in `workspace()` (`main.rs`), and the Inspector's
  group folds while Sheets is in front; when the arrangement moves Layers, the tabs should go with it. The Plot
  workspace is its own takeover in `body()`, first, before the bench; the title bar switcher (Compose, Bench, Sheets,
  Plot) can drive `scene.plot_wanted` and `scene.tab_wanted = Some(Panel::Sheets)`.
- **uilook**: I used the theme's own `Variant::PRIMARY` for each surface's main action and `Variant::DANGER` for a
  running Stop; general button shape and colour are theirs. The footer's Library… button sits where the
  framework's footer leaves room; if W7's unused footer buttons go, it can move into the footer proper.

## What Ian should try by hand

1. Simulator, isolated (as in PLOT-RESULTS.md): open the app with nothing on its port, File > Plot…: the
   workspace says no engine runs; Start the engine; pick Simulator; Connect; Start; watch the pen ring and the ink;
   Stop mid-pass, then Return home.
2. Two pens: the pen swap screen ("Load …" with the swatch); then "Only 2 · …" in the Plot select.
3. File > Pens…: edit a width and a height in the rows; is it "spreadsheety" enough?
4. Versions and Sheets tabs: undo with Versions in front; Sheets in front, File > Plot… plots the sheet.
5. The + in the Layers footer, then Library… and typing a name + Enter.
6. With the real AxiDraw, only after the simulator: "AxiDraw on this Mac" should not connect until Connect.

## Not verified

- **Hardware**: nothing touched it; "AxiDraw on this Mac" not connecting before Connect rests on the engine change
  and its stubbed test, not on a plugged-in AxiDraw. Return home on the real machine (it is `goto 0,0` with the pen
  up as the backend does it) was run on the simulator only.
- **The look** is provisional until Ian sees it: screenshots in `native/app/shots-uiplot/`.
- Double click on a catalogue row is checked only as a scripted pair of presses.
- The stage's ink follows `paths_done` and the reported position; a backend that reports neither (pi_ssh reports
  little) shows the drawing faint with no ink until the end.
