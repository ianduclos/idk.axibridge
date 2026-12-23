# Round 17, free

## First stretch (before TURN.md)
Everything here got its softness or its black from something solved, not from a gradient. After Ian's note I see the common fault: one smooth form, filled with even parallel rows.
1. **What does one tight thread do to something soft and heavy?** A soft body printed with lines, cinched. The thread only made a sausage; where the body folded over itself the black was good. Two inner folds looked like an insect, one push looked like a bird from every side, two pushes from two sides wrung it into a spindle. Kept: `a01-wrung`. Unsure: it still flies a little, and it is close to satin.
2. **Can a line be made only of what leaves it?** Straight tangents to an undrawn hand. Splinters, then eyelashes, then feathers. Dropped: the method was the only thing to see.
3. **What do ruled lines do when they are wet?** Rows stick to their neighbours, bundles to bundles. Kept: `a02-wet-rows`. The arches between the bundles are the best part; the hook at the end is calligraphy.
4. **Can a colour exist only under pressure?** Pale pink and blue rows, pressed together by undrawn weights, go violet-black at the contact. True and quiet, but a tint with a dark rim. Closed unfinished by TURN.md, nothing saved.

## After the turn
5. **What does a colour look like when it has crystallised and another has to grow through it?** Needles that branch, crowd and stop. From point seeds: flowers. From cut shapes: fans and tidy patches. From grains with their own angle and density: facets, seams and slits that nobody drew. Three inks grown one after the other gave rust, aubergine, bottle green and a dirty black that no pen has. Limiting the inks to regions made it pretty; the dirtier version is better. Kept: `t01-three-growths`.
6. **What if every line wants to roll up?** Leaves and snails, wallpaper. Dropped after one look.

### Shapes of my own (after SHAPES.md)
I never used the drift line. I looked at the two pictures once, for the reasons.
7. **A belt pulled tight over discs?** Compass circles and cut-out straights. Dropped.
8. **Arcs that tighten on their way and break into a corner** (`r17_free_taut.py`). One very long pull, a few middling ones, a dead straight run, and one small place where everything happens. Every piece has a length of its own, and the lengths are solved so that the loop closes. About one try in fifty is worth looking at. I chose from 30 drawn plainly. This is the best tool of the run and works for any texture.
9. **Two of them gripping, crystals growing inward from the skin.** Upright it was an animal; turned over it became a weight. Where a stretch of skin is missing the crystals run out and the contour gets lost. Kept: `t02-two-that-grip`.
10. **A hide folded blindly and scrubbed through all its layers.** Thin it had no body; dense it was a flat cut-out. With less pressure in one part of the packet it got both: burnt places, light places, a lost outline, and mirrored scrawls I did not plan. Kept: `t03-through-the-folds`.

## Sheets
- `t01-three-growths` (11.9 h), `t02-two-that-grip` (5.4 h), `t03-through-the-folds` (4.3 h). These are the ones I defend.
- `a01-wrung`, `a02-wet-rows` belong to the time before the turn and have its faults.

## At the end
- **Understood least:** t03. I don't know why the black mirrored scrawls in the light part hold the sheet together.
- **Unsure:** t01 has no shape, and its corners are as busy as its middle. In t02 most of the contour is still the same short comb. t03 stands well, but a thumb and a mitten can be read into it.
- **Best thing not finished:** the inner folds of question 1 (a soft body rolled over itself), given the skin and texture of question 9. Also t03 with two hides folded together.
- **Risky on paper:** t01 has about 59,000 lifts and four or five passes over large dark areas. t03 puts five passes, in places up to 12, on the burnt parts; try a corner first. t02 is over four passes on about 1.4 % of its ink.
- Solver, growth and folding are in `r17_free_soft.py`, `r17_free_grow.py`, `r17_free_c4.py`. The pass limiter `r17_free_lift.py` counts one ink at a time, not all together.
