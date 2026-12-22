# fitting, round 4: what makes a crowded page feel inevitable?

Kept as I went. Expectations are written before the run.

## Materials
`r4_fitting_things.py` makes a drawer of 80 loose things: 36 flat blanks (uncut plates, unsewn cloth), 16 plates and 28 sewn
cloths seen once and flattened to silhouette plus inner drawing. `r4_fitting_lib.py`: rigid flat bodies that report the load at each contact.

## What the trades say (read before drawing)
- **Dry stone wall** ([Conservation Handbooks](https://conservationhandbooks.com/dry-stone-walling-introduction/rebuilding-a-free-standing-wall/building/)):
  one on two and two on one; long axis *into* the wall, not along it ("tracing"); never a stone that acts as a down-thrusting wedge; one wedge the right
  size, never several thin; "one stone for one space"; keep the middle full ("keep your heart up"); awkward stones go in the centre where nobody sees. Rules may each be broken once; what
  is dangerous is two broken in the same place.
- **Type in a forme** ([a letterpress shop's notes](https://www.qsl.net/w/wd4nka/www/Homesite/TEXTS/typeset.html), [Briar Press](https://www.briarpress.org/34267)): furniture must *not* butt
  against furniture, or it takes the pressure and the type inside stays loose; pieces get longer towards the frame; least pressure that holds; proof is to lift one side and push. Tightening one line loosens another.
- **Clicking** (cutting shoes from hide; [Golding](https://chestofbooks.com/business/clothing/footwear/The-Manufacture-Of-Boots-And-Shoes/Stretchiness-And-Tightness.html), [Rushden lecture notes](https://rushdenheartsandsoles.co.uk/shoetrade/shoemakingclicking.html)):
  lines of tightness run out from the backbone; everything is cut "tight to toe"; straight to straight, curve to similar curve; worst leather where the shoe does not show; the two of a pair must stretch as mirror images.
- **Stowage** ([US Army TM 10-381, 1941](https://www.govinfo.gov/content/pkg/GOVPUB-W-bcdb2bd140a33e20e0ec3f626992f17f/html/GOVPUB-W-bcdb2bd140a33e20e0ec3f626992f17f.htm)): what is not wanted on the voyage goes in first; barrels
  lie in the "cantlines" of those below; weights are winged out, never all in one place; goods "of inferior value" are chosen to fill broken stowage.
- **Sheet cutting** ([The Fabricator](https://www.thefabricator.com/article/cuttingweldprep/smart-nesting-for-laser-plasma-oxyfuel-and-waterjet-cutting)): never cut next to where you just cut (heat); small slugs tip up and hit the head, so they are destroyed; two parts may share one cut line.

## q01 the lift test (forme)
**Question.** Unrelated things are locked up in a frame by tightening two sides only, then the frame is lifted. Which stay?
**Expected.** About one in seven falls, the small ones; the holes are scattered evenly.
**First run; its numbers are withdrawn, see "Correction" below.**
**Images.** `q01-lift-test-pie`, `q01-only-the-load`.
**Happened.** Wrong on both counts. Load per thing varies by four powers of ten, and size does not decide it. And there is no "one in seven": ask a little grip and 38 of 42 stay (1 or 2
more fall, then it stops); ask twice that and *two* stay. Between need 3 and need 6 the page goes from 95% held to 2% held, because what falls takes its neighbours' pressure with it (6, 7, 2, 9, 16 in
successive rounds: it nearly stopped at the third). One lock-up only, and a rigid frame; I have not shown that every crowd has this cliff. The two that stay are not the best wedged, they are two that hold
each other and one wall. The tall sheet is that: the lock-up at the top as it is after the lift, the pie under it in the order it let go. With only the load drawn, the shapes vanish but one still counts them.
**Made me ask.** Crowding has a memory (order of release). Can a fill carry the memory of a crowd that is no longer on the page?

## q02 the hide (clicking)
**Question.** The fill comes first: a hide has its lines of tightness before anything is cut. Every shape is cut twice, mirrored, either side of the backbone, toe along the lines. Then the pieces are taken off and stood
up toe down. Each line exists once, in the hide or in a piece. Do the pieces still look as if they come from one place?
**Expected.** On the hide the lines agree and the pieces are hard to see; off the hide the fills disagree and look like arbitrary hatching.
**Image.** `q02-hide-and-pairs`.
**Happened.** The other way round. Off the hide the fills agree with each other almost perfectly: cutting "tight to toe" means that each shape chose its own fill before it had one, so stood up they all run
the same way. It is the *hide* that is strange. The missing shapes have no outline there, only lines that stop, and they are still readable, more so near the backbone where the lines are steep. Where a piece was cut across the backbone its fill
has a kink nobody designed: the only place the two halves of a pair differ. The rows of pairs are dull, a specimen chart, and the hide drifted towards a mask, which I don't want.
**Made me ask.** The trade looks at the pieces; I looked at what was left. What *is* the leftover, as a shape? Can it be fitted in its turn?

## q03 cabbage (what tailors call the offcuts they keep)
**Question.** Take the gaps of the locked page q01 as things, with the weave they were cut from, and push them together by the same two-sided pressure. How well does leftover fit leftover?
**Expected.** Badly: gaps between rounded things are three-pointed and hook into each other. Fill under half (the first page filled 72%).
**The 68/62/53% here are withdrawn, see "Correction" below.**
**Images.** `q03-offcuts-bare`, `q03-offcuts-weave`.
**Happened.** Leftover fits leftover nearly as well as the things did: 68% against 72%. The gaps of *that* fit 62%, and theirs 53% (by then the pieces are a few mm and my grid is coarse, so don't trust the last). The reason is plain
afterwards: every edge of a gap was the edge of a thing, so the two families are the same kind of shape. In the bare drawing nobody can say which side of a line is a piece. The rounding of cloth and the straightness of plates survive, inside out. The weave gives it away at
once: there the drawing becomes patchwork, clearer and less interesting.
**Made me ask.** Fitting is not a property of the shapes. So is it a property of the *order*?

## q04 heat (sheet cutting)
**Question.** Cutters never cut next to where they just cut, because the sheet swells and the next cut lands wrong. Break the rule: a careless cutter fills and then outlines each thing, always taking the nearest next. The sheet swells by its own
heat (diffusing, cooling, elastic; swelling much exaggerated) and is drawn as it lies when cold. Does the outline still fit its own fill?
**Expected.** Every outline a bit too big for its fill, evenly; the last ones worst.
**Image.** `q04-careless-cutter`.
**Happened.** Not even, and not worst at the end. In every thing the fill climbs out over the top of the outline and falls short of it at the bottom: the first rows were cut in a cool sheet, the outline in a warm one. So the misfit points, and you can read which way the
cutter worked. It looks like a bad printing register but every shape is off in its own direction and by its own amount (big ones more: they made more heat). The holes are off too. The careless route left the page's composition: a hook round an empty middle.
**Made me ask.** The order of making leaves a direction. What does an order of *use* leave, in a drawer where nobody arranges anything?

## q05 the drawer (order of use)
**Question.** 27 things in a drawer. One is taken out, used, and shoved back near the hand at the front; the others give way. A few are used all the time, most hardly ever, some never. After 420 uses, where is everything, and who has travelled?
**Expected.** Used things in front, unused things packed at the back in the order they were last touched; the never-used barely moved.
**Images.** `q05-drawer`, `q05-floor-of-the-drawer` (both from a faulty run, see below), `q05-drawer-corrected`, `q05-floor-corrected`.
**Happened (corrected run).** The never-used (8 of 27) do hold the far edge and hardly move: 0 to 180 mm in 420 uses, against 0.7 to 2.6 *metres* of being shoved for the others. But nothing is packed at the back. It stays
loose there, single things with air round them, and the crowd is at the hand. Left alone, a drawer does not sort itself into order, it makes a dense place and a thin place. The thing used most (180 times) is not the most shoved: it is usually in the hand when the shoving happens.
The floor of the drawer, with everything lifted out, is a bush of scratches leaning away from the hand.

## Correction: my first solver was wrong
The first floor drawing had dark rings: things turning on the spot. I took it for a discovery, then checked: pairs that had got inside each other were spinning for ever (up to 827 radians in one use), also when nobody touched the drawer. The same fault was
under q01: the two survivors "holding each other" were stuck 14 mm2 into each other, and the locked page drifted 34 mm with nothing taken out. I wrote a second solver (`Soft`: goes downhill on one energy, so rest stays rest) and ran again with a do-nothing control.
- **q01 stands, and is stronger.** Four other pages, control under 0.01 mm of movement. All four hold 76 to 97% of their area up to some pull and hold 0 to 2% at the next one I tried. On page 5 the two are 0.3% of pull apart: at 0.3273 25 things stay, at 0.3281 none.
  The step was coarse for the other three. The frame is perfectly rigid, which a real chase is not; that probably sharpens the cliff.
- **q03 falls.** Same procedure for both, four pages: things fill 71 to 74%, their gaps 47 to 59%. My first expectation was right. The 68% came from letting the gaps slide together from where they already lay, next to their old neighbours, with the faulty solver.
  "Fitting is not a property of the shapes" was therefore wrong. What remains of q03 is only something seen: in the bare drawing I cannot tell piece from gap.
- **q04** does not use the solver for its physics, only the q01 page as a layout. It stands.
- `q01-lift-test-pie`, `q01-only-the-load`, `q03-*`, `q05-drawer` and `q05-floor-of-the-drawer` stay as images; don't read them as evidence.
**New image.** `q01-least-that-holds`: page 5 at the last pull before everything drops. The empty places are where things bore nothing and left; everything drawn is needed by the rest.

## Halfway
Most surprising: a crowd does not thin out, it holds or it is gone, and the page just before that has the best emptiness I have seen here, none of it placed.
Pulls me towards: pages brought to their limit by a trade's own test, and stopped there.

---
# Second half (after the lead's answer: other tests, bigger differences of size, fill with a cause, who owns the blank)
Read for this half: [Owen Rye, stacking woodfired kilns](https://owenrye.com/written-by-owen-rye/stacking-woodfired-kilns-2000) (tight slows the flame, open lets air in; loose in front, tight behind; flame takes the easiest route, so close the top and leave the bottom open);
[GDV on cargo shift](https://tis-gdv.de/?p=81826) (ferry surveyors assume that all cargo ends on one side, packed with no void); [friction and angle](https://en.wikipedia.org/wiki/Angle_of_repose) (steel slides at a small list, timber holds much longer).

## q06 what each one carries (photoelastic test)
**Question.** Engineers cut a part out of clear plastic, load it and count the fringes. Take `q01-least-that-holds`, load it as it is loaded, and let the fringes be the only thing inside each shape. Does the fill still describe the shape?
**Expected.** Straight bands from contact to contact, like struts; big shapes darkest.
**Image.** `q06-what-each-one-carries`.
**Happened.** No struts. The fringes knot at the touching points and go slack across the middle, and near a touch the knot continues in the neighbour, so the fill belongs to the joint between two shapes more than to either. Load and size have nothing to do with each other (correlation 0.04 over 25 things): a big plate at the right is
nearly blank, small ones are full. Reading it I look at who leans on whom and forget what the things were. (Approximation: point loads on an endless edge, summed; free edges are not corrected for.)
**Made me ask.** Size and burden are unrelated among equals. What if one thing is half the sheet and the rest are crumbs?

## q07 pulling stones (dry wall)
**Question.** One sewn cloth as wide as half the sheet lies on a bed of crumbs. Take the crumbs away one by one, always the one that bears least, and let everything settle each time. Stop just before the big thing comes down. How few hold it, and where are they?
**Expected.** Three stacks, under its lowest points. Perhaps one crumb in ten is left.
**Image.** `q07-shored-by-crumbs`.
**Happened.** Seen from the side it was a heap under a thing (not saved), and "bears least" kept useless corner stacks for their own weight. So I turned it to the view from above and borrowed the docker's version: a heavy piece is braced to the ship's sides with small timber. One cloth, 330 crumbs, tightened, then the idlest crumb
taken out again and again. There is **no cliff**. On both pages the pressure on the big thing leaks away crumb by crumb (330 crumbs 100%, about 170 crumbs 21%, 122 crumbs 5% on the page drawn). Equals hold or fall together; a big thing among crumbs is let down slowly. And it is not held by three stacks: at the end by
a bank on one side and one string of eight or nine crumbs at the opposite tip. (Left alone the big thing still creeps about 1 mm, against 8 to 9 mm during the test, so the leak is not all from the taking away. Two pages. An earlier run had a crumb caught in a hole of the cloth that faked the load; thrown out.)
**Made me ask.** Here everything grips alike. What if some things hold and others slip?

## q08 list (stowage)
**Question.** A loose deck of things, seen from above, is tilted to the right. Plates slip early, blanks later, cloth last. Each leaves scrape marks from where its edge was. Stop at the last tilt before the cloths go too. Surveyors assume it all ends packed on one side: does it?
**Expected.** Plates heaped against the right side, cloths standing alone in the middle where they were.
**Image.** `q08-list`.
**Happened.** Half right. Plates go first, but the cloths do not stay: 7 of the 9 cloths went more than 20 mm at a tilt every one of them would have held by itself. They are taken along by things that slip, and that is what starts most of the movement. And the surveyor's rule fails here: it does not end packed on one side, a few things stay far out at the high side,
arches form and shelter gaps. The scrapes do the drawing: they begin along the outline each thing left, so the empty half of the deck is full of edges that are no longer there, and they bend where something was pushed round something else. The deck was still creeping when I stopped it (two pages run, one drawn; the other says the same).

## q09 the draught (kiln)
**Question.** Potters say the flame takes the easiest way and that a tight setting leaves cold places. Let a flame through the gaps of a crowd, draw only the flame: do the things appear?
**Expected.** Yes, all of them, as white silhouettes in an even stream.
**Images.** `q09-draught`, `q09-what-stays-raw`.
**Happened.** The things do not appear. The flame takes a few roads: half of the open space carries 2.4% of it, and 32 of the 60 things are touched by none of the 150 lines. What looks like large calm shapes on the sheet are whole crowds the fire never entered; their edge belongs to nobody, it is where the road happened to pass.
And the roads themselves are white: where the lines come closer than the pen can part them I stop drawing, so the hottest place and the coldest place are both blank and only the shoulders are drawn. In the second image the raw pieces are put back.
(Model: slow flow, each gap lets through as the square of its width for the same pull; a real flame rises and pulls air, this one does not.)
**Made me ask.** Three kinds of blank on one sheet: too much, none, and simply inside. The lead says a blank is air when several own its edge. Is that why `q01-least-that-holds` works?

## q10 who owns the blank
**Question.** Stand in the middle of each empty place and look round: how many different things make its edge, and what of the page can be seen from there?
**Expected.** The least page has more owners per blank than the full page it came from; the edge of a blank is most of the drawing anyway.
**Image.** `q10-only-what-the-empty-sees`.
**Happened.** First half right: owners per blank, weighted by size, go from 3.3 on the full page to 4.1 on the least page. Second half wrong: from the middles of the 13 blanks only 27% of the outline can be seen, so most of the line on that page is spent facing a neighbour. But the count does not explain why the page is good:
`q05-drawer-corrected` scores higher (4.9). What does differ is that the great blank of the least page is 59% open to the bare paper: it is owned by four things and by nobody. (The paper's edge counts as one owner here. A blank inside one shape would score 1. Three pages, so a hint only.)
What is left when only the seen edges are drawn no longer reads as things at all: a line changes hands from one thing to the next without a sign.
**Made me ask.** Those pages were still. The lead's other test: take one stone out of the bottom.

## q11 one stone from the bottom (dry stone)
**Question.** A wall of unrelated things stands under its own weight. Pull one from the lowest course. What comes down?
**Expected.** A triangle above the hole; the wall either side stands.
**Image.** `q11-what-noticed`.
**Happened.** No triangle. 32 of 85 things moved (more than 3 mm, and more than twice what they do with nothing pulled); the loosening climbs in a leaning stem and then runs out sideways along the top, reaching things 300 mm from the hole, while many close to it never notice. Only four moved more than 20 mm: most of the wall just gives a little and holds again.
Drawn: only those that noticed, each with where it had been. The rest of the wall is the blank. (One wall. A second one was still settling when I pulled, so it says nothing. The first try was falling before I touched it; thrown out.)
**Made me ask.** The trails here are a fill nobody chose. Can the fill be there first and get pushed?

## q12 the ruled deck (fill with a cause)
**Question.** Rule the bare deck with even rows, then tilt it. Whatever slides drags the rows under it half as far as it goes itself. Draw only the rows. Can one tell what passed?
**Expected.** Smooth combed waves to the right, the things recognisable at the ends of their tracks.

**Image.** `q12-ruled-deck`.
**Happened.** Not smooth waves. The first run was undrawable: 860 m of line, solid black where the rows had been drawn out into sheets. Thread has its own answer, it snaps, so a row stretched more than three times is gone (my number; 77 m of line left). Then the tracks become bare lanes, each lane ends in a short dark lip where the rows were packed,
and only one thing is recognisable: a blank that hardly moved, left as a thin white outline cut in the rows. What moved least is drawn best; what moved most is only a lane. (The deck is the other of the two in q08, stopped a little earlier.)
**Made me ask.** What if only one thing moves, and it is huge?

## q13 what cracks first (glass)
**Question.** Glass breaks across the line between two presses. Tighten a page until things begin to split and draw only the cracks. Where do they come?
**Expected.** The largest things crack first, and the cracks join up into long lines through the page.
**Image.** `q13-only-the-cracks`.
**Happened.** Mostly as expected. Bigger things tend to go first (0.55 over 37 things; 5 of the 42 have no two presses facing each other and cannot split this way), and the cracks do join: 44% of their ends meet another thing's crack within 4 mm, so four or five long broken lines run through the page, one from the top edge most of the way down.
The surprise is the other side: with 25 of the 42 cracked and reduced to one line each, the 17 that held stand together in clumps, sheltered beside the long lines. (The rule is a disc between two presses, applied to shapes that are no discs. The strength is set so that seven in ten of those that can split do. A first version drew each crack as a leaf-shaped
bundle; that was decoration, thrown out.)

## q14 the plough
**Question.** One cloth as wide as half the sheet is dragged slowly across a floor ruled with rows and scattered with crumbs. Draw the floor and the crumbs, never the cloth. Is it there?
**Expected.** A clean empty lane behind, the crumbs heaped along its front edge, its back edge invisible.
**Image.** `q14-the-plough`.
**Happened.** Wrong on the lane: it is not empty. The rows behind the cloth are still there, leaning after it in long even folds; they snap only along the two sides, where dragged floor meets floor that stayed. So the path is drawn by two torn white edges, not by a clean strip. And the cloth is hardly there: crumbs hold 29% of its edge (19 crumbs), the front and one flank;
its back is nowhere, though a quarter of all the line on the sheet lies inside it. What one sees is a push without a pusher. (Half-drag and snapping at three times are my numbers. Left alone the crumbs move 0.1 mm.)

## Three things I now know
1. A crowd of equals pressed together holds almost whole or falls almost whole, with next to nothing in between; a big thing held by crumbs has no such edge and is let down a little at a time (four pages, two pages).
2. When a crowd is disturbed the trouble travels in branches, not in areas. Pull a stone and a stem climbs and runs sideways; let a flame in and half the open space gets 2.4% of it; squeeze and the cracks join into a few long lines. Drawing only what was reached makes a large unbalanced page with a reason for its empty parts.
3. A fill put down before the event tells more than one put into the shapes after it. Rows that are dragged keep the outline of what hardly moved and lose what moved far, and they tear at the sides of a path rather than behind the thing that made it.

## The image I understand least
`q11-what-noticed`. I can say why each thing moved and not why the whole looks like one gesture with a stem and two arms.

## With another day
One floor, ruled once, and several of these tests on it one after another without wiping: list it, pull a stone, let the flame through. And q11 on five walls, to know if the leaning stem is a rule or this wall's habit.

## Wanted
Nothing needed downloading. Would help: photographs of photoelastic grain experiments with the load written down, and plans of real shifted cargo (accident reports), source and size not looked up.

## Weak points
Few pages per claim, one to four each, given with each result. Tilt, wall and plough are slow pushing with friction and no speed: nothing here falls, bounces or has momentum. The first solver was faulty; what it made is labelled above.
