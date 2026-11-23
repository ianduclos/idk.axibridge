# Sheets, trays and output: results (branch `native/sheets`, 2026-11-23)

Grid sheets, the tray of frozen sheets, the contact sheet, the exports and "Export for the web app" in the native
app, document mode. The Plot dialog plots the sheet or tray sheet the Sheets workspace shows, through the same guided
pass queue as the drawing. Nothing here moves the machine except Start in the Plot dialog.

## What was built, file by file

### `native/document` (the document crate)

- **`src/sheets.rs` (new)**: the grid sheet, ported from `Session.sheet_document`, `_grid_place`, `_sheet_marks`,
  `_sheet_groups`, `sheet_passes`, `sheet_pages`: `Spec` (cols, rows, frames, t range, margin, crop `timeline|full`,
  marks; the web app's bounds and words), every frame resolved EXACTLY at its master time through
  `resolve::resolve(.., Some(t))`, the shared scale over all frames, the one-per-bake rotation choice, the portrait
  cell remap, the crosshairs on the first pass, passes grouped by pen in the order of each pen's first layer.
  Frames are cached process-wide (key: a fingerprint of the project without its tray, every layer's geometry key, the
  pens' widths; plus the time; 512 MB budget), so stepping pages, a capture or an export after a preview resolve
  nothing again. `frames()` takes a stop flag (checked between frames) and a progress callback. `grouped()` is
  `_grouped_document("all")`; `request()` builds the plot handover body for a sheet: one layer per pass, carrying
  its pen.
- **`src/staging.rs` (new, `ops::staging`, re-exported as `axibridge_document::staging`)**: the tray as document
  operations, each validate-then-commit and ONE undo step: `capture_to_staging` (kinds `sheet`, `frame`, `plot`),
  `rename_capture_group`, `delete_capture_group`, `duplicate_capture_group`, `reorder_capture_groups`,
  `rebake_capture_group`, `insert_staged_sheet` (one baked layer per pass, old layers hidden). The tray keeps
  Python's shape (`project.staging`, each sheet's frozen drawing a layered SVG in `State::staged` under its `file`),
  so a package saves it as it saves the web app's, and an export for the web app carries it. `staged()` reads a
  sheet back: the engine's SVG reader for ours, and `read_vpype()`, a small reader for the vpype SVGs the web app
  writes (old projects' trays). Four unit tests.
- **`src/export.rs` (new)**: the layered SVG (`inkscape:label`'d groups, one per layer or pass, shortest round-trip
  coordinates; readable by `svg_io.doc_from_svg` and the engine), `snapshot_svg` character for character as
  `project_io` writes it (17 significant digits, real fills), `safe_name`, the plot options' crop (`crop_rect`,
  a Liang-Barsky cut, as `session.cropped` applies to exports), a stored zip writer (no new crate), atomic file
  writes, `drawing_svg`, `passes_svg`, and `web_folder`: Export for the web app (DOCUMENT.md E3), built in
  `NAME.partial` and renamed, refusing a folder that exists.
- `src/lib.rs`, `src/ops.rs`: the module lines. `src/replay.rs`: seven op names and their dispatch.
  `src/http.rs`: the web app's staging routes as document operations (so the MCP's `native` target's `call_api`
  reaches the tray). `src/bin/axdoc.rs`: `axdoc sheet FOLDER SPEC` and `axdoc export-web FOLDER OUT`, for the
  parity script.
- **`parity/sheets.py` (new)**: the proof against Python (below).

### `native/app`

- **`src/sheets.rs` (new)**: the Sheets workspace, a takeover of the window body as a bench is (File > Sheets…). The
  stage shows ONE thing and prints it: "Showing: Live sheet · page 1 of 2 · 6 frames, 2 × 2 a page · t 0.00 to 1.00"
  or "Showing: Tray sheet (frozen) · NAME · sheet 1 of 2". The paper with the guide and the cell lines, the page in
  each pass's pen colour. The column: Plot…, Close; **Grid sheet**: presets 1, 2, 4, 16 frames a page, Columns,
  Rows, Frames, From and To on the timeline, Cell margin, Crop, Crosshair marks, Page − / Page +, the page's passes
  (pen, paths, points), Capture to tray, Export page SVG…, Export sheets zip…, Contact sheet PNG…; **Tray**: Capture
  drawing, Export tray zip…, each group with its sheets as numbered buttons (click shows that sheet), and for the
  group shown: Insert as layers, Rename…, Duplicate, Re-bake, Up, Down, Export SVG…, Export zip…, Delete. A layout
  runs on its own thread: the old page fades under a veil, a badge reads "Laying out page 1 of 2…" with "frame 3 of
  6 · 2 s" and a Cancel button; Escape cancels too. A tray action runs on a thread and the column counts its
  seconds. `doc.sheet`, `doc.sheet_request` and `doc.export` (control channel) live here.
- **`src/output.rs` (new)**: the exports and their save panels (Craft's `Dialogs`, `AXIBRIDGE_SAVE_FILE_ANSWER=DIR`
  answers a panel with `DIR/<suggested name>` for the check), each export on a thread with its seconds in the
  status bar and "exported … to PATH (n s)" or "export refused: why" at the end; the PNG rasteriser (round,
  anti-aliased lines at each pen's width, the portrait quarter turn as the canvas shows it; 8 px a mm for the
  drawing, 4 for each page of the contact sheet) and the contact sheet (pages side by side on a grey ground).
- `src/plotting.rs`: `Shown` (a label, the request builder, whether the geometry is already pen-compensated); when
  Plot… is asked for while Sheets is open, the dialog plots what the stage shows; its first line reads "Plotting:
  …" (the drawing on the canvas, or the sheet's label). A sheet's request is refused when the document changed since
  the page was laid out. A web-app tray sheet (stored compensated) is refused when holder calibration is on or
  unknown (it would shift twice). Everything else (estimate, queue, pen swaps, Start only by a click) is unchanged.
- `src/main.rs`: `mod` lines, the commands (Sheets…, Export Drawing as SVG…, Export Drawing as PNG…, Export Tray as
  SVG Zip…, Export for the Web App…), a File > Export submenu, two Scene fields, the body takeover (after the
  bench's), `sheets::tick` beside the Plot dialog, `ui.inspect`'s `sheets`. `src/control.rs`: three method names,
  one dispatch line, the `sheets` field of `ui.inspect`.
- `tools/check.py`: step **15c** (one function and one line in the step list), plus `AXIBRIDGE_SAVE_FILE_ANSWER` in
  the app's environment and `import urllib.parse`.

## Commands run, with real results

All with `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`, isolated config and projects folders, temporary ports,
simulator only.

| # | command | result |
|---|---|---|
| 1 | `cargo build --release` (document) | first: 3 type errors (Arc<Frame> vs Frame, `Key` not `u128`); fixed, builds clean |
| 2 | `.venv/bin/python native/document/parity/sheets.py` | first: fixture had no pens (isolated config), effects not registered; then 2 tray FAILs that were only pinned-id offsets (Python's capture snapshot draws an id) and an insert compared bit for bit through a stored SVG (exact to 2.8e-14 mm, not bit for bit); then **62 PASS, all passed** |
| 3 | `cargo test --release --lib staging` (document) | first: my crop test expected 2 pieces, the geometry gives 1 (the test was wrong); then 4 passed; read-back difference 2.8e-14 mm |
| 4 | `.venv/bin/python native/document/parity/docops.py` | all scripts identical |
| 5 | `.venv/bin/python native/document/parity/door.py` | door layers identical to Python's |
| 6 | `cargo build --release` (app), cold | 47 min on the shared machine; first: unresolved `axibridge_document::sheets` / `staging` (re-export missing), a borrow error; fixed |
| 7 | `check.py --shots … --keep` run 1 | 23/24: 15c 422 from the engine (simulator `time_scale` 0.05 < its minimum 0.1) |
| 8 | run 2 | 15c: the plot step's edited document asked Replace? (fixed: `doc.open` with `recovery_action: discard`) |
| 9 | run 3 | 15c: the column's sections did not show (I passed the body as Craft `Section::controls`, the header slot); fixed to `.show(ui, …)` |
| 10 | runs 4-6 | 15c: marks expected on but never ticked (the check now ticks the box: +18 paths); the tray's "1" button found the "1 frame a page" preset first; the export reader passed a str path to `project_io`; a 60 s wait for a panel folder the check never created dropped the control connection |
| 11 | run 7 | **24 passed, 0 failed, 104 s** |
| 12 | `cargo test --release` in `native/document` and `native/app` | document 56 passed (+1 and 1 ignored in the integration tests), app 20 passed |
| 13 | final `cargo build --release` (Escape left to the Plot dialog while it is open), `check.py --shots` | **24 passed, 0 failed, 117 s** |

Step 15c covers: the page laid out by the app against the web app's own `/api/preview/sheet` of the same project
(pass count, path and point counts per pass, both pages); the 16 and 4 presets; Frames typed to 6 (two pages); Page +
and Page −; Crosshair marks (+18 paths on the first pass); Capture to tray (one revision, the tray sheet shown);
Plot… from Sheets: the dialog reads "Plotting: Tray sheet (frozen) …", two passes named by their pens, Start pass 1
on the simulator, no second pass without a click, Start pass 2, Done; the live sheet's own estimate and label;
Duplicate then ⌘Z; Insert as layers (+2 baked layers, the old ones hidden) then ⌘Z; every export written through
`doc.export` and read back by the web app's own code (`svg_io.doc_from_svg`, `zipfile`, PIL, `project_io.load_project`
of the web folder: same layer names, the tray's 2 sheets of 2 passes); an export over an existing file refused;
File > Export Drawing as SVG… through the save panel; Save As and reopen keep the tray, and its sheet reads back.

Pictures I looked at (`check.py --shots`): `54-sheets-live` (2 × 2, the rectangle and the Lissajous in each cell,
cell lines faint), `55-sheets-16`, `56-sheets-page-2` (frames 5 and 6, the Lissajous shrinking as keyframe B
does, the column complete), `57-sheets-tray`, `58-sheets-plot-tray` (the dialog over the workspace: "Plotting: Tray
sheet (frozen) · 2 × 2 · 6 frames · sheet 1 of 2", the passes, crosshairs at the cell corners in pen A's blue),
`59-sheets-reopened`, and the exported `contact.png` (both pages side by side, marks, pen colours).

## Parity (`native/document/parity/sheets.py`, 62 checks)

1. **Grid sheets, bit for bit.** Five layouts (2 × 2 / 4 frames; 4 × 4 / 16 full crop with marks; 2 × 1 / 5 no margin
   with marks; 1 × 1 / 3 over t 0.2..0.8; 3 × 2 / 7 over t 0.9..0.1 margin 12.5), each in portrait and landscape, on
   the `family` fixture (an Animate family, an occluder, a region) with two pens: every page's pass order and every
   pass's drawing identical to `Session.sheet_document` (SHA-256 of the doubles). No 0.05 mm allowance was needed.
2. **The tray.** A sheet capture (2 × 2, 6 frames, marks) and a drawing capture: groups, sheets, files and pass
   statistics (pen, name, colour, paths, points, pen-down distance) equal to Python's, ids compared by order of
   appearance.
3. **Insert as layers** through the stored SVG: same pens, names, paths and points; the layers before it hidden.
4. **An old project's tray** (the web app's vpype SVG): inserted here, pens as Python's, coordinates within
   1.9e-05 mm of the layout it froze.
5. **Export for the web app**: the folder loads with `project_io.load_project` equal to the fixture (file references
   aside), every layer's source geometry bit for bit; an existing folder is never written over.

## Choices made

- **Placement: a workspace takeover (File > Sheets…)**, the bench's pattern, not a dialog and not a panel tab.
  Alternatives: a side-panel tab beside Layers (Ian's pick allows it; it would need a dock change in `main.rs`), or
  a window of its own. The takeover keeps the main window unrearranged and makes the "what the canvas shows" label
  literal: the stage IS the canvas while Sheets is open.
- **Plot plots what the stage shows.** With Sheets open, Plot… (the workspace's button or File > Plot…) plots the
  page or tray sheet shown; with it closed, the drawing as before. The dialog's first line names it.
- **Pen registration is applied once, at plot time.** Python bakes the nib offset into a sheet and into a tray
  capture; here sheets and captures stay uncompensated and each pass is handed over with its pen, so the engine's
  `plot_document` offsets it (the same arithmetic, after placement). Captures made here carry `format.compensated:
  false`. Consequence: exports from here carry the uncompensated drawing (identical with calibration off, the
  default). A web-app capture (compensated) is refused for plotting while calibration is on or unknown.
- **Captures made here keep no snapshot** (`snapshot: null`). Python's snapshot feeds only relayout and A/B
  interpolation, not offered here; Re-bake needs only the format and works.
- **Insert as layers names the layer by the pass's pen** ("flip · sheet 1 · Red"); Python names it by the SVG
  layer's label, which for a vpype file is its number ("… · 1").
- **Frames are resolved exactly** (the plot's path), not the canvas's fast resolve.
- **Contact sheet** = every page of the grid sheet in one PNG (the web app removed `bake_contact_sheet` for
  capture + insert; both exist here).
- **PNG** = a picture of the paper and the drawing at 8 px a mm, not a screenshot of the window.
- **Old trays** that are neither our SVG nor vpype's say so on the stage and are kept verbatim.

## What Ian should try by hand

1. An animated project, File > Sheets…: the presets, Frames, From/To, margin, crop, marks; Page − / +. Does the
   layout feel immediate enough on a big project (the badge counts frames; Cancel and Escape stop it)?
2. Capture to tray, click its sheets, Re-bake after an edit, Insert as layers, ⌘Z.
3. With a tray sheet shown, Plot…: the first line of the dialog, the passes, the pen swap.
4. File > Export: each kind, then open the SVG in the web app or Inkscape; Export for the Web App and open the folder
   in the web app.
5. An old project with a tray made in the web app: do its sheets show and plot?

## What is left (a list a fresh agent can continue from)

1. **Relayout and A/B interpolation** of tray groups (`relayout_capture`, `interpolate_captures`): need the capture
   snapshot (`_capture_snapshot`) stored by `capture_to_staging` (the state's layers, groups and geometry; in a
   package, as pieces) and a port of the interpolation core (`tween.py` blend functions).
2. **Rename** in the tray uses an inline text field in the column; Enter does not commit it (the app's known Enter
   limit), the Rename button does.
3. **Drag to reorder** tray groups (Up and Down only now).
4. **GIF / MP4 / frame-sequence exports** (`/api/animation/export.gif|mp4|zip` without a grid) are not ported.
5. **Raster preview** of the animation (the web app's preview window) is not ported.
6. The frame cache's key does not include assets: an asset replaced without any other edit keeps old frames until
   the document changes (rare: an upload is followed by an edit that uses it).
7. `doc.export` runs on the UI thread when an agent calls it (as `doc.save` does): a large contact sheet holds the
   window that long.
8. The plot handover of a sheet names each pass layer by its pen id (the engine names the plotted layers by it).
9. Sheets do not yet follow the master timeline bar (no timeline in the native app yet).
10. The MCP has no dedicated sheet tool; `call_api` on the `native` target reaches the staging routes; `doc.sheet`,
    `doc.sheet_request`, `doc.export` are control-channel methods only (docs/MCP.md not updated).
11. `native/README.md` and `BACKLOG.md` are not updated (left for the lead, to keep merges easy).

## Unverified

- Everything by hand: all input in the check is synthetic, and no plot of a sheet ran on paper (simulator only).
- Sheets with groups that hold tweens (the engine refuses tweens in grouped projects: the layout then says it cannot
  resolve), clip-follow frame sequences, and projects with Python-only effects (frames go through the door memo; not
  tested).
- The save panel itself (the check answers it by environment variable).
- Very large projects: the layout cost is frames × an exact resolve; not measured.
- Reopening a document this same process just saved shows "(read-only)" in the title (seen in the check's picture
  59 and by hand on an isolated instance); it comes from the existing lock handling, not from this work, and was not
  investigated.
