# debt: ink that is owed, and a sheet rebuilt from too few of its own pieces
Sheets are in `.local/matter/out/<thread>/all/` (jpg, and json with the strokes).

## Probe a: debt (error diffusion and sigma-delta, from printing and sound)
**In its own field:** a printer can only put a dot or not. It decides, then hands the error of that decision to the neighbours not yet decided. The dots look irregular, but the sum is always right. Sigma-delta does the same along time.
**Why here:** a pen is only down or up. Ian loved `r14-fields__a08-every-row-its-own-moment` and `a01-only-the-breaks-move` (straight rows, only the lifts change), called `a06-three-clocks` a "nice direction" and `a04-one-scale-of-breaks` "very nice. good approach to transparency". Colour mixing as flat shapes and wide strokes he refused almost whole: "pen plotter art cliches decorative and boring". So colour is to mix inside fine lines, through who is down where.
**Start:** those sheets; code `r14_fields_lib.py`, `r14_fields_1.py` to `_10.py`, log `results/r14-fields.md`. The debt can run along a line, be passed to the next line, or be paid by another pen: three pens that owe each other a colour (vector error diffusion).
**Places to bend it:** debts that are paid late, far away or to the wrong creditor; a pen that refuses and goes bankrupt, a debt that is forgiven at a border; a minimum stroke and a minimum lift, since a real pen has both; what is owed need not be a picture: it can be time, length, ink, or a colour the paper is supposed to reach.
**Watch for:** a halftoned picture. There should be no image behind it that you could have shown instead. No plain gradients.

## Probe b: lossy compression (dictionaries and motion vectors, from files and video)
**In its own field:** instead of storing a piece, say "the same as that earlier piece, moved by so much". Allow small differences and the file shrinks; allow large ones and wrong pieces turn up in right places. Video goes further: a frame is the last frame, cut up and moved, plus a correction.
**Why here:** a sheet rebuilt only from itself. Regular parts survive nearly untouched, since they resemble themselves, and exceptional parts get replaced by the nearest ordinary thing, or the other way round.
**Start:** a stroke sheet of your choice from round 14 marked well: `r14-built` a01, a02, a06, a12; `r14-fields` a01, a04, a05, a08; `r14-solids` a01, a02, a05, a10. Work on strokes, not pixels: pieces of line, or windows of lines, matched by shape. Find what a "piece" is; that decides everything.
**Places to bend it:** a dictionary taken from another sheet; a very small dictionary; a budget that runs out halfway through; motion vectors of one sheet applied to another; corrections drawn in another pen; copies of copies.
**Watch for:** the look of a glitched photo, or square tiles as decoration. If the pieces meet at hard borders, that has to be worth it as drawing.
