# loose, round 2: the same steps in another order

**What it does.** A drawing is cut into thousands of tiny steps. No step is added, only moved to another place in the line.

- *Sort*: put the steps in order of direction. Fully sorted, any drawing becomes an egg.
- *Borrow*: draw B using only A's steps. A is mostly round 1's `p2-ridge_errand` ("the suitcase"). B is usually a dancer: one body part as seen from another. In short stretches you get the suitcase; in long ones, the dance.
- *Uncross*: at each crossing the four ends are rejoined. The line stays whole, or sheds a closed loop.

**Generator.** `loose_gen.py`: ten parameters, about a tenth to half a second a sheet. The seed invents the supply (nested cases, a page of marks, facets, soft curves), so no saved drawing is needed. Movement is a recorded dancer (needs the local dance files) or an invented jointed limb (needs nothing). `picture` picks loose parts, a cutaway, the plain line or a sheet of states. `loose-gen-run.jpg` is seeds 201 to 216, unpicked. 80 more seeds ran without error or leaving the sheet; I did not look at those. Seeds repeat exactly.

**Turns**
1. Sorting a rope sheet gave a column capital (`d01`).
2. A dance made of suitcase steps (`e05`) became an apparatus.
3. Uncrossed, the apparatus became a cutaway (`g07`). Shedding loops gave parts, so I pulled them apart.
4. Each part is then sorted towards its egg as it recedes: stiff in front, undone behind (`i01`, `i02`, the run).

**Finished**
1. `run-05`: hips seen from a foot, drawn with a page's steps. From the unpicked run.
2. `i02-lifted-towards-eggs`: parts of a machine, lifted apart.
3. `g07-machine-uncrossed`: one line, a cutaway.
4. `f01-suitcase-learns-to-dance`: the same steps twenty times, in longer and longer stretches.
5. `d01-capital`: raw probe; a rope sheet, sorted.
6. `i03-supply-changes`: suitcase steps give way to page steps along one line.
7. `b03-out-of-step`: raw probe; the suitcase with its up-and-down running later and later.
8. `h07-body-in-parts`: a body-like machine, pulled apart.

`loose-run.jpg` is seeds 1 to 9, unpicked. The seed picks dancer, moment, body parts, supply and depth. 7 and 8 clog; the generator caps the ink.

**Best failure.** `f02`: the twenty states of no. 4 stacked as depth. A black thicket, because neighbouring states jump instead of flowing.

**Dropped, but someone may love**
- `h08`, `g03`: device catalogues.
- `i08`: every shed part laid on a tray.
- `g02`, `i09`: storks with suitcase steps.
- `c05`, `c06`: frames given false lengths. Ordinary warped grids.

**Weak spots**
- The suitcase is a strong flavour: rounded boxes everywhere, near mid-century still life.
- Some depth reads as plain extrusion, close to the offset look Ian disliked in fold; `undone=0` shows it bare.
- "Uncrossed" is nearly true: 0 to 2 crossings survive, 9 in `i06`.

**Next**
- Supplies from Ian's own drawings: his steps, someone else's movement.

The images above came from `loose_1` to `loose_9` and `loose_run.py`.
