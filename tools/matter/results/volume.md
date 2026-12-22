# volume, round 2

**What it does.** Two generators. In both, solids exist only in a simulation.

- `volume_gen.py` (**thrown**): solids are hurled, dropped or set adrift. The lines are the ways a few of their points went, and nearer lines interrupt farther ones. The volume is spread over time and never there at once.
- `volume_laid_gen.py` (**laid**): a flat, restless drawing made by round 1's shoving hands falls over hidden furniture. It climbs what it meets. Red may stand on other furniture than black.

Unset parameters are the seed's choice; `wander=0` holds the listed defaults. Seeds 101–112 (thrown) and 201–212 (laid) are unpicked, and all 24 regenerated exactly.

**Turns**
1. Free random curves sliding on hidden bodies (`a01`–`a07`): wallpaper. Only the bare contacts lived (`a05`).
2. Curves needed a cause, so I threw a solid. Four corners and their shadow became an animal (`c08`).
3. Dropping many small blocks to reveal a heap gave a crowd of people instead (`e06`). I followed the people.
4. A foreign regime in the gaps: crates, then writing made of one tiny throw that slowly changes.
5. Tidy-2's kind of drawing over absent furniture (`g06`): stiff walls out of loose curves. That became the second generator.

**Finished**
1. `laid-209`: loose drawing, opaque towers, one stray lamp.
2. `h06-queue`: dropped blocks, standing people.
3. `g06-projected-on-furniture`: chaos over three solids.
4. `g07-touched-chair`: a chair known only where lines touched it.
5. `g04-writing-round-a-throw`: rows of writing making room for a throw.
6. `c08-thrown-and-shadow`: one slab, four corners, their shadow.
7. `laid-203`: writing over soft lumps.
8. `f04-case-and-wake`: the case seen when it hits, ribs streaming behind.

`volume-run.jpg` is laid 201–212; `volume-run-thrown.jpg` is thrown 101–112.

**Best failure.** `g01`–`g03`: the same throw forty times, a hair different, overlaid. It answers the brief exactly, one line fraying into a body, and looks like string art. The same idea side by side (`f02`) works.

**Dropped, someone might love.** `e05` and `f01`: ribs that swell and fold. Very seductive, but close to the offset contours Ian called cliché. `c04`: lines that coil where a hidden body slows them, a box of springs. `d06`: twelve small creatures. `c02`: two sheets of glass that disagree. `e02`: the bomb, 420 crates.

**Faults to know about**
- Crates in the gaps can look like a catalogue (`thrown-102`). Thrown with few lines can be thin (`thrown-104`).
- Laid drawings made from throws are weaker than shoved ones.
- `laid-001` to `012` come from an earlier version with saw-toothed walls. Their seeds now give other pictures.
- The touched chair is not in a generator: its chair was built by hand.
- Laid imports round 1's `errand_table.py`.
- Writing is slow, up to about 20 seconds a sheet.

**Next.** A generator of touched things: furniture assembled by seed, known only by contact. Dropped people laid over furniture. Writing whose words change with what lies under them (`h03`, still too tidy).
