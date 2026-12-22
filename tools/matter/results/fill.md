# Fill

**Generators** (`--seed N --count K --set name=value`; `--help` lists the parameters). They invent their own marks and hidden things; shared code is in `fill_kit.py`, `fill_core.py`, `fill_honey.py`.

1. `fill_gen.py`, **inheritance**. Each mark averages what came out at its left with what the hand *had to do* in the row above. One springy hand redraws it, so columns drift, lock and tear. Marks may be drawn by a rake, slide off buried things, or appear only where they differ from the row above (`silence`).
2. `fill_silt_gen.py`, **silt**. One act by a heavy hand that sees late. Weight and lateness wander over the sheet, so it is calm, stitched or panicking. Rows settle on each other and on dropped things. On ruled sheets, the blank for a thing sits beside the thing.
3. `fill_poured_gen.py`, **poured**. Threads of honey on a moving sheet (a published coiling model). They coil where the sheet slows over hidden things.

**Turns.** Ten unlike probes. Marks inheriting along both axes beat everything built to show tone. A rake turned them into cloth. Rubbing them over buried shapes gave the x-ray without drawing it. Then I subtracted: only changes. Paying tone as ink debt works (`f05_owed`) but only reports a shape.

**Finished**
1. `d02_rake_over_things`: raked marks, scarred by things underneath.
2. `e06_only_changes`: the inherited sheet with everything already said left out.
3. `e04_poured`: coils over hidden things; some threads run back.
4. `fill_gen-s112`: three enormous marks a row, one small buried thing.
5. `fill_silt_gen-s202`: silt with a second, blue hand showing where the two disagree.
6. `fill_gen-s107`: rake, silence and burial together.
7. `c01_rubbing_soft`: barely there; soft things under a plain act.
8. `e08_no_outline`: solids made only of fills, displaced from their own faces.

`fill-run`: `fill_gen` seeds 101–112, unpicked. `fill-run-silt` (201–212) and `fill-run-poured` (101–112) are the same for the others.

**Most interesting failure.** The poured threads were meant to stay in rows. Where the sheet is almost as fast as the thread, the model leaves its valid range: threads turn round and run back as a jagged line. That jaggedness is numerical, not honey. I kept it; it is the best thing in the picture.

**Weak spots.** `fill_gen` can go inert with little `licence` and small marks (seed 110). Silt's buried things often read as arches or hills. Poured is reliable but its seeds resemble each other most. Colour from interfering pitches (`d08`) stayed muddy; colour from displacement (`d06`) works but shows plain rectangles. The stereogram (`f06`) has only been judged flat.

**Reproducing.** Silt seeds 1–12 and 101–112, and all `try1-` images, came from earlier versions of the code. Their geometry is logged, but the same seeds now draw something else.

**Dropped, someone may love.** `f08_late_knitter` (a knitting pattern followed too late, black flowers), `c06_wandering_weight`, `d05_someone_elses_edge`, `a09_fitted`, `f02_changes_both` (nearly empty), `a10_shoulder_field` (almost all black).

**Next.** Let one generator's output be the thing buried under another. Put different fills into real objects from the solids thread. Give `silence` a second pen that draws only what was left out.
