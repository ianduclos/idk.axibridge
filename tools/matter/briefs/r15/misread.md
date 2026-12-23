# misread: seeing solids that are not there, and removing what does not matter
Sheets are in `.local/matter/out/<thread>/all/` (jpg, and json with the strokes).

## Probe a: misread solids (line labelling: Huffman, Clowes, Waltz)
**In its own field:** early computer vision tried to understand line drawings of blocks. Every line is an edge that points out, points in, or hides something behind it; every kind of corner allows only a few combinations. Labels are ruled out from corner to corner until one reading is left, several, or none. An impossible figure has none.
**Why here:** a program that has to believe in solids, given lines that don't agree. Ian loved `r14-solids__a05-tanks` (several fills that disagree inside each face), and liked `a01-three-ideas-of-a-face` ("nice approach to fills. i like"), `a02-front-and-back-at-once` and `a10-windows-and-screens`. On `a17-where-the-edge-is-missing`: "needs more weirdness". On `a15`: "memphis pastiche".
**Start:** those sheets; code `r14_solids_lib.py`, `r14_solids_things.py`, `r14_solids_q*.py`, log `results/r14-solids.md`. Give it a line drawing (made by you, or by overlapping or breaking solids), let it read, and fill what it believes: which faces exist, which lies in front, which way each one leans.
**Places to bend it:** contradictions that are settled locally, so that a face is in front at one end and behind at the other; two readings of the same lines, one for each pen; the lines left out and only the belief drawn; a reader that is certain too early; lines that were never meant as a solid.
**Watch for:** Escher and textbook impossible figures; bright shapes with black contours; toys. The fills carry it, and they may be coarse.

## Probe b: seam carving (from photo resizing)
**In its own field:** to make a photo narrower without squeezing it, find the connected path from top to bottom that costs least to lose, remove it, and repeat. Important things keep their shape, dull areas disappear. Run backwards, it inserts paths.
**Why here:** regular parts can stay exactly regular, while everything that happens, happens along a few paths. Ian, on another sheet: "i want the distortions a bit more deliberate and contrasting with more regular parts".
**Start:** strokes, not pixels: a displacement of the plane that is a jump across each seam, applied to lines. Good subjects: `r14-fields__a01-only-the-breaks-move`, `r14-built__a01-two-ringers-again`, `a02-one-line`, or plain rows.
**Places to bend it:** lie about what matters (the cost); remove so much that far apart things become neighbours; insert paper, or insert what does not belong there; let the line bridge the jump, or stop at it, or be drawn twice; seams that may not cross, or have to.
**Watch for:** a photo effect; jagged stairs on every line. Few seams with large jumps may do more than many small ones.
