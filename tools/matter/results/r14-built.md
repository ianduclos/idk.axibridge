# Round 14, built

Start: `r13-open__n12-two-ringers-miss`. Ian: smoother curves, no stray lines, build more, go beyond the limits and crop.
Code: `r14_built_lib.py` (the instrument), `r14_built_a.py` to `_g.py` (one file per group of questions), `r14_built_keep.py` (saves a09 to a17 from what `_e`, `_f`, `_g` left in `work/`). 17 sheets, all A2.
Every kept sheet was looked at whole and in at least one close-up.

## What changed in the instrument
- **Rails every 7 degrees round a peg, not 24.** The old line had a corner every 24 degrees; that was the facet.
- **`bend()`** relaxes each line along its own length, up to 7 mm in the open and much less close to a peg. Neighbours get nearly the same treatment, so they stay neighbours. Straight runs stay straight. `faceted` is 0.0 on every sheet.
- **`limits()` rewritten.** With finer rails the old laying made more crossings, not fewer: 1,200 on the original body (476 with 24 degree rails). Bundles that face each other in a triangle did not know how far the other one bulged. Now each stops halfway to what it really faces: 2 crossings. That count is for the original body; I counted again only for a10 (0, before a last change to the discs its line was first laid round).
- **`trim()`** cuts a loose end back until the line has neighbours on both sides. **`rung()`** starts from closed rings, which have no ends at all. All sheets after a01 use rings, so a line only ends where the paper cuts it (or on purpose, a11, a12, a17).
- **`reduce()`** draws the proportions of a line that is too long to draw. **`churn()`** is a random history of neighbours changing places.
- Found on the way: `Pegs.loop()` on pegs that are not neighbours quietly makes separate small circles. `grown()` avoids that.

## Questions
1. **The original with curves and without ends.** Expected the same picture, cleaner. The bends are now curves and 9 lines became 7: two never entered the body and went. The folds look softer, more like cloth. The body also has a different outline, because the frame round it is wider; it is the same history, not the same silhouette. Pen 0.3, spacing 0.9, so more of the greys stay open; the tightest third is still solid black. **a01**. Asked: if ends are not needed, are several lines needed?
2. **One line.** Expected something thinner than nine lines. Got a complete body: one closed line, 240 m, one lift, 1.7 hours. All tone comes from how tightly it lies. **a02**
3. **More bells, more colours.** Fourteen bells, four rings. They never cross, but where they are squeezed the inks overlap: brown and violet that no pen has. **a03**, a raw first result.
4. **Larger than the paper.** A body 1.5 x 1.6 m, made once, then windows looked for on a map. Expected the middle to be best. The corner is better (**a04**): the lines go out to a point and come back, and the fold has no centre to look at. The edge (**a05**) works through its empty paper. The inside (**a06**) is the heaviest. A fourth window only repeated a06 and was dropped.
5. **Two bodies on one spot.** Expected mud. The inks do the opposite: where both are loose there is a woven light green, where both are tight a solid dark one, and each body stays readable through the other. **a07**. Three bodies on a standing sheet (`work/g1`) had more air and less to say; not kept.
6. **A much longer history.** Sixty rows; the line would cross 2 x 10^19 edges. Only the proportions are kept. Expected one line like a02. It fell apart into three lines, one very long and two shorter, plus three tiny rings round single pegs. The falling apart comes from rounding, not from the bells. **a08**
7. **Many small histories instead of one.** Fifty-six pegs, each busy only with its neighbours, cropped on all sides. Expected an even texture. Got two heavy bodies and thin connections between them. **a09**
8. **Bodies as pegs of a body.** First with round discs: polite, a diagram (`work/e2`). Then the line was made to feel the real outlines. Better: it has to squeeze between neighbours. Just below the window some lines run over the green body, a fault I cropped away rather than solved. **a10**
9. **Only the shadow.** The line of one body, drawn only where its neighbours press. A black torn thing with no outline of its own. **a11**, and the rest of the same line in blue, **a12**. They can hang side by side; laid over each other they are the whole body.
10. **Ages.** One history after five, seven and eight rows on the same pegs, the older the finer. The first version, with black and nine rows, was mostly black and put more than 4 passes on 6 % of the ink (`work/f1` was overwritten). With yellow, red and blue it opens up. **a13**
11. **Markers.** 3 and 2 mm. At that size a sheet holds one crease, and it is enough. Half an hour. **a14**
12. **One peg far too big**, 224 mm. Expected a round hole. The line only partly goes round it, so the hole has corners. **a15**. A pair of thin lines runs off to the left; it belongs to the body, but it is close to what Ian called stray.
13. **Standing, short history.** Sixteen bells stacked. The bodies stay apart, like things piled up. The quietest sheet. **a16**
14. **Lines that snap** where they are pressed below half their room; the ends spring back and roll up. Expected a neat fringe. Got foam. The rolling is a drawn rule, not physics. **a17**

## Paper and time
- **a06** is the risky one: 2 % of the ink above 4 passes, 7 at worst, over 92 % of the sheet, 5.6 hours. Heavy paper, or leave out black in the dark wedge.
- **a13**: 1.2 % above 4 passes, 8 at worst, where three pens meet.
- **a15**, **a10**, **a17**: 6 to 7 passes, on under 0.2 % of the ink.
- a08: 0.2 %. The others at or near zero. All others take 0.5 to 3 hours.
- Light and dark pens touch along their whole length in a01, a03, a04 to a06, a08, a09. The preview does not model a dark pen dragging wet ink into a light one. Let the light pens dry.
- In the previews at 4 pixels per mm some greys show faint rippling that the close-ups do not; judge tone from the close-ups. Inside the solid blacks tiny rows of paper dots do remain at 8 pixels per mm (a01, a08); they depend on gaps of about 0.05 mm and I don't expect them on paper.

## Least understood
a08. A line about 10^16 times longer than a02 gives nearly the same body, only with a skeleton of red in it. The rounding decides where the red runs, yet it looks like the most deliberate line of all.

## Next
- a04 and a14 together: a corner of a very large body, in marker, with the fine pens of the same line inside its creases.
- a07 with a third body placed on purpose where the first two leave paper.
- Snapping during the ringing, not after, so that a broken line changes what the others do.
- For a generator: pegs, rows, mistake, window and pen are already separate; laying takes 1 to 6 seconds at sheet size, about 30 for the 1.5 m body.
