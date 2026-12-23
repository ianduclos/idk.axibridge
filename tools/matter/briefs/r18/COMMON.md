# Matter, round 18: common brief (2026-12-23)
Ian on round 17: **"next round, lets build compositions with 3-5 of these shapes, using similar aesthetic criteria for the initial line references, and limit to 4 pens"**.

## What he marked
- **Love:** `r17-cover` t02 (a skin that let go), t03 (the scrape was there before the break), t04 (two skins and the one between); `r17-skin` t01 (stands on a needle).
- **Good:** `r17-skin` t03, "super nice . dont like the threads falling outside the shape. inner ones are ok"; `r17-swell` t04 (forced through a neck).
- Something: `r17-limb` t02, `r17-swell` t03, `r17-free` t02. Meh: `r17-rib` t03, `r17-free` t03. **No:** both sheets that were only surface (`r17-swell` t02, `r17-limb` t01).
Look at these again, all of them, in `.local/matter/out/r17-*/all/`.

## The task
Every sheet: **three to five shapes, four pens at most** (a pen is one colour in one width). `tools/matter/r18_lib.py` refuses more; look and save only through it.
"These shapes" means their kind: outlines that come from what a material went through, with a real surface. Make new ones with the tools of round 17 (`r17_cover_crack.py`, `r17_cover_paint.py`, `r17_skin_hide.py`, `r17_skin_pile.py`, `r17_swell_mix.py`, `r17_free_taut.py`, `r17_free_c4.py` and the others; import them, whoever wrote them). Don't paste last round's sheets together.

## The criteria, now for the whole sheet
They were read from the line drawings Ian pointed at (`tools/gesture/results/hybrid_hands-drift.jpg`, `-chainctx.jpg`). **The intent only: no line, seed, recipe or outline of theirs, and nothing recognisable from them.**
- The composition changes temperament: one part slow and sure, another nervous, another stubborn. The change is sudden.
- Extreme difference of size: one shape may be cut by the paper on two sides, another no bigger than a fingernail, and the small one matters.
- Tension between shapes, not only inside them: pressing, nearly touching, wedged, hanging on by a point, holding another off. The paper between them is as sharp as they are.
- One dead straight run somewhere.
- Lopsided, but it stands. It nearly makes one thing out of its parts, and doesn't. Not an animal, a face, a tool, a landscape.
- Every end does something.
Not a collection: if one shape can be taken away without loss, take it away. Not spread evenly, not centred, not all the same size, not one texture on all of them.

## Why last round came out
Ian: **"yeah came out good cause the compositions are good and use a proven method"**.
So: no new technique this round. Use what already gave loved sheets (outlines from cracking, pulling, squeezing, tightening arcs; the paint, pile and mixing engines) and put your whole effort into the composition. If you find yourself building an engine, stop.

## Four pens
The same four inks have to make every shape, so what differs is how they are laid: which one stays away, in what order, how dense, what mark. That is where unity and difference come from. Choose four that make good dirt together. Last round was nearly all rust, ochre, plum and near-black: find other fours, and note yours in the ledger. A sheet may use fewer.

## Lessons to keep
- What was loved most: a surface with a history of its own (painted, scraped, dried), and an outline that cuts it without asking. Colour and marks run on across cracks and overlaps.
- Everything over everything goes black. Let inks push each other aside.
- Not only short hairs: fur was the tic of the round.
- Nothing may hang out of a shape. Texture yes, never ruled rows. Soft and lost edges where they have a reason, sometimes hardly there.
- Ink over 4 passes: at most about 5 % of the inked area, no spot above 10.

## How to work
1. **Layouts first, plainly.** `L.plain()` shows flat silhouettes. Make many, look at them together, change them by eye, throw nearly all away. Put your best three to six side by side in `.local/matter/out/r18-<you>/PLAIN.png` and go straight on; the lead may show them to Ian. A word from Ian may come at any time and goes first.
2. Then give a body to the ones that survive. Look at every try whole and in 60 x 45 mm crops at full size. Change the drawing, not a parameter.
3. The ledger `.local/matter/out/r18-ledger.md`: read it before each new composition, append one line with `>>` (name | what the shapes do to each other | which kinds | the four pens). If it is taken, do another.
4. Three to five sheets you would defend. Names `a01-...`, thread `r18-<you>`.

## Rules
As in round 17: repo root, `.local/gesture/.venv/bin/python`, install nothing, web only to read and never with Ian's name, the project or a file from this disk; create only `tools/matter/r18_<you>_*.py`, `tools/matter/results/r18-<you>.md`, files in `.local/matter/out/r18-<you>/` and your ledger lines; edit nothing else, delete no saved sheet; one heavy process at a time, about a minute a run, `NUMBA_NUM_THREADS=2 OMP_NUM_THREADS=2`; no git writes, no other agents, no plotting, no live app. No text on a sheet, no bodies or faces, nothing sexual.
Log as before: short, plain, honest about doubts and about risky paper. When it has given what it has, write one sentence into `.local/matter/out/r18-<you>/DONE` and end your turn.
