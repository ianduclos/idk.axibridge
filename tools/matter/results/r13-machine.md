# Round 13, machine: the plotter, ink and paper

## Read
- Crossing lines in forensic work: liquid and gel inks form two layers or mix depending on drying time; the last line can skip over the first. <https://www.aafs.org/sites/default/files/media/documents/AAFS-2019-J13.pdf>, <https://www.pubmed.gov/24378300/> (abstracts and search extracts only). So order and age are really in the paper.
- Feedback arc set: finding the best linear order is hard in general; <https://en.wikipedia.org/wiki/Feedback_arc_set>, <https://arxiv.org/pdf/0911.5094> (search extracts).
- Misfit layers: a sheet with its own spacing on a ground with another one locks in register over wide areas and pushes all the error into narrow walls. <https://en.wikipedia.org/wiki/Frenkel%E2%80%93Kontorova_model>, <https://doi.org/10.1103/PhysRevLett.82.4488> (Ag on Pt(111), abstract). I tried to read cond-mat/0608192 whole and could not.
- Fan-out on printing presses: wet paper grows mostly across the grain, 0.04 to 0.2 % <https://patents.google.com/patent/US6553908> and other patents (extracts).
- Trip tables from traffic counts (van Zuylen and Willumsen 1980): many different traffics leave the same counts. <https://ideas.repec.org/a/eee/transb/v14y1980i3p281-293.html> (abstract).
- HP 7470/7475 manuals: 38 cm/s, 2 g, slower pen = thicker line; pens dry when left uncapped (extracts). AxiDraw: speeds and accelerations read from its own configuration file on this disk.

## Instrument 1: the press (`r13_machine_press.py`)
Every other picture here is drawn by `between.draw`, which only knows WHICH colours lie at a place. The press lays strokes in order, each at a moment from a small motion planner, with ink that can still be wet.
Measured: nothing about ink. Assumed: absorbance adds per pass; wet ink fades as exp(-age/dry); a crossing pen drags some along; paint hides. Real: AxiDraw's 55 mm/s and 762 mm/s2.
Checks: one pass of 50 % grey reads 0.498, three passes 0.125 (theory 0.124). A 200 mm line takes 3.709 s (by hand 3.709). Opaque last wins, opaque first loses. Yellow 5 mm past black is soiled after 1 s, less after 25 s, clean after 100 s.
- **a01** a pen with no ink of its own (a colourless blender) over 31 lines. Expected: the age of the lines made visible. It is, as a slow fade left to right, but as a picture it is a chart. Work only.

## Instrument 2: ORDER (`r13_machine_order.py`)
Whole lines, given. Opaque ink, last one wins. Ask for a picture; the only freedom is the queue (and the colour of a line). Each line is lifted out and put back at its exactly best place until none wants to move.
Checks: 12 small cases against all 40320 orders: never worse than the best. A 60 x 60 picture made by a hidden order comes back at 99.7 % from one start.
- **b01** Expected a mosaic of rooms. The solver found black was most of what was asked, buried 156 lines and cut out one blue triangle and one long orange line. I would not have drawn that. Keep, raw.
- **b03** three families, gaps between lines, colour of a line free. Rooms from a tangle become slabs, and every slab has to pay for itself with dashes all the way to both edges. Keep.
- **b04** the same with a person who changes the pen at most nine times (`turns`; the solver left the last turn empty, so eight): 83.6 % instead of 86.6 %. Real plotting becomes possible, and the picture gets simpler and harder.
- **b05** 943 lines of an old errand sheet, not one moved, new queue, slanted bars asked for. The bars are gone; the network turned into bodies lying over each other. But about 50 layers of paint in the trunks: paper would not take it.
  The fix (`bare`: leave out lines that would end up buried) brought 47 layers to 13. Still an old drawing recoloured. Work only.
- **b02** a hand's loops against black rows. Rows can only come over a loop whole, so parts of loops are bitten off level. Kept raw.
- **b06** the ruled lines first lie down on a tangle (instrument 3), then ORDER is asked to colour the rooms of that same tangle. Expected neat rooms, since the lines now follow the walls. Got something between cloth, bones and map, with one long pale limb nobody asked for. (72 %.)
- **b07** see "Stolen". 47.5 % of what was asked: the poorest obedience and one of the best pictures. I asked for bars and a disc; neither can be found.
- **b08** clear film: one queue, two pictures. The front belongs to whoever came last, the back to whoever came first (`two_sides`). Front 60 %, back 75 %. The lines in the middle of the queue serve neither side, and show only as dots.
- **b09** lightning asked of straight lines in eight directions: 89 %, and it falls into the curved envelopes of string art. Turned down myself, work only. The more directions, the more obedient and the duller.
- **b10** a film frame of water (H2O, 1929) for the darks and lights, and lines that cross at only 2 to 18 degrees, as ripples do. I took how a reflection is built, not the picture: nearly level things crossing flatly can only make tongues. Expected mush. The tongues came by themselves; 71.5 %.

## Instrument 3: REGISTER as a force (`r13_machine_register.py`)
A second plate is elastic and grips the first where marks coincide. It stretches, up to a point, then slips one whole mark and grips again. The error gathers in walls instead of spreading as moire.
Checks (one direction): steepest slope in a wall 0.1999, theory 0.2000. Walls enter from a free edge between 0.95 and 1.1 of the misfit theory gives, none below. Then `snap`: the same for any drawing: a line grips the nearest line that runs its way, right or wrong.
- **c01** two plates, 7 and 6 % misfit. Black where they agree, walls where they don't, and only the top edge confesses that the rows have moved one whole place. Kept, raw and clear.
- **c02** with a hard pull at one place: became a dent in a net. Work only. **c03** four copies of one sparse tangle: each line found its own partner again, so it was only bad printing. Work only.
- **c04** ruled paper in three directions gripping a tangle that is not printed. Expected faint echoes. The tangle is there, but shared out among the colours by direction: no pen has the drawing. Snap was stopped after 14 rounds while still moving (last step 6 to 8 mm); it is a moment, not a resting state.
- **c05** a mark 38 mm long, three plates, slips up to 42 mm. Where two plates agree you get a colour that no pen holds. Looks like handwriting at a distance; the mark is made of cuts from a river line, no letters. (A first mark looked like an A. Thrown out.)

## Instrument 4: TRAFFIC, backwards (`r13_machine_traffic.py`)
Given a road map (any drawing cut at its crossings) and a wanted darkness: how often was each road walked, and what is the ONE walk that leaves that wear? Rounding, then mending odd crossings with a tree, then joining all loops into one.
Checks: every pass is walked exactly once, in one closed line, on every sheet. Error of the wear 12.5 % on d01 where rounding alone costs 11.3 %.
- **d01** two dark bodies wanted, on a tangle's roads. The bodies half vanish. What I see is the walker turning round at the edge of each. Close up, all the passes squeeze through each crossing and come out in another order: ribbons.
- **d02** the marker sheet b03 walked again by three fine pens, one unbroken line each. Expected a weak copy. The errands between islands became the drawing: it looks like wiring. Error 15 to 31 %, mostly from those errands.
- **d03** d01's close-up made the subject: 131 roads, a 2.6 mm pen, six colours one after another along one walk. Left third nearly empty; I left it.

## Instrument 5: a loose arm (`r13_machine_e.py`, `arm`)
The arm as a weight on a spring, told to go far too fast. Gives what it draws, and backwards, what it must be told. Check: told plainly it misses by 20.9 mm; told the correction, 0.45 mm at 1 ms steps, 0.11 at 0.25 ms. The spring numbers are invented; a real AxiDraw is far stiffer.
- **e02** red = what the loose arm does, blue = what it should have been told; the wanted line is left out. Interesting to know, thinner to look at. **e03** the same with rows: ornament. Work only.

## Ink again
- **e01** first dragging of wet bars: too little of it. Work only.
- **e04** wet bars and two long walks (instrument 4) by a pen with only water. Every grey and pinkish line was laid by a pen without ink; its colour tells which bars it had just passed and how old they were. Nothing chose those colours. I like it most of the ink ones and trust it least: all of it hangs on assumed numbers.

## Can the paper take it?
Share of the inked paper with more than five passes, counted from the strokes: none on b01, b02, b03, b04, b08, c01, c05, e02, e04. Over the limit in places: d03 0.3 %, b10 0.5 %, d02 0.9 %, c04 1.8 %, d01 1.8 %, b06 4.3 % (deepest 30), **b07 10.4 %** (deepest 14).
`lifted` raises the pen over ground that will be buried: b07 falls from 13 to 8 at the deepest, b06 from 33 to 17, about 3 % of the pixels change. Not solved. The saved b06 and b07 are the unlifted ones. No sheet goes past 3.1 hours by `ink_time`.

## Reading the pictures
All were drawn by the press, in drawing order. The b sheets need opaque paint markers (acrylic); drawn by `between.draw` their colours would multiply and the picture would be gone. b01, b02 and b03 take 26, 36 and 77 pen changes; b04, b06, b07, b08, b10 need 7 to 11 pen changes. The colour given for the water pen in e04's strokes is nearly paper: the strokes alone do not show what it does.

## At the end
- **New here:** a picture made only by the queue of whole lines, with a solver that says how much of a wish a queue can afford; one queue with two faces; misregister that gathers in walls; one unbroken walk worked back from a wanted wear; a pen without ink.
- **The one I understand least:** b07. It obeyed least, and I can't say why it holds together. b06's pale limb comes next.
- **Stolen:** the photo helper's lines that may never stop nor cross (n11, "told by two"). There they are thin and carry a photograph. I made them fat and opaque and let only their queue speak (b07). From film: flat crossings of water (b10).
- **Next:** (1) a real test sheet for the ink: age of a line against how far a blender drags it, and which markers truly cover; everything in e04 depends on it. (2) ORDER with a paper that slips a little at every pen change, the solver knowing it or not. (3) ORDER asked for more than it can give, on purpose: obedience between 45 and 75 % gave the best sheets. (4) A dither for lines was in my brief and I did not get to it.
- **Wanted:** nothing downloaded. Photographs of real AxiDraw sheets with opaque markers crossing, own ones best, no licence question.

Files: `press`, `order`, `register`, `traffic` are the instruments; `a` to `e` the drawings; `deep` the paint count. `show("save")` writes the picture; without it a quick look goes to `work`.
