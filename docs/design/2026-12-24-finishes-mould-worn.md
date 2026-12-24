# Finishes: Mould and Worn surface (2026-12-24)
Two more finishes in the bench of `2026-12-23-finishes-bench.md`; everything there still holds (live, Keep as group, reopen, Update group, no write to `pens.json`, not bit-identical but the same look). Decisions: `2026-12-24-matter-next-benches-ideas.md`. Ian on the sheets: Mould "love the moldy look", Worn surface "these are amazing please yes". On the trial picture he said "continue"; the lead then took all four, A to D.
Python reference: `tools/matter/r23_lead_fills.py` (functions `damp`, `drop`, `scraped`, `pelt`), picture `.local/matter/out/r23-lead/fills.png`.

## In the bench
A row to choose the finish (Grown in, Mould, Worn surface), then its own starting points, then its own controls. Changing the finish keeps the shapes, the inks he chose by hand and the seed. Grown in must look and behave exactly as today, and groups kept before this change must open and update unchanged.

### Mould (a stain that starts somewhere and spreads)
Starting points: **Damp** (`damp`, dabs, four inks) and **One drop** (`drop`, rings, three inks; the fourth row is simply absent).
| Control | Meaning |
|---|---|
| Starting spots | handles on the canvas: drag, double-click inside a shape to add, Delete to take away. They start inside the shapes by themselves, never outside. A spot whose shape has moved away goes back inside the nearest one |
| Spread (mm) | how far it gets (`stop`, `reach`). First value fitted to the shapes, so a wide shape keeps some clean paper |
| Rings | how strong the drying rings are; 0 = none |
| Raggedness | how uneven the front is |
| Crossing | whether it gets over a gap to the neighbour, and how wide a gap. 0 = every shape by itself |
| Mark size, Seed, Inks | as in Grown in |

### Worn surface (one painted and scraped surface under the whole sheet; the shapes only cut it)
Starting points: **Scraped** (`scraped`) and **Rose and olive** (`pelt`, without the dried corner).
| Control | Meaning |
|---|---|
| Slide | drag the surface under the shapes on the canvas (a handle or a drag on empty paper); the shapes stay |
| Turn | the whole surface, and with it the scrape |
| Scrape | how deep the blade went; 0 = no scrape |
| Patches | size of the colour patches |
| Frayed edge | 0 = clean cut (first value), up = part of the contour dissolves. Never outside the shape |
| Mark size, Seed, Inks | as in Grown in |
- **No cracks.** Leave the crack and shatter parts out altogether.
- Two shapes must show the same surface running on from one to the other; moving a shape and updating shows another part of it.
- Overlapping shapes are joined, as today.

## Engine
- New modules next to `finish/grown.rs`, same signature; share `field.rs`. The recipe says which finish; a recipe without it is Grown in.
- `drop` and the surfaces use `lay`, not `long_`: port it as a second walk.
- Compute only around the shapes. The surface is a function of the place on the paper, so it must not change when another shape is added or the area grows.
- Speed: under 150 ms while dragging on three medium shapes (a coarser grid is fine), under 1 s on release.
- Handles and slide are numbers in the recipe, in millimetres, bounded.

## Stages, each committed
1. **Engine** for all four, with comparison pictures beside Python on both sets of shapes (`own`, `thin`), coverage per ink within a few per cent.
2. **Document**: keep, reopen, update, undo, save and open, for both new finishes, and an old Grown in group.
3. **Bench**: the finish row, controls, canvas handles.
4. **Check**: extend step 14f0 or add one beside it: each new finish, one handle dragged, keep, undo, redo, move a shape, reopen, update, save and open. Screenshots, looked at.
5. **RESULTS-finishes.md**: what was built and checked, deviations, what only Ian's hand can judge.
