# Animation and sheets, what was left: results (branch `native/motion`, 2026-11-23)

The items left by `RESULTS-animation.md` and `RESULTS-sheets.md`, in the brief's order, in document mode. Nothing here
moves the machine; the Plot dialog is unchanged except for its first line.

## State

Green and committed on `native/motion` (`d364681`, this report after it). `check.py` (document mode) **29 of 29**
(143 s); `cargo test --release` in `native/document` **65 passed**, in `native/app` **29 passed**; `docops.py` **all
25 scripts identical** (two new); `door.py` identical; `tests/test_mcp_*.py` **133 + the 6 new passed** (one failed
before its fix, below). **Not tried by hand**: all input in the check is synthetic.

Built, in the brief's order: 1 the ▸ glyph; 2 sheets following the bar (one shared frame grid); 3 the Plot dialog
naming the frame; 4 manual tweens (create, explode, t / sweep / window controls); 5 keys reordered by drag; 6 the frame
range, fps and lit frame ticks; 7 the raster preview that plays; 8 GIF / MP4 / frames-zip exports with progress and
Cancel; 10 tray groups dragged; 11 Enter commits a tray rename; 12 the frame cache keyed on assets; 13 `doc.export` off
the window's thread (`wait: false`); 14 the MCP native target. **Not built: 9, tray relayout and A/B interpolation**
(below).

## What was built, file by file

### New files

- **`native/app/src/glyphs.rs`**: a fallback face (macOS Apple Symbols, else Arial Unicode) added at the lowest
  priority of every font family, once, from the first pass. Keyframe names keep Python's `NAME ▸ A` (U+25B8) and
  manual tweens `A ⇄ B` (U+21C4); both drew a missing-glyph box in the Layers panel and the Inspector's title. Names
  are not rewritten: agents, the web app and the parity scripts read them as stored.
- **`native/document/src/tween_ops.rs`** (child module of `ops.rs`): `create_tween_layer(a, b)` and
  `explode_tween(id)`, ported line for line from `Session`, one undo step each, validated before commit.
  Compatibility uses Python's reasons (new `axibridge_engine::tween::check_compatible`); the insertion rules (the
  deepest shared group, never splitting a child group's block); explode materialises the tween at each sweep step
  (`i / (sweep + 1)`, or at `t`), bakes its own transform and effects (Python-only effects through the door memo),
  names `NAME t=0.25`, hides the tween.
- **`native/app/src/motion.rs`**: the **Animation dialog** (the bar's Animation… button, Layer › Animation…): the
  frame grid (Frames, From, To, fps, Palindrome), a **raster preview that plays** (every grid frame resolved exactly
  through `sheets::frame`, cached by content, drawn at 3 px a mm on a thread; it plays as frames arrive and says
  which frame it is drawing, with seconds and Cancel), and the **exports without a grid**: GIF, MP4 (ffmpeg, refused
  with the reason when missing) and a zip of one layered SVG a frame (`frame_0000.svg`, the plot options' crop), each
  through the save panel, on its own thread, with frames done, seconds and Cancel (nothing is written when cancelled).
  `doc.animation` (control channel) reads and drives all of it off the window's thread; `doc.export {wait: false}`
  runs a sheet/tray/drawing export the same way.
- **`native/app/src/gif.rs`**: a GIF89a writer (LZW, a palette of the paper and a ramp to each pen colour, loop
  forever, disposal 2), no new dependency; unit tests round-trip the LZW through a decoder.
- **`native/app/RESULTS-motion.md`**: this report.

### Small edits to shared files

- `native/app/src/timeline.rs` (the bar): **`Grid`**, the frame grid shared by the bar, Sheets, the Animation dialog
  and the Plot dialog's label (window state in egui memory, never document state); the track shades the grid's
  [From, To] range, its ticks are the grid's frames and **light up once drawn at this revision** (the web app's S5
  hint), snapping is phase-locked to From (`snapToGrid`), Play runs the grid (with the palindrome's way back), the
  frame buttons step it; **key chips** replace the key toggles: a click selects and jumps, **a drag along the row
  reorders the chain** (one `PUT /chain/order`, one undo step); for a tween: **t** (or the **window from/to** while it
  follows the timeline) as drag-or-type numbers committed once on release, **sweep − / +**, **Explode**; the
  Animation… button; `plot_label`; `tween_commands`, `Scene::interpolate_selection`, `Scene::explode_lead`.
- `native/app/src/main.rs`: `mod glyphs; mod gif; mod motion;`, `glyphs::install` before each pass, three Layer
  commands (Interpolate Between Layers, Explode Tween, Animation…) with their enabled states and menu rows, the
  `motion` Scene field, `motion::show` beside the Plot dialog.
- `native/app/src/control.rs`: `doc.animation`; `doc.export` with `wait: false` goes off the window's thread.
- `native/app/src/plotting.rs`: the first line names the frame: "Plotting: the drawing on the canvas, frame 2 of 5
  (t 0.350)", "…, at t 0.437", or "…, at rest (each animation at its own stored position)" when something animates.
- `native/app/src/sheets.rs`: Frames, From and To follow the shared grid both ways; **Enter commits a tray rename**;
  **tray groups reorder by dragging their title line** (a line shows where it lands; one undo step).
- `native/app/src/output.rs`: five helpers made `pub(crate)` for the animation exports.
- `native/document/src/sheets.rs`: the frame cache's key includes the asset store's version.
- `native/document/src/ops.rs`, `replay.rs`, `http.rs`: the module line, two op names, `POST /layers/tween`, `POST
  /layers/{id}/explode`.
- `native/engine/src/tween.rs`: `check_compatible` (Python's reasons) and `materialize_layer`, public, additive.
- `native/document/parity/docops.py`: scripts `manual-tween` (21 steps) and `manual-tween-grouped` (8 steps).
- `native/app/tools/check.py`: step **14v** (`step_motion`, its helpers, one line in `DOCUMENT_STEPS`); step 15c's
  opening assertion now expects the shared grid's 8 frames (2 pages) instead of Sheets' own 4.
- `axibridge_mcp/native.py`, `docs/MCP.md`, `tests/test_mcp_native.py`, `tests/test_mcp_freshness.py`: the native
  target maps `GET /api/compose/resolved?t=` (the window's timeline goes there for the read and back), `GET` / `PUT
  /api/timeline`, `GET /api/animation/sheet_info`, and `call_api` POSTs `/api/native/sheet`, `/sheet_request`,
  `/export`, `/animation`; the freshness test exempts exactly `native.NATIVE_ONLY_PATHS`. No change in `axibridge/`.

## Commands run, with real results

All with `PATH="/opt/homebrew/opt/rustup/bin:$PATH"`, isolated config and projects folders (check.py's own), temporary
ports, simulator only. The machine was shared with four other agents' builds and checks throughout. The worktree's
`target/` folders were APFS clones of the main checkout's (`cp -c -R`), so the first build was warm (12 min, not 47).

| # | command | result |
|---|---|---|
| 1 | `cargo build --release` (document) | first: a let chain in the engine (edition 2021 there); fixed |
| 2 | `docops.py manual-tween manual-tween-grouped` | **PASS, PASS** first time; a 5th refusal on both sides turned out to be two exploded steps of different structure (the region's jitter steps in at 0.5), so a duplicate was added for the structural route: PASS 21 steps |
| 3 | `cargo build --release` (app) | 3 errors (an ambiguous `.into()`, a borrow in the texture loop), deprecated `Id::new`; fixed |
| 4 | `pytest tests/test_mcp_*.py` | 1 failed: the freshness guard flagged the native-only paths; the test now exempts exactly `native.NATIVE_ONLY_PATHS`; 133 + 21 pass |
| 5 | `check.py --shots` run 1 | 22/1/6: 14i "no `Un-animate`": row two overflowed with the new tween fields |
| 6 | runs 2-3 | 14v: the sweep `+` anchor matched the status bar's "sweep (4 ms)"; then Explode cut off: the tween's numbers and Explode got a third row, shown only while a tween is the lead |
| 7 | run 4 | 14v: the Plot dialog would not close mid-estimate (waited for the plan, as 14g does) |
| 8 | runs 5-6 | 14v: the check's document is portrait (654 x 900 pictures); then Play below the dialog's fold: the preview now fits 640 x 440 |
| 9 | runs 7-11 | 14v "Broken pipe": diagnosed with `sample` on the live app: the app was idle, the check was waiting 120 s for a GIF that never came and the cleanup's call then hit the timed-out connection and masked the timeout. Counters showed the dialog's Export GIF click never registered (the dialog was re-laying out after the grid went 240 -> 5). The step now waits for the preview to settle; cleanup never masks a failure; the export report settles a finished job itself and a dead export thread is reported, not shown as running |
| 10 | run 12 (`check.py --shots`) | **29 passed, 0 failed, 143 s** |
| 11 | `cargo test --release` (app, document) | 29 passed; 65 passed (+1, 1 ignored) |
| 12 | `docops.py` (all), `door.py` | all scripts identical; door layers identical |

Step 14v covers: Interpolate Between Layers on two layers (one step, `A ⇄ B` selected, half way at 45 mm), sweep +
twice from the bar, Explode (three baked layers t=0.25/0.50/0.75, the quarter at 22.5 mm, the tween hidden, one step,
undone); Animate, a third key, chip A dragged after C (one step, chain B C A, undone); the grid set to 5 frames over
0.2..0.8 by `doc.animation` (the bar reads it, first frame 0.2, a frame forward 0.35, "frame 2/5"); the Plot dialog's
first line "Plotting: the drawing on the canvas, frame 2 of 5 (t 0.350)" with its estimate (nothing moves); Sheets
opening on 5 frames over 0.2..0.8; the Animation dialog's preview (5 pictures), Play then Pause; GIF, frames zip and MP4
through `doc.animation` read back by PIL and `svg_io` (5 frames, loop 0, 229 colours; `frame_0000..0004.svg`; an MP4
`ftyp` box); an export over a file refused; a 240-frame export cancelled at once writes nothing; the dialog's own
Export GIF… through the save panel. It removes its layers and puts the grid back to 8 frames. Step 15c's opening now
expects the shared grid's 8 frames (2 pages).

Pictures I looked at (`check.py --shots`, scratchpad): `motion-tween` (the bar's third row: Position t 0.50, sweep 3,
Explode), `motion-exploded` (three rectangles between A and B, the Layers rows `Motion A ⇄ Motion B t=0.25` with the ⇄
drawn), `motion-keys-dragged`, `motion-grid` (the shaded 0.2..0.8 range, five ticks, two lit, "frame 2/5"),
`motion-plot-label`, `motion-preview` (the dialog: grid row, the paper picture, Play / Frame − / Frame +, the three
export buttons), `anim-chain` (`Check polygon ▸ A` now drawn with the ▸).

## Choices made

1. **Glyph: a fallback face, not a substitution.** Apple Symbols is added at the lowest priority of every family; the
   names stay Python's. Alternative: display `›` for `▸`; rejected because agents and the check read the names.
2. **"Sheets follow the bar" = one frame grid** (`timeline::Grid`: frames, from, to, fps, palindrome), shared by the
   bar, Sheets (both ways), the Animation dialog and the Plot dialog's label, as the web app's Plot tab shares
   `frameGrid()` with its bar. It is window state (egui memory): never saved, never dirty, back to 8 frames over 0..1
   at start. Sheets therefore opens on 8 frames (2 pages of 2 x 2), not its old 4.
3. **The bar grew a third row**, only while a tween is the lead: its window (following) or t and sweep (manual), and
   Explode. Row two could not hold them at 1440 points. Alternatives: the tween's controls in the Inspector (it still
   says "its controls are not in this inspector yet"), or a popover.
4. **Keys reorder by dragging their letter chips** in the bar (one `PUT /chain/order`). The diamonds on the track still
   only select and jump. The chips replace Craft toggles because a toggle gives no drag.
5. **Tween numbers commit once**, on release or Enter (egui `DragValue`, held locally while dragged): one undo step
   per gesture, since `set_tween_params` has no coalesce key in Python either.
6. **The Animation dialog is a dialog** (first placement), opened from the bar's Animation… button or Layer ›
   Animation…. Alternatives: a workspace takeover like Sheets, or a panel tab.
7. **Pictures at 3 px a millimetre** (the web app's 900 px export width), round anti-aliased lines at each pen's
   width (`output::raster`); preview and exports are the same pictures. Pen opacity is not applied (the PNG export
   does not either).
8. **GIF without a dependency** (`gif.rs`): a palette of the paper plus a ramp to each pen colour; a crossing of two
   pens takes the nearest entry. **MP4 through ffmpeg** as the web app does; refused with the reason when missing.
9. **Exports run one at a time, off the window's thread**, shared by the dialog and agents (`doc.animation`);
   `doc.export {wait: false}` uses the same slot. Cancel stops between frames (or kills ffmpeg); nothing is written.
10. **"Frame-sequence ticks" read as the web app's lit ticks** (S5): a tick fills once its frame was drawn at this
    revision and grid; a hint only.
11. **The MCP's `?t=` read moves the window's timeline and puts it back**, so Ian's view is left as it was.
12. **The frame cache keys on the asset store's version counter**, which changes on any upload or document switch
    (coarse, honest).
13. **Lockfiles not committed**: `native/app/Cargo.lock` and `native/document/Cargo.lock` gained `miniz_oxide` for the
    engine (cargo catching up with main's engine manifest, not this work); left for whoever merges.

## What Ian should try by hand

1. A layer with an animation: `NAME ▸ A` in the Layers panel and the Inspector's title: is the ▸ legible at that
   size (Apple Symbols' is small)?
2. Select two plain layers (⌘-click), Layer › Interpolate Between Layers; in the bar's third row drag t, step sweep,
   Explode; ⌘Z.
3. An animation with three keys: drag a letter chip along the row.
4. The bar's Animation…: change Frames / From / To / fps; the bar's shading and ticks follow; open Sheets: it follows
   too. Play in the dialog; Export GIF… / MP4… / frames; Cancel a long one.
5. Plot… while scrubbed to a frame: the first line names it.
6. Sheets: capture twice, drag a group's title line above the other; Rename… then Enter.

## What is left (a list a fresh agent can continue from)

1. **Tray relayout and A/B interpolation** (`relayout_capture`, `interpolate_captures`): not built. They need the
   capture snapshot (`_capture_snapshot`: the state's layers, groups and geometry, as pieces in a package) stored by
   `staging::capture_to_staging` (today `snapshot: null`), and a port of `tween.py`'s capture blend
   (`blend_effect_stacks` is shared with the canvas tween; the engine has `effect_blend` / `source_blend` privately in
   `tween.rs`).
2. Sheets does not open on the page holding the bar's current frame (it opens on page 1).
3. The Inspector's tween row still says its controls are elsewhere; the bar has them.
4. The bar in engine mode (it needs the HTTP worker to pass `master_t`), unchanged.
5. The preview holds every picture as a texture: 240 frames of a portrait page is about 565 MB of textures. A lower
   preview resolution or a window of frames would bound it.
6. The GIF palette ignores pen opacity and mixes of three or more pens beyond nearest-colour.
7. `doc.export` still blocks the window by default (`wait: false` is opt-in, to keep the old scripts' answers).
8. A clip-backed (frame-sequence) layer in the preview and the exports was not exercised (no video upload yet).
9. `native/README.md` and `BACKLOG.md` are not updated (left for the lead, to keep merges easy).

## Unverified

- Everything by hand: the chips' drag feel, the third row's layout at other window sizes, the dialog at other sizes.
- MP4 playback in a player (only the file's `ftyp` box was read); the GIF was read by PIL, not viewed in a browser.
- The preview on a heavy document (the check's is small); the asset-keyed frame cache after a real clip upload.
- Tray group drag and Enter-to-rename: built, **not driven by the check** (synthetic Enter into that field is the
  app's known weak spot); try them by hand.
