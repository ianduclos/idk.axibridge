# Waxed: a bench that makes the whole sheet (2026-12-25)
Ian on round 23: "9-12 i dont like at all, rest are good enough"; on the hits page (K3): "the first has better more bezier curves, which id like, and id go further". On the plan below: "sure". Native app, Rust engine. Decisions before this: `2026-12-24-matter-next-benches-ideas.md`. The bench is called **Waxed** until a second whole-sheet generator joins it (name to pick then).

Python reference: divisions `tools/matter/r23_curves_div.py` (`cub`, `chain`, `until`, `lobe`, `sweep`, `cling`, `further`, `grow`, `fair`), dyeing `dye` in `tools/matter/r22_skin_bath.py` (with `merge`, `thin`), the eight sheets `c1` to `c8` in `r23_curves_bath.py` (`tidy` for c8). Pictures `.local/matter/out/r23/all/01-…jpg` to `08-…jpg` (main checkout). 9 to 12 are refused; nothing of `r23_slits.py` goes in.

## What it is
A few curved lines divide the whole sheet into areas that share their edges. The sheet is dyed four times, light to dark, and areas are waxed between baths: an area waxed early stays paper, one waxed never takes all four inks. Dye creeps a little under the wax.

## What Ian does with it
1. Layer > **Waxed…** (and the bench picker). A finished sheet is there at once, on the project's own bed. No shapes are needed.
2. Picks one of **eight starting points** (sheets 1 to 8 with their own lines, areas, inks and way of marking, fitted to the bed) or presses **New division**.
3. **Drags the dividing lines.** This is the heart of the bench. Click a line: its points and their two handles show. Drag a point, a handle (uneven lengths, same direction; Alt breaks it) or the line itself. Double-click a line adds a point, Delete takes the point or the line away; a way to add a line.
4. Clicks an area to step it through Paper, One bath, Two baths, All four.
5. **Keep as group**: one layer per ink, light to dark, one undo step. Reopen, change, Update group, as in Finishes.
6. **Send to Finishes**: the chosen area or areas become closed shape layers and the Finishes bench opens on them.

## The division as data
- A line is a list of points (x, y, direction, handle in, handle out), in millimetres, plus how each end sits: **free** (runs off the sheet), or **on another line** (which line, and how far along). When a line moves, whatever sits on it goes along.
- A line stops at the first line it meets among those **before it** (`until`). Store the whole line, not the cut one, so dragging it back opens it again.
- Areas are found afresh after every change. The bath of an area is remembered by its place: an area keeps the bath of the old area it overlaps most; a new one gets the first bath no neighbour has (`grow`). No flicker of colours while dragging: that would ruin it.
- The bench must stay sane when lines cross themselves, touch, or leave the sheet; slivers go to a neighbour (`merge`).
- The generator (New division) is `further` and `lines_` with the same proportions, kept to what `fair` accepts, tried until one passes. Rust's own random numbers are fine; the kind of lines must be the same: slack for a long way, then a tight turn; passing another line a few mm off; one hard straight cut.

## Controls, few and in this order
| Control | Reference | Note |
|---|---|---|
| New division, Seed | `grow` | leaves inks and marks alone |
| Slack | handle lengths | acts on every handle at once: low = tight turns, high = long slow curves. Middle = as drawn. He asked to "go further", so give it room |
| Areas | number of lines | for New division; not a target the bench forces |
| Marks | `fill` | Long marks, Along the fold, Dabs |
| Direction | `nap` | a dial for the first direction; the second keeps its angle to it |
| Dark gathers (side, how much) | `dip` | where the last bath stands |
| Thin place | `thin`, `lift` | one handle on the canvas with a size; can be off |
| Creep | `lam` | how far dye gets under the wax; stays under 2 mm at the start |
| Mark size, Inks (4 rows) | `w`, `long` | exactly as in Finishes, library pens included; `pens.json` never written |

Text: strokes, metres, time, and the most passes on one spot. Every number bounded. No option panel beyond this; leave out ghost, out, twice, slide.

## Engine
- New module beside `finish/` that uses its `field.rs` and `marks.rs` (`lay`, `Dice`, `Noise`, `Last`). Move shared parts if needed; Finishes must draw exactly as before (prove it by comparing output before and after).
- **Never more than 8 passes on a spot** (`thin`), counted honestly with the pen's real width.
- Not bit-identical to Python; it must look the same: per sheet and ink, coverage within a few per cent, same mark lengths, no stroke outside the margin.
- Speed: moving a line must feel immediate. While dragging, areas in flat mixed colour (`mul`) under 30 ms; dyed on release, aim under 1 s for A2. If dyeing comes out fast enough to follow the hand, draw it live.
- Memory: under 2 GB on A2. Marks have a ceiling per ink, and the bench says when it is hit.
- On a small bed (300 x 218) the eight starting points must still look right: fit Mark size as Finishes does.

## Stages, each committed on the branch `native/waxed`
1. **Engine**, a small command that draws a case, comparison pictures beside Python for sheets 1 to 8, and a plate of 48 new divisions beside a Python plate. Look at them.
2. **Document**: keep, reopen, update, undo, save and open; export to the web app as Finishes does.
3. **Bench**: starting points, line editing, areas, controls.
4. **Send to Finishes.**
5. **Check**: a step beside 14f1: open, New division, drag a point and a handle, step an area, keep, undo, redo, reopen, update, save and open, send one area. Screenshots, looked at.
6. **`native/app/RESULTS-waxed.md`**: built, checked, deviations, what only Ian's hand can judge.
