# Outsider

**What the mechanism does.** A wire object (lattice beam, mast, plan of rooms, tray of parts) turns or rocks in front of the sheet. The sheet has a clock: every point of the paper looks at the object at its own moment. A wire leaves a mark wherever it happens to be at the moment that point looks. With a clean sweep (a slit crossing the sheet) this is a rolling shutter: the beam bends into an arch, then into blades. With a **lumpy clock** (the sweep has hills and hollows) the beam closes into rings, limbs and cells, while the lattice stays readable inside them. The clock can also spread outward from a line, or from the lines of the previous drawing. Nothing is random after the seed.

**Generator.** `tools/matter/outsider_gen.py`: `generate(seed, **params)`, `--seed N --count K --set name=value`, `--list` prints the parameters. Ten parameters; about half a second per picture. Checked on seeds 100–111, 1–12 and six with parameters set.

**Turns.**
1. Wrote ten ideas (`.local/matter/out/outsider/ideas.md`) and began with the one I could least judge: a closed line used as a map and fed to itself (a01–a08). It shrinks to a crumple.
2. Four more kinds: a recorded line's turns half-sorted (c), evolutes (d), ribbons unrolled flat (e), rolling shutter (b). Only the shutter was alive.
3. Long built things instead of cubes and wheels (f, g): stiff becomes organic for a reason you can feel.
4. Misuse: a clock that is not a sweep (g08). This was the find.
5. Pushed: the clock grown from a recorded line (h05), from the drawing itself (i01), a frame larger than the sheet (i03), calm plan against knotted lattice (i02).

**Finished** (source names in `all/`)
1. `h09-truss-rocking-lumpy`: a rocking beam turned into a branching animal.
2. `h05-truss-exposed-outward-from-a-recorded-line`: the clock spreads from round 1's a05 line; one forked object.
3. `g08-mast-bumpy-time`: the first lumpy clock; cells with a lattice inside.
4. `f03-truss-tumbles`: plain slit; beam, arch, blades.
5. `i02-plan-and-truss-one-time`: clean rooms against a knotted beam, same clock.
6. `i01-clock-generation-3`: the drawing used as its own clock, twice over; stiff middle, torn ends.
7. `gen-0103`: straight from the generator, unpicked.
8. `b06-box-radar`: second-hour raw probe, one crumpled box.

`outsider-run`: seeds 1–12, unpicked.

**Most interesting failure.** Too much lump or motion (`i03-frame-harder`, `i05-…-once-more`, run seeds 1 and 6) and every object becomes the same marbling. The object must survive in places; the defaults sit just under that edge, not always.

**Dropped, might be loved.** `c06-rows-bubbling` (a tangle that grows a long handle while its turns are being sorted); `e04` (a line drawn on a ball beside its peeled-off flat twin); `d01-blob-evolute` (a few spears through a blob); `i03-frame-edge-to-edge` as a fill; `g06-plan-spins-up`, the seductive one.

**Weak spots.** Lattices are over-represented; strokes are not yet joined for plotting.

**Next.** Objects with more identity (round 1's solids, contraptions) as wires; a clock taken from a real recorded gesture's timing; lump that varies across one sheet so one thing goes from stiff to liquid.
