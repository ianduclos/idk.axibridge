# r4 large: what holds a very big sheet together?

Eyes, for reference: peak contrast sensitivity is about 3 cycles per degree. At 5 m that is a wave about 29 mm long, at 30 cm about 1.7 mm. A 0.4 mm line at 5 m
is a quarter of an arc minute: not seen as a line, only as grey. So from five metres you see ink per 30 mm, from thirty centimetres you see direction and spacing.
These are two separate drawings on one paper unless something ties them. `r4_large_look.py far` makes both views.

## q01 the drum
**Looked at.** Contact sheets of the scans on disk (Cohen, Oehlen, Marden, Hokusai, bubble chamber), then the Iceland drum seismograms
(`earth/iceland-analog-seismograms`; [what a drum recorder is](https://earthquake.usgs.gov/monitoring/seismograms/about.php)). Shrunk, those pages have huge diagonal bands, waves
and pale columns. Close up there are only ticks on parallel lines. Nobody drew the diagonals: something repeats at nearly, not exactly, one turn of the drum.
The page-size form is the wrap, and no single line knows about it. When the needle swings further than the row gap, rows bridge into masses.
**Question.** If a dancer's hand (motion capture, relative to the hip) holds the pen while a one-metre drum turns under it, does the page get a large form too?
**Expect.** No diagonals, dance is not periodic enough. Blots where the hand is busy, evenly spread, a grey all-over page.
**Images.** `q01-drum-staccato` (fast turn), `q01-drum-eight-sessions` (slow turn, eight sessions one after another, 107 m of line).
**What happened.** No diagonals, as expected (no autocorrelation peak above .12 anywhere), but not an even grey either. The page gets *strata*. What makes them is not movement but
holding still: a held pose is a straight line, and a hand held high for ten seconds moves whole rows up, so rows collect at some heights and leave gaps at others. In the first image a single
row at the top falls 60 mm onto the next: he lowered his arm once. The straight lines of stillness are what the tangle hangs on.
As drawings both are slack. The slow one is an all-over tangle, which is the thing to avoid; the seismogram is better because its line is mostly *nothing* with small events.
**Made me ask.** The large form came from something with a budget (a turn, a length of paper), not from something with a shape. What if the unit of a big sheet is a budget?

## q02 a day's work
**Looked at.** Fresco giornate: the patch that can be painted before the plaster dries ([Arena Chapel, about 625 of them](https://en.wikipedia.org/wiki/Scrovegni_Chapel); in
[one Catalan cycle](https://diposit.ub.edu/dspace/bitstream/2445/110967/1/624842.pdf) two to seven irregular ones per scene). A day of sky is huge, a day of heads is small. So all patches hold *equal work*.
**Question.** If every patch has exactly the same length of pen line, leans on the edge of the day before, and simply stops when the line is used up, what shapes come, and does equal work look balanced?
No outline is drawn: the shape is where the day ended.
**Expect.** Patches like quilt pieces. The tight ones win completely and the wide ones look like empty paper with some lines.
**Images.** `q02-equal-days` (first run; a bug kept the finest days out), `q02-season-over` (finer wall, 19 planned days of 6 m).
**What happened.** Not quilt pieces. Because a day leans on the *whole* edge it can reach, later days wrap round earlier ones, so shapes inherit each other's corners and fill and outline are the same event.
The wide days did not look empty, they became the largest figures on the sheet. The strongest shape in the first one is the bare middle, which four days made by each stopping for its own reason.
From 5 m it is a different drawing: flat cut-paper pieces in 6 or 7 greys, all the row structure gone, the tight little days as black accents. Size and greyness are locked together (half the size = four times as dark),
so *every patch weighs the same*, and that may be why a bare 40 % at the bottom left is not a hole.
In the second, seven of nineteen days found no room: tight days fell into crumbs between others and ended after 1.5 m or nothing. The black accents are where a day was wasted.
Fault: contour-offset rows are a known look, and arcs are clean because the edge follower rounds every corner.
**Made me ask.** Both q01 and q02 hold because of something not visible as a thing (a turn, a day). What about a physical handling of the paper itself?
## q03 folded to fit the table
**Looked at.** Hantaï's *pliage*: canvas folded, painted blind, then opened ([Pompidou](https://www.centrepompidou.fr/en/ressources/oeuvre/c9jX58e), [Lyon](https://mba-lyon.fr/en/node/1933)); and the plain fact that a sheet wider than an arm gets folded on a table.
**Question.** If a one-metre sheet is folded to hand size, drawn on, half opened, drawn on again, does the opened page keep any memory of having been one packet?
**Expect.** Shards with straight cut edges, spread fairly evenly, related by mirror symmetry.
**Images.** `q03-folded-to-fit` (ordinary folds, drawn in four stages), `q03-pleats-opened` (pleats that keep the front up; the sideways ones missed the paper by mistake), `q03-one-hand-opened` (eight pleats and darts, both ways).
**What happened.** Ordinary folding: 44 of 55 m of line landed on the back of the paper or never on the front at all. The page is a corner, another corner and nothing. Not spread evenly.
Pleats: the opposite. One hand-sized drawing (300 mm, 4 m of line) opens to a one-metre composition, and nothing has been enlarged: line, gesture and curve stay as they were, only the *distances* are new.
The pieces end on straight invisible lines, no edge is drawn, and the eye still joins them over 400 mm of bare paper. The void is not between things, it is *inside* one thing. That is why it holds, I think.
The darts turn pieces by a few degrees, so ends nearly line up and do not. Nearly is better than exactly.
**Made me ask.** Parts that nearly line up: how far can they disagree before one thing becomes several?

## q04 surveys that disagree
**Looked at.** How map sheets are joined when they do not meet: node snapping, rubber sheeting, and *adding connector segments* ([USGS 89-519](https://pubs.usgs.gov/of/1989/0519/report.pdf)); US land survey correction lines, where the error is
measured on purpose into one side ([BLM study guide](https://www.ntc.blm.gov/krc/uploads/940/BLM_Module2_Studyguide.pdf)); Ogilby's road strips, every strip with its own north ([Britannia](https://en.wikipedia.org/wiki/Britannia_(atlas))).
**Question.** One large thing is surveyed by ten parties. On the left they agree, to the right they agree less and less. The compiler never corrects anyone, he only joins every line to its other half with a straight connector. Where does it stop being one thing?
**Expect.** Left whole, right rubble, a clear breaking point about two thirds over. Connectors like scratches.
**Image.** `q04-ten-surveys` (59 connectors, longest 143 mm; the thing is a cut-plate object from `solids_gen`, enlarged to a metre, taken apart).
**What happened.** No rubble and no breaking point. The honest connectors, meant as repairs, become the strongest shapes: at small error they are little steps running across the plates, like a fault in rock; at large error they are
long flat blades and folded ribbons, because parallel lines are cut together and sent astray together. One object turns into another object from left to right and nothing on the page says where.
It is the *joining* that keeps it one thing, not agreement. The error looks more deliberate than the parts that are right.
Weakness: it is an enlargement, curves are slightly angular at this size.
**Made me ask.** Joining lines as the thing that holds. Where are joining lines the actual work?

## q05 the loft floor
**Looked at.** Ship lofting: hull lines laid off at full size on a floor, with side view, plan and cross-sections all from one base line, and one large space for them ([FAO manual](https://www.fao.org/4/V9468E/v9468e05.htm), [lofting](https://en.wikipedia.org/wiki/Lofting)).
A nineteenth-century text also shortens the length only ("contracted method") to see unfairness in long curves.
**Question.** If three views of one odd body, at full size, are laid over each other on one base line, with the lines that carry a measure from view to view left standing, does the sheet read as one body, three, or none?
**Expect.** A muddle in the middle where they overlap; the carried measures will be weak background scaffolding.
**Image.** `q05-loft-floor` (1200 x 800, 13 sections in two long views, 8 cross-sections, thin carried measures).
**What happened.** Wrong both ways. No muddle: it reads at once as *one* large body, a vehicle or a shoe, that is none of the three views. The shared base line and shared length fuse them. The carried measures are not scaffolding, they look like windows and doors in it.
But it is what the brief warns of: one object in the middle of the sheet, and from 5 m only its outline. Three true views make one false thing, which is interesting; the page is not.

## Halfway: what the five say together
- What held a big sheet was never a shape on it but something done to all of it: a turn of the drum, a day's length of line, a fold, a join. Handling, not composing.
- The best emptiness (q03) is inside one thing that has been pulled apart. The next best (q02) is where the work stopped. Neither was placed.
- Near and far are the same drawing in q03 to q05 and two different drawings in q02 (rows near, flat grey cut paper far).
- Repairs, stops and hidden strips draw stronger shapes than the parts that went right.
- Open: these sheets each have *one* rule. The risk in the brief, a sheet no single rule explains, has not been taken yet.

# After the halfway stop
Lead: q03 and q04 hold best. Now: several handlings that answer each other; darkness that comes out of handling; smooth at size; off the middle.

## q06 pleat, draw, open, mend, pleat elsewhere, draw
**Question.** A mender finds the opened sheet of q03 and joins every cut line to the nearest cut line that faces it, not knowing which was its partner. Then someone else pleats the mended sheet elsewhere and draws on *that*,
stopping at every line already there and going on after the next one. Does the third hand's work fit what it was drawn on, once opened?
**Expect.** The mends will fill the void and kill it. The third drawing will be confetti.
**Image.** `q06-mended`.
**What happened.** Wrong on the first count. The mends do not kill the void, they give it a body: because the mender carries each line on in its own direction, 20 joins become long slack tendons, up to 450 mm, that no hand would
have drawn at that size, and the machine parts become their joints. Several joins are to the wrong partner and those are the best (the big crossing at the left). The third hand is nearly confetti, as expected: small nervous bits, but it sits believably behind the tendons.
A 4 m drawing now carries a whole square metre and is still smooth, because nothing was enlarged. From 5 m still faint.
**Made me ask.** Where would black come from here?

## q07 pulled tight
**Looked at.** Wiring harness form boards: full-size drawings on plywood with pegs, bundles laid round them ([Siemens](https://www.siemens.com/en-us/technology/formboard-design/), [patent US4483373](https://patents.google.com/patent/US4483373)).
**Question.** If lines may not cross what is already there and are pulled tight, each lying against the last, does tone make itself?
**Expect.** Black hugging corners, white pockets behind the things; the undrawn things will be readable from the bends.
**Image.** `q07-pulled-tight` (265 lines, 255 m, six things nobody drew).
**What happened.** Tone yes, from 5 m it is the darkest sheet. The things are *not* readable: a pulled line touches only a corner, so six bodies shrink to eleven knuckles. But it looks like string art; even combs of start points are my composing, not handling.
Two expected results out of three: change the source.
**Made me ask.** Not even combs. Let the *amount of thread* be the rule (q02) and the cuts of a pleated drawing give the ends (q03, q06).

## q08 equal thread
**Question.** As in q06 the mender joins cut lines, but every mend gets the same 7 m of thread, laid to and fro side by side. Who was there first is not crossed; later mends go under, with a thin white seam.
**Expect.** Short thick, long thin, yes. But I expect the black to sit on the drawing like stickers.
**Image.** `q08-equal-thread` (44 mends, 229 m of line, 89 cut ends).
**What happened.** Black from handling. One amount of thread makes round seeds where the gap was 50 mm and whips where it was 470, and everything between, in one family without a family being designed. The thin drawing becomes
the stalks and hinges that the black hangs on, although it was there first. Where mends crowd, they stack like scales. No outline was drawn and none filled: the edge of each black is the last pass of the thread.
From 5 m the thin drawing disappears and only the black flock remains, evidently one thing still. So near and far are two drawings again, but this time the far one is *made of the repairs* of the near one.
Fault: some short ones are faceted, my sampling was too coarse.
**Made me ask.** All that ink is wet. What happens to a wet sheet that is handled?

## q09 something rolls over it
**Looked at.** Rocker blotters and cylinder seals: a round thing picks up wet ink and puts it down again once every turn, weaker each time. If it tapers, like a bottle, it does not roll straight but round its own point.
**Question.** One hand-sized wet drawing, one tapered bottle. Does a sheet of 1500 mm hold when everything on it is the same thing, losing ink?
**Expect.** A fading arc, like a stroboscope photograph. Dull regular rhythm.
**Image.** `q09-bottle` (1500 x 760, apex under the sheet, six turns, 271 m). The ink field is one fixed wetness: each turn keeps only what was wetter than the turn before.
**What happened.** Not a stroboscope and not dull. The arc is only the first glance. Because the losses are nested, each turn is a *smaller true thing* than the last: the outline goes first, then the thin mends, and the eye follows one group of
five black mends across the whole sheet long after the drawing they belonged to is gone. It is reprise in music: the phrase returns with less of itself and is recognised by its weight, not its contour.
The enormous bare field below holds without anything in it since the arc bends over it. This is also the first sheet with a direction of time you can read off.
**Made me ask.** Handling saved a poor drawing (the knot alone is only so-so). Can it save my worst one?

## q10 a thread pulled tight
**Looked at.** Gathering and smocking: a running stitch through cloth, pulled, packs the cloth along the stitch and lets it fall in rays beside it.
**Question.** The slack tangle of q01 (eight dance sessions, even grey, no composition) gets two running stitches and both are pulled. Does a composition appear that the drawing never had?
**Expect.** Two dark seams with rays, still a tangle elsewhere. Better but fussy.
**Images.** `q10-pulled-thread` (stopped long before the pull had spread, hardly moved), `q10-pulled-home` (longer; the name promises too much: the threads were to shrink to 13 and 16 % and got to 54 and 66 %, flat cloth cannot ruffle upwards and so resists).
**What happened.** Two bites at the edge and a creased corner. No composition. A tangle has no cuts, no ends, nothing to answer a later hand; every place in it is like every other, so handling slides off it.
q03, q06, q08 and q09 worked since the first drawing had *things* and *cut ends*. That is worth knowing: a sheet must be left unfinished in particular places before anyone can go on with it.
**Made me ask.** So: leave ends. Four hands, one sheet.

## q11 four hands
**Question.** 1400 x 900. (1) Pleat, draw, open. (2) A mender with equal thread who only reaches as far as an arm from where he sits. (3) The sheet is folded shut while his thread is wet, on a slant, off the middle; part of it closes on nothing but the table.
(4) A second mender, with one single thread per join, ties the ends still loose to the edges of the blots, taking the blots for things. Does it read as one sheet, four, or a mess?
**Expect.** The mirror will win; a fold is the strongest rule there is and everything else will look like decoration of a butterfly.
**Image.** `q11-four-hands` (1400 x 900; 8 mends, 4 blots, 27 ties).
**What happened.** The butterfly does not come. The slanted fold makes the twin group, but the second mender ties loose ends into it as if it were a real object, and the ties are not mirrored, so the pair stops being a pair: one is an origin, one a mistake that was believed.
From far: two black groups answering across a gap; the long whip going up from one of them and the debris along the foot are nearly gone (checked in the blurred view). No rule explains why the whip is there (one loose end at the top that only pointed that way).
I cannot say which hand holds it. The two arm's-length limits (reach of the mender, edge of the fold) are what leave the lower left empty.
It leans towards an animal, which nobody meant.

## q12 broken and joined thread by thread
**Question.** q04 joined single contours. If a sheet with *black* mends is cut in strips, the strips slip apart, and every single thread is joined to its other half, what happens to the black in the gap?
**Expect.** Straight black bars across the gaps, same width as the black they come from.
**Image.** `q12-thread-by-thread` (960 x 1360, 594 joins, 89 m of the 260 lie in the gaps).
**What happened.** Not bars of the same width: the slip direction decides. Where a piece moved nearly along the black, sixty threads close up to a thin hard rod; where it moved across, they stay broad. So the black changes weight at every break, with sharp
elbows, and curved swollen bodies alternate with straight stretches. It looks jointed, as if made to bend there. The breaks were cut without looking at the drawing, and are now the most purposeful places on it. (Again legs, not meant.)
All of it is still unbroken pen lines. The upper right stays empty since every strip slipped away from it.

## q13 the walk to the ink pot
**Looked at.** Desire paths: people take the way others have worn unless the detour is too long ([desire path](https://en.wikipedia.org/wiki/Desire_path)). A dip pen carries only a few centimetres of line.
**Question.** A pleated and opened drawing, four metres of line, in pieces across the sheet. Every 40 mm the pen must be dipped, and it does not lift on the way. The pot stands near a corner. Walks prefer ways already walked. Is the traffic, the pure waste of the work, a better drawing than the work?
**Expect.** A tree. Handsome and too familiar, the drawing hung on it like leaves.
**Image.** `q13-walk-to-the-pot` (118 dips, 214 m of walking for 4.7 m of work).
**What happened.** Exactly what I expected: a tree. The numbers are the good part (45 to 1). The picture is the darkest and the least mysterious of the set; growth forms are a trap, everybody knows how to read them.
Note on tone, for all black passages from q07 on: threads lie .42 mm apart with a .42 mm pen, so on paper the black should be even. The soft grey bands inside the black are the screen image rounding line widths, not the drawing.
**Made me ask.** What if the walking is done on the packet?

## q14 walked while folded
**Question.** The same traffic, but on the pleated packet, where the ways are short; then the sheet is opened and nobody mends it. Does the tree survive?
**Expect.** Black stumps with straight ends, still obviously a tree cut in slices.
**Image.** `q14-walked-while-folded` (1500 x 960, 105 dips, no mending).
**What happened.** Half wrong. In places you still see branches, but the tree as a figure is gone; what stands out are black blades with one straight slanted end, cut where nobody drew an edge. A straight cut through black is a much
stronger mark than a cut through a thin line, so the pleats become visible for the first time, as edges without lines. And weight now runs through the emptiness: you feel the missing trunk between two blades 400 mm apart.
It joins what I thought were two different things, tone and void: the void is inside something *heavy*.
**Made me ask.** All of these start from one drawing. What if the parts never belonged together?

## q15 sewn from offcuts
**Looked at.** The Bayeux embroidery, nine lengths worked apart and sewn; the first join is [botched and the later ones hide better](https://www.cambridge.org/core/journals/anglo-saxon-england/article/bayeux-tapestry-invisible-seams-and-visible-boundaries/4499AECF8A7A277E746884E249A0AB15).
**Question.** Four pieces cut from q08, q12, q14 and q09, made under four different rules, are laid out on a big sheet. A joiner goes along two facing cut edges and joins first end to first end, second to second, whatever they are, until one side runs out.
**Expect.** A collage: four islands with cables.
**Image.** `q15-offcuts-sewn` (1700 x 1150, 363 m of line).
**What happened.** Not a collage. Joining by order, without looking, splits one black band over several partners and gathers several bands into one, so the cables are not cables between islands: they carry the grey of one piece over into the next and hang from it.
The black legs of q12 now hang from the mends of q08 like things on a line, though neither was made for the other. The joiner ran out: 85 threads on the first edge and 158 on the third found no partner and stop at a straight cut.
One edge failed outright: the q14 offcut has no cut ends on the side facing the others, so nothing could be sewn to it, 54 ends were left, and it sits alone at the lower right. That was an accident of where I cut, and it is what the balance of the sheet hangs on.
The large bare middle has no single cause: it is left by four pieces, three seams and one failure. This is the sheet I set out for, no one rule explains it, and to me it still reads as one thing. Whether it does is for Ian's eye.

---
## Three things now known
1. **Emptiness holds when it is inside a thing.** A sheet pleated small, drawn on and opened (q03, q14) has voids of 300 to 400 mm that pull, because the same form goes on at the other side. Nothing is enlarged; only distances are new. With black in it (q14) the pull is stronger.
2. **Repair makes the large form, and the darkness.** Joins meant to be neutral (q04 connectors, q06 mends, q12 threads) become the strongest shapes. With the *same length of thread* for every repair (q08), tone, shape and edge come out of one
   number: a short gap swells black, a long one stays a whip. No outline, no fill.
3. **A later hand needs ends.** Handling did wonders for drawings with cut ends and separate things, and nothing for an even tangle (q10). What must be left on a big sheet for others to go on with is not space but loose ends.

Smaller: near and far can be two drawings (q02, q08), the far one made only of repairs. A print that loses ink keeps its identity by weight after its contour is gone (q09). Breaks cut without looking become the joints (q12). Traffic makes black at 45 to 1 but grows trees (q13).

## The image I understand least
`q11-four-hands`. Its fold should have made a butterfly and did not. I can say what each hand did, not why the pair looks as if one were remembering the other.

## Another day
- Let the thread run out for the whole sheet, not per mend: the mender has 200 m, starts with what is worst, and stops.
- q15 with offcuts whose makers knew nothing of each other at all (from other helpers), and the joiner allowed only one long thread.
- Actually pleat a real sheet, draw on it by hand and open it, to see what the model leaves out: paper thickness, ink on the crease, the hand sliding off an edge.

## Weak points, plainly
- q01, q05, q10 are not good sheets. q07 is string art, q13 is a tree. The file name `q10-pulled-home` is wrong: the threads never got there.
- The hand-sized drawings nearly all come from one source (`solids_gen`, thicket). The mechanical look of the whole set is partly that.
- Several sheets lean towards limbs and animals (q08, q11, q12). Not meant; the joints do it.
- The black passages are 0.42 mm lines side by side, up to 363 m a sheet: long to plot, and very wet. Not tested on paper. Grey bands inside the blacks are screen rounding.
- The five-metre view is a simple blur with the contrast stretched, so real faintness is worse than it shows for the thin sheets (q03, q04, q06).
- Choices of where to pleat, fold, cut and place offcuts were mine, made by hand, usually on the first try.

## Wanted
- Conservation maps of fresco day-patches with their overlaps, e.g. the Scrovegni chapel (about 625 patches): order and size of each patch. I found the counts, not the maps.
- Photographs of the *back* of mended and patched textiles (Japanese boro, European darning samplers; museum open-access sets, some tens of images, under 1 GB) to see how real menders decide where thread goes.
