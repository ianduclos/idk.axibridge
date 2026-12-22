# stats: counting as a material (round 13)

## Read
- Texture by looking for the most similar surroundings (Efros and Leung 1999), https://people.eecs.berkeley.edu/~efros/research/EfrosLeung.html
- The same for strokes, element by element (Barla and others 2006), read as text from the PDF: https://research.autodesk.com/app/uploads/2023/03/stroke-pattern-analysis-and.pdf_rec4Yp6nwts1suIhl.pdf . They treat a stroke as one finished element and need an even spread of neighbours. Nothing is drawn in time.
- Curve Analogies (Hertzmann and others 2002), abstract only: https://diglib.eg.org/handle/10.2312/EGWR.EGWR02.233-246
- Shuffling DNA while keeping the exact count of every short word (Altschul and Erickson; uShuffle 2008), https://pmc.ncbi.nlm.nih.gov/articles/PMC2375906/
- Different structures with the same set of distances, homometric (Patterson 1939 on), https://en.wikipedia.org/wiki/Homometric_structures
- Julesz's textures that agree in second- and third-order statistics and still look different, https://escholarship.org/content/qt29c2b966/qt29c2b966.pdf (search summary only)
- What happens when a model learns from its own output (Shumailov and others 2024), https://arxiv.org/abs/2305.17493 (search summary only)

## Built: `tools/matter/r13_stats_lib.py`, checked by `r13_stats_check.py` and `r13_stats_w2.py`
1. **euler_shuffle.** Another line with exactly the same number of every k-long movement. Checked for k = 2, 3, 4, 5: counts of k-long words identical, counts of longer ones not, every element moved.
2. **untidy_sort.** The same turns, sorted from left to right inside windows. Fully sorted, every hand I tried (ingres, matisse, fly, dancer) becomes two spirals joined by a stroke. Expected a curve, did not expect one so near to ornament.
3. **same_echo.** Two drawings with exactly the same autocorrelation: marks at places, and marks at the places turned half round. Checked: difference 4e-16; the same marks scattered freely differ by 0.95. (First check said 0.21: my rounding, not the theorem.)
4. **Seen, the pen that has been here before.** A drawing is learned as a list of moments in the order they were drawn: 16 whiskers feel the older ink round the pen and how it runs, plus its own last 18 steps. To draw, the pen finds the most alike moment and does what was done then. Every step it makes was once made; only the order is new.
   - Known case: rows 6 mm apart come back 6.00 mm apart on an empty sheet.
   - Against me: asked only to guess the next turn of an unseen part of a hand, the whiskers make the guess worse (0.094 with them, 0.046 on its own steps alone, 0.092 by chance). They are no use as prediction there.

## Log
(Instruments 5 to 7 came out of the work and are described where they appeared.)

**a, the pen that has been here before** (`r13_stats_a.py`). First tried on eight old drawings, 15 cm each: it draws relatives of them, not copies. It jumps to another place in its memory at 12 to 38 % of its steps.
- **a01** a memory of one knitted sheet, on empty paper. Expected patches of knitting. Got bodies: the source has rows lying against rows, so wherever the pen comes back to its own work it knits onto it. It also learned the hole in the source, and makes black knots of it.
- **a02** the same pen with no feeling on its left. Expected drawings that lean. Got an even scatter. Not kept.
- **a03** seven heirs, each learned only from its forerunner's strip. Expected a collapse into one movement, as with language models. That did not happen in seven steps; one long arc and one toothed curl are handed down and grow common. Seven is few.
- **a04** two pens, two memories, one sheet. Black can only take the red lines for knitting, so it uses them as a frame to hang on.

**b, counting and carrying** (`r13_stats_b.py`). **6. first_said**: a passage that was made before (within 0.8 mm, turned or not) is carried back to where it was first made.
- **b01** the knitted sheet: 2063 passages leave. What stays is the damage round the hole, and a margin.
- **b06** a rope drawing: 602 passages come down to 4 places, one of them used 450 times. Laid side by side, the counts turn into slabs. The drawing contains its own bar chart and does not look like one.
- **b04** an old drawing cut at its crossings, the turns inside each piece put in order. Red: pieces that could not be sorted without losing their ends (left as they were). The skeleton stays readable, the temper is another person's.
- **b05** one mark, turned half round in some places, so that the echo of the mark is unchanged. Expected a visible area. Only its EDGES show, as light and shade, as if raised. Inside and outside have the same grey. Honest limit: the equality is exact for a whole set turned together, not for a sheet of both.

**c, never the same movement twice** (`r13_stats_c.py`). **5. never_twice**: a pen follows a path, but no run of five (or six) turns may ever be made a second time. Seven turns, runs of five: a stock of 16807. Checked by recounting: most often made, once.
- **c01, c02** asked for level rows. Expected growing noise. Instead there are three ages: level; curling and losing the row; then stammering, because only runs shorter than five are still free. 16786 of 16807 used.
- **c03** an old drawing traced in its first order. The early lines are calm, the late ones shake. Order of drawing becomes visible.
- **c05** two pens, one stock. Each spoils the other's future.
- **c07** threads from photo's stage, laid from the top.
- **The map** (`r13_stats_map.py`, `r13_stats_where.py`): 3583 earlier drawings, twelve plain measures (ink, lifts, bends, spread, unevenness, repetition ...). I looked for threes that never met although every two of them had. 96 such threes, many of them only geometry. The best real one: covers the whole sheet, very uneven, never repeats itself. **c04** (not saved) missed it. **c06** was aimed at it four times and comes to the edge, not in: repetition 0.40 where under 0.33 was needed. c01, which I did not aim, lies 0.64 from its nearest earlier drawing; 99 % of the earlier ones have a neighbour within 0.50. Going to the hole on purpose gave a politer picture than the rule that ignored the map.

**d, with what the others made** (`r13_stats_d.py`)
- **d01** the pen learned photo's danced-over threads and lays them again; a red knot by another hand is already there. Expected rows bending round it. The first rows are ruled, then one disturbance teaches the next, and rows end up all over.
- **d02** photo's loom by heart. It forgets the weaving and keeps the hanging threads. Raw.
- **d03** every remembered moment used once and only once (34706 of 34706). Second half in red. The fit gets four times worse towards the end, and the red goes round what the black left.
- The pen that does what was done at the LEAST similar moment: two clots. Not kept.
- d03's rule on a strapped machine: loose scatter, like the first tests. Not kept.

**e, film as permission** (`r13_stats_e.py`), two of the H2O frames each time as light and dark only.
- **e01** dark water: repeat as you like. Light water: never twice. At the top there is no picture, because the pen can still pay. Lower down it appears.
- **e02** two frames, two pens. It stammers although 81 % of the stock is untouched. I took it for a bug and looked: only 1.4 % of the states are dead ends, but every step from level into light goes through the same seven doors, and all seven are used. Bankruptcy by doorway.

**Paper** (`r13_stats_paper.py`): four sheets laid too much on one spot (b01 up to 140 passes, by a mistake in my cap; d03 20, a01 19, a04 14). They are kept as they came, and again as `...-for-paper`, where the pen lifts at four passes. They look the same. b01 for paper still has about 0.5 cm2 between five and six. c02 has 6 mm2 over five. All others are fine. No sheet passes 1.5 hours by the rough estimate.
I looked at every sheet whole, and close up at a01, b01, b04, b05, c07, d01, d03; the others only whole.

## At the end
- **New here:** drawing as a stock that is spent (never_twice, and memories used once), so that WHEN a line was drawn can be read on the sheet; a pen that reacts to foreign ink from what it once saw, with no rule for it written anywhere.
- **Least understood:** d01. I cannot say why the disturbance spreads instead of dying out, or why it leaves white bays.
- **Stolen:** photo's walked-over threads (n12 in c07, n20 in d01) and loom (n07 in d02). They are measurements of a stage there; here one is a debt and the other a habit.
- **Next:** never_twice with a living source, where someone's movement spends the stock; many pens with different stocks; heirs for a hundred generations; a drawing whose doors are chosen first.
- **It made me ask:** is a hand recognised by what it does, or by what it does twice?
- **Wanted:** strokes with real times from someone drawing for an hour without stopping. Every order in this folder is a program's order. Nothing found or checked; no link.
