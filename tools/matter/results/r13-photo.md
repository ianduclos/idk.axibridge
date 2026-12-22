# r13 photo: log

Field: translation. Started 2026-12-22.

**Found at the start.** No frames in `.local/matter/film/` yet, but the corpus already has film: two fixed-camera recordings (38 and 41 min) of one dark figure on an empty grey floor, two performers of the same dance score. I use its traffic (where the dark is, when), never the figure.

## Read
- Slit photography: one axis is place, the other is time (https://en.wikipedia.org/wiki/Strip_photography , https://cabinetmagazine.org/issues/25/belden-adams.php). Walkers in x-t slices braid: Niyogi & Adelson (https://persci.mit.edu/pub_pdfs/niyogi_gait.pdf).
- Timetable charts (Ibry, then Marey): on single track, trains may only meet at stations (https://courses.isds.tugraz.at/ivis/surveys/ss2025/ivis-ss2025-g3-survey-string-charts.pdf).
- Marey's black suit: he dressed the body out of the picture because the photograph knew too much (https://smarthistory.org/?p=60168).
- Weaving: the shafts a cloth needs = its number of different columns (https://www2.cs.arizona.edu/patterns/weaving/webdocs/mo/D/FabricAnalysis.pdf). So a loom with few shafts must make places share a history.
- Visual cryptography: two random sheets, one picture (https://en.wikipedia.org/wiki/Visual_cryptography).
(Read as search summaries, not whole papers, unless said otherwise.)

## 1. Conserved lines (`r13_photo_lib.traffic`)
The photo is read as a timetable for a fixed crew. n lines cross the sheet; none may start, stop or cross. All the picture can do is pull them together. (It is one-dimensional optimal transport from each column to the next.)
Checked: lines never cross; share of lines per 4 mm cell against the column's share of want, r = 0.994.
- Expected: the photo in odd hatching. Happened: the photo almost goes, and the *journeys* between its dark places become the drawing. Curtains hang where a whole crew has to change level in a few mm.
- n01 lightning, n02 lightning in three crews (colour), n03 eaten leaf. Raw first results, kept.
- The curtains asked for far more ink than paper takes. `spare` now rests every 2nd, 4th... line where they crowd; `layers` counts ink layers per mm2 for every sheet.

## 2. Shared secrets (`r13_photo_2`)
Two pens. Pen 1 is pure chance: each row keeps to its upper or lower side, then changes. Pen 2 does the same where the photo is light and the opposite where it is dark. Checked against the picture (local averages): pen 1's side r = 0.03, its turns 0.02; pen 2 0.04 and 0.02; their agreement 1.0.
- n04: one photo, red and blue. Expected a faint ghost; it is as readable as a newspaper photo from far and pure mason's bond from near.
- n05: three pens, two photos (control room; discharge tree). A/B agree about one, B/C about the other, so A/C agree about a third picture, the exclusive-or, which nobody chose. It is the pen pair that carries the colour: where A and B agree you get blue against yellow, etc.

## 3. A loom too small (`r13_photo_3`)
The photo has to be woven, but the loom knows only k sorts of column and k sorts of row (co-clustering, then 8-end satin for tone). Checked: 9 sorts x 8 shafts = 72 different columns in the drawn cloth, counted.
- n06, pump hall, nine sorts. Expected ghosts of the hall repeated. Happened: a plaid; the photo is gone but its proportions stay. A demonstration, kept raw.
- n07: binding removed, so a thread is held only where the photo changes sort. Long floats hang loose and tangle. Much better than the correct cloth: tightness now has a reason (short = held).

## 4. The bubble chamber's own decoder (`r13_photo_4`)
Hough's 1959 machine for these very photographs: a bubble at (x, y) becomes the curve of every straight line that could have passed it; a track becomes a place where curves meet (https://en.wikipedia.org/wiki/Hough_transform ). Checked: a line at 1.1 rad hidden among 200 stray dots came out at 1.096 with 43 curves in company.
- n08: 600 bubbles as 600 roads; black where enough agree. Expected string art; got a slack net with splinters in it. Close to things people know, kept anyway.
- n09: each bubble may only speak where others say the same. First whole view was a small thing floating in emptiness; then I went inside it. Black garlands: a garland is a bent track (its direction slides along). I did not foresee the garlands.

## 5. Back and forth (`r13_photo_5`)
Conserved lines across; then the *drawing* is the picture and gets conserved lines downwards; and again. Expected mush. Instead every round turns slants into steps and corners, so any photograph becomes rooms and windows. Nobody asked for architecture. (Lines may only go across or down, so whatever they agree on ends up across or down.)
- n10: lightning, sixth telling, one pen. n11: eaten bark, the last two tellings by two crews. n11 is a curtain.

## 6. The film (`r13_photo_film`, `r13_photo_6`)
- n12: threads across an empty stage (seen from above), dragged by the feet for 41 min; drawn afterwards. Threads cannot cross, only fold: it is marbling with a dancer as comb. The first try asked for 83 layers of ink in its middle. New rule `full`: a pen may not go where the paper has had its fill, and comes back when there is room.
- n15: the small unbound loom, warp = places, weft = moments. Reads like a score, and the long floats show how long nobody was there.
- Second film read (a: 30 673 frames, b: 28 714, at 12.5 a second). Two performers, one score.
- n13: conserved lines through both films: every line is a place that would rather be where the dancer is. Clear, and a chart. Kept raw.
- n14: shared chance, but the "photo" is the space between the two performers at each moment. Each pen alone: chance. Together: only their disagreement has colour.

## 7. Collisions (`r13_photo_7`, `_8`, `_9`)
- n17: one river photographed in 1985 (black) and 2014 (red). Two crews of equal size must get down the sheet by it. First try had 190 lines and drowned; 110 and a stricter idea of what is river made it. The long flat bodies are crews commuting to a lake at the same height as the river: absurd and exact.
- n16: the photo of section 2 split into two sheets of chance, one laid under each performer for the whole film. Expected mush. The photo is still there at the rim where nobody walked; inside, two colours fight over its remains.
- n18: every second of the dance as a bubble; drawn only where the seconds agree. n19: the places of agreement in a chamber photo taken as bubbles and asked again. I understand n19 least.
- n20: marbling can be undone (each step is reversible: https://people.csail.mit.edu/jaffer/Marbling/Mathematics ). First check failed: film run backwards left threads up to 49 mm off. Each step is now inverted exactly: the whole film undone leaves 0.004 mm at the median, 0.39 at 95 %, 4.5 at worst (threads had been carried up to 89 mm). So: one performer dances the floor, the other's film of the same score is run backwards to put it right. What stays is the difference between two people, as landscape.
- `full` let n16 through with 14.6 layers. I first blamed threads folding onto themselves; fixing that changed nothing. The real fault: the step that mends short gaps drew again what the limit had just refused. Fixed; n21 is n16 at 4.5 layers (99.9 %, one spot 6.5). n16 as saved, and the darkest spots of n12, are too much for paper.

## 8. Stolen, around the middle
Looked at all four. Taken from **machine**: ORDER (`r13_machine_order.turns`): whole opaque lines that may not be moved, only queued, asked for a picture. There it was fed with ruled families and rooms.
- n22: I gave it threads dragged by two dancers, one set lengthwise, one crosswise, four fat colours, nine pen changes, and asked for the photograph of a pump hall. Expected a bad pump hall. It could give 58 % of what was asked, and that 58 % is a painting: no pump hall, no dance, no grid, and all three of them needed.
- My ink count was wrong for fat pens (cells narrower than the line said 84 layers; machine's own count said 14). Count fixed, and lines underneath now rest where they would only pile up.

## 9. Avoidance and conversation (`r13_photo_11`)
- n23: conserved lines with the wish turned round: each line would do anything not to be where the light was. Expected the discharge tree left white. The tree is gone; its root opens the sheet at the bottom like a tent, and the rest is a wood of tall gaps.
- n24: one film's time runs across, the other's down; each crew hears its own film and, louder each round, the other's last drawing. Expected them to merge. They bend each other and stay two.

## What the instruments can do that nothing here could
- **Conserved lines**: make a fixed crew of lines obey a picture without ever starting, stopping or crossing, so the picture has to be paid for with journeys.
- **Shared chance**: hide a picture (or the difference between two films) so that it exists in no pen, only between pens.
- **The floor**: let a real film drag any drawing about, exactly, and take it back exactly.
- **The bubble decoder**: draw only agreement.
- `full`: any sheet can be told how much ink the paper will take.

## The image I understand least
n19: I know each step and could not have told you a single mark. Second: why n22 holds together at all.

## Stolen
ORDER, from machine (n22). Machine took my conserved lines at about the same time (their b07).

## Weak ones, said plainly
n06, n08 and n13 are demonstrations. n14 reads as a chart until you are near. n16 is the unplottable twin of n21. n12's darkest spots go to about 8 layers.

## Not checked
Nothing has been plotted. Ink layers are counted, not measured; opaque markers are assumed to cover fully. Which moments of the two films belong together is only "same share of the running time": the performers' own sections were not aligned.

## Next
1. Align the two films by section, then undo one with the other again (n20): how flat does the floor get?
2. Undo only part of a film, or undo out of order.
3. Shared chance where the key is itself a drawing somebody would want, instead of chance.
4. Conversation (n24) among three or four films; and let it run until it settles, if it does.
5. ORDER with n24's lines as the crew.

## Wanted
- NASA's year-by-year pictures of the Ucayali river, 1985 to 2023: https://svs.gsfc.nasa.gov/15021 . Asks for a credit to NASA's Scientific Visualization Studio; I found no licence line, so check. 39 crews for 39 years.
- Fixed-camera street and factory films, 1894 to 1912, Library of Congress paper prints: https://www.loc.gov/collections/america-at-work-and-leisure-1894-to-1915/about-this-collection/ . Many are public domain; rights stand on each item's page and were not checked per film. Crowds instead of one person: many feet on one floor.
- More runs of the same dance score from the same camera (the source has 21): http://scores.motionbank.org/dh/ . No licence stated.

# Second go: the film frames (n25 to n29)
83 frames came after I had finished. I took how two of the films are built, not their pictures: H2O (Steiner, 1929) is a decoder, since water breaks up what it shows; Le Retour a la raison (1923) records only what covers the light.

## 10. Water (`r13_photo_water`, `r13_photo_12`)
Read: Stilwell 1969, the sea's slopes from one photograph, because brightness goes with slope (https://data-ww3.ifremer.fr/BIB/Stilwell_Pilon_JGR1974.pdf ; search summary, not the whole paper). Longuet-Higgins 1960 on the images a moving surface makes and unmakes (https://data-ww3.ifremer.fr/BIB/Longuet-Higgins_JOSA1960a.pdf ; summary).
Built: one frame is read as slopes, integrated to a water surface, run on in time by the deep-water wave law, and used as a mirror. A line seen in it is a level set, so it can break into rings. The dragged floor can never do that.
Checked on invented water photographed once: height read back r = 0.996, and 0.977 one second later. With the wave direction guessed wrong: 0.249. **A real frame does not say which way the waves run or how large they are; I assumed both. So this is a possible future of that water, not the true one.**
- n25: a fence in that water, each post looked at a tenth of a second after the last. First try too grainy (film grain read as ripples); smoothed. Expected rings everywhere, got ropes: the slanting twists are wave crests met by one post after another. The file name says a minute; it is 13 seconds.
- n26: where the two performers stood over their films, hung up as two bent posts and seen in the water. Expected wobbly posts. Quick crossings became coastlines, and waiting became standing cloth.

## 11. Lamps (`r13_photo_13`)
Three pens, each a lamp in its own place, each stopping in its own shadow. What lies on the paper leaves white; what floats splits into colours, wider with height; high things blur because lamps have size. Checked: a wire 50 mm up under a lamp of 0.4 throws its shadow at 120.0 mm, as it should.
- n27: a wire along one performer's walk, on the paper when the film begins, climbing for 41 minutes. The beginning is a clear white line, the end is weather.
- n28: the threads of n20, lifted as high as they had been carried from home. What nobody moved stays white and ruled. Expected a tidier picture; the middle burns out, as in an overexposed print. 31 564 pen lifts, 8.4 hours: the most laborious sheet.

## 12. The wrong order (`r13_photo_9`)
- n29: half a film in five chapters, danced into a net, then taken back chapter by chapter, but first chapter first. Checked with the right order: all of the net is back within 0.3 mm (99 % within 0.17). In the wrong order 81 % is, and the rest is off by up to 44 mm. An earlier run showed faint ripples all along the walk; those were my coarse steps, not the dance, and went when the steps were made finer. The first attempt (nine chapters, whole film, wider feet) had to be stopped: threads undone in the wrong order can stretch without end.

## After the second go
New here: a mirror that breaks lines; time as height; order made visible.
Least understood now: n26, for how much it looks like a place.
Ink: n26 has a few spots near 8 layers, too many. The others stay under 3.5.
Next: water and lamps together (shadows on a moving surface); more than one frame of the same shot, which would settle the direction of the waves; the films aligned by section is still open.
Wanted: two or three consecutive frames of any one H2O shot, from the same copy the frames came from. No licence stated there, so private study only.
