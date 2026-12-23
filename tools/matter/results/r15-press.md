# Round 15, press

Two probes: laying a wound body flat (a), and a false certainty in a walk (b). Nine sheets, all A2 lying, all through `r14_lib`.
Code: `r15_press_flat.py` (mesh, weights, map), `r15_press_pose.py` (walk, beliefs, solver), `r15_press_a1.py` to `_a4.py`, `_b1.py` to `_b3.py` (the questions), `r15_press_keep.py` (saves a04 to b04), `r15_press_tile.py` (quick pictures side by side).
Every kept sheet was looked at whole and in at least one close-up. Tries that were not kept are in `work/`.

## Probe a: flattening
What is real: a triangle mesh over the body, its rim pinned to the sheet, every inner point at the weighted average of its neighbours, one sparse linear solve. The lines are then carried through the map.
What I changed: the map is blended across triangles so that lines stay curves, and lines are smoothed a little afterwards (1 to 3 mm). Notches in the outline narrower than 8 mm are bridged.

1. **The one line, rim pinned to the sheet.** Expected a fisheye with a black middle. Got neither: the body fills the paper, its lobes become blocks with square corners, and the notches between them become seams. The middle is black, but it was black before. Harmonic weights are kept: **a01**, a raw first result. Plain Tutte weights gave nearly the same body with a grain in it, because the mesh is uneven (`work/a1-tutte`). That grain is rather beautiful and nothing in the drawing causes it.
2. **The cut in a wrong place.** A slit inside the body becomes the edge of the sheet, and the old outline becomes a hole. Cut across the lines, they all end as stubs at the paper's edge. Cut along the line itself, the rows run parallel to the sides. The hole can take the body's own mirrored silhouette (`work/a2-p`), but everything round it swirls and looks glossy. Not kept. It asked: what if the body doesn't join in?
3. **A part that refuses.** The slit is in the loose rows; everything more than 60 mm from it (56 in a03) keeps its shape and size ratio. Expected a compromise. Got two drawings from one line: an intact body, and its own loose rows pulled out into a frame round the sheet. Where the two are joined, the rows fold over with real turns. **a02**, and with three pens **a03**.
   - Two rules of mine: I chose where the body sits, and the old outline may come no nearer than 32 mm to the sheet's rim. Without the second, about fifty rows were pressed into a black cord. Softer weights did not cure that.
4. **Negative weights** (points push their neighbours away), in calm ruled rows, rim pinned. A large patch threw the whole sheet off the paper (`work/a4-n0` to `n3`). A patch of about 150 mm creases the sheet from side to side and leaves the rest calm: **a04**, the pushing patch in red. The crease is much longer than the patch, which I did not expect.
5. **Until it fails.** Two pushing patches, one at -0.55, near the weights where the equations stop having a stable answer: a small change of weight gives another sheet. **a05**. Lines that leave the paper are cut at 8 mm.

**Worth going deep on?** Yes. Not for flattening as such, but for "one part refuses": it gives a regular order and one deliberate break, from a single line.

## Probe b: false loop closure
What is real: a pose graph (place and heading), steps measured from the drawing, Gauss-Newton on a sparse system, a robust kernel (Geman-McClure) that lets a recognition go when it disagrees too much, tightened step by step.
What I changed: steps are limited so that no heading turns more than 0.6 radians in one round, and the solver is stopped after 15 to 20 rounds. These are not always settled answers: b01 after 60 rounds has more swung rows (`work/b1-o5`).

1. **Rows as one walk, one false belief, nothing else holding them.** Expected a tangle or a soft wave. Got calm rows, slightly tilted, and a few that swing right across the page. **b01**, the raw first result.
2. **Rows that also recognise their neighbours.** Without doubt they behave like cloth: a soft wave with one pulled thread (`work/b1-c1`), the thing the brief warned of. With doubt the wave goes and the sheet tears instead. **b02**: most rows lie still and a few threads are dragged through them. Nothing in b02 is cut; it is one line, one lift.
3. **Five beliefs that contradict each other.** Four spots 100 mm and more apart, all said to be one. Expected mush. The block breaks into plates that slide over each other. **b03**
4. **Before and after.** One long stretch (41 poses, 100 mm) taken for another, neighbours held weakly. Plates again, but straight and rigid, over the blue rows as they were walked. **b04**. One plate leaves the paper at the top.
5. **The body of a02 (round 14) as a walk.** Only a short piece of its line lies between the two spots, so a few loops come loose and leave white channels where they were (`work/b2-p5`). The channels are good; the loops outside are the stray lines he does not like. Not kept.
6. **Changing its mind halfway.** It believes A, drops it, believes B; what it let go stays lost. Expected scars of A in B. The second belief moves whole plates and hides them (`work/b3-m1`, `m2`). It looks like a poorer b04. Not kept.

**Worth going deep on?** Yes, the version with doubt: it decides by itself where a calm order gives way, and the cause can be placed by hand.

## Paper and time
- All between 0.4 and 2.5 hours.
- **a03** and **a02** are the risky ones: 0.5 % and 0.35 % of the ink is above 4 passes. The report counts up to 36 and 39 on single points, along the old outline where it runs under the body (roughly x 180 to 400, y 240 to 345). That is a real risk of tearing there. Heavy paper, or thin the rows along that line.
- a04, a05: 0.15 % above 4 passes, 13 at worst, in the tips of the creases. b03: 6 at worst, b04: 5, on almost nothing. a01, b01, b02 are safe.

## Least understood
a04. The patch is small and the crease runs almost from corner to corner, with four tight eyes I did not place.

## Next
- a03 with a second part that refuses, so that two intact bodies share one frame.
- b02 with a body instead of rows, but with the spots chosen so that nothing leaves the outline.
- a04 on a wound body: one lobe that pushes.
- For a generator: the slit, the part that refuses, the patch and the two believed spots are all already plain inputs; a solve takes between 1 and 20 seconds.
