# press: flattening, and a false memory of place
Sheets are in `.local/matter/out/<thread>/all/` (jpg, and json with the strokes).

## Probe a: flattening (Tutte embedding and its relatives)
**In its own field:** to lay a curved surface flat, pin its rim to a convex outline on the plane and let every inner point settle at the weighted average of its neighbours. It never folds over (with positive weights and a well connected mesh). Which rim you cut, and which weights you choose, decide where the stretching goes. Relatives: harmonic and mean-value weights, conformal maps, cuts along seams.
**Why here:** Ian, on `r14-built__a01-two-ringers-again` and `a02-one-line` (which he loved): "id go further. more elements, some stranger displacements, and go until the edges to flatten it somehow". On `a03-four-rings`: "i want the distortions a bit more deliberate and contrasting with more regular parts". On `a06-inside-where-it-is-tightest`: "really nice this is what i meant about the edges. it could be more interesting though".
**Start:** those four sheets; code `r14_built_lib.py`, log `results/r14-built.md`. Pin the rim of a wound body to the rectangle of the sheet (8 mm inside the paper), so that it fills it and lies flat. He refused the two crops with much empty paper (`a04`, `a05`).
**Places to bend it:** the lines themselves can be the mesh, or lie on a mesh; the cut can be put in a wrong place; several rims; weights that refuse to give in one region, so that it stays regular while another takes all the strain; negative weights, which make it fold.
**Watch for:** a plain fisheye or a stretched grid; lines that crowd to black at the centre, which plain Tutte does.

## Probe b: false loop closure (pose graphs, from robot mapping)
**In its own field:** a robot walks, measuring each step from the last, and errors build up. When it recognises a place it was in before, the whole path is bent by least squares so that the two moments coincide. When it recognises wrongly, one false certainty bends the whole map, stiff parts staying stiff and loose parts giving way.
**Why here:** displacement with one cause. Everything stays locally right; only the whole is wrong.
**Start:** a drawing as the walk. It can be one long line (`a02-one-line`), a set of calm rows drawn as one path, or something else. Then make it believe that a few far apart places are the same.
**Places to bend it:** who is stiff and who is loose; one false belief against five that contradict each other; robust solvers that can throw a belief away, and one that changes its mind halfway; keep the map from before and after on one sheet.
**Watch for:** a plain tangle; a soft wave over everything. It is about a stiff order that had to give somewhere.
