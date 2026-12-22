# xray: solids seen by a camera that will not hold still

**What it does.** 13 real things (femur, wrench, plug, blister pack, drill body...) and endless invented ones are built as true solids.
Two generators look at them.

- `xray_gen.py`: a camera with one slit. The things turn while the sheet is exposed, so every column sees a later
  moment (or time spreads in rings or folds). Hatching is a grain fixed inside the solid, so it bends with it. A *lens*
  is one more object, never drawn: inside its shape the outer skins are gone.
- `xray_cut_gen.py`: the sheet is a cut that turns and buckles through overlapping solids. Where solids share a
  place their grains add, multiply, cross or cancel into a pattern neither has alone.

The seed chooses everything you do not set. Nearly empty sheets are retaken automatically.

**Turns.** Plain x-ray lines looked like CAD. About twenty-five other routes followed. A crude slit camera turned scissors
into an unplaceable instrument, so I rebuilt it properly. Ready-made fill patterns looked like wallpaper; grain inside
the solid replaced them. The lens came last.

**Finished** (`final/`)
1. `genb-3`: large calm shells against a crust of wreckage. Blister pack included, unfindable.
2. `cutb-105`: layered grains, edge to edge.
3. `f07`: elbow, carton, scissors; red knows what is behind.
4. `fills-21`: everything filled, seen through an undrawn thing. Set by hand: `skins=lens grain=0.9 behind=red frames=1`.
5. `e05`: the middle is older than the rim. One bare crumpled object.
6. `f04`: a vertebra nobody drew takes the skins off.
7. `cutb-102`: sixteen neighbouring cuts, nearly writing.
8. `d04`: gear, box, bottle, all grain.

`xray-run` and `xray-run-cut`: seeds 101–112 of each generator, unpicked. 3, 5, 6 and 8 come from probe scripts, not the
generators, though the generators contain their mechanisms.

**Real against invented** (`e09`, `e08`). Real things win: a trace of purpose survives the bending. Invented ones
tend towards sculpture.

**Best failure.** `c04`: a slice rebuilt from only seven x-ray angles. The objects vanish; the streaks of the method
become a landscape.

**Dropped, but look.** `b15` (only the seams where two solids collide: small near-signs), `c12` (a thing known at 17
samples across), `c08` (64 slices of a bag), `b04` (a heap unrolled like a tin label), `b01` (only what is hidden).
Dead: `b05`, `b06`, `b12`, `c02`, `c03`.

**Doubts.** Faces appear by themselves (`d04`, `d05`). Small beads along some edges are errors of the mesh; I kept
them. Dense grain can go nearly black (`cutb-105`, lower left) and would flood with a real pen; there is no
minimum spacing. In grids, things are cut off at the cell edge. `gen-1` to `-9` and `cut-1` to `-9` predate the last
changes and will not regenerate exactly; `genb` and `cutb` do.

**Next.** Let the lens change the time as well as the skins. Make solids that turn into other solids during the
exposure. Give the seams of `b15` a generator of their own.
