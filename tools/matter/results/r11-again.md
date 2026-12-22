# r11 again: drawings that act on themselves

Code: `tools/matter/r11_again_*.py` (lib; darn, theseus, copyist, rut, lean, heal are the processes; pages and p1 make the saved images). Do-nothing versions and tries: `.local/matter/out/r11-again/work/`.

## Looked at first (search results only, not the full papers)
- River terraces made by the river itself, and which of them survive: https://lamb.caltech.edu/documents/19660/Limaye_Lamb_2016.pdf , https://esurf.copernicus.org/articles/10/635/2022/
- Brandi and tratteggio: a repair that can be seen as a repair, and stops where guessing starts: https://cabinetmagazine.org/issues/40/burnett.php , https://www.wikiwand.com/en/articles/Cesare_Brandi
- Darning: start in healthy cloth, and too tight a thread puckers it: https://www.wikipedia.org/wiki/Darning , https://www.ifixit.com/Guide/Woven+Darn+a+Hole+in+a+Knit/185402
- Drawings copied from copies drift to what the copier expects: https://pmc.ncbi.nlm.nih.gov/articles/PMC8020772
- Eye-skip, the scribe's eye coming back to the wrong line: https://wiki.helsinki.fi/xwiki/bin/view/stemmatology/Homoeoteleuton/

## q01 Worn where it is mended
Question: if cloth wears out where there is most thread, and mending adds thread, where do the mends go?
Expected: one spot that never heals and eats the page.
Image: `q01-worn-where-mended` (nothing: `work/q01-nothing`; wear without preference: `work/q01-greed0`).
Happened: not one spot. Chains of scars, because a tight mend crowds the cloth beside it, not under it. Without preference the mends are scattered patches. The pull folds the whole sheet.
Weak: the holes are perfect discs. Next: the scar moves on by itself, so can a drawing be a scar's path?

## q02 Restored from itself
Question: what is left when every part has been replaced by a quotation from elsewhere on the sheet?
Expected: the plain lines win, being easiest to fit.
Image: `q02-restored-from-itself` (`work/q02-nothing`).
Happened: about right, and dull. Gravel: each quotation breaks lines and nothing joins them again. Small islands of coils survive quite whole. A dead end as it stands. Next: errors must be made along a line, not in patches.

## q03 Eye-skip
Question: what does a line become when it is copied from its last copy, by an eye that may come back to the wrong line?
Expected: shortcuts, a simpler drawing.
Image: `q03-eye-skip` (`work/q03-nothing`; the same without skips: `work/q03-slip0`, corners just shrink).
Happened: he gets trapped. Two thirds are forgotten in the first copies, and by copy 8 he is going round one figure eight. Then he falls out of it into a scrap and stays there. Forgetting and obsession are the same event. Next: let him read the page he is writing on.

## q04 Four copyists, one rut
Question: where does the weight go when what you wrote is as good a model as the drawing, and others read it too?
Expected: each copyist a rut of their own, in their own colour.
Image: `q04-four-copyists-one-rut` (`work/q04-nothing`; one copyist: `work/q04-rut`; one who gets bored: `work/q04-bored`, which evens everything out and loses it).
Happened: they fall into the same rut. Four colours pile into near black, with colour only at its fringe, and half the drawing is never touched. The heavy black drawing was chosen by nobody. One pen, one width.

## q05 Always to one side
Question: if each copy leans the same way, does the error stay an error?
Expected: bands, like agate.
Image: `q05-always-to-one-side` (`work/q05-nothing`).
Happened: bands, yes, and something else: at every loose end the copier goes straight on, so limbs run out to the edge of the paper and get their own pelt. Next: a loose end is an instruction.

## q06 Loose ends carry on
Question: can a sheet heal by its loose ends alone?
Expected: nearly the old lines back, with seams.
Image: `q06-loose-ends-carry-on` (`work/q06-nothing`; with less turning: `work/q06-straight`).
Happened: it comes back emptier. The first lines to cross stop the others, so a wound closes into a few large cells, like veins in a leaf, and each new wound in a healed place has fewer ends to start from. Healing loses more than wounding does.

# After the halfway stop: one cycle
The lead asked for the two finds to act on each other, at one large scale, with causes for every wound. The cycle is in `r11_again_cycle.py`: a copyist digs a rut; where the rut is heavy, what lies near it wears through and the torn threads fray back; loose ends grow into the hole until they touch something; the next copyist starts again. The pages are in `r11_again_p2.py`. Estimated drawing times are all under 3 hours.

## q07 Worn through
Question: what does a copyist do on a dense ground when there is also a black drawing to follow?
Expected: he follows the drawing.
Image: `q07-worn-through` (`work/q07-nothing`).
Happened: he forgot the drawing at once and was carried off along the grain. The ruts became long faults that leave the paper. I took the drawing out. This also ended the likeness to handwriting. The second copyist did not copy what grew; he dug elsewhere.

## q08 The pelt torn
Question: what if the ground is itself grown, from one gesture, always to one side?
Expected: the same faults, bent.
Image: `q08-pelt-torn` (`work/q08-nothing`, the pelt alone).
Happened: the ground is a body with an outside, so its loose ends also curl out into the empty paper in large arcs. One worn place inside, many arcs outside. The arcs are perfect circles, a little too neat.

## q09 Sees only what grew
Question: what does a second copyist do who sees only the long new lines, not the ground or the first rut?
Expected: ruts all along the new cells.
Image: `q09-sees-only-what-grew` (`work/q09-nothing`).
Happened: he is caught on one line and makes a single red bar beside the black rut. With shorter lines allowed he made small bars that read as arrows, so he now sees only lines over 170 mm. This was my choice, not the process.

## q10 All from one line
Question: can a rut wear itself through, with no ground at all?
Expected: a broken line.
Image: `q10-all-from-one-line` (`work/q10-nothing`).
Happened: the broken threads bloom out of the breaks, and the blue copyist makes branches of them. The upper half stays empty. The first tries failed: the limit for wear was so low that nearly all the rut went; then no thread could get out of the crowd, so new ends now ignore what they touch for their first 45 mm.

## x10 Worn marks (rejected, in work only)
`work/q10-worn-marks`: a ground of marks makes the ruts look like writing. Not saved.

## q11 Drawn tight
Question: if the rut is a thread pulled tight, does a woven ground gather before it tears?
Image: `q11-drawn-tight` (`work/q11-nothing`).
Happened: it gathers, gently, and tears in small ladders. On a weave the rut can change direction at any crossing. The weakest of the pages.

## q12 Ten times
Question: what is left after ten rounds on one sheet?
Expected: almost nothing of the first ground.
Image: `q12-ten-times` (`work/q12-nothing`; 25 rounds: `work/q12-25-rounds`, numbers in the `.txt`).
Happened: 79% of the ground on the paper is left. The copyists mostly stay in the bed they made. I first thought the loss had stopped; over 25 rounds it had not. It stands still (72% in rounds 12 to 16), then a copyist gets out and a large piece goes at once (61%), and so on to 56%. One run, so a hint and not a rule.

## q13 Torn by its turns
Question: can the wounds come from the shape of a line, wide where it turns tightly and narrow where it runs straight?
Image: `q13-torn-by-its-turns` (`work/q13-nothing`).
Happened: long combed fringes along the line, a large opening at the turns. The copyist stayed in one corner and left the rest of the line thin.

# At the end
**Territory:** pages made by habit and loss: weight is where a hand could not leave, emptiness is where repair gave back less than was taken. The black drawing is not placed on the ground; it is worn into it.

**The image I understand least:** q10. I can say what each step does, but not why it holds together with half the paper empty.

**Hand choices, so nobody credits the process with them:** where the first copyist starts, the wear limits, the colours, the 170 mm rule in q09, and throwing away tries that looked like signs or writing.

**With another day:** follow the long stillness and sudden move in q12 over many runs. Let the arcs of q08 bend by what they pass, so they stop being circles. Let two copyists avoid each other's ruts.

**Wanted:** nothing to install.
