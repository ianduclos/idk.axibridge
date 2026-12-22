# r4 empty: what is an empty place on a page made of?

Code: `r4_empty_lib.py` (measuring), `r4_empty_q01*.py` to `q05*.py`. Images: `.local/matter/out/r4-empty/all/`.
Measured on 12 Matisse, 13 Hokusai, 8 Ingres sheets (ink by threshold, sheets chosen and cropped by eye, signatures left in) and random samples of our own sheets.
Threshold breaks crayon and pencil lines a little, so gap counts for Matisse and Ingres are somewhat too high. Small samples: directions, not constants.

## q01 How do their blanks differ from ours?
**Looked at.** All three scan sets as sheets, then five full size (KKS10069, KKS13600, KKS1971-93, Hokusai 57265, 57288). By eye: Matisse's blanks run into
each other through gaps; lines die inside a blank; one contour has a different blank on each side.
Also how astronomers find voids between galaxies: each void has a deepest point and a lowest door through which it spills into a deeper one; the ratio says how much of a place it is
([ZOBOV](https://arxiv.org/pdf/0712.3049), read in search summary only). I took that over: blank = largest disc that fits, door = narrowest place on the way to a larger blank.
**Expected.** Theirs very unequal in size, with nearly shut doors. Ours either sealed or wide open.
**Happened.** Wrong on both. Largest blank against second largest: Matisse 1.20, ours 1.17. Matisse's doors are *wider* than ours. What does differ is who holds the blank.
Stand in the middle and look round. "Held" = at least 80% of the horizon is ink, blank at least a tenth of the sheet's short side:

| | held blanks per sheet | door / radius | separate pieces holding one (effective) | one piece is >90% of the horizon |
|---|---|---|---|---|
| Matisse | 6.2 | .40 | 2.9 | 14% |
| Ingres | 3.1 | .35 | 5.1 | 4% |
| Hokusai | 3.3 | .02 | 1.0 | 77% |
| ours (180) | 3.1 | .06 | 1.0 | 61% |

Matisse's blank is held by strangers and stays open. Ours belongs to one connected shape. Hokusai is on our side here: his blanks are sealed, so this is Matisse and Ingres, not "masters".
**Images.** `q01-doors-of-a-room` (a Matisse interior as blanks, doors and threads, its ink not drawn), `q01-doors-of-our-own` (the same for solids2 f-b03-1).
The first shows a "capital": one blank nearly all others open into. I thought that was a finding and checked: ours have it as strongly (68% of rooms open into one; Matisse 50%). Refuted.
**Made me ask.** Can blanks be made first and be held by strangers?

## q02 If blanks are bodies that grow, what do loose threads become?
**Expected.** Threads swept into packed walls between blanks, tufts in the corners. Bodies are never drawn; the paper's edge is no wall.
**Happened.** `q02-pushed-aside` (58 threads, 7 bodies): no walls, single lines bent just enough that you feel something big beside them. The zigzag in the lines is a fault in my bending rule, kept.
`q02-nine-blanks` (190 threads, rule repaired): worse. Threads that cross are one connected net, so owners per blank fell back to 1.0-2.0, and random loops make blanks of their own that compete.
**Learned.** More line makes less emptiness, not because it fills the paper but because it joins up. Strangers must be few and must not touch.
**Made me ask.** What stands at either side of a gap?

## q03 What are doorposts made of?
**Expected.** Matisse: a line's tip facing another line's side. **Happened.** Yes, 33% of his doors, and 63% have a tip as at least one post. Ours: 33% with a tip; mostly two sides facing (37%), i.e. channels.
**Test.** Rule: a line arriving at another stops short by a share of the smaller blank it keeps apart (gaps come out from 1 to 20 mm). Applied to a closed sewn cloth of ours, enlarged past the paper.
**Happened.** `q03-stops-short`. The blanks keep exactly their sizes (.28 .25 .19 .15 of the sheet) but owners go from 1.0 / 3.5 / 2.1 to 3.7 / 5.0 / 5.4, and the object turns into air.
**Learned.** How empty a place feels here is not its size; it is who owns its edge. My eye, one drawing; needs Ian's.

## q04 A blank that has to be kept empty
**Looked at.** Lithography: the blank is a film of water, and when water runs short, ink first appears behind heavily inked areas in the direction of travel, then spreads
([US 5050994 and related patents](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/5050994), read in search summary only). My model of roller, dirt and sway is invented, not calibrated.
**Expected.** Tails under the drawing that fade.
**Happened.** `q04-water-fails`. No fading: each failure dirties the roller that causes the next, so the ghost settles at once and repeats for ever, swaying. Only lines that ran *with* the travel are remembered; level lines leave nothing.
**Made me ask.** Where does an emptiness fail when nothing travels?

## q05 A blank that somebody carved
**Looked at.** Woodblock cutting: far ground is cleared with a broad gouge and mallet, near the line with a small tool ([Baren Forum](https://barenforum.org/encyclopedia/entries/014_01/014_01.html)); too shallow a clearing and
the paper sags into it and picks up stray ink (weak source, but it is plain mechanics). Computed the sag of paper resting on the lines, and printed gouge ridges where it hangs low. Lines not drawn.
**Expected.** One island of marks in the middle of each large blank.
**Happened.** `q05-where-paper-sags`. The open margin sags most and prints solid; the unseen cloth becomes the single white place, with faint scraps where its rooms were. Inside out.
Then `q05-unseen-props`: what is the cheapest unseen thing that holds a blank open? Ring of 9 dots, cluster of 9 dots, a line, an angle, two lone dots. I bet the ring would hold its inside.
**Happened.** Only just: its middle starts to print again. The line and the angle join into one great blank neither has alone. One dot still holds a small one.
**Learned.** An empty place can be nearness to something not shown.

---
After the halfway stop. The lead asked for: blanks held by things not drawn, all owners on one page, heavy ink, and the same measures on two blanks by other helpers.

## q06 Do the measures see a pleated void or a weaver's white as special?
**Measured.** r4-large `q03-one-hand-opened`, r4-kimono `q05-four-weavers-no-plan`.
**Happened.** The weaver's white: yes, a little. 97% ink horizon, 3 owners, and heavy ink behind the edge (.42; our contour sheets .04-.06; Hokusai .54-.63). The pleated void: no. It reads as plain margin (20% ink horizon).
It holds to the eye, so the measures miss something.
**Guess 1.** Lines that stop are answered by lines across the void. Refuted: 0% answered, shuffled directions give 2%. Matisse, Hokusai, Ingres also at chance.
**Guess 2.** Lines stop *together*, along an edge nobody drew. Weak support only: most tips on one straight edge 7 against 5.2 when jittered, weaver 6 against 4.5; scans barely above chance.
**Image.** `q06-where-they-were-going`: every tip of the pleated sheet carries on with the bend it had; its own ink is not drawn. The drawing gave me guess 2.

## q07 Can a fill be one of the strangers?
**How.** Rooms are found by blanks and doors, not by closed outlines. Some rooms fill with echoes of one of their own lines, the room's other lines are removed, and the fill stops at doors that are not drawn.
**Happened.** `q07-fill-as-stranger`. Yes. Six large blanks with 2.4 to 6.6 owners each. Not asked for: where a fill's lines *stop* at an edge the blank looks in front and owns it; where they *run along* it the fill owns it.
This is known in perception as contours made by line ends (abutting gratings, Ehrenstein; [overview](https://en.wikipedia.org/wiki/Ehrenstein_illusion), read in search summary only). New for us is using it to decide who owns a blank.

## q08 How few stopping lines hold an edge?
**Expected.** It breaks somewhere as spacing opens from about 1.5 to 18 mm. **Happened.** `q08-how-few-hold`: it did not break in that range, so the limit is still unknown. The one stretch I *drew* is the weakest: a contour
where stopping lines already hold turns air back into an object. The same lines end raggedly on the left and hold nothing there. (The stairs in the drawn stretch are a grid fault.)

## q09 Can one page carry every kind of owner?
**Happened.** `q09-every-owner`: it carries them, but side by side, each in its own object; an inventory. The strongest part is the cloth that was taken away and is only where lines stop.

## q10 One unseen body through several unrelated drawings
**Expected.** A white cut-out. **Happened.** `q10-one-body-under-four`: a river of bare paper across a metre. Four cloths that share nothing all stop at it. On the left nothing holds it for long stretches and it goes on.
For me the best page.

## q11 Blanks growing inside a pack
**Expected.** Near-black walls that part. **Happened.** `q11-pack`: the pack hardly gave. Bodies asked to be 6 to 62 mm all came out nearly alike: in heavy ink the strands decide the size. A centred motif that looks like knots or eyes; weak, left.

## q12 Ownership that changes hands along one edge
**How.** One heavy mass, one unseen body; at one end the lines follow its edge, at the other they are cut off by it, in between one turns into the other.
**Happened.** `q12-changing-hands` (38% of the sheet covered). Where the edge changes owner the flat mass folds and turns into a thing with sides. Nobody drew a fold.

## q13 The least ink that holds a page
**How.** Remove pieces as long as no blank gets an opening wider than 75 degrees (or than it already had). **Happened.** `q13-least-ink`: 22% of the ink is enough by the measure, and to the eye the blanks are gone. Even twigs, no emptiness.
**So the halfway claim is too strong.** Owners round a blank are necessary, not sufficient.

## q14 Some strangers drawn, some not
**How.** The 70 pieces of q13 hold up sagging paper; 14 of them are drawn. **Happened.** `q14-some-shown`: clearings with their cause lying in them, next to clearings without one. The same pieces that failed in q13 hold here.

## q15 Was q13 only missing a full place?
**Happened.** `q15-somewhere-full`: half wrong. The full place becomes a thing (and by accident a bit of a fish head, not intended), the twigs stay twigs. What q10 and q14 have and q13 and q15 lack is that the pieces give way to the *same* thing.

## q16 Where does the largest blank sit?
`q16-largest-blanks`: left 66 of our sheets, right 33 scans, each at its place on the page, only its held sides drawn. Scans: distance from the middle .41, ours .34; right and high in theirs (.69, .33), all over in ours (.47, .55).
Careful: most scans are single figures, so the middle is taken.

---
## Three things nobody here knew
1. A blank's size and its owners are independent. You can turn an object into air without changing any blank, by making each line stop short in proportion to the room it parts (q03).
2. Who owns an edge is decided by what lines do at it: stopping gives it to the blank, following gives it to the ink. Drawing the edge as well weakens it (q07, q08, q12).
3. Strangers hold an emptiness only if they give way to the same thing. Ringed by ink that agrees on nothing, a blank vanishes (q13, q15 against q10, q14).
All three rest on my eye and few drawings; the measures alone would have passed q13.

**Least understood:** `q14-some-shown`. The same twigs fail alone and hold here, and I can't say how much is the sag and how much is only having dark beside light.

**With another day:** find where q08 breaks; two unseen bodies crossing in q10, so that one emptiness lies in front of another; a measure for "giving way to the same thing", which mine do not have.

## Wanted
Nothing.
