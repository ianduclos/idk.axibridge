# nottext, round 2

**What it does.** A small lumpy body is never drawn, only handled. A finger pushes it towards a place it never quite reaches and walks round it to push again: that is round 1's bottom row. New: the body is first **wound with thread**. Each turn is a slice through its height, and later bundles hide earlier ones. The winding stays where the body was, the finger's skin follows the body, so hard core and loose skin no longer fit. That misfit makes each one look specific.

**Generators** (offline, seeded; `--seed N --count K --set name=value`; `--name` if a seed was already saved)
- `nottext_gen.py`, *carried*: the wound body is put down again every few millimetres while it turns, softens and its thread creeps. Slow is dense, fast falls apart into single bodies. `path` changes the picture most, then `pace`, `cover`, `knead`. 1 to 15 s.
- `nottext_gen_handled.py`, *handled*: rows, sets, heaps, one alone, from a shared stock of parts. `lay`, then `handling` against `winding`. 1 to 50 s; `field` is slowest.
- Both need the other `nottext_*.py` files.

**Turns**
1. Tried kneading, turning solids, binding, rubbing, rehearsing a stroke. Rehearsed strokes became letter As.
2. Wound a body, then handled it (`c07`): the find.
3. Shared parts, so a page has kin. Then heaps, and rows from stiff to soft.
4. Laid one softening body along a strip (`f03`): handwriting nobody wrote.
5. Let the thread persist (`g`): spines, jaws, screws. Not planned.

**Finished**
1. `handled-0711`: rows leaning on each other.
2. `gen-0601`: a page written by carried bodies.
3. `gen-0102`: one large passage.
4. `e05-heap`: later covers earlier.
5. `g05-in-place`: one body changing without moving.
6. `h07-page`: columns, long and short.
7. `handled-0702`: one alone.
8. `c07-both`: the raw probe it all comes from.

`nottext-run.jpg` is seeds 601 to 612, `nottext-run-handled.jpg` 701 to 712, unpicked. 1, 2, 3 and 7 come straight from the generators; the rest from probe scripts.

**Best failure.** `h03`: one body shrinking in place became a human head in profile, ear and all. Unrepeatable, slightly horrible.

**Dropped, someone may love.** `c04-pokes` (only the pushes), `f06-into-line` (wound where found, then pushed into a row), `f04-kept-off`, `c05-sentence`, `b04-turned-one`, `e04-enormous`, `e07-journey`.

**Faults.** Carried bodies lean towards bones and larvae; `knead=0` and coarse thread pull away from that. A lone body can look like a figure or a C or S. Thread ends show small saw teeth when enlarged. `rows` stops at 420 bodies, so tiny ones leave the page unfinished. Generator pictures up to seed 412 were made before a clipping fix, and many *handled* ones there no longer reproduce. I judged legibility by eye only.

**Next.** Two bodies carried through each other, exchanging thread. Handling that answers the winding, a finger avoiding or picking at the thread. A long text where the stock of parts slowly changes.
