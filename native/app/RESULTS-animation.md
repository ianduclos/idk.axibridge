# Animation in the native app: results (branch `native/animation`, 2026-11-22)

The master timeline and everything animated, in document mode: Animate on a layer, keyframe chains, the timeline bar
(scrub, frame snap, keyframe jumps, play), the document resolving at a master t, resolving in
the Rust engine.

## State

Green and committed on `native/animation`. `check.py` (document mode) **24 of 24** (104 s); `cargo test --release`
in `native/document` **53 passed**, in `native/app` **20 passed**; `docops.py` **21 of 21 identical** (two new
scripts); `door.py` **11 of 11**; engine `parity.py --tweens` **160 identical**, `--compose` **40 identical** and every
real project identical given Python's sources. **Not tried by hand**: input in the check is synthetic.

## What was built, file by file

New files (one module per feature):

- `native/document/src/animate.rs` (child module of `ops.rs`): `animate_layer`, `unanimate_layer`,
  `add_chain_keyframe`, `remove_chain_keyframe`, `reorder_chain_keyframes`, `set_tween_params`, ported line for line
  from `Session` (including `_auto_frame_keyframe_b`, the key suffix letters, the family delete rules through
  `delete_layers_in`, `_validate_chain_keys`). One undo step each; validated before commit.
- `native/document/src/timeline.rs`: what follows the master timeline (`follows`, the web bar's predicate),
  `effective(state, t)` (no position for a state nothing follows), keyframe positions (`chainKeyPositions`), frame
  snapping (`snapToGrid`), with a unit test.
- `native/app/src/timeline.rs`: the timeline bar, the Layer-menu actions (`Scene::animate_lead`, `add_keyframe_lead`,
  `unanimate_lead`), the `doc.timeline` control method.

Small edits to shared files:

- `document/src/ops.rs`: the `#[path] mod animate;` line. `replay.rs`: six op names. `http.rs`: the web app's routes
  (`POST /layers/{id}/animate`, `/unanimate`, `/chain/keyframe`, `DELETE /chain/keyframe/{key}`,
  `PUT /chain/order`, `PUT /layers/{id}/tween`). `lib.rs`: `pub mod timeline`.
- `document/src/host.rs`: `Command::SetMasterT`, `Remote::set_master_t` and `Remote::master_t`, `Shared.master_t`,
  `Published.{master_t, drawn_t, exact_t}`; the resolver resolves at `timeline::effective`, drops a resolve whose
  position moved meanwhile, runs the D6 (a) hold check only at rest; `drawing_to_save` treats a drawing at a frame as
  stale (so a package never stores a frame as the document's drawing; it is rewritten once an exact drawing at rest
  lands); a newly opened document starts at rest.
- `document/src/bin/axdoc.rs` + `parity/docops.py`: a script step may carry `master_t`, and its resolve is compared
  at that position on both sides. New scripts `animate` (26 steps) and `animate-grouped` (17 steps); the
  `family-tween-placement` steps now compare their resolves (they were skipped as an engine gap).
- `engine/src/tween.rs`: `groups.tween_frames` and `groups.tween_source_correction` ported literally (shared
  ancestry removed, the input frame, reference transforms and baselines, the mirrored-midpoint fallback);
  the `tween-groups` refusal is gone. `engine/src/compose.rs`: `CanvasLayer.tween_input_transform`,
  `Project::effect_origins` (`placed_project`'s `_effect_translation`: a grouped tween runs its effects from its
  placed origin) used by the effect context and the shape cache key; `chain` is `pub(crate)`.
- `app/src/main.rs`: `mod timeline`, the bar's strip under the canvas in `group_view` (only when `timeline::wanted`),
  three Layer-menu commands (Animate Layer, Add Keyframe, Un-animate) with their enabled states. `control.rs`:
  `doc.timeline`. `server.rs`: `ProjectLayer.frame_follow` / `frame_offset`. `tools/check.py`: step 14h
  (`step_animation`) and its helpers. `BACKLOG.md`: the "tweens in groups" line updated.

## The bar (what Ian sees)

Row one: **Rest** (each animation at its own stored `t`, which is what Save keeps), to the start, a frame back,
Play/Pause, a frame forward, to the end, the track (frame ticks, keyframe diamonds of following animations, the
playhead; a press or drag snaps to the frame grid, Shift drags freely, a click on a diamond selects that key and jumps
there), the readout (`t 0.429 · frame 4/8` or `at rest`), and − / + for the grid's frame count (8 by default, as the
web app's Plot tab). Row two: what is happening (`drawing frame 3/8… 0.4 s` while a frame resolves, `playing 6.1 fps
of 8` when the drawing is slower than asked, `drawn`), then the lead layer's controls: for an animation its keys
A B C… (select and jump), Add key, Remove key, Linear / Ease / Ping-pong, Follows timeline, Un-animate; for a plain
layer Animate; for a layer reading a frame sequence Follows timeline and its frame offset (±0.05).
Selecting a keyframe of a following animation jumps the timeline to it.

## Commands run, with results

| # | command | result |
|---|---|---|
| 1 | `docops.py animate family-delete family-patch` (first build) | PASS, PASS, PASS |
| 2 | `docops.py animate-grouped family-tween-placement family-groups animate` (engine fix in) | 4 PASS |
| 3 | `cargo build --release` (app), first | 4 errors: `gen` is a reserved word in edition 2024, `METHODS` array length, an icon-name lifetime; fixed |
| 4 | `check.py --shots`, run 1 | 21 passed, 1 failed (14h: after the reopen the master sat in a closed group row, so the check could not click it), 2 skipped. Check reordered: Un-animate from the bar before saving |
| 5 | `check.py --shots`, run 2 | **24 of 24** (114 s). Pictures showed the bar's selected buttons drawn like the others (Craft `Button::selected` draws nothing distinct here): switched to `ToggleButton` |
| 6 | `cargo test --release` (document) | 53 passed |
| 7 | `door.py` | 11 of 11 |
| 8 | `docops.py` (all) | 21 of 21 identical |
| 9 | `check.py --shots`, run 3 (final build) | **24 of 24** (104 s); toggles readable in `50-anim-chain` |
| 10 | `cargo test --release` (app) | 20 passed |
| 11 | engine `parity.py --tweens`, `--compose` (first without rustup on PATH: build failed, rerun with it) | 160 identical; 40 identical, real projects identical given sources |

Pictures I looked at (scratchpad of this session): `anim-bar`, `anim-scrubbed`, `anim-chain`, `anim-grouped`,
`anim-reopened`.

## Choices made

1. **Placement: a strip under the canvas, inside the canvas's area**, shown only while something follows the
   timeline or the selected layer belongs to an animation (Ian's 2026-11-20 pick: "the timeline is on screen only
   when animating"). It takes 62 pt from the canvas's bottom; nothing else moves. Alternatives: a panel tab beside
   Layers/Inspector (keyframe lanes next to parameter rows, his other open idea), or a floating palette.
2. **The position is outside the document**: no revision, no undo step, never dirty; it lives in the host and the
   resolver draws at it. A static document never resolves at a position.
3. **Rest is a real state** (`master_t = None`): each tween at its stored `t` (Animate stores 0.5). The bar says
   "at rest"; Rest returns there. Save keeps the rest drawing; a save made at a frame is stored as stale and rewritten
   when an exact drawing at rest lands (otherwise reopening would mark animated layers "held").
4. **Plot plots what the canvas shows**: `exact_current()` is the drawing at the timeline's position (not touched in
   the Plot dialog itself).
5. **Play waits for each frame's drawing** before the next, at most 8 fps; honest speed over smoothness.
6. **The frame grid** is 0..1 with N frames (the web app's Plot tab also has t-from/t-to; not here).
7. Stateful buttons are Craft `ToggleButton`s; the track is painted by hand (Craft's `craft-timeline` widgets work in
   seconds and need the `timeline` feature, a new dependency for a 0..1 scrub).
8. Engine mode is not given the bar (it would need the HTTP worker to pass `master_t`); the Layer-menu actions go
   through the same web routes and do work there.

## What Ian should try by hand

1. Select a layer, Layer › Animate Layer: the bar appears, the layer becomes `NAME ▸ A`, `▸ B` and the master.
2. Select B (or click B in the bar): the timeline jumps to the end; move B on the canvas; drag the track: snaps per frame,
   Shift drags freely.
3. Play, Pause, the frame steppers; − / + frames.
4. Add key, move it; Ease and Ping-pong; Remove key; Un-animate.
5. Animate a layer inside a group, move the group: it follows.
6. Save while at a frame, reopen: the document opens at rest.

## What is left (for a fresh agent)

1. **The `▸` in keyframe names draws as a missing glyph** in the Layers panel and the Inspector title (the app's font
   lacks U+25B8). The names are Python's; fix in the panel's text (a fallback font or a display substitution).
2. Manual tweens: `create_tween_layer(a, b)` (needs the engine's `check_compatible` exposed) and `explode_tween` are not
   ported; a manual tween's `t` and `sweep` and the window from/to have no control (only the `PUT /tween` route).
3. Reorder keys by drag (the op and route exist; no UI).
4. The web app's t-from/t-to frame range, fps setting, frame-sequence ticks, render popup, sheets and contact sheets.
5. Engine mode: the bar (`/api/compose/resolved?master_t=`), and `doc.timeline` over the MCP's native target (it is a
   control method only; `axibridge_mcp` was not changed).
6. A frame-sequence upload (video, `clip#NNNN`) does not exist in the native app yet, so the clip-follow controls were
   exercised only by code reading, not by the check.
7. The Plot dialog does not say which frame it plots.

## Unverified

- Everything by hand (feel of the scrub, Play speed on a heavy document, the bar's layout at other window sizes).
- Clip-backed layers following the timeline in the app (resolve path is the engine's, unchanged and parity-tested by
  `--tweens`; the bar's controls for them are untested).
- Play's measured rate under a slow resolve (no slow animated fixture in the check).
- The stale-save rewrite after returning to rest (code path shared with H6; not driven by the check).
