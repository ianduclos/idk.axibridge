# r15 misread: log

Code: `r15_misread_lines.py` (the reader), `r15_misread_seams.py` (seams for strokes), one file per question (`r15_misread_a*.py`, `r15_misread_b*.py`), kept sheets are made by `r15_misread_keep_a.py` and `r15_misread_keep_b.py`. Nothing was plotted; numbers are what `r14_lib.py` reports. Every kept sheet was looked at whole and in at least one close-up, not all over.

## Probe a: misread solids

**What is real and what is changed.** The corner dictionary is the one of Huffman and Clowes (L, Y, W, T), the filtering is Waltz's. Changed: every corner is always believed, and what can't be settled is paid for by lines that change their meaning halfway (smallest total price, integer programme). Added: a dictionary for crossings, loose ends and corners of four, which the original doesn't have; readers with a taste (corners that come out, or go in); and a plane in depth for each face, as near to the labels as planes can come. A face that is believed to be behind is written on a little way under its neighbour.

**q1. Does it read?** Five honest bars: one reading, no contradiction, all corners right by eye. Asks: what does it do with a broken drawing?

**q2. Five lines rubbed out; only the belief drawn, one ruling cut through the planes.** Expected mess. Happened: contradictions stay local, three lines out of about 40, face in front at one end and joined at the other. As a picture it was op art. Asks: can the contradiction itself be the place where ink goes?

**q3. Two readers, two rulings.** They agree on the paper and cross on the faces. True, but cross-hatching. Not kept in this form.

**q4. Three readers write everywhere, no contour.** Expected layers. Happened: a dark even carpet. Everybody doing everything hides the disagreement.

**q5. Each reader gets a part of the job.** Red and blue write on faces that lean their way, black only where the reading contradicts itself, heaviest at that spot. Happened: the knots are where the drawing can't be true, and faces nobody wants stay empty. Kept: `a01-where-it-cannot-decide`.

**q6. One coarse striping on the whole sheet, each of its pens believes another reader.** First in yellow and blue: an awning. In grey, dark red and black it is calm outside and disagrees only on the faces. Kept: `a02-three-believers`.

**q7. A zigzag of twelve strokes, never meant as a solid.** Expected refusal. Happened: it reads folded sheets, quite sure of itself, because crossings are always allowed in my dictionary. Kept: `a04-twelve-strokes-folded`.

**q8, pushed until it fails: 25 strokes, 94 faces.** The labels hold (8 lines change their meaning), the depth doesn't: two faces in five want to be steeper than allowed and the planes tear apart. It looks like a crumpled sheet. Kept: `a03-a-scribble-taken-seriously`. With the scribble drawn in pink it became stained glass; dropped.

**q9. A reader that is certain too early** (one pass, never revised). 14 of 46 corners wrong. With long fills behind, in four colours, it was close to memphis; dropped. The reader works (`early` in `r15_misread_a9.py`) and could be used with quieter fills.

**q10. One corner as large as the sheet, two readings.** Each reader writes only on what it believes is near. Expected two full layers. Happened: they fill opposite parts of the same faces and meet in one dark band. The going-in reading isn't in the dictionary for a thing on paper, so it had to be told to like it, and its planes are not tied to the paper. The black knot in the middle is my placing, not the reader's. Kept: `a05-it-comes-out-it-goes-in`. The strongest of this probe, I think.

**Worth going deep on?** Yes: as something that decides where fills go, disagree and lie under each other. Not as a way to make shapes.

## Probe b: seam carving

**What is real and what is changed.** The cheapest path by dynamic programming, removal, insertion, price recomputed on the closed-up sheet: as in the original. The price is how much the ink changes from place to place. Changed: a seam is a band with a width (22 to 66 mm) and a smooth edge, so lines get one clean jump and no stairs; strokes are cut exactly at its edge. Putting one path in again and again is done as one wide opening, which gives the same lines.

**q1. The plain algorithm on `r14-built a01`.** Removal eats the outer edge first, as it should, and leaves a torn rim. Insertion at the cheapest path gave a small stretch of perfectly straight lines between two untouched halves. That was the find. Asks: what if the path is the dearest one?

**q2. The dearest path is opened.** Expected damage. Happened: the lines sort themselves into a band of straight strokes, dense or empty by what the path met, and the bends are deliberate. Kept: `b01-the-dearest-path-pulled-long`. **Pushed until it fails:** three dull bands out, one path 190 mm long, the known failure on photos (smearing). Here the smear is the calm part. Kept: `b02-the-same-path-again-and-again`.

**q3. Plain sloping rows, two important things that are not drawn.** Expected to feel them. Happened: no. In parallel rows a jump hardly shows; with the pen running along the seam it is a river map, with the pen lifting it is nearly nothing. Not kept. Seams need a subject whose lines go in many directions.

**q4. Where does the waste go?** Laid beside the rest, each band pulled straight. The waste is as good as what was kept. Kept: `b03-kept-and-thrown-away`. The same on `r14-fields a01` also worked but needs 45,000 lifts and 7 hours; only in `work/b4b.jpg`.

**q5. Opened both ways.** Two paths cross; the crossing point becomes a room, empty but for one line that happened to pass near it, with the four corners untouched. A piece of `r14-built a15` was cut out for this, so lines end at a straight cut right and at the bottom. Kept: `b04-a-point-becomes-a-room`.

**q6. The two probes together:** `a05`, without its small neighbour, opened along its dearest path. Loops become straight lines and loops again. Kept: `b05-the-corner-pulled-long`.

**Worth going deep on?** Yes, and mostly for insertion, hardly for removal. It gives regular parts and one strong displacement with a reason, on any drawing made of lines, and it is simple enough to become an effect.

## At the end

**Least understood:** `b04-a-point-becomes-a-room`. I don't know why nothing at all, blown up, holds the sheet.

**Next:** openings of different widths along one path; an opening where the lines arrive somewhere else than they should (shifted by one or more); a reader (probe a) that decides the price for the seams, so that the sheet opens where it can't be believed. For probe a: q10 with several corners.

**Weak points:** b01 to b04 borrow last round's drawings; what is new in them is only the opening. a01 and a04 look alike in their pens.

**Risky for the paper:**
- `a05`: up to 10 passes, 1 % of the ink over 4, all in the black knot.
- `a01`: up to 12 passes, 0.9 % over, in the two black knots.
- `b05`: up to 10 passes, about 0.7 % over, the same knot as in `a05`.
- `b02`: up to 5, 0.7 % over, in the black middle, which is almost solid ink.
- `b04`: up to 7, 0.3 % over. `a04`: up to 8, 0.2 % over, on slivers.
- The others stay at 6 or under. All sheets take under 3 hours.
