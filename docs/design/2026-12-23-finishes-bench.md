# Finishes: a bench that puts Matter's surfaces on Ian's own shapes (2026-12-23)
Ian on Matter round 22: "tbh the thin shapes are my favourites. id love to be able to apply these finishes on my own shapes", and after a trial on foreign outlines: "this is so good. id go direct to the bench". Native app, Rust engine, live.

## What he does with it
1. Draws or imports closed shapes on one or more layers, selects them, and opens **Finishes** (Layer menu, and the bench list).
2. Sees his shapes, large, filled with the finish. Picks a starting point from three presets, moves a few controls; the drawing follows the hand.
3. **Keep as group**: one layer per ink, light to dark, in a group named after the finish. One undo step. His own shape layers stay as they are; they are hidden by Keep only if "Hide my shapes" is on (default on), in the same undo step.
4. Reopens the kept group in the bench. It takes the shapes as they are **now**; if they changed since Keep, the drawing is remade and Replace group swaps the members in place. If the shape layers are gone, the outlines stored at Keep are used and the bench says so.

## The finish ("Grown in")
Reference: `grown()` in `tools/matter/r22_cover_1.py`, with `Mat` (`r17_cover_paint.py`), `long_` / `_long` (`r20_cover_forms.py`). A skin comes in from every edge at an uneven speed, faster from one side; colour changes with depth; marks stand across the edge; one ink draws the rim. Presets are the RUN settings of e11 Slow bend, e12 Slipped, e13 Stops short, inks included.

Controls, in this order, few and with plain names:
| Control | `grown` | Note |
|---|---|---|
| Depth (mm) | `deep` | how far in the colour grows where the shape is wide |
| Bands | `at` | where one ink hands over to the next; one control or two, not three |
| Faster side (angle) and How much | `fast`, `lean` | angle as a dial; 0 = even all round |
| Unevenness | `uneven`, `calm` | one control for both if that works by eye |
| Mark size | `long`, pen reach | 1 = as on A2; smaller for small shapes |
| Seed | `sd` | dice, as in the other benches |
| Inks, 4 rows | `INK`, `W` | colour and pen, innermost to edge |

- Inks: each row starts with the preset's colour and width and can be set to a pen from his library. Never add to or change `pens.json` without a button he presses. A pen's real width is what the fill counts with.
- Also show, as text: strokes, metres and the time estimate the app already has.
- Every numeric value bounded. Millimetres. The project's own bed, never 300 x 218 as an assumption. Nothing outside a shape or the bed.
- Shapes: closed paths of the selected layers as they resolve on paper, even-odd, holes kept. Open lines are ignored and the bench says how many. Shapes that overlap are joined.

## Engine
- A new source module in `native/engine`, a function of (outlines, params, seed) alone: distance with nearest-edge index, gaussian blur, fractal noise, the walk that lays marks. Only the area around the shapes is computed, not the whole bed. Coarser grid while dragging is fine, full on release.
- **Not bit-identical to Python, and needn't be** (Ian's ruling of 22 and 23 November: different drawings from the same principles are acceptable; show him sheets where they aren't exact). It must look the same: same coverage per ink within a few per cent, same mark lengths, same softness.
- Speed to aim for: under 150 ms while dragging on three medium shapes, under 1 s in full.
- Leave room for a second finish (mould) as another function behind the same bench; don't build it.
- The web app and the Python engine get no port now. A kept layer must survive export to the web app as frozen geometry, as other native-only layers do; if there is no such path, report it.

## Stages, each committed on the branch
1. **Engine**, a small command to draw a case, and comparison pictures against Python for the shapes of `tools/matter/r22_lead_own.py` and of e11, e12, e13 in all three presets.
2. **Document**: keep, replace, reopen, undo, save and open.
3. **Bench**, in the manner of the existing ones (`bench.rs`, `bench_dial.rs`, `bench_status.rs`, `bench_presets.rs`).
4. One broad scenario in `native/app/tools/check.py`: draw two shapes, open Finishes, change preset, a dial and an ink, keep, undo, redo, move a shape, reopen, replace, save and open again. With screenshots, looked at.
5. `native/app/RESULTS-finishes.md`: what was built, what was checked, what only Ian's hand can judge, every deviation from this page.
