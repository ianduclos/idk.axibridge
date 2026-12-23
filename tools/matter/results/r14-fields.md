# r14-fields: melting fields for real pens

Code: `r14_fields_lib.py` (a field of rows, a pen that is only down or up, a clock for the breaks) and `r14_fields_1.py` to `_10.py`, one function per sheet, same number as the sheet. One width per pen everywhere. 19 sheets in `.local/matter/out/r14-fields/all/`. The questions overlapped a little: from the fourth on I often ran two or three unlike ones side by side.

**What the start showed.** The accident gave four things: breaks that line up from row to row into fronts, hard patches of a second pass, gaps that close, an edge that ends in dots. In all of them the dash pattern followed the swelling. Here each is made on its own.

## Questions
1. **Can the breaks alone carry the drawing, with no line moved?** I expected a weak picture. It is strong: straight rows, and the rope is all there in where the pens lift. Left, sharp, it is broken weave; right, dissolved, it is slow curtains. `a01-only-the-breaks-move` (first result, unchanged)
2. **What if the pens share one line and hand it over?** The drawing is a mistake in the handover: too early is dark, too late is paper. I expected a fine texture and got big flags falling apart. Only 2.3 hours. `a02-relay` (first result)
3. **What if a pen may not land on ink?** Then the moire makes the breaks: its open bands become solid slabs, its closed ones bare rows, its steep places small slanted dashes. Nobody designed a dash here. A bug (positions added twice) hid this at first; also, a coarse distance map made the pen stutter where it only just fits, smoothed since. `a03-pens-that-refuse`
4. **Is beat length alone a full scale of tone?** Yes: nothing, dots, dashes, whole line, dark joints, line laid twice; one pen, no threshold to see. First try was cut off by the frame; now the beats shorten towards the edge. `a04-one-scale-of-breaks`
5. **Can a drawing be only disorder?** Same ink everywhere; inside, each row keeps its own time. It reads at once, and as something soft lying in the stripes. `a05-out-of-time` (first result)
6. **A moire of rhythm only?** Three pens on exactly the same rows, beating differently. Six mixed colours and paper from three pens. The stripes of the beat are stronger than the wide bands I wanted. `a06-three-clocks`
7. **Take those stripes away?** Every row starts at a random moment, shared by its three pens. The stripes go, the differences stay: close up noise, far off clouds of colour. This is the nearest to melting without moving a line. 7.5 hours. `a08-every-row-its-own-moment`
8. **What if a patch is one more field, not a second pass?** Each step of a hidden hill gets its own field, turned a degree or two, so each patch has its own moire and a hard border. The most like painting. Two holes in the orange can be read as a mask; not meant. `a07-a-field-for-every-step`
9. **What if the beat runs too fast for the rows?** Rings appear that are in no rule. The first try had small rings, 93000 dots and 12 hours; this one has a third of the rings' speed. The hidden hand only dents them. `a09-losing-count`
10. **How large can it get?** 3 mm felt pens. The bars become things and the overlaps become colours. It does not melt any more, and I don't miss it. Under an hour. `a10-bars`
11. **Draw only where two fields would meet?** Ribbons on bare paper. Two earlier hidden drawings gave an eye or a pair of eyes in the middle, so I changed it; round spots remain. The most decorative sheet, and the nearest to a contour map. `a11-only-the-meetings`
12. **A clock that never catches up?** (After three sheets that looked like contour maps.) The body slows the pen's clock and the row stays late for good. The body is small; its delay fills the sheet to the right. `a12-the-delay` (first result)
13. **No clock, breaks inherited from the row above?** They wander, meet, become one, and open again where a line gets too long. They look like veins or water, in light on brown. Hidden drawing changed once because the first looked like a pelvis. `a13-inherited-breaks`
14. **Nearly solid?** 2 mm rows that just touch, pushed by less than the pen's width: pressed together they make a dark seam, pulled apart a hair of paper. 1 hour. `a14-seams` (first result)
15. **The melting rope again, with a habit for each pen?** Yellow never lifts, red works in long shifts with hard borders, blue breaks only where it lies on red. The dark bands of the moire get eaten into long lens-shaped openings, which I did not foresee. `a15-three-habits` (first result)
16. **No lines at all?** Two grids of taps. Roses of hexagons, dragged by a weak hidden body. Nice from close by, rather grey from afar. `a16-taps` (first result)
17. **Sheets without edges?** Three crossing fields that end in dots. Pushed by the nearest point of a line, the rows jumped and went jagged. Pushed smoothly, they fold over themselves and the folds gather into plaited cords. Best surprise of the round. `a17-sheets-without-edges`
18. **Same ink, only spread?** Every row laid four times; where the four part, the dark line frays into cloth. The quietest sheet. `a18-fraying` (first result)
19. **Rows that double?** One more in every gap, five times over, until the ink closes. From open paper to solid with hard steps, no dashes. `a19-doubling` (first result)

## Effects now to hand, beyond the first four
error in a handover; refusing to land on ink; order against disorder at equal ink; differences between clocks, with or without stripes; a delay that lasts; breaks that are inherited; seams and hairs; folds that become cords; fraying; doubling; echoes from losing count.

## At the end
- **Understand least:** `a13-inherited-breaks`. The breaks hardly know the drawing that steers them, yet the sheet looks as if it depicts something.
- **Next:** put the lasting delay (a12) into rows that also fold (a17); use the random start of a08 in the 3 mm pens of a10; let doubling (a19) and refusal (a03) decide together who may enter a gap.
- **Paper:** `a17` is the risky one: up to 14 passes in the cords, 0.75 % of its ink above 4 passes. I took this knowingly, since the cords are the drawing; heavy paper, or push less (`19` in `push`). `a07`: up to 6 passes, 1 % above 4, spread through the orange. `a15`: 7 passes in a few spots. `a18` has 4 passes over most of the sheet, just at the limit. All others stay at 4 or less.
- **Needs an exact machine:** `a14` (hairs down to under 0.1 mm will partly close, and a worn tip closes them all), `a19` (solid areas have 0.04 mm of overlap; expect fine streaks), and `a02`, `a06`, `a08`, `a18`, where pens must return to exactly the same row after a pen change.
- **Longest:** a08 7.5 h, a09 7.0 h, a06 6.8 h, a01 6.6 h, nearly all of it lifting. None is near 12.
- Checked by eye: every sheet whole and in a close-up, at the preview's assumptions; nothing has been on paper.
