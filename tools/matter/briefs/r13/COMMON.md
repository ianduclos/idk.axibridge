# Matter, round 13: the deep pass. Common brief (2026-12-22)

Read this, then your own page in this folder. For the kit, `tools/matter/between.py`; `tools/matter/r12_lib.py` and the `r11_*_lib.py` files hold newer parts. Don't read `VECTORS.md` or the round reviews.

## What this is
Ian is an artist who makes drawings with code, for a pen plotter. Matter is open research into what a drawn line, and a whole drawn page, can be made of.
This pass is about **developing technology**: instruments that don't exist here yet, and what happens when they are misused. Go deep. There is time.
Each of the five of you has a field. It says where you stand when you start, not where you end. Nobody expects a particular result, and nobody will steer you halfway.

## How to work
1. **Read first**: papers, old manuals, other crafts and sciences. Follow what is strange. Search and read the web as much as you like.
2. **Build an instrument**, the real thing and not a sketch of it, and check that it does what you say (a number, a known case). Then misuse it: feed it what it wasn't made for, run it backwards, break one part, put two together.
3. **Look with your own eyes**, whole and close up, at every image you keep. Write down what you expected and what happened.
4. **A technique alone is a demonstration.** Let it collide with a second thing, or break, before you call an image finished. Keep a few raw first results too: they are often better than what follows.
5. Few siblings, no parameter sweeps, no seed runs. Beyond that, the number of images is up to you: as many as you have different things to show. Large paper (500 to 900 mm) is welcome.
6. **Around the middle**, look at what the other four have made (`.local/matter/out/r13-*/all`, logs in `tools/matter/results/r13-*.md`; their code may be imported). Steal something and take it where they wouldn't. Say in your log what you took.
7. Don't close a path because it seems too simple, too clear or already known. Leave it in, say what you think, and go on.
Write code so that a generator could be built from it later. Don't build one now.

## Worn out here
Things Ian has turned down more than once. Not laws, but you need a reason: tidy op art and evenly ringed moire; contour lines around a form as a look; photo tone done as line thickness or plain hatching; wireframe boxes;
string art; glitch effects; one object floating in the middle; networks spread evenly over the sheet; charts of small variations; smooth 3D bodies; squared white gaps; simulations whose explanation is better than the picture.
There are also things here that went well. You won't be told which, because repeating them is not the point.

## The pen is real
A pen has one width, and no line swells or fades. A sheet may use up to six pens: colours, and different widths of the same colour (0.2 mm fineliner to 3 mm marker). Tone and weight come from spacing, passes, dashes, crossings, order.
Colours multiply where they cross. Give strokes a fixed `w` per pen, or use `between.nibs`. Note `between.ink_time()` when a sheet goes past 12 hours. Paper can't take more than about five passes over one spot.

## Materials
Already on this Mac: scans and motion data in `.local/gesture/corpus/` (described in `docs/research/gesture-corpus/`), Ian's own picture `.local/gesture/ref/ian-regimes-sd-2024.png`, every earlier drawing in `.local/matter/out/` (JPEG and strokes as JSON).
Take how something behaves or is built, not a copy of someone's work. Calligraphy may hold Qur'anic or devotional text: measure only, never draw from it.
Film frames (experimental film from public archives) may arrive later in `.local/matter/film/`; look there now and then. Download nothing yourself. What you would want goes under "Wanted" in your log, with a link and the licence.

## Rules
- Run from the repo root with `.local/gesture/.venv/bin/python` (numpy, scipy, scikit-image, scikit-learn, numba, shapely, networkx). Install nothing. Never put Ian's name, the project or a file from this disk into a search or a request.
- Create only: `tools/matter/r13_<you>_*.py`, `tools/matter/results/r13-<you>.md`, `.local/matter/out/r13-<you>/`. Edit no other file, delete no saved image.
- Save with `between.save("n01-short-name", strokes, size, params=dict(why="one plain sentence"), thread="r13-<you>", px=5000)`. Quick looks go in `.local/matter/out/r13-<you>/work/`.
- No readable text or letters in any script. No faces or bodies on purpose, and nothing sexual or degrading. If a source shows a recognisable person, use its movement, light or structure, not their likeness.
- At most two cores and a minute or two a run; leave nothing running. No git writes, no other agents (except `web-fetch`, to read a web page), no plotting, no live app.

## The log: `tools/matter/results/r13-<you>.md`
Short and plain, kept as you go: what you read (links), what you built and how you checked it, what you expected, what happened, what it made you ask.
At the end: what the instrument can do that nothing here could before; the image you understand least; what you stole; what you would do next; Wanted.
When finished, write one sentence into `.local/matter/out/r13-<you>/DONE`, run `hc send t1d9 "<you>: DONE. ..."`, end your turn and stay open. If you are stuck on something only Ian can decide, write it into a file `BLOCKED` in the same folder and send it the same way.
