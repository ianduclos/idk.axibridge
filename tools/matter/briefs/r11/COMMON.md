# Matter, round 11: five lines of flight. Common brief (2026-12-22)

Read this, then your own page in this folder, then `tools/matter/between.py` (the kit) and `tools/matter/under_gen3.py` (where we are).
Don't read `VECTORS.md`, the round reviews, or the other helpers' pages.

## Where we are
Ian is an artist who makes drawings with code, for a pen plotter. Matter is open research into what a drawn line, and a whole drawn page, can be made of.
The current line of work: several colour pens draw the same dense sheet of lines; hidden things move, gather, roughen or empty it, a little differently
for each pen, so colour and form appear where the pens disagree; sometimes a black drawing comes out of it.
Look at these, full size: `.local/matter/out/under3/all/seed-009.jpg`, `seed-012`, `seed-014`, `seed-001`, `.local/matter/out/between-f/all/f01-melting-rope.jpg`.
It works, and it has begun to repeat itself. **You leave from there and find new territory.** Five of you go, each in another direction.

## What "new territory" means
A kind of drawing that the current generators could not make at any setting. If someone who knows them would say "a nice variation", you are still at home.
Your page names a direction, not a destination: leave it as soon as something odder shows up. Being lost for a while is part of the work. Playing safe is the only real failure.

## How to work
1. **Look outside first**: other fields, crafts, papers, machines, odd corners. You may search and read the web. Look at your own images with your own eyes (Read), whole and in close crops.
2. **One question at a time**, one whose answer you can't predict. Write what you expect before running it, then what happened. The next question comes from the difference.
3. **Follow the anomaly.** If you were right twice in a row, change direction.
4. **At most three images per question**, and never siblings, sweeps or seed runs. 12 to 18 images in all, each a different kind of thing. Keep the first honest result as well as the improved one.
5. **Then make pages, not demonstrations.** By the end, at least five of your images should stand alone as whole drawings on large paper (500 to 900 mm): a composition someone would stay with,
   not a sample of a technique. Two or three things going on and holding together beat ten.
6. Write code so that a generator could be built from it later (functions with seeds and parameters), but don't build one now.

## The pen is real
One pen has one width. No line may swell or fade by changing width. Tone and weight come from what a pen can do: spacing, passes side by side, going over again, dashes, crossings, order of colours.
Give strokes one width per pen (0.3 to 0.8 mm), or make them with `w` as a function and pass the result through `between.nibs(strokes, nib)` before saving. Colours multiply where they cross, as real ink does. At most five pens a sheet.
`between.ink_time()` gives a rough idea of the drawing time; mention it if a sheet goes past 12 hours.

## Materials (use, break or ignore)
The kit: `between.py` and what the later files add (`between_f.py` melt, weather, chimera; `between_g.py` texture, gatherer, insect, land). The Gesture hands: `between.hand(name, seed, length, box)`.
Earlier drawings: `between.old("thread/name")`, from `.local/matter/out/`. Scans and motion data in `.local/gesture/corpus/`, described in `docs/research/gesture-corpus/`: take how something behaves or is built, never a copy of its forms.
Calligraphy there may hold Qur'anic or devotional text: measure only, never draw from it.

## Rules
- Run from the repo root with `.local/gesture/.venv/bin/python`. Download and install nothing; if something would really open a door, write it under "Wanted" in your log. Never put Ian's name, the project or any file from this disk into a search or a request.
- You may create only: `tools/matter/r11_<you>_*.py`, `tools/matter/results/r11-<you>.md`, `.local/matter/out/r11-<you>/`. Never edit any other file.
- Save with `between.save("q03-short-name", strokes, size, params=dict(why="one plain sentence"), thread="r11-<you>")`. Quick looks and crops go in `.local/matter/out/r11-<you>/work/`. Never delete a saved image.
- No readable text or letters in any script. No faces or bodies on purpose, and nothing sexual or degrading.
- One heavy process at a time, at most two cores, about a minute a run; leave nothing running.
- No git writes, no other agents, no plotting, no live app.

## The log: `tools/matter/results/r11-<you>.md`
Short and plain, kept as you go. For each question: what I looked at (links) / the question / what I expected / images / what happened / what it made me ask.
At the end: what territory this is, in two sentences; the image you understand least; what you'd do with another day; Wanted.

## Halfway stop
After 5 to 8 images, run `hc send t1d9 "<you>: ..."` with your most surprising finding and where it pulls you, in two or three sentences. Then **end your turn and wait**; the lead looks at everything and answers.
When finished, write one sentence into `.local/matter/out/r11-<you>/DONE`, send "<you>: DONE", end your turn and stay open. If blocked, say so the same way.
