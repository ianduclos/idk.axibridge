# Matter, round 14: common brief (2026-12-23)

Read this, then your own page in this folder. Don't read `VECTORS.md`, the round reviews or the other helpers' pages.

## What this is
Ian is an artist who makes drawings with code, for a pen plotter. Matter is open research into what a drawn line, and a whole drawn page, can be made of.
Each of the four of you takes up one thing Ian has asked for. Your page quotes that request. It is where you start; where it goes is yours. Nobody will steer you halfway.

## The pen is real, and it is part of the drawing
Every sheet is A2 and made with pens one can buy. **Look and save only through `tools/matter/r14_lib.py`** (read its first lines): `look()` for quick pictures and close-ups, `save()` for a sheet to keep. It refuses what a pen can't do.
Don't use `between.draw`, `between.save` or any other renderer, not even for a quick look: they flatter. Older code builds geometry on other paper sizes in other widths; design at A2 with a real pen from the start, and don't shrink a finished sheet.
- Ink is transparent. Where pens cross, or one comes back over itself, it gets darker and the colours mix. Pens go down light to dark. No opaque paint, no paper-coloured ink.
- Strokes have round ends. Short dashes become dots. Gaps finer than about 0.1 mm close up.
- What the pen does to a drawing (stacked ink, dashes, dots, gaps closing) is material. Work with it; don't tidy it away.
- Paper is assumed to take about 4 passes on one spot. Above that is your risk to take knowingly on a small area, not over a whole sheet. Say so in the log. Past 12 hours of drawing you need a reason.
- No line may run to the edge of the paper only because the construction needs it. Curves are to be smooth when they are meant as curves: enough points, at most about 0.5 mm apart on a bend (`faceted` in the report near 0), but no more points than that on straight runs.

## How to work
1. Look at the starting sheets first, with your own eyes, whole and close up.
2. **One question at a time**: write down what you expect, code it, look, write what happened, and let that make the next question. An experiment is a different question, not another seed. No parameter sweeps, no runs of siblings.
3. Look at every image you keep, whole and in at least one close-up, before you keep it.
4. A sheet should stand as a sheet when it comes out: composition, edges and empty paper included. Keep a few raw first results too; they are often better than what follows.
5. Don't drop something because it seems too simple, too odd or already known. Keep it, say what you think, and go on.
6. About 10 to 20 kept sheets, all different in kind. Fewer is fine. Write code so that a generator could be built from it later; don't build one now.

## Rules
- Run from the repo root with `.local/gesture/.venv/bin/python` (numpy, scipy, scikit-image, scikit-learn, numba, shapely, networkx). Install nothing. Use the web only to read; never put Ian's name, the project or a file from this disk into a search or a request.
- Create only `tools/matter/r14_<you>_*.py`, `tools/matter/results/r14-<you>.md`, and files in `.local/matter/out/r14-<you>/`. Edit no other file, `r14_lib.py` included (if it is wrong, say so in the log and work around it). Delete no saved sheet. Earlier code may be imported.
- At most two cores and about a minute a run; build at low resolution first, and leave nothing running. No git writes, no other agents, no plotting, no live app.
- No readable text or letters in any script. No faces or bodies on purpose, nothing sexual or degrading.

## The log: `tools/matter/results/r14-<you>.md`
Short and plain, kept as you go: for each question what you expected, what happened, what it made you ask, and the names of the sheets. At the end: the sheet you understand least, what you would do next, and which sheets are risky for the paper.
When finished, write one sentence into `.local/matter/out/r14-<you>/DONE`, end your turn and stay open. If only Ian can decide something, write it into a file `BLOCKED` in the same folder instead.
