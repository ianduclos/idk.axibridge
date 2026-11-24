# The Linedraw bench in the native app (branch `native/linedraw`, 2026-11-24)

The brief: the Linedraw bench as an instrument (RESULTS-images "What is left" item 1, RESULTS-benches item 4), with the
web bench's capabilities: the image from the document's assets, the controls in groups, guides (face regions, people,
detail regions) drawn on the stage with the pointer and undoable inside the bench, live redraw, tries, Keep, reopening
a kept layer with its guides and Update. Rust where it exists, the Python door where it does not.

**State:** `check.py` (document mode, background) 38 of 38 twice in a row (see "Verification"); cargo test green in
native/engine, native/document and native/app; MCP pytest 136 passed; docops.py identical; door.py 17 of 18 with one
failure that predates this branch. Not tried by hand.

## Which engine draws what

| | Draws | Why |
|---|---|---|
| **Linedraw (sketch)** (`linedraw`) | **Rust** (`axibridge_engine::modules::linedraw`, bit-identical), on the bench's thread: 21 to 43 ms a redraw at the check's settings on its 240 × 300 image, 100 to 190 ms with Hatch scale near its finest (the full runs' four dial redraws: 27, 22, 101, 24 / 27, 29, 191, 40 / 27, 21, 100, 21 / 88, 31, 178, 43 ms; one dev run under other helpers' builds: 120 to 830 ms) | ported before this branch |
| Linedraw (sketch) on a clip (`name#`, the `frame` axis) | **Rust** (the engine's asset store resolves the frame) | same |
| **Linedraw v3** (`linedraw_v3`): analysis (faces found) and every redraw | **Python, through the door** (`linedraw` command: the web app's own job manager) | learned models (PyTorch, DSINE, MediaPipe) plus numpy/scipy/shapely tracing and shading; no Rust port exists and none was attempted here |
| Linedraw v3 on a clip | Python, as above; the guides reset when the frame changes (the web bench's rule: guides belong to one image) | same |
| The guides' editing, hit-testing, undo, the source image under the drawing | Rust, in the app | UI |

Linedraw v3's guides cannot redraw "in Rust": every guide asks the models for new evidence (a face region is a crop the
model reads again). With the check's synthetic evidence a v3 redraw through the door takes 0.7 to 2.4 s (Python's
render plus polling); with real models the analysis loads weights and can take minutes, which is why adding a guide
turns automatic redraw off, as in the web bench.

## What was built

- `native/app/src/bench_linedraw.rs` (new): the instrument, for both modules, inside the generic bench (Mosca and Second
  Reading are built the same way). Both: "Drawn by ..." and Show the image (the source under the drawing, faint, placed
  and rotated exactly where the drawing lies: `engine.rotate_points`'s clockwise turn and the kept layer's placement).
  Linedraw v3 adds: the models' readiness (the door's `status`), Analyse (an analysis job: faces found replace the face
  regions, identities taken; one step of the guides' history), Redraw, Automatic redraw, Components (contours, form
  shading, dark cores), Guides, and under Regional face + form the detail categories.
  - **Guides on the stage, with the pointer**: face regions are ellipses (drag inside to move, the dot at the corner to
    resize, drag on the image to make one), people and detail regions are polygons (drag inside to move, a vertex to
    reshape, drag on the image for a rectangle, or Draw outline and click points, then Finish outline or Enter). A
    click selects; the selected guide's own rows sit in the column (Include; a person's face; a detail's owner and
    category). The other modes' guides show faintly dashed. An outline that would cross itself is refused
    (`valid_outline`'s rule, checked before Python sees it).
  - **Undo inside the bench**: every guide edit (made, moved, resized, reshaped, deleted, a component or category
    switched, an analysis, the reset when the image changes) is one step of the bench's own history. Edit › Undo and
    Redo (Command-Z, Command-Shift-Z) and Delete reach it while the bench is open (`main.rs` asks the bench first), so
    the document's history is not touched; Undo and Redo buttons too. Undo selects the guide it brought back.
  - **As the web bench**: changing the image or frame clears the guides and identities; Regional face + form switches to
    detail regions and makes a whole-frame person (linked to the only face) when there is none; deleting a face unlinks
    its person, deleting a person takes its details; a face already another person's is refused.
- `native/app/src/bench_engine.rs`: Linedraw v3's route: `linedraw_job` starts a job through the door, polls it, and
  cancels it **cooperatively** when a newer try supersedes it or Cancel is pressed (the job ends its model process group
  itself; ending the worker, as a stale `generate` is ended, would orphan the model process). Its stage and fraction
  feed the bench's badge and status line. The drawing's components come back in order, placed as a kept layer opens.
- `native/app/src/bench_instrument.rs`: an instrument may now paint under the drawing (`underlay`), add column rows
  under the schema's rows (`column_after`), keep its own Undo, Redo and Delete, and ask for a Redraw that its `ready`
  holds back.
- `native/app/src/bench_generic.rs`: Linedraw's groups (Image, Drawing, Tone folded; v3: Image, Drawing, Shading and
  direction folded, Guides after them, the web bench's order) and the web bench's words for v3's choices (Light form,
  Regional face + form, ...), through a new `enumLabels` schema hint that `form.rs` shows.
- Reachable as every bench: the catalogue's Open in Bench (Linedraw (sketch) is in Image; Linedraw v3 also in Bench),
  Command-B on a kept layer, a double click on its row, the row menu and the Inspector's Open in Bench. Reopened, Update
  is the main action (the shell's).
- `axibridge/door.py`: a `linedraw` command (`status`, `start`, `get`, `cancel`) over the web app's own
  `linedraw.jobs.manager`; `native/document/src/door.rs`: `door::linedraw`. No document operation was added (Keep and
  Update are the existing `/api/layers/generate` and `/regenerate`), so docops.py parity is unchanged.

### Three fixes found on the way (the first two were not Linedraw's alone)

1. **Images an agent adds never reached the pickers** (`local.rs`): the window's image list was sent only on open,
   reload and pens. It is now sent whenever the asset store's version moved, so `put_assets` and `import_sequence`
   (MCP, `doc.apply`) show in every image select at once.
2. **A generic bench's row turned back to its opening value did nothing** (`form.rs`): `Form::edits` leaves out a field
   back at its opening value, and the bench lays edits over a recipe that already held the earlier change, so a choice
   turned back (Regional face + form, then Light form) or a box ticked off and on stayed changed. Benches now use
   `Form::bench_edits` (every field the rows changed since they were built); the Inspector keeps `edits`.

3. **A drag on the stage of a reopened bench was sometimes lost** (found by the check, about one run in three): egui
   hit-tested the window dock's own click-and-drag area (the whole body, `[40,68]-[1440,876]`, registered by the
   pinned Craft framework) above the bench's stage, so the press went to the dock and the guide did not move; no OS
   pointer event was involved (the check reads the app's trace). The Linedraw stage now takes the pointer in egui's
   Middle order (popups and tooltips stay above; over the drawing badge's Cancel it yields while a drawing is
   pending), and also starts a gesture from the pointer's own state when egui reports no drag. **The Magnetic field
   and Second Reading stages use a Background `ui.interact` the same way and may lose a press after a reopen too**;
   not changed here (other instruments), worth the same move.

## The check

`check.py` step **14z** (`check_linedraw.py`), document mode, on a document of its own, with **synthetic model
evidence**: the step writes `linedraw.json` into the run's isolated config (never the user's) naming
`tools/linedraw_synthetic_worker.py`, which writes evidence of the real worker's shapes (the image's own edges as line
maps, a full foreground, normals from luminance, one proposed face). The real runtime runs unchanged around it. The file
is removed when the step ends, so 14q's "refused, not configured" case is unaffected. Pixels and pictures are
synthetic: no photograph, no model, no derived geometry is a fixture. Each drag on the stage reads the app's trace of OS
pointer events: a drag that does not land while a real cursor crossed the window is made again once and named in the
step's result; one that does not land with no OS event fails, with the trace.

## Not built, and why

- **Keep separate layers** (the web's `detach`: each component kept as its own frozen layer) is not here: it needs the
  completed job's geometry bound to the live project (`completed_snapshot`), i.e. a document operation of its own. Keep
  makes one ordinary Linedraw v3 layer, as the web's Keep does.
- **Numeric face fields and the vertex text areas** of the web's "precise coordinates" disclosures: the stage replaces
  them; a typed coordinate is not offered.
- **Exclusion polygons** of a detail region (`exclude_polygons`) are kept as the recipe has them but cannot be drawn.
- **No Rust port of Linedraw v3** (see the table).
- The image shown under the drawing is decoded by the engine (EXIF-corrected); Python bounds v3's input to 1536 pixels;
  the aspect is the same, so the guides line up, but a different crop rule would not be caught.

## What Ian should try by hand

1. A real photograph with the real models configured (`tools/setup_linedraw.py`): Analyse, wait for the badge, check
   the face ellipse lands on the face; drag a second face region; Redraw; move it with automatic redraw on and watch
   how long each redraw takes with real evidence.
2. Regional face + form: a person outline clicked point by point, a detail region dragged out, Hands and feet only.
3. Command-Z and Command-Shift-Z in the bench (guides only), then close the bench and Command-Z (the document's).
4. Linedraw (sketch) on a clip: play the frame axis with Show the image on.
5. Whether the faint image under the drawing is the right strength, and whether the guide colours read on it.

## What I could not verify

- Real models (none configured where the check runs; the user's config was not read): redraw times with real
  evidence, real face detection, MediaPipe.
- Cancel of a real long analysis ending its model process group in practice (the code path is the web app's; the
  synthetic worker finishes in about a second).
- Anything by hand on Ian's screen.

## Verification

- `cargo build --release` in native/app: built (one warning that predates this branch, `library.rs`).
- `check.py` (document mode, background), on the final build (`cbbca4e`): **38 passed, 0 failed twice in a row** (runs
  5 and 6: 257 s and 275 s). Before them: run 1 passed; run 2 failed in 14z (the lost drag after a reopen, fixed in
  `cbbca4e`); run 3 passed; run 4 failed in 14g Pens ("the new pen in the library", 67 OS pointer events and a focus
  change during that run: the machine was in use; 14g passed in every other run). Step 14z's line in run 6: "sketch in
  Rust: groups Image, Drawing, Tone; redraws [88, 31, 178, 43] ms; image under; clip frame stepped. v3 through the door
  (synthetic evidence): analysed, face made, moved, resized, Command-Z/Shift-Z and Delete in the bench (document
  untouched), person outlined, detail dragged and reshaped (8 guide steps); kept (one step), Command-B reopened, Update
  (one step), double click reopened; undone".
- `cargo test`: native/engine 123 passed (1 ignored); native/document 78 + 1 passed (1 ignored; new:
  `door::tests::linedraw_jobs_answer_through_the_door`); native/app 60 passed (new: the instrument's four tests and
  `form::tests::a_choice_turned_back_is_a_bench_edit`).
- `.venv/bin/python -m pytest -q tests/test_mcp_*.py`: 136 passed. `tests/test_linedraw_jobs.py` and
  `test_linedraw_runtime.py`: 11 passed (the job manager the door command wraps).
- `docops.py`: all scripts identical (no document operation was added).
- `door.py`: 17 PASS, 1 FAIL `no-memo-no-python` ("0 layer(s) wait for Python"). Not this branch's: the script still
  names `hand` and `eigen_fill` as the effects only Python has (`UNPORTED`, line 264), and the base of this branch
  merged `native/rsfx2`, which ported both, after the last fix of that script (4ef583e). The integration helper on main
  owns it.
- Screenshots: `native/app/shots-linedraw/` (untracked): 01-03 the sketch (drawn, image under, a clip's frame), 04-09
  Linedraw v3 (analysed, a face made, moved, a detail region, an outline being clicked, regional), then Keep, the
  reopened layer; `full1/` and `full2/` hold the full runs' pictures.

Looked at critically: the source image was too strong under v3's ink at first (faded from 47 % to 28 %); the style
choices showed raw ids (now the web's words); the guides list was above the image picker (moved under the groups, the
web's order). Still open to taste: the guides' colours (yellow faces, green people, the accent for the selected one) and
the dashed faint guides of the other modes.
