# Animating hand-drawn layers: results (branch `native/animfix`, 2026-11-24)

Ian animated a layer drawn with the pointer (keys A B C, Follows timeline). The timeline bar counted "drawing frame
8/8… 44.3 s" for ever over an empty frame, the growing number pushed the buttons after it sideways, and the status
strip read, cut at its start, "...ble in this build (tween-geometry:drawing): the last drawing stays".

## The cause of the endless wait

Two things together.

1. **The frame could not be drawn.** The Rust tween port refused any tween between pen, drawing, brush, shape or
   mosca2 layers (`HIDDEN_GEOMETRY_SOURCES` in `native/engine/src/tween.rs`): Python morphs their captured geometry
   with `_blend_geometry`, which had not been ported. The resolve came back `Unsupported(["tween-geometry:drawing"])`.
2. **Nothing told the bar the wait was over.** The document host's resolver sets `Published::drawn_t` only when a
   resolve produces a drawing (`native/document/src/host.rs`). An unsupported or failed resolve set
   `unsupported` and sent an event, but left `drawn_t` where it was. The bar's wait was
   `set == sent && drawn != Some(t)`, with no other way out, so the elapsed clock ran for ever.

## What changed

- **Engine (`native/engine/src/tween_geometry.rs`, new; `tween.rs`).** `_blend_geometry` ported, with the JSON-mode
  dumps (`model_dump(mode="json")`) of the hidden fields: pen `subpaths`, drawing `strokes`, brush `strokes`, shape
  `ops` (every declared key, defaults filled, floats as floats, so A and B compare as Python compares them).
  `_source_paths_at` morphs (`_blend_source_params`); `effective_generator`'s nested reduction steps, as Python's
  `_blend_module_params` does. Single tweens, keyframe chains, sweeps and nested tweens all go through it; the
  plotting (Exact) path is the same code (tween geometry is always materialised exactly). PORTING.md rule 29 notes
  the traps (the bool test comes before the `None` tests; a `None` handle is `[0, 0]`).
- **Document host (`host.rs`).** `Published::undrawn` (`Undrawn {rev, t, unsupported, error}`) records a full
  resolve that ended without a drawing; cleared when one lands. `Remote::undrawn()` answers it for the newest
  revision at the position set. Unit test `an_unsupported_position_is_undrawn_not_pending`.
- **Timeline bar (`timeline.rs`).** The wait also ends when the position set comes back undrawn. The bar then says
  "frame 8/8 cannot be drawn" once (why in the tooltip), a frame drawn with nothing in its animations says "frame
  8/8 is empty", and no clock runs. Row two holds only controls. Row one's readout ("t 1.000 · frame 8/8") and "8
  frames" sit in places of fixed width. `doc.timeline` reports `undrawn`.
- **Status bar (`main.rs`, new `status.rs`).** The message starts at the left edge, is cut at the right with an
  ellipsis, and shows whole in a tooltip when cut. A warning (any `Outcome::Failed`, and the new
  `Outcome::Warning` for what cannot be drawn) is in the look's warning colour (`warn_fg_color`) for as long as it is
  the message shown. At the right end, outside the scroll, a fixed-width timeline segment (230 pt: drawing… s /
  cannot be drawn / is empty / playing N fps / drawn), then zoom, then paper size. Digits are tabular: egui cannot
  ask the font for `tnum`, so each digit gets the letter spacing that makes its advance the widest digit's.
  `ui.inspect` reports `status_bar {warning, timeline}`.
- **Plain words (`local.rs` `plain_unsupported`).** "not resolvable in this build (tween-geometry:drawing): the
  last drawing stays" is now, for what is still unsupported, for example "this build cannot draw an animation of
  mosca2 layers yet: the canvas keeps the last drawing".
- **check.py.** New step `14ia` (39 steps now): a pointer drawing animated with three keys (Animate, Add key, key
  C's stroke moved 60 mm by an agent). It checks a morph half way from B to C (+30.00 mm, not a jump), checks "To
  the last frame" from the bar (frame 8/8 at +60.00 mm, not empty, wait ended, segment "drawn", no warning), and
  checks that the bar's buttons stay put while the readout changes. Then a Mosca 2 animation: "frame 8/8 cannot be
  drawn" in the warning colour, unchanged a second later, with the plain message. Both are undone. A
  development-only `--only` flag runs chosen steps after step 1; it is not the proof.

## Proof

- Parity `parity.py --tweens`: the existing 160 synthetic cases still identical, plus 24 new captured-geometry
  projects (drawing, pen, brush, shape; pairs, chains, sweeps, a nested tween; same-structure keys and a few of
  another structure) x 4 master t = **96 bit-identical, 96 with drawn geometry, 0 unsupported**. 41 of their
  segments morph and 6 step. `--geometry` runs those alone. No contact sheet was needed.
- `parity.py --tweens` (all): **256 identical** (224 with drawn tween geometry), 0 unsupported, 0 differ.
- `parity.py --no-real`: **ALL PASS** (pen 44, drawing 63, brush 120, shape 119, mosca2 21 cases bit-identical;
  the one same-kind module as before).
- `cargo test --release`: engine **125 passed**, document **80 passed** (+1 integration), app **62 passed**.
- `check.py` (document mode): **39 of 39 twice in a row** (301 s and 286 s). Two runs before them failed in steps
  this branch does not touch: once 12 (the Rectangle tool was active when the paper was clicked, so the click drew
  instead of deselecting), once 14f (a timing assertion on a pending Gesture Studies drawing). Step 12 passed alone
  twice. Those runs saw 26 to 35 pointer events from the OS against 3 in a quiet run, while Ian's own `AxiBridge
  Native` was open and another helper was compiling. I take them as interference, not this change, but that is a
  judgement, not a proof.
- Screenshots in `native/app/shots-animfix/` (untracked): `only/02-animfix-last-frame.png` ("drawn" in the segment),
  `only/03-animfix-cannot-be-drawn.png` (the warning message and "frame 8/8 cannot be drawn"),
  `only/failed-14ia.png` from an earlier build (the "frame 8/8 is empty" state, seen when the mosca2 tween still
  resolved empty), `run3/`, `run4/` (full walks).

## Left out

- **mosca2 tweens stay refused** (`tween-geometry:mosca2`, now in plain words). Its hidden `parts`, `history` and
  `settings` are not dumped here. Without the refusal a mosca2 tween resolved *empty* in Rust where Python morphs, so
  the refusal is kept rather than a wrong drawing.
- Other ported sources with structured (list) parameters still make a tween unsupported as before
  (`tween-params:source:<id>`). Their hidden scalar fields blend the same either way.
- **Not seen with my own eyes:** a message long enough to be cut (the elision and its tooltip are egui's
  `overflow_character` and `galley.elided`), and the running "drawing… s" clock in its new place (frames here draw
  in milliseconds). The status message sits a point or two higher than the segment beside it. Nothing was tried by
  hand; all input is the check's.
