# r4-kimono: when do a shape and its fill disagree, and still belong together?

## Looking first
- Hokusai block drawings on disk (57265, 57272, 57283), at full size, with a gradient angle measure (`r4_kimono_look.py`).
  - **The brief's premise is only half true here.** Lying figure (57265): the woven cloth is drawn as eight small patches of crossed strokes on
    an otherwise empty robe. The strongest thread angle per patch is 152, 162, 137, 52, 172, 82, 72, 72 degrees: a patch is straight inside
    itself and the angle *jumps* from one part of the robe to the next. It never bends round a fold. The patches mostly stop short of the outline.
    Eight samples make the whole robe read as filled.
  - Hexagon cloth (57283): by eye upright to the page at all three places it shows, whatever the sleeve does (my angle measure was too contaminated
    by the brush outlines to confirm it). The red underdrawing has the body and no pattern: the shape came first, the cloth only with the black.
  - Warrior (57272): the nested-square crest is as heavy as the fold lines. At right a fold runs straight across it and the crest takes no notice;
    at left the sleeve opening cuts it. You tell crest from fold only by *who stops at whom*.
- Kasuri: a binder marks the picture on tape that follows the path of the weft, so a whole picture lives along one thread before there is any cloth
  ([Google Arts](https://artsandculture.google.com/asset/wAGBJm3Dt--hkw), [Tokamachi](https://kogeijapan.com/locale/en_US/tokamachigasuri/)).
- Machine embroidery: fill stitches pull the cloth in along themselves and push it out across, so a filled circle comes out oval and the outline sewn
  after it misses ([Wilcom](https://wilcom.com/resources/blog/push-and-pull-compensation), [Mr X Stitch](https://www.mrxstitch.com/pull-compensation/)).
- Darning: starts about a centimetre out in sound cloth, crosses, goes as far again ([Dillmont](https://gutenberg.org/files/20776/20776-h/20776-h.htm)).
- Lazy lines: diagonal joins inside one plain colour, there because the weaver would not reach across the rug
  ([Arizona State Museum](https://statemuseum.arizona.edu/online-exhibit/19-century-navajo-weaving-asm/navajo-weaving-methods), [Wikipedia](https://en.wikipedia.org/wiki/Lazy_line)).
- Boulle marquetry: two sheets sawn in one packet, the pieces exchanged. Heraldic hatching: DrawShield's own page says a rotated charge wrongly takes its
  hatching round with it ([DrawShield](https://www.drawshield.net/catalog/colours/hatchings/index.html)): direction there is a *name*, not a surface.

| Trade | What tells the fill to stop | Who decided |
|---|---|---|
| Hokusai's weave | nothing; it is a sample and gives up early | the reader, who carries it on |
| Hokusai's hexagons | the outline already there | the shape |
| Kasuri | a place along the thread, long before weaving | the thread's length and the loom's width |
| Embroidery | the plan; but the filling moves the ground under the plan | the fill |
| Darn | enough sound cloth to hold on to | the cloth *outside* the hole |
| Lazy line | the weaver's arm | the body at work |

## Expectations, written before running
- q01 (a cloth folded flat, printed on one side with patches, no outline drawn): I expect the folded shape to be readable from the cut patches.
- q02 (a picture dyed on one thread, woven on a loom whose width wavers): I expect the shapes to lean like italics.
- q03 (fills sewn on stretchy cloth, each followed by its outline): I expect every shape to come out as a waist, the outline standing off evenly at two sides.
- q03 second (pieces planned edge to edge, no outline sewn at all): gaps of one even width at the row ends, none along the rows.
- q04 (a darn over damage that is not drawn; each row goes on until it has crossed enough sound cloth): I expect a swollen copy of each hole.
- q05 (several weavers at one loom, each with their own reach and yarn; nobody plans a shape): I expect upright diamonds, one kind per weaver.

## What happened
**q01. Is a folded shape readable from its print alone?** `q01-folded-print-no-edge`, `q01-folded-print-back-showing`. No. First try: seven folds turned nearly
all the print face down; one patch was left on a large empty sheet. Second, with the back showing through as sparse rows: a bent limb appears, but not the
folded cloth's own outline. An edge shows only where a patch happens to lie across it, and shows best where the rows change heading. The print decides which
edges exist. Asked: what if the print knew nothing of the cloth at all?

**q02. One dyed thread on a wavering loom.** `q02-one-thread-loom-half-a-millimetre-narrow`: no italics. The thread runs right, then left, so each error goes
both ways: every shape **splits into two half-dense ghosts** that lean apart and fold over at the selvedges. A loom at most 0.55 mm narrow in 420 is enough.
Overlap reads as a second tone nobody asked for. `q02-same-thread-tapering-cloth`: past that it is noise, until near the bottom a dyed *straight bar* came back as
an **oval ring**, where the cloth is half the dyed width. `q02-straight-bars-waisted-cloth`: only that. Three straight bars; where the width sits near exactly a half,
they close into ovals and arches; between, noise. The drift per row falls to zero there and turns round, so a bar becomes a curve and its mirror. The outline of the
cloth draws the figures inside it, and shows itself only as turns at the edge where dye happens to fall.

**q03. Sewing moves the ground.** `q03-each-outline-sewn-after-its-fill`: rows do shrink from the outline at their ends, but the misfit is lopsided: the fill
**spills out over the outline at the end where sewing began**, because each later row pushed the first ones on. The misfit records the direction of work.
`q03-planned-to-touch-no-outline` and `-whole` (the same sewing; the first ran off its sheet by my mistake, kept): 11 of 13 pieces planned with no gap at all.
Seams do not open evenly. They come out as white channels, or black overlaps, or change from one to the other along their length, by row angle and by who was sewn first.
Two pieces were never filled and are now hard to tell from gaps. The simulated tension is far above real thread; pattern of misfit is the finding, not its size.

**q04. A darn without its holes.** `q04-darn-without-its-holes`. Not swollen copies: the two directions make different shapes of the same damage, so it comes out as
overlapping crosses. The hole lies somewhere in the doubly crossed part and cannot be recovered. Near holes fuse in one direction and stay apart in the other.
The worn cloth I put in had little visible effect. The least surprising of the five.

**q05. Four weavers, no plan.** `q05-four-weavers-no-plan`. No diamonds except the first heaps. Each row lies on what others left, so rows bend, crowd black against slopes,
and leave wedges and cliffs. The largest shape on the sheet is the weaver in white yarn, who is not drawn: an active maker who appears only as emptiness with an exact edge.
The fine zigzags are a side effect of stepping two warps at a turn, unplanned. The rows ran a little off the top; my end rule was too loose.
Who came first is a real fact here and still hard to read off the page.

# After the lead's answer: the row itself, bigger and interrupted, and a trade that is not cloth
## Looked at
- Scythe: an arc right to left, a swath about 1.5 m wide thrown in a windrow at the left; teams go staggered, clockwise round the meadow, and end in the middle;
  whetting is frequent and in the field ([Wikipedia](https://en.wikipedia.org/wiki/Swathe), [One Scythe Revolution](https://onescytherevolution.com/mowing.html),
  [Penn State](https://extension.psu.edu/mowing-with-a-scythe)). I found no figure for advance per stroke or for whetting intervals; the ones I use are guesses.
- Unravelled yarn keeps the shape of the stitches it was in, which is why knitters steam it ([Andrea Rangel](https://andrea-rangel.squarespace.com/tutorial-blog/using-frogged-yarn), [Jimmy Beans](https://jimmybeanswool.com/blogs/tutorials/getting-the-kinks-out-tutorial)).
- Archaeology: a cut is known only from its different fill ([Harris matrix](https://en.wikipedia.org/wiki/Harris_matrix)). Boats: planked from keel up and rail down; the last plank
  has the shape of whatever is left ([lobster boat](https://www.fishermensvoice.com/archives/201505BuildingAWoodenLobsterBoat.html)).
## Expectations, written before running
- q06 (four mowers; the stroke is drawn only where it really cut grass; blades dull and are whetted; they are called off): I expect tidy rings with bands of density.
- q07 (one yarn: woven, partly unpicked, rewoven, partly unpicked, woven a third time, never steamed): I expect the third cloth to be plain rough noise.
- q08 (a big loom; weavers come and go, run out in mid row, then unpick whatever lies uncovered, anyone's, and use that yarn with its bends; colour goes with the
  yarn, not the weaver; every row lies on the row below, so a bend lifts what comes after): I expect q05 with rougher rows and a few bites taken out.
- q09 (three kinds of line; each stops at one kind and cuts through the other, in a circle, so there is no top): I expect a fair three-way patchwork.
- q10 (one rule for every line: start somewhere free, keep the distance you find to your nearest neighbour, never bend tighter than a wire, stop at whatever is there):
  I expect to see at once which lines were first.
- q06 second (rakers in the mown field; lines are dragged, bunch up, and tear when stretched): I expect neat dark windrows.
- q11 (one unbroken line rules a sheet; blunt things are pushed through it; it never tears; nothing is added): I expect clean channels with even banks.
- q12 (rule, clear, rule what was cleared, clear again): I expect to be able to read the order from who stops at whom.
- q11 second (the same push, but the line has thickness and may not lie on itself; it breaks when stretched): I expect banks as thick as the ground they came from.
- q12 second (the cycle again with thickness): I expect the order to become readable, because old banks are thicker.
- q13 (five generations: nearly all of the page is swept off, the next rows are laid on what is left): I expect only rings by the end, the first straight rows forgotten.

## What happened, second half
**q06. Mowing: does work order survive outside cloth?** `q06-meadow-called-off`. Yes, but not as tidy rings. Each mower steers by the last one's edge, so a small swerve is passed on and
grows; swaths swell, loop and pinch off slivers. A stroke is an arc that exists only where grass still stood, so later arcs are clipped by earlier ones and the page reads as thick ropes
lying over each other, though nothing overlaps. The spacing of the row has a cause: the blade dulls and is whetted. The middle was never mown and is the emptiness.
`q06-raked-and-left-for-the-night`: rakes drag the strokes. **Fill, dragged far enough, becomes outline.** The black rims are the hay that used to fill the white they stand round. The best answer
I found to the question. (Stroke advance, dulling and the rake are guessed values, not measured ones.)

**q07. Can the row carry its own past?** `q07-one-yarn-third-use`. Yes. Not noise: every bump in the second cloth is an old selvedge turn, and the bumps line up into wandering
ghost edges of the first cloth inside the second. The third holds two sets. Where the bent yarn is used up the rows go dead straight. Some long turns overshoot at steps in the shape: my curve for the turn, not the idea.

**q08. The loom, interrupted.** `q08-unpicked-and-used-again`: with no new yarn everybody lives off unpicked rows and the cloth **stops growing**; most of the sheet stays empty for a reason.
`q08-new-yarn-now-and-then`: 17 new balls, 50 times out of yarn, 601 rows unpicked. A bend lifts every row laid on it, so one kink becomes a long vertical fold in the fill.
Cliffs go black by crowding; bites of white are unpicked work or white yarn, and the two cannot be told apart. A few heaps run above the planned top.

**q09. Who stops at whom, in a circle.** `q09-stops-in-a-circle`. 1725 cuts. No hierarchy, and it shows as restlessness: any flank line of one patch is the edge of the next. The three kinds are hard to tell apart.
It goes evenly to every edge, a weak page but a clear test: stopping alone, without a push or a load, makes edges and no shapes.

**q10. Is an outline just an early line?** `q10-first-and-last-by-one-rule`. I expected the first lines to stand out. They do not: once later lines keep their distance, the first are buried. It also looks like
wood grain, which everybody has seen. A failure worth knowing: date alone does not make an outline.

**q11. The push, alone.** `q11-one-line-pushed-aside`: one unbroken line, nothing added. The banks collapse into what looks like **one clean drawn contour with hatching inside**: exactly the outline-first
drawing the brief warns against, made entirely the other way round. The proof is lost because the pushed lines lie on top of each other. `q11-the-edge-must-hold-what-it-swept`: with thickness the edge
tells: whole strands side by side where rows lay along the push, torn crumbs where they lay across it. The outline's texture is the angle between fill and push.

**q12. Fill, edge, fill.** `q12-fill-becomes-edge-becomes-fill` (no thickness; flat, and some lines were pushed off the sheet) and `q12-new-rows-lie-on-old-edges`. In the second, new rows lie on a bank of old rows and
take its shape; then they are pushed in turn. I expected to read the order; I can do it only locally. In places the fill is older than its edge, in places younger, often both on one shape. The page
where nobody can say which came first. Pieces that left the sheet are not drawn.

**q13. Leftovers as ancestors.** `q13-five-times-swept-and-laid-on-the-rest`. An odd thing in q12: one torn crumb becomes the centre of a whole field of rings. So: sweep nearly everything, lay on the rest, five times.
I expected only rings. Instead a scrap that, by its tilt, is still the first straight ground sits in the middle, and everything near it bends round it. Most of the sheet is empty, with dotted arcs where a sweep passed.

## Three things nobody here knew
1. Outline and fill can be one material at two moments: push fill aside and it is the outline of the place it left. Its texture tells how the fill lay. Without thickness the evidence disappears and it passes for a drawn contour.
2. A picture that lives along one thread splits in two if the loom is half a millimetre out, and makes closed curves nobody drew where the width passes an exact half.
3. A row can carry its past as bends, and one bend becomes a fold in everything laid after it. With no new yarn, such a cloth stops growing.

**The image I understand least:** `q02-straight-bars-waisted-cloth`. I can explain the ovals, but not why the noise between them looks so much like a surface.
**With another day:** rake the long loom page, with thickness, so that rows with a past become edges; find a real raked field or paste paper to measure how thick a bank really is; give the mowers unequal grass.
**Wanted:** high scans of ukiyo-e colour prints with patterned robes (Met Open Access, CC0, about 20 files, roughly 100 MB): the corpus has only block drawings, so the flat colour-block pattern in the brief is still unchecked.
Close photographs of old kasuri (Met or Cleveland open access, about 10 files). The search summaries were read, not the full pages, for most links above.
