# Matter: ideas for later rounds

## Ian, 2026-12-22, while round 1 was running (his words)

- "i have been wanting to explore 3d, be it wireframes, flattenning, different sorts of operations in translating 3d to line. displacements, translations and distortions of the plane are also interesting"
- "deeper morphological statistical analysis of lines, abstract descriptors and how these can be used with feedback to cybernetically create out there results"
- "push the line corpus techniques further, how they can be used, how they can be extracted. this ties back to the former"
- "fills. hatching patterns, draw inspiration from dithering, perceptual techniques for light and even color. pushing beyond any pen plotter cliches or canon stuff"

Note: this opens fills and hatching as a subject. The gesture bank's "never hatching" was about hatching as a default way to make tone.

## Claude's additions (proposals, not decided)

- 3D 1: the projection is the misbehaving part. Each line has its own viewpoint, or the camera moves while the line is drawn.
- 3D 2: unwrap instead of project. Draw on a surface, then cut and flatten it badly; the seams and stretch are the drawing.
- 3D 3: a wireframe as a structure under load, or a mesh whose connectivity is wrong while its positions are right.
- Descriptors 1: steer by difference, not by target. A line senses its own statistics and the sheet's, and reacts when it becomes too predictable (or too unlike its neighbours). A homeostat, never a score to maximise.
- Descriptors 2: contradictory descriptors: a hand's curvature with a river's rhythm and a map's spacing, solved for, so the line has to invent a form that satisfies all.
- Corpus 1: extract decisions, not shapes: what a line does when it meets another, nears an edge, finishes, restarts. Learn responses to situations.
- Corpus 2: extract what is between lines: spacing, gaps, order, white shapes.
- Fills 1: error diffusion along one line: the tone a stroke fails to deliver is a debt passed to the next.
- Fills 2: tone by behaviour: dark is where lines hesitate, repeat or get crowded; no pattern.
- Fills 3: colour by optical mixing: two or three pens whose spacings beat, so a colour exists only at a distance. Moire as something placed.
- Fills 4: a fill that belongs to the wrong shape: it obeys a boundary that isn't the drawn one.

## Round 3 idea (Ian, 2026-12-22): Opus/Fable tandem pairs on about four themes. Being brainstormed, nothing decided

- Pairings proposed by Claude, a different one per theme: exchange (each works on the other's sheet), maker and eye (one draws, one only looks; swap halfway), split (no contact until the middle, then steal one thing), rivals (answer the other's best image).
- Themes proposed: inside/outside (3D, sections); surface (fills, light, colour at a distance); a line that knows itself (descriptors, feedback); borrowed behaviour (corpus mined for decisions). One slot kept open for a round 2 surprise.
- Ian's answer: go with your gut; and the result must be generators (see PROCESS.md, "What counts as a result"). So a pair trades code and generator output, not drawings: each ends with a parameterised generator.
- Asked Ian: a theme that isn't technical? does he want to be in a pair? one shared sheet or two that disagree?
- **Second half: the shuffle (Ian, 2026-12-22).** "once all of them are done, shuffle the themes and make them switch partners and roles with another group". Claude's proposal for how, not yet confirmed:
  - Everyone gets a new partner, a new theme and the opposite role. Opus/Fable stays the mix in each pair.
  - Each helper carries one thing from its old pair: a working piece of code, not the theme or its look.
  - The new pair inherits the theme's generator from people who are gone: code, parameters and unpicked runs, without the write-up at first, so they can misread it.
  - They must end with a generator that neither first-half pair could have made. First-half generators stay frozen, for comparison.
  - Ian's notes on the first half could come before the shuffle, so the second half also answers them.
- `outsider_gen.py` (round 2) has a natural open slot for Ian: its clock can spread from any line, so from one he draws.
- **Exceptions, a fifth theme (from Ian: "exceptions is quite a spot ... a rather pataphysical endeavor", 2026-12-22).** Claude's proposal, not confirmed: Ian picks one drawing that shouldn't work but does. One helper writes the imaginary law under which it is normal; the other builds the generator from the law without seeing the drawing. The clinamen, one unexplained swerve in a strict system, is a candidate parameter anywhere.
- Joins waiting to be tried: `fill` generators inside `xray` solids; `outsider`'s clock on `xray` or contraption objects; `volume_laid` with other threads' drawings.

## Round 3 after Ian's round 2 notes (Claude's proposal, 2026-12-22, waiting for Ian's go)
1. **Surface** (from silt and poured): more layers, disagreement that varies across the sheet, better things in the holes, implied shapes.
2. **Unknown solids** (from xray c01, d02, e05, 9011): clean expressive contour, coherent, unnameable; an inventive fill or none.
3. **Mechanism** (from a04-splints, xray c05 and b08): rods, joints, bindings, housings. Hard parts, no blobs, no scenes.
4. **Context** (from h07-page, a1, drift 9007 and 9011): one material as ground, layer or slow change into another. Takes finished generators as input.
5. **Exceptions**: a1-bored-calm, loved only because it is kitschy.
Dropped from the earlier theme list: a line that knows itself, borrowed behaviour. The row of signs in push-b2 stays a small open request: simpler.
Pause for Ian's notes between the halves.
