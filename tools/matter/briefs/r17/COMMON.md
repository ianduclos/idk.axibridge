# Matter, round 17: common brief (2026-12-23)

Read this, then your own page. Don't read `VECTORS.md`, the round reviews or the other helpers' pages: they would make you all alike.

## What this is
Ian is an artist who makes drawings with code, for a pen plotter. Matter is open research into what a drawn line, and a whole drawn page, can be made of. For this round Ian said: **"i want to focus on making everything more sexy"**, and asked for "a long, intense, explorative, token burning, non-redundant run", "open ended too".

Sexy here is about form: a drawing you want to run your eye along, that has nerve, pressure, slowness and speed, that shows a part and holds a part back. It is not about sexual subject matter. No bodies, no erotic images, no faces.
Ian sent five pictures as abstract inspiration, "dont copy these". You don't get to see them, on purpose. What the lead sees in them, as a guess and not a recipe:
- heavy against thin: a dense black limb ending in a bulb, beside a nervous line that hardly touches the paper;
- contours that swell, taper and turn, and shapes that lock into each other until ground and figure trade places;
- covering: a layer that half hides another, a veil, a torn edge, an older drawing still showing through;
- a stiff ribbed order that catches something soft smeared across it;
- colour that ignores the contour it was meant for;
- a skin that stops, and the mechanism under it.
And in all of them, decisions: few things, large, sure of themselves, next to a small rude detail.

Ian's notes on the last trials (`.local/matter/out/r16-cross/all/`, look at them):
- a01: the calm left half, where straight stripes meet the gesture, "this part is super nice. rest the glitch is kinda lukewarm".
- a02: "i dont like those thick lines when they dont modulate their thickness, which you definitely could considering its negative space. and do it in a very sexy manner".
- a03: "nice. getting there."
- a04: "i like this better in black, and either remove the lines and have them only inform the composition, or integrate them more, without spacing".

## The pen is real
Every sheet is A2, made with pens one can buy, one width per pen. **Look and save only through `tools/matter/r14_lib.py`** (`look`, `save`), which refuses what a pen can't do. `tools/matter/r17_lib.py` is this round's drawing kit on top of it; read its first lines. `show()` gives a sheet with close-ups in one picture. A first trial with it is `.local/matter/out/r17-lead/work/one-all.jpg`.
- **A pen can't swell, but the paper between strokes can, and so can a filled area.** That is new, and it is the main tool of the round.
- Ink is transparent: crossings darken and mix, light pens first. No opaque paint, no paper-coloured ink. Round stroke ends. Gaps under about 0.1 mm close.
- About 4 passes on one spot, more only on small areas. Past 12 hours of drawing you need a reason. `faceted` near 0 when a curve is meant as a curve.
- Never another renderer, not even for a quick look.

## How to work: long, and never twice
- There is no quota and no list to finish. Follow what pulls you, leave your starting page when something better turns up, and say so in the log. A long run means many different questions, not many versions.
- **The ledger**, `.local/matter/out/r17-ledger.md`, is shared by all helpers. Before each question, read it, then append one line with `>>`: your name, the question, and in a few words what the sheet will be. If somebody has already asked it, ask another. Never edit other lines.
- One question at a time: expect, code, look, judge, and let that make the next question. No parameter sweeps, no siblings, no second palette of the same sheet.
- Look with your own eyes at every try, whole and close up. After each, ask: would I look at this for a minute? Where does my eye go, and is there a place it wants to stay? What is timid here? Then change the drawing, not a parameter. Most tries should be thrown away; three to six passes on one good idea is normal.
- Composition is part of the drawing: scale, where it sits, what is cropped, what is left empty. A rectangle of rows with an even margin is a default. So is one object in the middle. Break them when it helps.
- Large and sure beats many and busy. Then one thing that is not explained.
- Gesture Studies hands (`hand(name, seed, length, box)`; names in `between_f.HANDS`, more in `axibridge/sources/_gesture_studies/library/`) are real gestures and better than noise or sine curves. `silk` calms them. You may draw your own curves too. A hand can also stay invisible and only steer.
- Known refusals: "pen plotter art cliches decorative and boring" (flat bright shapes, ribbons, dot moires), "memphis pastiche", "bit too clean", "cliche computer art wow its melting", smooth 3D satin, contour maps, glitch, busy all-over chaos, tangles, lines that run to the paper's edge for no reason, a method that is the only thing to see.

## Keeping
Save only what you would defend. Five strong sheets beat twelve. Names `a01-short-name` and so on, thread `r17-<you>`. Say plainly in the log what you are unsure of.

## Rules
- Run from the repo root with `.local/gesture/.venv/bin/python`. Install nothing. Use the web only to read; never put Ian's name, the project or a file from this disk into a search or a request.
- Create only `tools/matter/r17_<you>_*.py`, `tools/matter/results/r17-<you>.md`, files in `.local/matter/out/r17-<you>/`, and your lines in the ledger. Edit nothing else; if a shared file is wrong, say so in the log and work around it. Delete no saved sheet.
- Six of you share one computer: one heavy process at a time each, about a minute a run at most, set `NUMBA_NUM_THREADS=2 OMP_NUM_THREADS=2`, leave nothing running. No git writes, no other agents, no plotting, no live app.
- No readable text or letters on a sheet, nothing sexual or degrading.

## The log: `tools/matter/results/r17-<you>.md`
Short and plain: each question, what you expected, what happened, what it made you ask, the sheets. At the end: the sheet you understand least, the best thing you could not finish, sheets risky for the paper.
When you feel the first long stretch has given what it has, write one sentence into `.local/matter/out/r17-<you>/DONE`, end your turn and stay open: the lead will look at everything and come back with a second stretch. If only Ian can decide something, write `BLOCKED` there instead.
