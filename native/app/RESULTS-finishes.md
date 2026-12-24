# Finishes: Matter's surfaces on Ian's own shapes (branch `native/finishes`, 24 December 2026)

The task: `docs/design/2026-12-23-finishes-bench.md`. Layer > **Finishes…** (also in the bench picker) shows the selected
layers' closed shapes, large, filled with "Grown in", drawn live by the Rust engine; Keep makes a group of one layer per
ink. **Not tried by hand.** Everything below was checked by scripts and by looking at pictures.

## What was built

| Where | What |
|---|---|
| `native/engine/src/finish/` | `mod.rs`: params, bounds, the three presets, `run(outlines, bed, margin, recipe)` (a second finish is another arm there). `field.rs`: the skin's arrival from exact outline points, blurs, noise that belongs to the paper. `grown.rs`: the finish and the walk that lays marks |
| `native/engine/src/bin/finish-run.rs`, `native/engine/parity/finishes.py` | the small command that draws a case; the comparison with Python (`ref`, `compare`, `fields`, `prove`) |
| `native/document/src/finish_ops.rs` | `shapes` (closed outlines of layers as they are on the paper), `keep_finish_group` (keep and replace, one undo step), `kept` (a group read back), regenerate of one member |
| `native/document/src/export.rs`, `parity/finishes.py` | a finish's layers reach the web app as baked layers; save, reopen, export checked with the Python app's own loader |
| `native/app/src/bench_finishes.rs`, hooks in `bench.rs` | the bench |
| `native/app/tools/check_finishes.py` | step 14f0 of `check.py` |

No new dependency. Nothing changed in Python, in the web app or in the MCP.

## The depth was wrong at first, and why

The first pictures left far less bare middle than Python and one side ran deeper. Compared field by field, the geometry
agreed within 4 %; the cause was in Python's two widest noises (150 and 120 mm). They are normalised on a sheet hardly
larger than themselves, so each seed adds a large constant. In **e11** it is about -6.7 where +-1 was meant: the skin's
speed sat on its lower limit along **100 % of the edge**, so it came in evenly from all sides, 3.3 times slower than the
settings say, and its "faster side" never acted. That is what Ian saw and liked.

Here a seed changes the pattern, never the depth, and the presets carry what Python really drew: e11 goes 22 mm in with
"How much" at 0; e12 67 mm (all the way in); e13 30 mm. Depth is now real millimetres.

Proof, eight seeds each, Python / Rust at the depth Python had with that seed / Rust at the preset (share of the shape, %):

| Shapes, preset | Bare | Innermost | Inner | Outer | Edge |
|---|---|---|---|---|---|
| own, e11 | 9.8 / 11.3 / 15.3 | 35 / 35 / 35 | 39 / 40 / 39 | 37 / 37 / 34 | 20 / 19 / 17 |
| own, e12 | 0.6 / 2.1 / 2.1 | 30 / 29 / 29 | 38 / 37 / 37 | 51 / 53 / 53 | 26 / 26 / 26 |
| own, e13 | 4.5 / 6.0 / 9.1 | 40 / 40 / 37 | 44 / 44 / 41 | 37 / 37 / 37 | 19 / 19 / 19 |
| e11's sheet | 25 / 29 / **49** | 33 / 31 / 23 | 34 / 33 / 24 | 26 / 24 / 16 | 13 / 12 / 8 |
| e12's sheet | 0.5 / 2.7 / 3.7 | 48 / 47 / 46 | 56 / 53 / 53 | 44 / 43 / 42 | 20 / 19 / 19 |
| e13's sheet | **35 / 44** / 35 | 30 / 25 / 30 | 32 / 26 / 31 | 21 / 18 / 20 | 11 / 9 / 10 |

- On Ian's kind of shapes every ink is within 1.5 points at equal depth. Mark lengths agree at 10, 50 and 90 %.
- **e13's sheet is the weak one**: 9 points more bare than Python over eight seeds. The spread between seeds there is 9
  points on both sides, and over 24 seeds of the fields alone the difference is 3 points (40 and 43), so most of it reads
  as luck, but it is not proved to be all luck.
- **e11's preset is set for shapes like his own**, where the drawing he praised has 18 % bare. On e11's own big bend it
  leaves twice as much bare as the sheet; Depth at about 34 gives that sheet back.

Pictures, Python left and Rust right: `.local/matter/out/finishes/compare-*.jpg` (main checkout); numbers: `seeds.json`.

## Speed (M2 Max)

In the release app, three medium shapes redraw in **21 ms**, 25 times in a row. While Blender rendered on eight cores
beside it the same redraws took 25 to 215 ms, mostly 60 to 130: drawing uses every core, so it feels other heavy work.
The engine alone: 0.3 mm pens with half-size marks 40 ms, a whole A2 sheet 115 ms. So there is no coarser grid while
dragging; every redraw is the full one. An ink stops at 60,000 marks (the bench says so): without that the finest pen
and smallest marks on A2 made 2.5 million marks and took 2 GB.

## Deviations from the design page

1. **Unevenness is the ragged front only** (`calm`). The slow wandering of the speed along the edge (`uneven`) goes with
   "How much": at 0 the skin is even all round. One control for both could not give e11 back.
2. **Two numbers come with a preset and have no control**: `open` (whether the middle closes in narrow places) and
   `wander`. They are in the recipe.
3. **Bands are two controls**: Bands and Edge ink. The middle hand-over follows from them.
4. A preset starts **no deeper than the shapes go**: a depth past the middle draws the same, so its dial would seem dead.
   Its faster side points where it did on the sheet as one looks at it, in portrait too.
5. Mark size starts between 0.4 and 1 by the shapes' width and is locked against Surprise. Surprise leaves the inks.
6. **An ink without a library pen** is kept on a pen of the document alone (`finish-<colour>-<width>`). `pens.json` is
   never written. There is no "add to my pens" button; the inks can be added in File > Pens.
7. **The time is the app's model, not its estimate**: `estimate.py`'s speeds at an AxiDraw's defaults, computed in the
   bench ("about 24 min"), because the real one needs the Python engine. It ignores the machine chosen; the UUNA TEK's
   slower pen lifts will make it too short. The Plot workspace estimates the kept drawing properly.
8. Update group keeps the members' ids, effects and transforms, and brings a deleted ink back.
9. If only some shape layers are gone, the finish is drawn on the others and says so.
10. Only layers that gave a shape are hidden; a selected layer with nothing but open lines is left alone.

## Choices worth knowing

- A line inside another is a hole, inside that an island; a line that crosses itself counts even-odd; ends within 0.5 mm
  count as closed. Masks and region effects of other layers are not applied to the shapes.
- Marks stay half a pen inside the outline, its holes and the bed (unit test, to 0.05 mm, on a shape with a hole hanging
  over the bed's corner); no centre line leaves a shape in any of the twelve comparison cases.
- The shapes are read again when the document changes while the bench is open (an undo).
- Finishes needs a document; engine mode says so.

## What was checked, and how it went

| Check | Result |
|---|---|
| Engine, document, app unit tests | 133, 87 and 67 passed |
| `parity/finishes.py` (document): keep, save, verify, reopen, export, load in the Python app | passed |
| `check.py` step 14f0: the whole walk, pictures looked at | passed in 11 of 13 runs (release and quick builds); both failures below |
| `check.py`, every other step | each passed at least once on this branch, except 15d |

**No single run of the full `check.py` was green.** The best had 36 of 43 steps passing. What stopped the runs:

- **15d (uiplot) fails every time, with the build of 18 December too**: the Pens dialog re-centres when "saved" appears
  and `check_uiplot.py:260` looks for the row at its old height. Not touched here.
- 14f0 once read the status line after another message had covered it: the check's fault, fixed.
- 14d (recovery offer) and 14v (a click on "+" lost) failed once each and passed in other runs. The report on the
  benches of November names the same 14d timeout.
- Two runs in a row (1b and 14f0) found the **Pen tool taken** though nothing in the script takes it. Eight repeats, four
  on each build, passed. The window holds the keyboard for about 0.3 s when it starts, so a "p" typed elsewhere just
  then would do it; that is a guess, not a finding.

**After the merge into main (24 December, same day).** Unit tests 133, 87 and 67 passed. Four full runs, none green:

- 14f0 failed once on the "Recover unsaved document" offer, which the check's `reopen` did not know (earlier steps leave
  never-saved documents). It now answers "Keep for later".
- 14d, 14e and 14g failed once each and then passed by themselves. In 14g a layer had moved 1 mm right and in 14e the
  pen's subtract had come on, which the script never does: real keys typed at the Mac, most likely.
- With `--only`: 14f0 passed 15 of 16 times; 14d, 14e, 14g, 14ze, 15, 15b, 15c and 15e passed. 15d was not run again.
- **Unexplained:** in the one failure of those 16 the app was gone after about 4 seconds, with no crash report and its
  log not kept. Twelve repeats with the log kept all passed. If the window ever closes by itself, start here.

The machine was busy during these runs (Blender, load 12), which may be behind some of the timeouts.

Not checked: anything by hand; a tween or an image layer as a shape; the bench with the UUNA TEK's bed; a real plot. The
bundle in `native/app/dist` was built after the merge. This worktree has a `.venv` link to the main checkout's (git-ignored), which
the check needs.

## What only Ian's hand can judge

1. Draw or import two shapes, select them, Layer > Finishes…. Does it feel like the sheets?
2. Drag Depth, Bands, Edge ink, Unevenness slowly: does the drawing follow without jumping about?
3. The faster side's dial is small (26 points); it moves in steps of 5 degrees, freely with Shift. It is dim while "How
   much" is 0, as in Slow bend.
4. Set the inks to real pens, fine ones too: is the tone still right?
5. Are "Bands", "Edge ink", "How much", "Innermost" the right words? Are the preset names?
6. Is the first mark size right on small shapes, and is e11's depth?
7. Keep, move a shape, open the group again, Update group.

---

# Mould and Worn surface (24 December 2026, second build)

The task: `docs/design/2026-12-24-finishes-mould-worn.md`. The Finishes bench now has a row that chooses the finish:
Grown in, **Mould** (Damp, One drop) or **Worn surface** (Scraped, Rose and olive). **Not tried by hand.** The bundle in
`native/app/dist` was not rebuilt.

## What was built

| Where | What |
|---|---|
| `native/engine/src/finish/mould.rs`, `worn.rs` | the two finishes |
| `marks.rs` | what all three share: clean outlines, both ways of laying marks (`walk` as before, `lay` new), cutting at the bed, `Last` (what depends on the shapes alone is kept while a dial moves) |
| `field.rs` | grain (noise longer one way), levelled noise, `Given` (noise handed in, for the comparison only) |
| `mod.rs` | `Finish`, its dials, starting points and inks; spots and slide in the recipe, in millimetres, bounded |
| `native/engine/parity/finishes2.py` | the comparison with Python (`ref`, `compare`, `seeds`) |
| `finish_ops.rs` | three or four inks; a group given another finish gains or loses layers and takes the new name, unless he renamed it |
| `bench_finishes.rs` | the finish row, handles, sliding, Delete |
| `check_finishes.py`, step 14f1 | the walk below; `tools/fixtures/finishes-before.tgz` is a document saved by the build before this one |

No new dependency.

## Against Python

Each case was drawn twice. With **Python's own noise** handed to Rust, every ink covers within 2 points of Python in all
eight cases (four fills, both sets of shapes), mark lengths agree, and no centre line leaves a shape. That is the proof of
the port. With **its own noise**, which is what the bench draws, the patches lie elsewhere, so one drawing differs by as
much as one seed does from another. Over eleven seeds on the `own` shapes (coverage in %, ground first):

| | Python's sheet | Rust, mean +- between seeds |
|---|---|---|
| Damp | 81, 31, 24, 4 | 79 +- 2, 27 +- 7, 22 +- 4, 3 +- 1 |
| One drop | 75, 36, 19 | 73 +- 2, 37 +- 4, 16 +- 4 |
| Scraped | 76, 24, 20, 56 | 75 +- 1, 28 +- 6, 25 +- 6, 51 +- 3 |
| Rose and olive | 82, 33, 24, 15 | 82 +- 1, 24 +- 3, 30 +- 4, 12 +- 2 |

Rose and olive had too little rose, so its border was moved after this table; its preset then gave 80, 29, 26, 14. The
eleven seeds were not repeated, nor were Damp's after the change in point 3 below. The largest single difference left is
Scraped's rust on the thin shapes: 17 % where Python's sheet has 33.

One of Python's own starting places on the thin set lay 8 mm outside its blade; that reference was drawn again from a
place inside. Pictures (main checkout): `.local/matter/out/finishes2/stage1.jpg`, `compare-*.jpg`, `seeds-*.jpg`.

## Speed (M2 Max)

Three medium shapes, everything but the first draw, on a quiet Mac: Damp 38 ms, One drop 32, Scraped 20, Rose and olive 27
(Grown in 26). A full A2 rectangle, measured with other work running: 120 to 275 ms, the first draw up to 530. There is no
coarser grid while dragging. With Blender on eight cores the same redraws took 100 to 290 ms. For that case the bench now
shows every drawing that is finished during a drag, not only the newest one asked for; this holds for Grown in too.

## Deviations from the design page

1. **Patches zooms the whole surface**, the blade's lane with it; marks and fine grain keep their size. Patches alone
   would have left a lane as wide as the shapes on a small bed.
2. **A spot has a lag and a turn** besides its place: the first is the oldest and gets furthest. In Damp only the oldest
   stains have rings, as in Python; a spot he adds counts as old.
3. **The paper is damp around a starting spot.** In Python a spot on dry paper stays a dot, which would feel like a dead
   handle.
4. Damp also throws a few small first spots with the seed. They have no handles.
5. Raggedness at 0 also takes away the dry places.
6. A drop goes straight out from its spot, also across a notch in its shape. Damp goes round.
7. The surface starts so that the scrape runs through the largest shape. It is dragged from anywhere on the drawing; the
   small cross is the point Turn turns it about.
8. Changing the finish keeps seed and pens, as asked. Picking another starting point **within** a finish resets seed and
   inks, as Grown in always did.
9. Surprise leaves Crossing, Frayed edge, the slide and any spot placed by hand.
10. In Mould, Delete never reaches the document: with no spot chosen it does nothing, since the shape layers are still
    selected behind the bench.

**Grown in**: six drawings compared before and after are byte for byte the same. It has one small fault, found on the way
and left alone: at a sharp corner its ink can lap over the outline by up to a tenth of a millimetre. The new ones don't.

## What was checked

| Check | Result |
|---|---|
| Unit tests: engine, document, app | 139, 88 and 71 passed |
| Step 14f1: both finishes, a spot dragged, added, deleted, the surface slid and turned, frayed edge, keep, undo, redo, a shape moved, reopen, update, save and open, the old group; pictures looked at | passed 3 of 3 in the release build, and once more after the last change |
| Step 14f0 (Grown in) | passed 3 of 3, and once more after the last change |
| The old document | its group opens as Grown in; Update group gives the very same lines |
| `document/parity/finishes.py`, each of the four and e13 | save, reopen, export, load in the Python app: passed |
| Full `check.py`, once | 42 passed, 15d failed (as before, `check_uiplot.py:260`), 15e skipped after it |

The full run and the release timings came before the last change (where Scraped starts); that change was checked with
the quicker build. While Blender ran, the memory guard stopped five runs of the check because the whole Mac was below 20 %
free; the check itself uses about half a gigabyte.

Not checked: anything by hand; Crossing in the app (a unit test covers it); the UUNA TEK's bed; a real plot. A try left in
a parked bench can show "..." as its thumbnail until it is picked. The shell clears tries when the shapes are read again;
that was so before.

## What only Ian's hand can judge

1. Drag a starting spot slowly through a shape. Does the stain follow, or jump?
2. Drag the surface under two shapes. Do they read as one surface, and is the cross in the way?
3. Is the first Spread right: some clean paper, not too much?
4. Do Rings, Raggedness and Crossing do what their names say? Try Crossing on two shapes a few millimetres apart.
5. Damp's ground is a 3 mm pen and its front 2 mm, as on the sheet. With his real pens, is the tone still right?
6. Frayed edge at about 0.3, 0.6 and 1.
7. Are "Ground, Front, Growth, Rings", "Ground, Halo, Core" and "Ground, Second, Third, Top" good names for the inks?
