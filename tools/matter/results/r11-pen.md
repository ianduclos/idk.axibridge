# r11 pen: the pen itself

Images: `.local/matter/out/r11-pen/all/`. Code: `tools/matter/r11_pen_*.py`. Times are `ink_time` guesses; pen changes are not counted.
**What I assume about ink:** colours multiply where they cross; a line keeps its width at any speed; ink dries before the next pen comes; nothing spreads. None of it tested on paper.

## Looked at first (search results and abstracts only, no full papers)
- Fossil feeding trails, drawn by a computer with an x-y plotter in 1969: [Raup and Seilacher](https://scilit.com/publications/8c16c586db14881b885fc6a8169b3430). The rules I use (stay near the old trail, don't touch it, turn back) are the commonly told ones; I could not check them in the paper.
- Yarn dyed in stretches, and why it makes argyle only at some row lengths: [Predicting Planned Pooling Patterns, Bridges 2024](https://archive.bridgesmathart.org/2024/bridges2024-361.html).
- Trodden paths: [active walker model](https://arxiv.org/abs/cond-mat/9806097), [trails and detours](https://arxiv.org/pdf/2611.04346).
- Ploughing and embroidery: searched, little that helped.

## q01 If one line changes colour every so many mm, what does a detour at the top do to the bottom?
Expected: two hidden shapes, seen as wiggles, that throw a slanted shadow over everything after them.
`q01-yarn` (305 m, 2.2 h). The shapes hardly matter. Every row they touch turns into thin stripes over the *whole* width; below them, where all rows are equally long, the page suddenly makes huge calm diamonds.
Made me ask: then the length of the row is the picture. What if the outline is all there is?

## q02 Can an outline alone decide everything inside it?
Expected: calm eyes where the row length fits the colour cycle, noise elsewhere.
`q02-silhouette` (312 m, 2.4 h). Right. Two eyes, at two different heights, and long flames leading to them, like ikat. The thing drawn is not hidden anywhere: change its outline at the top and every colour below moves.
Right this time, so I left it.

## q03 Four pens with one rule and different habits: who gets the paper?
Rule: stay beside whatever is drawn, never touch it, turn back after your own distance (black 130 mm, blue 40, yellow 300, red never). Lift and land nearby when stuck.
Expected: an even mixture. First version trapped itself within 2 m of line; it needed to look about 10 mm ahead.
`q03-grazers` (124 m, 1 h). Not a mixture: countries. Each habit makes its own cloth, and pens that came later take over the edges of earlier ones, so two early straight runs still shape the whole middle.

## q04 One pen circles a black drawing; colour by distance
Expected: spokes of colour, bending outwards.
`q04-round-and-round` (154 m, 1.1 h). Bands and sectors, weaker than spokes. The surprise: the pen went to the edge of the sheet and also worked inwards, then found no landing place it liked and stopped. The untouched paper is the strongest shape in it. Offset lines round a figure are a known look; this one is the nearest to home.

## q05 A pen that prefers its own tracks, until the paper has had enough
One line runs 739 errands between 19 places. Trodden ways are cheaper; after about 9 passes they get dearer again. Colour is time: yellow, red, blue, black.
Expected: a road map with thick roads and braids.
`q05-errands` (260 m, 1.9 h; in principle one line per colour, saved as 739 legs). It grew a body. The soaked middle pushes every later era outwards, so age lies in rings, and the last black passes draw an outline nobody asked for. A few yellow lines from the first minutes, never used again, cross the empty parts.
Weak: the straight parts fall into 45 degree directions, an artefact of the grid. Where the places meet, over 100 passes land on one spot: real paper would tear. The places need a landing ring, or a limit.

## q06 A rule about crossing that goes in a circle
Red stops at blue, blue at yellow, yellow at red; the pens take turns.
Expected: one colour wins in each region.
`q06-may-not-cross` (252 m, 10,486 lifts, 3.1 h). No winner. By eye, nearly every small patch holds two colours and shuts out the third, so it becomes a cloth of orange, green and violet parallelograms. True and neat, and a swatch: no composition.

## Note
`q03` and `q04` were drawn before I seeded the random numbers inside the compiled code. Their strokes are saved, but the scripts will not draw exactly the same sheets again. Seeded since, and checked: two runs of q03 gave the same file.

## Where it pulls (halfway)
The drawings that surprised me have a **history**: what the pen did early is still deciding things at the end (q01, q03, q05). Nothing is hidden under the sheet; the drawing is its own past.

# Second half (after the lead's answer)

## q07 A harsher outline: bay, crack, slot, hole, all on one thread
One thread goes to and fro through all parts at once and is used up only where there is something to sew. The crack is slanted but equally wide, so it should not disturb the row length.
Expected: calm areas that jump across the crack. A first outline looked like letters and was thrown out before saving.
`q07-one-thread-torn` (317 m, 2.6 h). Yes, and more: with the colour cycle set to the row length of the wide middle, the calm opens into large leaf-shaped fields that continue on the other side of the crack, while the hole and the bay break their columns into thin stripes in every part above and below. The cycle length matters a lot: 492 mm a row gave only stripes there, 524 this.

## q08 Habits as far apart as they go, a latecomer, land nobody takes
Expected: the pen that can hardly move stays a small knot.
`q08-latecomer` (132 m, 1.1 h). The opposite: turning back every 7 mm, always to the roomier side, makes a frill that travels further than anyone. The frills close off rooms, and the black pen, which comes after 84 m, fills only some of those rooms. It stops at 135 m because I stopped it, so the empty land is partly my choice.
Watch: a few small black spirals at the left could be read as eyes. Not meant.

## q09 Errands without the grid or star points; places that close and open
Own path search in 32 directions, landing grounds of 20 mm radius. Most passes in one 3 mm cell: 23 (it was 107, counted differently).
Expected: a ghost on the left, a new body on the right.
`q09-moved-away` (330 m, 2.4 h). Yes. What I did not foresee: black, the colour of the change itself, becomes the hinge between the two. A bit too clear, almost a diagram of its own story.

## q10 The errands' tracks as walls, one grazer beside them, colour by distance
Expected: each room makes its own colour rhythm.
`q10-rooms` (181 m, 1.4 h). No. Laps following a wall are too uneven, the colour becomes confetti, and the page falls back towards contour lines. Kept as the honest first result.

## q11 The same walls, but the thread sews the rooms to and fro
`q11-sewn-rooms` (199 m, 1.8 h). Now the walls set the row and the row sets the colour. With thread to spare it looked like stained glass; with 160 m it runs out in the middle of the last room, and that hard edge is the best thing in it.

## q12 Two lives
Red turns back after 6 mm when young and 420 mm when old, black the other way round.
Expected: two textures mixing in the middle.
`q12-two-lives` (159 m, 1.4 h). They hardly mix. Black's early long runs make one hard diagonal that divides the sheet for good. Age can be read from the texture alone.

## q13 What does the machine draw in the air?
Only the pen-up journeys of q07, colour by colour, with the same four pens.
Expected: mud, three colours everywhere.
`q13-the-air` (237 m, 1.9 h). Not mud. The big fields come back paler, and the crack and the hole, the only empty places in q07, are now the most solid things on the page, because every pen has to cross them. Jumps under 6 mm are left out. It assumes each colour is drawn in the saved order; a plotter program that sorts its lines would make another drawing.

## At the end
**Territory:** drawings that are made of their own past: the route, the length of thread used and the order of arrival decide the form, and nothing is hidden under the sheet. One small cause (a hole, a wall, a turning distance) acts far away from where it is.
**The image I understand least:** `q13-the-air`. It is a complete drawing that every plotted drawing already contains.
**Strongest pages, to my eye:** q07, q13, q12, q08, q11. Nearest to home: q04 and q10.
**With another day:** q07 and q13 as a pair, or on one sheet with the air in a single pen; the air of a hand drawing; the frill as a wall-maker for sewn rooms; a thread whose colour lengths themselves change with age.
**Not tested:** anything on paper. Dense sewing puts 0.8 mm lines 1.05 mm apart, so a wet pen may close the gaps, and each colour is one full pass whose registration must hold to about 0.3 mm.

## Wanted
- One small paper test: 100 x 100 mm of q07 with real pens, to see whether the crossed fields mix or go muddy.
- A way to keep line order through to the plotter, since here the order is the drawing.
