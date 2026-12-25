# Matter: how the work is run

Matter asks what a drawn line could be made of. Separate from the gesture bank, and later its own bench.

## What counts as a result (Ian, 2026-12-22)

**Code that generates endlessly, offline, with parameters.** "im not interested in agents
drawing. im only interested in creating code to drive endless generations offline, even
better if parameterized." Images are evidence of what a generator can do. Agents may place
marks themselves only if it serves that: building a corpus, or standing in for Ian at a point where
he can step in later. No model calls while generating (the Mac's built-in viewer is local, so it is fine).

Each thread hands in `tools/matter/<thread>_gen.py`: `generate(seed, **params) -> (strokes, size)`,
deterministic, with a `PARAMS` dict (default, min, max or choices, one plain sentence each) of about
4 to 10 parameters that change what the picture *is*, plus a command line
(`--seed N --count K --set name=value`).

## The loop
1. **Briefs** (`briefs/`): one common brief, one short brief per thread. Threads share only `ink.py`.
2. **Helpers**: Opus 5.6 through `hc`, one per thread, side by side. They sketch in loose Python,
   look at their own images, change course, and write `results/<thread>.md` and a `DONE` file.
   Watch with `tools/matter/watch.py <threads>`.
3. **The lead looks at every image**, not only the finals, and writes its read before seeing Ian's.
4. **Review page**: `results/roundN.json` (read, picks, comments) + `review.py` -> a private artifact
   with every image, marks and notes.
5. **Ian marks and writes.** Notes live in the page's database, collection `notes`, id `<thread>__<image>`.
6. **Compare first**: `results/roundN-review.md` says where the lead was wrong, and `VECTORS.md` is updated.
7. **Next round** from the notes. What Ian keeps goes to Rust later, judged by eye, not bit parity.

## Rounds
| Round | Threads | Outcome |
|---|---|---|
| 1, 2026-12-22 | rope, fold, edge, tool, almost, errand, wild | 467 images. Tool and rope lead; the discarded solids and the contraptions were the surprise; wild and fold stopped. `results/round1-review.md` |
| 2, 2026-12-22 | xray, fill, contraption, liquid, nottext, volume, loose, outsider (Fable, same open brief as loose), vectors | 939 images, 16 generators, 192 unpicked seeds. Page: https://claude.ai/artifact/WfJUan9B1xMKwPYF1QL3Uu. Fill leads (14 of 24 loves), xray's clean contours next; volume killed, outsider and loose stopped. `results/round2-review.md` |
| 3, 2026-12-22 | five Opus/Fable pairs (surface, solids, mechanism, context, exceptions), then partners, themes and roles shuffled (`<theme>2`) | 2,089 different images, 15 generators, 180 unpicked seeds. Page: https://claude.ai/artifact/53MZ8GZEdzMfRJkfWLeBzu. 35 love, 83 good; Ian: "a bit of a fail", not exploratory. `results/round3-review.md` |
| 4, 2026-12-22 | six Opus helpers, research first: kimono (shape and fill), large, fitting, empty, crossing, free | 121 images, about 80 questions, no generators. Page: https://claude.ai/artifact/XnKWJWNF6f66QLuxf4oHbE. 1 love, 9 good. `results/round4-review.md` |
| 5, 2026-12-22 | between: several pens draw one sheet, hidden things move some of them. The lead alone, no helpers | 34 images, no generators. Kit `between.py`, probes `between_a/b/c.py`. Page: https://claude.ai/artifact/3pEkCkUcPCoZ5h6sC99dJA. 5 love, 13 good. `results/round5-review.md` |
| 6, 2026-12-22 | under the sheet: plain dense sheets on large paper, kept drawings, a depth map and a print hidden beneath, and fills used as fills. The lead alone | 13 images, no generators. Probes `between_d.py`, images in `out/between-d`. Page: https://claude.ai/artifact/71KQY2mew93usjy9Eq4qfe. 8 love, no refusals. `results/round6-review.md` |
| 7, 2026-12-22 | weight and moire: each request in the round 6 notes taken up. The lead alone | 12 images, no generators. Probes `between_e.py`, images in `out/between-e`. Page: https://claude.ai/artifact/Tq8o6qr9PetDEv5HCQHcYT. 2 love, 2 good, 1 no. `results/round7-review.md` |
| 8, 2026-12-22 | melting: shape and ground as one field, irregular moires; first generator of this line. The lead alone | 8 probes (`between_f.py`) and 12 consecutive seeds (`under_gen.py`), 20 images. Page: https://claude.ai/artifact/1T2ciudaQiLfV7puHK5hfn. 6 love (4 of them seeds), 5 good. `results/round8-review.md` |
| 9, 2026-12-22 | regimes: the line itself changes kind from place to place. The lead alone | 6 probes (`between_g.py`) and 12 consecutive seeds of the second generator (`under_gen2.py`), 18 images. Page: https://claude.ai/artifact/UamEvg7LatZDme8r5Tbgvv. 1 love, 8 good, 2 no. `results/round9-review.md` |
| 10, 2026-12-22 | a black drawing against a coloured ground, white areas fully empty. The lead alone | 16 consecutive seeds of the third generator (`under_gen3.py`), no hand-made probes. Page: https://claude.ai/artifact/WNmpGrcdZX2qPpqvGZNptG. 4 love, 8 good, nothing refused. `results/round10-review.md` |
| 11, 2026-12-22 | five Opus helpers, each leaving in another direction: layers, shape, pen, again, elsewhere | 75 images, [page](https://claude.ai/artifact/Godyokcnra9ddbxZHUjhVs). Logs `results/r11-*.md`. 5 love, 12 good; `results/round11-review.md`. Lead's order: shape, pen, layers, again, elsewhere |
| 12, 2026-12-22 | the lead alone, on Ian's two requests: slits (colour through black) and errands (pens sharing roads), and where they meet | 14 images, [page](https://claude.ai/artifact/JzymDJ2ddNbwhW9NT9U3gM). Code `r12_*.py`. 1 love (c02), 4 good; `results/round12-review.md` |
| 13, 2026-12-22 | the deep pass: seven Opus helpers build instruments, five by field (eye, photo, stats, machine, open), two on artists (Marden; Oehlen and Polke). No steering halfway; they could see and steal from each other. 83 film frames as an extra source | 123 images, 115 shown (8 are heavier twins of the paper versions), [page](https://claude.ai/artifact/NxdMs7UzJKUVmno2oz4bXu). Briefs `briefs/r13/`, logs `results/r13-*.md`, the lead's read `results/round13-lead-read.md`. 11 love, 12 good, 50 no; `results/round13-review.md` |
| 14, 2026-12-23 | real pens from the start: four Opus helpers, each on one request of Ian's (built: n12 larger and cropped; mixing: colour from stacked ink; fields: melting without swelling lines; solids: things with layered fills), no steering; the lead looked again at refused sheets through real pens | 69 new sheets and 20 old pairs, [page](https://claude.ai/artifact/MbKWMNNBDs6podNsNKte8V) (slug a6c17755-08c7-4271-bdaa-bebf022ad81e, note keys `r14-<helper>__<image>`, `r14-second__<image>`). Briefs `briefs/r14/`, logs `results/r14-*.md`, the lead's read `results/round14-lead-read.md`. 4 love, 12 good, 22 no (14 of them mixing); `results/round14-review.md` |
| 15, 2026-12-23 | six probes with algorithms borrowed from other fields (Tutte flattening, false loop closure, error diffusion, lossy compression, line labelling, seam carving); three Opus helpers, two probes each, no steering | 28 sheets, [page](https://claude.ai/artifact/NYTkniegAuUbVuUEYVGvfX) (slug ae747502-41d5-4b34-ba61-8d66156fee66, note keys `<image folder>__<image>`, so `r15-debt`, `r15-misread`, `r15-press`). Briefs `briefs/r15/`, logs `results/r15-*.md`, the lead's read `results/round15-lead-read.md`. 0 love, 2 good, 19 no; `results/round15-review.md` |
| 16 trials, 2026-12-23 | the lead alone, after Ian's note on round 15: the fine-row finish crossed with the logic of Gesture Studies; a gesture is never laid on the rows, the rows know about it | 4 sheets, [page](https://claude.ai/artifact/AVP9WY9mWrV8rMxKsVDo1F) (slug 4cd8b8ce-287b-49e6-9dae-bf07596fc966, note keys `r16-cross__<image>`). Code `r16_cross.py`, page data `results/round16-trials.json`.  2 good, 2 meh; `results/round16-review.md` |
| 17, 2026-12-23 | "more sexy": six Opus helpers with open pages and a shared ledger, steered live by Ian (diffusion; no texture or blending; shapes; don't copy) | 67 sheets, 13 on the [page](https://claude.ai/artifact/UrEvLbs1qW4b9KhvmosuqU) (slug e186c44e-5438-4331-87a0-faa785eca3bb, note keys `r17-page-<group>__<helper>-<image>`). Briefs `briefs/r17/`, logs `results/r17-*.md`, the lead's read `results/round17-lead-read.md`. 4 love, 2 good of 13; `results/round17-review.md` |

## Lessons
- Helpers dropped things Ian loved because they looked like exercises. So: raw probes count as results.
- A lead's ban ("no machine words") removed what Ian wanted. Prefer warnings to bans.
- Show everything. About half of what Ian kept in round 1 was not in anyone's finals.
- The page: pack contact sheets into one JSON per thread, not hundreds of files.
- Keep/drop is too coarse (Ian). New marks are being discussed with him.
- **Round 2, making the page.** Asking for generators changed the work: the lead could run twelve seeds nobody chose from each, and the finals flattered several generators. Those unpicked seeds are now a fixed part of the page (`unpicked.py`). The lead put 27 images back that helpers had left out of their finals.
- **Round 2, the page.** One-tap reactions, boxes drawn on an image, opened images remembered, the lead's comments closed until Ian reacts, ten near twins, ten round 1 sheets shown again to test the surprise measure. Desktop only (Ian, 2026-12-22). Large files go up in two uploads (64 MB each at most).
- **A shared habit to watch.** Five of nine helpers separately arrived at "the cause is hidden, the consequence is drawn". Good now, a formula if round 3 repeats it.
- **Round 2, after the notes.** 4 of the lead's 34 picks were loved. The lead still favours finished-looking sheets: pick from the first probes first.
- **Don't quote Ian's taste in the common brief.** One quoted line about repetition produced the same specimen grid in most threads. Give each thread its own material, and the shared brief only rules and method.
- **Five marks from round 3**: Ian asked for a step between love and something here, because "theres something here, but its not a piece yet". Now love, good, something in it, meh, no.
- **Round 3, pairs.** Briefs: `briefs/r3/`. Each pair kept a `talk.md`; `watch_pairs.py` reported who finished or stalled. Both halves together took about an hour and a half.
- **Round 3, the shuffle.** Each newcomer had to carry one piece of mechanism over and explain it. It worked where one piece gave the other a reason (surface2, solids2, context2), not where they only sat together (mechanism2). The lead's view, still to be tested on Ian's notes.
- **Round 3, pairs polish.** Two agents agreeing talk each other out of the bare and strange. mechanism2 tuned its best probe out of the generator's reach. Keep every probe's settings reachable by the final generator.
- **Round 3, the page.** Number and arrow keys didn't work in the large view before this round (focus was lost on opening). The same picture saved twice is now shown once. Three uploads.
- **Round 3's main failure (Ian): agents generated instead of experimenting.** Asking every pair to end in a generator and run it on many seeds made them settle early and print siblings. From now on: an experiment is one question in code, shown in a few images, then a different question. A generator is built only after Ian has chosen the experiment.
- **Count kinds, not images.** About 2,000 images held perhaps a few dozen kinds of drawing. A page should show each kind once, with siblings folded behind it.
- **Round 4, questions first.** Briefs: `briefs/r4/`. Each question: look outside the project, say what you expect, code it, at most three images, say what happened, let that make the next question. Helpers refuted their own claims in the log (empty's ownership measure, fitting's faulty solver, crossing's order of arrival). The lead thinks it worked; Ian's notes decide.
- **Round 4, the halfway stop.** After about half the images each helper stopped, the lead looked at every image and sent back a few lines (what is alive, what is a habit, one finding from another thread). In fitting and empty the second half was clearly stronger.
- **Round 4, controls.** A simulation needs a do-nothing run beside it. Fitting's first solver moved things nobody touched and had already produced a "discovery".
- **Round 4, a habit to watch.** Evenly ruled rows were the starting material in most threads. The next brief should give other starting material, without banning rows.
- **Round 4, the page.** `"cards": true` in the round JSON: every image large under its question, zoom with Z, 2600 px. One upload (42 MB). Don't rebuild and upload in parallel: the old file can go up.
- **After round 4 (Ian).** Less consistent than Gesture Studies, and early favourites were lost. The lead's reading: Gesture Studies shared one set of measured hands and one kit that grew; Matter restarted each round. So: one kit per line of work, marks and lines from the Gesture hands (`between.hand`, `between.snips`), and check each round what was kept earlier and never continued.
- **Round 5.** The first batch (invented angular marks on a full sheet) looked computed. The same effect with marks cut from the hands, or with a kept drawing as the sheet, looked drawn. The lead's eye only, until Ian's notes.
- **Round 5, corrected by Ian's notes.** The lead's reading above (hands as marks, drawings as sheets) was mostly wrong: all five loves are a plain sheet with a hand-made drawing hidden beneath, and most bare drawings in three pens were a no.
- **Page size.** Uploads stop at 32 MB a file: split a folder into sections with `dir` in the round JSON. `side` sets the image size for dense sheets.
- **Round 6.** The best round so far came from changing few things: a kept recipe (plain dense sheet, strong hidden drawing, large paper) and Ian's written requests taken one by one. The lead's picks matched Ian's loves for the first time.
- **Line weight** is in the kit: `pen(sheet, colour, w)` takes a function xy -> mm, saved per point as `v`. No plotter pen does this; a machine version needs several passes or several nibs.
- **Round 7.** One clean idea shown clearly is what the lead keeps picking and Ian keeps calling graphic design. Weight that copies a picture's tone is ordinary hatching.
- **Irregular moire**: bend the sheet with a Gesture hand blurred until unreadable (`weather`), and let each pen feel a different one. `melt` mixes blurs of one drawing across the paper, so it dissolves into the ground.
- **Upload limits**: 32 MB a file and 64 MB a call; send the rest in a second call.
- **Round 8.** First generator in Matter with loved seeds. It worked because it was built from things already loved, and shown as consecutive seeds with nothing left out.
- **Regimes** (`texture`, `stray`, `land` in `between_g.py`): change the sheet before any pen reads it, so all pens share the new texture and the colour effect survives.
- **Round 9.** The lead called it the strongest set; it got one love. More regimes on a sheet is not better. Dropping every other line leaves a comb that reads as maths; empty an area by fading line weight to nothing instead.
- **Round 10.** Since round 7 sheets were drawn with line widths no pen can make; Ian caught it. `between.nibs()` turns them into one real nib with side-by-side passes and dashes. Check that a pen can do it before showing it.
- **Round 11.** Five open directions with one halfway answer each gave the most varied round so far (lead's view, before Ian's notes). What seemed to help: a direction and not a destination, "what may the pen not do" as a rule, naming dead ends at halfway, and asking for pages afterwards. Limits taken from the pen (don't overfill a seam, don't cross wet ink) made some of the best passages.
- **Round 11, after the notes.** None of the lead's 19 picks was loved, and three of the five loves had been dismissed at halfway. Don't close a thread before Ian has seen it; at halfway push outward, don't prune.
- **Round 12.** Draw colour only where a slit shows it (39 h became 6 to 11). Three pens on the same roads make brown; let two meet at a time.

## Learned in round 13 (before Ian's notes)
- An instrument with a check (a number, a known case) and then misuse gave more unlike images than questions did in rounds 4 and 11.
- Seeing each other's work paid off: machine made photo's lines opaque, open stirred two tangles through machine's queue, marden sank open's tangle, stats learned photo's threads.
- Fields kept overlap low without narrowing anybody; "open" went furthest.
- The page now has deep zoom (`"deep": true` in the round JSON): full-size WebP files, loaded only on zoom. One artifact version holds at most 256 MiB in all; round 13 needed files 79 to 115 re-saved by hand at quality 38 to fit. For more than about 110 dense images lower the quality in `review.py` first.
- Film frames are pulled straight from the online copy with ffmpeg seeking; no film is stored. Two helpers asked for consecutive frames of one H2O shot; Ian has agreed only to single frames so far.

## Learned from Ian's notes on round 13
- The widest round gave the most loves since round 4, and the most refusals. Width works; the lead's picks don't predict (1 love in 44).
- Assume transparent ink, light to dark. No opaque paint unless Ian asks.
- Lines that run to the paper's edge only because the construction needs them have to go. Ian wants sheets "really good straight out of the box".
- `between.draw` flatters: square stroke ends, no darkening of a colour over itself, no ink spread, so gaps too fine for a pen read as opacity. Ian saw it; the lead first denied it. No new round is shown without an honest pen preview at A2.

## The synthesis (2026-12-23, asked for by Ian)
- One Fable agent read all 1,129 notes and measured 265 sheets through an honest pen at A2: `SYNTHESIS.md`, `REMAKES.md`, `results/catalogue.json`, `results/synthesis-log.md`. Page: https://claude.ai/artifact/D7zJBAzgko89CVhcKkwAEZ (slug 62276fc0-9f1a-4b46-ad9b-38ea7fea0576, note keys `syn-remakes__`, `syn-pens__`, `syn-dropped__`).
- **`real_pen.py` is the renderer for anything shown to Ian from now on.** `between.draw` only for sketching.
- Read `SYNTHESIS.md` sections 3, 4 and 6 before planning a round: loves that were dropped, requests nobody answered, mistakes.
- After each round: run `collect_notes.py` so the notes stay in one file.

## Round 14 (before Ian's notes)
- **`r14_lib.py` is the only way to look and save**: A2, pens one can buy, one width per pen, at most 8 pens, nothing within 8 mm of the paper's edge, drawn only by `real_pen`. Reuse it for the next round. None of the 69 sheets has a swelling line.
- Helpers got Ian's words only for their own request. It gave more unlike sheets than round 13 (lead's view).
- The four took 20 to 30 minutes side by side. Watching `DONE` files with `watch.py` (`hc run --no-notify`) keeps their messages out of Ian's input.
- Drawing the 168 refused sheets again: most only get darker. A tone measure misses what dashes do, so sheets with swelling lines were taken by hand.
- **After the notes.** Mixing was refused almost whole. Its brief said "not versions of c02" and asked for colour, so the helper left the fine lines the colour lived in. When Ian likes one quality of a sheet, keep what carries it.
- The lead noted "poster-like" and picked four mixing sheets anyway. When the lead names a known refusal, believe it.
- `results/all-notes.json` now holds round 14; the second look got no marks.

## Round 15 (before Ian's notes)
- A brief per algorithm: what it does in its own field, why here (Ian's words), where to bend it, what to watch for. "Push it once until it fails" gave usable sheets.
- The best results came from running an algorithm against its purpose (seam carving that inserts, flattening where one part refuses).
- Page groups are by probe, not by helper, so a group's name differs from its image folder (`dir` in `round15.json`).
- **After the notes.** The weakest round. An algorithm is not a subject: over a finished drawing or plain polygons it only shows itself. Give a finish a gesture and a relation to work on, and try it small before a round of 28.

## Round 17 (before Ian's notes)
- **Show one raw sheet early.** Every real turn came from Ian seeing something half done, not from a brief.
- **Shapes came when nobody drew them:** a hide pinned and pulled, a block ground by a drum, paint that cracks. Drawn curves were logos, taped cut-outs were worse, the old gesture lines were a copy.
- **Blending needs inks that push each other aside.** Everything over everything goes black. A colour can also be made by the pen that stays away.
- **Texture came when strokes stopped being rows:** each seeded alone, following a grain, ending where the ink is paid.
- A shared ledger stops repeats of a question, but one new word from Ian (diffusion) still sent five helpers to the same answer.
- When Ian is live, pass on only what he says to pass on.
- **After the notes.** Ian: "came out good cause the compositions are good and use a proven method". Next: compositions of 3 to 5 such shapes, four pens at most (`r18_lib.py` refuses more), no new technique.

## Round 18 (2026-12-23): compositions, four pens
- **How it ran.** Ian asked for compositions of 3 to 5 shapes (then 4 to 7) with at most four pens. First flat layouts, by four helpers and then by the lead: three plates, three misses. Then back to the method of the loved sheets: `cover` and `skin` made one sheet each, `cover`'s went to Ian raw ("i like it a lot"), and both explored for an hour. 30 sheets on the page; `results/round18-lead-read.md`. 7 love, 9 good of 30; `results/round18-review.md`.
- **Learned.** Flat layouts judged apart from their surface led nowhere: 'not really sexy', 'busy and random', 'not really there'. What worked was one event that makes outline, surface and arrangement together.
- **Learned.** One raw sheet shown early was worth more than plates of options.
- **Uploading a review page.** Upload everything `review.py` writes: `index.html`, `full/*.webp` and every `top-*.json`. The `top-*.json` files hold the pictures; round 18 went up without them and showed no images. Compare with `list_files` of the round before.

## Rounds 19 to 22 (2026-12-23): raw sheets, answers in words
- **How they ran.** The same two helpers (`cover`, `skin`), 7, 10, 9 and 12 sheets, opened raw with no page; Ian answered in a few lines. Reads and answers: `results/round19..22-*.md`, briefs `briefs/r19..r22/`.
- **Learned.** Small rounds with a word from Ian between them converged; each brief kept what he had just liked. The realism of round 19 cost hours and was not worth it to him.
- **Learned.** Number the sheets once per round: two sheets called d01 made his answer ambiguous.
- **From sheet to tool.** Before a port, look at what the numbers really did: a hidden constant had decided the depth of e11. The comparison script froze the Mac twice (an open npz read inside a loop, four at a time); measure the memory of a new script on one case first, `tools/memory_guard.py`.

## Hits to benches (2026-12-24): Mould and Worn surface
- **How it ran.** A page of eight hits, Ian's picks, three questions in chat, a one-picture trial on foreign outlines (`r23_lead_fills.py`), then a helper built all four fills in the native Finishes bench from a design page.
- **Learned.** Compare a port twice: with Python's own noise handed in (every ink within 2 points, so the port is right), then over several seeds with its own noise, since one drawing differs from another as much as seeds do.
- **Learned.** Settings made for an A2 sheet need fitting to small shapes: spread, patch size and where the scrape lies now start from the shapes.

## Round 23 (2026-12-24): curve divisions, slits as a melting ground
- **How it ran.** The lead alone: a division generator, three flat plates of 48, nine dyed, eight kept; four slit sheets. Opened raw, numbered 1 to 12.
- **Learned.** Choosing on flat plates costs seconds, dyeing 20 s a sheet: judge the division first. Lines with uneven handles gave far more usable divisions than the old film (5 kept of 96).
- **Learned.** Three inks over the same place average to beige; give each its own country.
- **Ian's word** (25 December): 1 to 8 "good enough", 9 to 12 refused (`results/round23-review.md`).
- **Learned.** Two liked things crossed are a new thing: show one sheet before making four.
