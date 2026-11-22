# Hand fixes: the first hand test of the native app (2026-11-22)

Ian tried the bundled app by hand and found these. Each was reproduced first in an isolated run, fixed at its cause,
and given a regression that fails without the fix. Nothing is committed; the work is in the tree for the lead.

**State:** all seven items fixed and green: `check.py` (document mode) 22 of 22 passed (83 s); `cargo test --release` in
`native/document` 45 of 45 and in `native/app` 15 of 15; `native/document/parity/door.py` 10 of 10 identical to Python
(the new `door-keep-group` included). **Not tried by hand**: input in the check is synthetic. The bundle was rebuilt
once, at the end.

## 1. "The spline lines on pen tool shouldn't be white"

- **Reproduction.** The check's own pictures (step 14e) before the fix: the pen draft's path, the anchor overlay, the
  knife and shape previews were all already blue (the theme's accent, `#378ef0`). What was white is the **direction
  handles' arms** of the last anchor while drawing: in `19-pen-draft` the arm between the two handle circles is a white
  1-point line on the cream paper, nearly invisible. That is what a person sees while pulling a curve out.
- **Cause.** Craft's `PenTool::paint_pen` draws those arms in `look.handle.fill.off.rest`, the theme's handle fill,
  which is fixed white (`craft-libs` `crates/draw/src/ui/pen/tool.rs:755`, the token `overlay.handle_fill` =
  `Rgba::WHITE` in `crates/theme/src/values.rs:268`). Everything else the pen tools draw uses `overlay.line`, which is
  the accent. Craft's own anchor overlay (`BezierOverlay`) draws its arms in the line colour; only the draft pen does
  not. Nothing in this app passed a colour. The landing line (a stored path shown thin until the drawing has it) was
  the ink colour `#26241f`, invisible off the paper.
- **Fix** (`native/app/src/pen.rs`). Craft is a pinned git dependency, so the fix is in our wrapper `PenHost`: after
  Craft paints, it repaints the last anchor's arms in the pen's line colour (between the anchor's square and the
  handle's circle, which stay as Craft draws them). To paint the draft as it is in this pass, not one pass late, the
  host now drains the tool's events after every input and keeps the newest draft; the pass hands those events on to
  `take_pen_events`. The landing line takes the same colour. Every pen-tool line now comes from one helper,
  `line_look`, so the draft, its arms, the freehand stroke, the shape and knife previews and the landing line all use
  the accent the selection box uses.
- **Test.** `check.py` step 14e reads the `pen-draft` picture (a plain-Python PNG reader) and samples the out arm
  between 30 % and 70 % of its length: blue over red must exceed 80 at 5 of 7 points. White, the paper and the ink
  score 0 or below; the accent scores about 185.
- **Pictures after the fix** (`check.py --shots`, run 3, which I looked at): in `19-pen-draft` the path, the anchor
  squares' outlines, the handle circles' outlines and now both arms are the accent blue `#378ef0`, readable on the
  cream paper; the last anchor is filled blue, the others white with a blue edge (Craft's look). `20-pen-stored`: the
  selection box is the same blue. `27-knife-drag`: the knife's dashed line and cut dots blue. The arm sampler reads
  blue-over-red of about 185 along the arm now; on the pre-fix picture it read −13 at every point (paper).

## 2. "Offset fill is not working at all"

- **Reproduction.** A scratch driver on `check.py`'s `Run` (isolated config and projects, temporary ports) added
  effects from the inspector's Add effect select, exactly as a user does, and read `doc.state` and `doc.resolved`:

  | layer | Offset fill | Hatch fill | others tried |
  |---|---|---|---|
  | filled hexagon (polygon) | 7 → 95 points, rings drawn | 7 → 65 | Coherent jitter 7 → 181, Contract/expand 7 → 37, Hand 7 → 601 |
  | text_fill "AXI" | 117 → 131 (Python: 117 → 131) | 117 → 211 | |
  | closed pen path | 5 → 65 | 5 → 81 | |
  | open pen path | 4 → 4 | 4 → 4 | |
  | unfilled rectangle, Lissajous | unchanged | unchanged | |
  | (Depth map displace with no image) | | | unchanged, as in Python |

  Every effect reached the document as one step, with exactly Python's default params, resolved and redrew
  (picture: rings in the hexagon). The add-effect path and `offset_fill` are fine. text_fill with its default empty
  text draws nothing at all, which is deliberate.
- **Cause.** Not a broken effect: the fill effects (Offset fill, Offset fill v2, Hatch fill, Eigen fill) act only on
  closed, filled paths and pass everything else through unchanged, and nothing said so. An open pen line, a Lissajous
  or a rectangle with Filled off gives no visible change and no word. The likeliest case for Ian is a pen path (open)
  or a generator whose shapes are not filled.
- **Fix.** The app now says it where the effect is: the step's row in the inspector reads **nothing to fill** on its
  header (in place of its value), and its body starts with "Nothing to fill: this layer has no closed, filled shape.
  Open lines and unfilled outlines pass through unchanged; close the path, or turn on the generator's Filled."
  - `server.rs`: `ResolvedPath` keeps `filled` (the engine's JSON always had it; document mode fills it in
    `local.rs`).
  - `canvas.rs`: the plot records per layer whether its drawing holds a closed, filled path (`layer_filled`,
    `closed_filled`).
  - `inspector.rs`: `nothing_to_fill`: an enabled fill step with `outline` on (its default), on a visible, drawn,
    non-region layer whose drawing has no closed filled path. Effects keep `filled` and closure by contract, so a
    fill that worked always leaves filled outlines in the drawing; with Keep outline off the note stays silent.
- **Test.** `check.py` step 8: Offset fill added to the unfilled curve reads `nothing to fill` on its header and the
  sentence in its body, then is removed (one step each). Step 10: Offset fill added to the filled polygon fills it
  (points more than triple), its header reads its spacing, not the note; undone.

## 3. Gesture Studies: "doesn't change with study dropdown" → it did, slowly

Ian's correction: "wait it did work just took a lot of time". The defect is that the bench looked dead while Python
drew.

- **Reproduction.** Picking Shape atlas: the old drawing stayed at 45 % opacity, a small grey "drawing…" sat in the
  paper's corner, nothing counted; picking another study while it drew waited for the slow one to finish (the bench's
  one worker thread was inside the door call).
- **Cause.** `bench.rs`: the pending state was a corner label (`painter.text(... "drawing…" ...)`), and the worker
  only skipped stale requests *between* requests: a running Python request ran to its end (`door.rs` `exchange`
  blocks; a door request cannot be cut short inside Python).
- **Fix.**
  - The study's name and controls switch at once (they already did; the select and the rows rebuild on the pick).
  - While a drawing is pending, the old drawing fades under a paper veil, and a badge in the middle of the paper
    reads "Drawing Shape atlas…", the seconds since it was asked for, "the faded drawing is the previous one", and a
    **Cancel** button. The status bar reads "drawing Shape atlas… 7 s · Cancel or Escape stops it".
  - Cancel (or Escape while drawing) stops it: the current try goes back to its last drawing; a try that never drew
    is dropped and the controls go back to the drawing shown. The status bar says "drawing cancelled".
  - Picking again does not wait: `door::interrupt(thread)` (new, `native/document/src/door.rs`) ends the worker when
    the request on the wire belongs to the bench's thread (never a document resolve's), the request answers
    `interrupted`, the door goes back to Off and the next request starts Python again (about a second). The bench
    stops a request a newer one has made stale once it has run a second, never while a dial is held (a drag would
    restart Python again and again).
  - Stage progress: the door has no progress channel (`report_progress` reaches only the web app's `X-Axb-Task`
    stream), so the timer stands in for it; adding progress would mean interleaved frames on the door's pipe.
- **Tests.** Rust: `door::tests::interrupt_stops_a_long_request` (a Shape atlas request stopped from another thread
  answers `interrupted` within seconds; another thread's id stops nothing; the door draws again after). `check.py`
  step 14f: Shape atlas picked → within 3 s the bench reports it pending, the badge and Cancel show and the select
  reads Shape atlas; after 1.6 s the status counts seconds; Cancel goes back to Hand Drift; Shape atlas picked again
  and then Drawing and its measure after 1.5 s → it draws in under 15 s (without the interrupt it waits ~40 s).
- **How long each built-in study takes through the door** (this Mac, a fresh worker, the bench's own request; first
  column the study's defaults, second its seed moved on, uncached; "no seed": the study has no seed control):

  | study | defaults (s) | seed moved on (s) |
  |---|---|---|
  | Hand Drift | 0.34 | 0.24 |
  | Danced chain | 3.50 | 6.91 |
  | Two voices, one surface | 9.34 | 3.02 |
  | Drawing and its measure | 0.26 | 0.29 |
  | Shape atlas | 43.19 | 33.69 |
  | Conversation | 1.47 | 1.11 |
  | Annotated page | 3.62 | 2.59 |
  | Three voices | 0.62 | 0.63 |
  | Numbered atlas | 0.28 | 0.28 |
  | Dance and its atlas | 0.03 | no seed |
  | Margin chart | 0.17 | 0.15 |
  | Merged shadow | 0.88 | 0.79 |
  | Chorus, several pens | 0.76 | 0.63 |
  | Sampler | 0.68 | 9.77 |
  | Ledger, straight rules | 13.49 | 4.80 |
  | Leaf miner gallery | 0.15 | 0.26 |
  | Brood gallery | 0.39 | 0.31 |
  | Drawing and its specimen plate | 0.31 | 0.30 |
  | Taxonomy of one hand | 0.14 | 0.13 |
  | Re-chained from its atlas | 0.26 | 0.31 |
  | Dance, atlas, one line | 0.07 | no seed |
  | Bold swell | 0.11 | 0.13 |
  | Dry line, swelling answer | 0.14 | 0.12 |
  | Swell sentence | 0.13 | 0.15 |
  | Found ground (after Oehlen) | 0.40 | 0.28 |
  | Where a limb stops, it writes | 1.08 | no seed |
  | Where a limb stops, it writes (levitation) | 0.78 | no seed |
  | River belt, tighter (a line that morphs) | 0.16 | 0.16 |
  | Revived keeps, composed | 1.96 | 2.49 |
  | Lines that listen | 0.75 | 0.65 |
  | Amazon, zooming | 0.04 | 0.04 |

  Slow: Shape atlas (34-43 s), Ledger straight rules (5-13 s), Two voices (3-9 s), Sampler (up to 10 s), Danced
  chain (3.5-7 s), Annotated page (2.6-3.6 s), Revived keeps (2-2.5 s). Everything else is under 1.5 s.
- **Found while measuring, fixed:** Seed − / Seed + on a study with no seed control sent a `seed` value Python
  refuses ("unknown control value(s) ['seed']"), so the bench showed an error. They are now disabled on such studies
  (`has_seed`).

## 4. Measuring devices in the Gesture Studies bench

- **What was missing.** The native bench had no Measure section; Keep made one layer.
- **Built.**
  - A **Measure** section in the column (collapsed, "N on"): the door catalogue's 13 devices in their order, each a
    box (slow ones say "(slow)", the device's description as its tooltip); a device that is on shows its Placement
    (over, under, margin, beside), its Side for margin and beside, and the controls the catalogue shows for it
    (sliders, boxes, choices; the ledger's "Rules drawn by" lists straight or the library's hands). Turning a
    device off and on again brings it back as it was; a new placement takes the catalogue's side and size where it
    is the device's own, as the web bench does.
  - The preview draws the devices on the sheet, each ink in its colour (the door's `generate` now also answers the
    source's preview report, `styles` and `extra`). Under a device that drew nothing the bench says why (the
    catalogue's own sentence), or Python's error, or how long it took when that was 2 s or more.
  - Keep reads **Keep as group** when the study keeps as a group, as the web bench decides: devices on, measurements
    the study draws itself (`measure_roles`), or a voices study. It posts `/api/gesture-studies/keep`.
  - `axibridge/door.py` (the one Python file changed): a `keep_group` command runs
    `Session.keep_gesture_study_group(params)` in a throwaway session and hands back the group, its layers in
    drawing order, the pens they use, the order the session minted the layers' ids, how many pens it added to the
    library, and each member's geometry.
  - `native/document`: `keep_gesture_study_group(params)`, a document operation (`door_layer.rs`), one undo step; ids
    of its own minted in Python's order; the pens merged into `pens_used`; each member's geometry frozen as made in
    Python. HTTP `POST /api/gesture-studies/keep`, replay vocabulary `keep_gesture_study_group`. A study that keeps as
    one layer is refused, as the session refuses it.
- **Parity.** `native/document/parity/door.py door-keep-group` (on the `grouped` fixture, resolves compared): Hand
  Drift with three devices (margin, under, beside), undo, redo, Drawing and its measure (drawing + Chart), the same
  with Survey marks, a hide, a one-layer study and an unknown device refused on both sides: identical to Python's
  `Session` in project JSON, source geometry bits and the resolved drawing. The harness seeds the pens first: both
  sides share one pen library, and whichever made a missing pen first would mint an id the other never mints.
- **Found while testing, fixed:** a Keep the document refused (Python: "the measuring devices found nothing to read
  in Drawing and its measure; turn on another one", when the only device drew nothing) vanished: the bench wrote
  its readout to the status bar every frame, over the refusal. It now writes it only when the readout changes.
- **Test.** `check.py` step 14f, on Drawing and its measure: Measure opened, Scale ruler ticked (it cannot draw on
  this study: "drawing extent does not fit region at true millimetre scale") → Keep as group is refused, Python's
  reason is still in the status bar a second later, no group; ruler off, Pen's flight on → the sheet redraws with
  the device's red ink, Keep is one step and makes a group of "Drawing and its measure", "Measure · Chart",
  "Measure · Pen's flight", the measurements on pens of their own, the study pinned.
- Which devices draw on Drawing and its measure (door preview): Pen's flight 1660 inks, Inventory 447, Roll 459,
  Arc-length ticks 297, Turning fan 153, Survey marks 85, Density contours 47, Heading rose 6; Arcs of the score and
  Stations nothing to read; Scale ruler refuses (does not fit at true scale).

## 6. The strip of tries

- **Rule now.** Moving a dial, typing a value, changing a choice or a measuring device edits the **current** try in
  place (its thumbnail follows the drawing). A new thumbnail comes only from a jump: Surprise, Seed − / +, a typed
  seed, another study, opening the bench or reopening a kept layer. Back and a click on a thumbnail go to that try
  as it was last left. A try left before it ever drew (a slow study passed over) leaves no empty thumbnail.
- Recipes already drawn still show at once (a cache of the last 24 drawings, apart from the strip).
- **Test.** `check.py` step 14f: the drift drag leaves one try; Surprise makes a second; Back shows the first
  exactly as the drag left it; the Machine share drag leaves the try count as it was.

## 7. "How do I open the bench when it's no longer opening, just creating layers?"

- **Reproduction** (pre-fix build, isolated run): New Layer › Territory opened the bench fresh, after Close, after
  Keep, with another layer selected and by double click; Gesture Studies too. What did create layers: the
  browser's **Benches** heading listed ten generators, and eight of them (Magnetic field, Synthesis, Venation,
  Homeostat, Mosca, Mosca 2, Second Reading, Linedraw v3) have a bench only in the web app, so choosing them under
  "Benches" added a layer. Also, with a kept Territory layer selected, New Layer › Territory reopened that layer
  instead of a new bench, and Layer › Open in Bench on an unrelated layer opened Territory silently.
- **Cause.** `browser.rs` grouped by the module library's `bench` category (the web app's benches), while only
  `bench::Kind` has a bench here; `Scene::open_bench` preferred the selection even when the browser asked for a new
  bench.
- **Fix.** Benches lists exactly the generators with a bench in this app (Territory, Gesture Studies); the other
  eight sit with the other generators and add a layer. Choosing one under Benches always opens a **new** bench
  (`open_new_bench`). Layer › Open in Bench (Cmd+B) reopens the selected kept layer; with no kept bench layer
  selected it opens Territory and the status says the selection was not kept from a bench.
- **The rule a user can state:** "Everything under Benches in New Layer opens its bench. Cmd+B on a layer kept from
  a bench reopens it there."
- **Test.** `check.py` step 14f: the browser's Benches heading lists two generators; New Layer › Territory with the
  kept Territory layer selected opens a new bench (not "Reopened"), adds no layer; Cmd+B then reopens the kept one.
- **Design question for Ian:** should the other eight web benches get native benches, or show in the browser as
  "bench in the web app"?

## 5. The bench shell

- **Paper and strip.** The paper was centred alone and the strip under it hugged the stage's left edge, which read
  as uneven margins. Now the paper and the strip are one block centred in the stage, the strip on the paper's width
  and left edge.
- **One slider layout.** Long labels ("Machine share", "Chart rows") wrapped onto their own line while shorter ones
  sat left of the slider. Every bench slider (controls and devices) now uses Craft's stacked layout: the label and
  the value on one line, the slider across the column under them, whatever the label's length. Selects, boxes and
  number fields keep the label on the left, as in the inspector.
- **Locks** was egui's `CollapsingHeader` in egui's larger default font; Locks and Measure are now Craft `Section`s,
  as the inspector's rows, with a count at the end ("0 locked", "1 on").
- **Zoom.** The status bar showed the hidden canvas's zoom (Craft's field: device pixels per document unit, so
  536 % for a millimetre document). A bench has no zoom, it always fits its paper; the status bar reads **Fit** while
  a bench is open.
- **Test.** `check.py` step 14f: Machine share and Chart rows have their value on the label's line; the Locks
  header is no taller than the labels; the status bar reads Fit and shows no percentage.

## Commands run

All from the main checkout, `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`, isolated config and projects folders,
temporary ports, simulator only. The bundle Ian had open was not touched until the end.

| # | command | result |
|---|---|---|
| 1 | `check.py --shots` on the build before any change | 22 passed (the baseline; its pictures are the bug 1 reproduction) |
| 2 | scratch driver: effects added from the inspector on 5 layer kinds | the table under bug 2 |
| 3 | door timing script (every built-in study, the bench's request) | the table under bug 3 |
| 4 | scratch driver on the pre-fix binary: New Layer paths | item 7's reproduction |
| 5 | `door.py door-keep-group`, first runs | FAIL: a measure pen's id (`f0000000` vs a new one). The harness's two sides share one pen library; fixed by seeding the pens first, and the door reports the pens a keep mints (`pens_minted`) so the document's ids follow Python's |
| 6 | `door.py door-keep-group` | PASS, then moved to the `grouped` fixture so the resolves are compared too: PASS |
| 7 | `cargo test --release` (document), first runs | the new interrupt test failed twice on its own setup (a `seed` value Shape atlas does not take; the catalogue's extras in the study), then on the two door tests sharing one worker in parallel: serialised with a test lock. 45 passed |
| 8 | `check.py`, run 1 | 21 of 22: 14f "a dial drag made a new try: 2 → 3": a study's first edit writes its default seed into `values`, which the jump test read as a typed seed. Fixed (the study's default seed counts) |
| 9 | `check.py`, run 2 | 21 of 22: 14f the kept group never came: the Scale ruler draws nothing on that study, Python refused, and the bench hid the refusal. Fixed (above); the check now asserts the refusal and keeps with Pen's flight |
| 10 | `check.py`, run 3 | **22 of 22**, 83 s |
| 11 | `door.py` (all) | **10 of 10** identical; start to hello median 0.91 s |
| 12 | `cargo test --release` in `native/app` | **15 of 15** |
| 13 | `native/app/bundle.sh` | built `native/app/dist/AxiBridge Native.app` (Info.plist OK); its binary is the one run 3 checked (sha1 `2bb8891c`). Not opened |

Not run: engine mode (`--engine`) and `--deep`; `docops.py`'s scripts that copy real projects (they read
`~/AxidrawProjects`).

## Noticed, not fixed

- The bench's "kept N layer(s) from this bench" counts Keep presses, a refused one included.
- The check's dial drags press at the start of a stacked slider, which sets the value there before the drag (Drift
  0.6 → 0.56 in run 3, Machine share 0.3 → 0.22); the check asserts that the value moved, not which way.

- The document canvas's zoom field has the same meaning (device pixels per millimetre: 536 % is about fit on this
  screen), and View › Print Size uses Craft's 72 ppi convention, not the screen's real size. Not a bench defect;
  Ian decides whether 100 % should mean actual size there.
- With devices on, the bench's preview fits the grown frame (beside panels) onto the bed as the kept group is
  placed; the web bench shows the same.
- Python's door cannot report stage progress; a progress channel would need interleaved frames on its pipe.
- The other eight web benches have no native bench (item 7's question).

## What Ian should retry

1. P, click, click, then drag out a curve: the arms of the last point are blue now, as the path is.
2. Add Offset fill to a pen line that is not closed: its row says "nothing to fill". Close a path (or use a
   polygon with Filled on) and it fills.
3. Gesture Studies: pick Shape atlas: the badge says what is drawing and counts; Cancel; pick it again and then
   another study: the second draws without waiting.
4. Measure: tick a device or two, change a placement, Keep as group: a group with the drawing and a layer per
   device (and per measurement the study draws itself), each on its own pen.
5. Drag a dial slowly: one thumbnail, updated; Surprise makes a new one; Back.
6. New Layer: under Benches only Territory and Gesture Studies; each opens a new bench. Cmd+B on a kept layer.
7. The bench's column: every slider the same shape; Locks and Measure as the inspector's rows; the status bar
   reads Fit.

## Job A: the door wrote the pen library behind the engine (merge of native/pens, 2026-11-22)

- **Reproduction.** With native/pens merged, `check.py` 14g refused every save: "the engine at … holds a different
  pen library than …/pens.json". A probe (an isolated config dir with one pen, a door worker, one `keep_group` of
  Drawing and its measure with Pen's flight, every file hashed before and after) showed the door worker, pid 86002, a
  second Python process on the same `AXIBRIDGE_CONFIG_DIR`, rewrite `pens.json` and add exactly "Flexoki black" and
  "Flexoki red", the pens in the failed picture. Nothing else in the config dir changed.
- **Cause.** `door.py`'s `keep_group` ran `Session.keep_gesture_study_group`, whose `measure_pen` / `voice_pens`
  (`gesture_studies_session.py`) add a missing pen with `pen_library.upsert`, which persists. In the web app that
  runs in the engine itself, so its memory and the file stay one; in the door it is a write behind the engine.
- **What the web app does** when a device needs a pen the library lacks: the keep adds "Flexoki <ink>" to the
  machine library (the Pens tab then lists it) and the layer uses it. The native app now shows the same result.
- **Fix.**
  - `axibridge/door.py`: the door is stateless. `_stateless()` (at the worker's start) makes a JSON store's save,
    and any file replaced or renamed into `CONFIG_DIR`, raise ("the Python door is stateless…"), so no module can
    write a machine store from the door, pens, settings, module library, gallery or saved studies alike. `keep_group`
    chooses pens from a copy of the library read fresh from disk and held in memory only; the pens it lacks come back
    in the reply (`pens_new`), with their ids minted before the group's, as before.
  - `native/document`: `keep_gesture_study_group`'s answer carries `pens_new`; the group's layers use them and they
    are in `pens_used`. The document never writes the library.
  - `native/app`: the host's answer becomes `Outcome::NewPens`; the next pass stores each pen the library lacks the
    way File > Pens… stores a pen (`Library::write_all`: through the engine's `POST /api/pens` when one answers,
    checked against `pens.json` first, else the file), one after another on one writer thread.
- **Tests.**
  - `door.py`: new `door-stateless`: a config dir with a pens.json (a pen of no Flexoki ink) and settings.json, then a
    door session of three group keeps (with devices), a door generation and a door effect: every file
    byte-identical after. Before the fix the probe showed `pens.json` changed.
  - `check.py` 14f: after the group keep, the measure pens are in the engine's library, the engine and `pens.json`
    list the same pens, and the last library write says "saved through the engine"; the keep is then undone (its red
    ink would sit under 14g's pixel test) and the pens stay in the library.
- **Two check-script defects found on the merged tree, fixed:**
  - 14g read "the curve already shows the pen colour (distance 59)": 14f's kept group drew Pen's flight in Flexoki red
    across the canvas, near 14g's crimson test ink. 14f now undoes its group keep.
  - 14g "timed out waiting for the width stored" in 2 of 4 runs: `dialog_value` took the leftmost text right of a
    label, which is the label's own ":" (a separate text) whenever it lies past the label's box by a fraction of a
    point; the click landed on the colon. The helper now skips the colon. That only showed once the library listed
    four pens and the dialog's layout shifted.
- **Also fixed:** `door::tests::interrupt_stops_a_long_request` asserted the door was Off right after the interrupt;
  with the merged tree's extra tests another test's request can restart the worker in between. It now asserts the
  door is not Down.
- **Results on the merged tree:** `check.py` 23 of 23, twice in a row (90 s each); `door.py` 11 of 11 (with
  `door-stateless`); `cargo test --release` in `native/document` 52 of 52 (twice) and in `native/app` 20 of 20. Not
  committed; the bundle is not rebuilt (that comes at the end of job B).

## Job B: closing pen paths, and drawn layers from New Layer (2026-11-22)

Ian: "make it easier to close pen paths". Built on the merged tree (after 55cef60), not committed.

### B1. Closing pen paths

1. **A snap ring around the first anchor.** While a draft of three anchors or more is open, a thin ring of
   14 points' radius (`CLOSE_RING`) is drawn around its first anchor in the accent. Under the pointer it lights up
   (filled with the accent at 43 %, a heavier edge), and a press anywhere inside it closes the path. Craft's own reach
   is the click slop, a few points. How: `PenHost` moves a press that lands inside the ring onto the first anchor,
   and keeps that offset for the press's drag and release, so the close is the Craft pen's own (a small slip is no
   drag; a real drag still pulls the closing handles). ⌘ and ⌥ presses are left alone. Picture `29-pen-close-ring`.
2. **Close from anywhere.** C (Tools › Close Path) and Shift+Enter while drawing close the draft whatever the pointer
   is over and store it as Enter does: one undo step, then back to Select unless Repeat is on
   (`Scene::close_draft`; the host ends the draft itself with `PenTool::draft(None)`, which drops Craft's run with no
   event, so the path is stored once). Plain Enter still stores the path open.
3. **Closed and Filled per path.** A pen layer's Generator row lists its paths, "Path 1 · 3 points", each with a
   **Closed** box (from two anchors) and a **Filled** box (only while closed). Each box is one stored change
   (`Edit::Source`, one regenerate, one undo step). With none: "No paths yet: draw into this layer with the Pen (P)."
4. **Close paths.** Where a fill effect's row says "nothing to fill" on a pen layer that has an open path of three
   anchors or more (or a closed one set unfilled), a **Close paths** button sits under the sentence: every such path
   closes and fills, one undo step, and the fill shows. Picture `31-pen-close-paths-filled`: the triangle filled with
   Offset fill's rings, its row reading its spacing again.

**A model change, for the lead to know (a boundary).** The pen model had no "closed but not filled": a closed
subpath was always filled. A subpath now takes an optional `filled` (`axibridge/sources/pen.py` `PenSubpath`, and
its Rust port `native/engine/src/modules/pen.rs`): absent or `null` keeps the old rule (closed = filled), `false`
makes a closed path an outline (it does not occlude, the fill effects pass it by), and an open path is never filled
whatever it says. Stored params are kept as sent, so no existing layer changes; the Filled box writes `filled: false`
and removes the key again when ticked. The web pen keeps the key when it edits a path (`pen_ops.js` copies the
subpath). Tests: `tests/test_pen_source.py::test_closed_but_not_filled_is_an_outline`, the Rust pen test, and a
`filled: false` step in `docops.py pen-gestures` (identical to Python). No other Python file changed in job B.

### B2. New Layer › Pen, Freehand, Shape

At the top of the New Layer browser, above Benches and the generators, a **Draw** heading with three entries: Pen,
Freehand, Shape. Each makes an empty layer of that kind (`pen`, `drawing`, `shape`, with no paths), one undo step,
selects it and takes its tool (Pen, Draw, Rectangle), so the next press on the paper draws into it: the Pen appends
to the selected pen layer, Draw to the selected drawing layer, a shape becomes an add op of the selected shape layer.
The status bar says "a new empty Pen layer: draw on the paper into it (Delete removes it)"; a layer never drawn into
is an ordinary empty layer, and Delete removes it. Typing in the browser's search filters these entries too, so
"linescan" or "territory" plus Enter still pick the generator.

### Tests (check.py step 14e, `pen_closing`)

New Layer › Pen (the Draw entries above Benches) makes an empty pen layer, selected, the Pen taken (one step); three
clicks and C: a closed path stored in that layer (one step), back to Select; three clicks and a press 8 points off
the first anchor: closed, three anchors (the press added none), one step; three clicks and Shift+Enter: closed and
stored; the three paths are filled; Filled off on path 1: an outline in the drawing, one step; on again: the key gone,
one step; a second New Layer › Pen with one open path, Offset fill added: Close paths closes and fills it (points more
than triple), one step, the "nothing to fill" note gone. The save and reopen at the end of 14e now carries these
layers.

### Results

`check.py` 23 of 23, twice (92 s); `door.py` 11 of 11; `docops.py pen-gestures shape-ops` identical; `pytest
tests/test_pen_source.py tests/test_effect_pen_context.py` 22 passed; `cargo test --release` in `native/engine` 70,
`native/document` 52, `native/app` 20, all passed. Bundle rebuilt once: `native/app/dist/AxiBridge Native.app`, the
binary the checks ran (sha1 `f2e9898a`). Not opened.

### Noticed, not changed

- Close paths shows only on pen layers: a Lissajous, a freehand drawing or a generator with Filled off has no paths
  the app can close; its note still says to turn on the generator's Filled.
- The ring is drawn only while drawing a new path; closing a committed open path is still Closed in the inspector, or
  the Pen continuing its end and pressing its first anchor.

### What Ian should try by hand

1. New Layer › Pen: draw straight into the new layer.
2. Place a few points, move toward the first one: the ring lights up; click anywhere in it.
3. Place a few points and press C (or Shift+Enter) with the pointer far away.
4. In the Generator row of a pen layer, untick Filled on a closed path: it stays closed, stops occluding and the fill
   effects leave it.
5. Add Offset fill to an open pen path: "nothing to fill", then Close paths.
6. New Layer › Freehand and › Shape: the next stroke or rectangle goes into the new layer.
