# liquid

**What it does.** One thread is fed from above into things that are never drawn: ledges, cups, pins, jugs, wheels, moulds. It cannot pass through itself. Its substance (syrup, wet string, wire) changes along its length. While part of it has set, things happen: warm patches pass and it lengthens, the sheet is stood on another edge, strands are hauled out, the apparatus is taken away. Then stretches of the same line get a second life: a slack sprung pen, a poured coil, stirred liquid, fibres, crumbs. Taut passages show where the apparatus was; packed passages show how much thread arrived.

**Generators**
- `liquid_gen.py`: the above. 11 parameters, 5 to 40 s a sheet.
- `liquid_drift_gen.py`: one small fallen bit of thread retold in a grid. Each telling copies the last one's errors, while the substance drifts across and down. About 1 s.

Both repeat exactly from a seed. Every parameter was run at its limits without failing; I did not look at those pictures.

**Turns**
1. Six ways of being a substance, plus melting a round 1 sheet (`b-melt`). The melted part swelled into squirm held up by a line that had stayed cold.
2. A falling thread folds differently for each stiffness (`c-tower3`). Alive at once, with no ruled page to start from.
3. Undrawn vessels (`d`, `e`). This became the thread.
4. Outside the brief: finished sheets used as the walk of another hand (`f`). Putting that on only part of a line gave the register changes.
5. After Ian's steer: generators.

**Finished**
1. `run1-110`: one line, looped, taut, stirred, packed.
2. `run1-103`: a heap, a tent, a sling with something in it.
3. `run2-209`: hauled and melted, then sprung. A hand seems to appear; nobody put it there.
4. `e-haul-1`: raw probe. Two strands dragged from a soft heap.
5. `run2-211`: one mould, nine substances, mould removed.
6. `run1-109`: two heaps and what passed between them.
7. `f-stirred-d-press-1-1`: raw probe. A dry slab ending in liquid, partly solid black.
8. `drift2-16`: the second generator.

`liquid-run.jpg` is `liquid_gen` seeds 201 to 212, unpicked.

**Most interesting failure.** `g1-5` and `g1-7`: the coiling hand lost its nozzle and swung huge arcs over a tiny heap. A bug, now fixed, but the scale jump is good.

**Dropped, someone might love.** `c-oldpour-1` (rope-2 walked again by a dawdling hand), `f-retrace-e-moulds-1` (twelve small legged things), `c-nails-1`, `c-dry-1`, `e-moulds-1`.

**Weak spots.** Nearly everything hangs or heaps, so gravity is a signature. Coils and stirring in crowded parts can go nearly black. The drift sheets can look like wallpaper. Early probes (`a` to `g2`, `drift1`) and the four-part series in `run1` predate later edits, so re-running them may differ; their geometry is logged.

**Next.** Gravity that differs across one sheet. Two threads of different substance in one vessel. Drift as an event inside a heap. The lost-nozzle arcs as a deliberate state.
