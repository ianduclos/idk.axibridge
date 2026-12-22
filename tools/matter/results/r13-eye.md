# Round 13, eye: seeing

## Read
- Bressloff, Cowan and others, *What geometric visual hallucinations tell us about the visual cortex* (2002), read as text, equations and all: <https://smf.emath.fr/sites/default/files/2019-10/Bressloff%20et%20al.%20-%202002%20-%20What%20Geometric%20Visual%20Hallucinations%20Tell%20Us%20about.pdf>. The cortex as cells with a place and a preferred angle; the eye-to-brain map is a logarithm; with too much gain, rest is unstable and patterns appear.
- Tamekue and others on Billock and Tsou's experiments, the introduction: <https://arxiv.org/pdf/2401.09108>. A fan drawn in the centre makes flickering surroundings show rings, and the other way round. The original paper would not open.
- Freeman and Simoncelli, *Metamers of the ventral stream* (2011), parts: <https://www.cns.nyu.edu/pub/eero/freeman10-reprint.pdf>. Away from the gaze only statistics over patches survive.
- castleCSF (2024), parts: <https://www.cl.cam.ac.uk/~rkm38/pdfs/ashraf2024_castleCSF.pdf>. I did not use its parameters; my curves are simpler.
- Watercolour effect, about 6 arcmin per stroke: <https://sites.bu.edu/steveg/files/2016/06/TanGroPin2010.pdf> (parts).
- McCollough effect, Charles Bonnet patients (brickwork seen by blind eyes), artists' eye movements: search summaries only. Formulas credited in the code to Mannos and Sakrison, Mullen and Peli are from memory, not looked up.

## Built and checked
1. **The viewer** (`r13_eye_lens.py`): ink to light to optics (or a defocus disc) to three colour channels, octave bands, a threshold per band, distance from the gaze.
   Finest grating seen 39 cycles per degree (people: about 50), red-green 7 (about 12), blue-yellow not measured after the last fix. 10 degrees off the gaze 14, where I expected about 9. So it is somewhat too blind straight ahead and too sharp beside it. An earlier version gave 49 and 11, but only because its bands were labelled wrong.
   Defocus of 2 dioptres at 1 m turns black into white for lines closer than about 6.6 mm: theory 6.56.
2. **Cortex** (`r13_eye_cortex.py`, `r13_eye_brain.py`): the 2002 equation on two half brains, with my own addition of a round, unoriented hat. Lines go in as lines and come out as lines. Growth at 0.9, 1.0 and 1.1 of the critical gain: theory -0.1, 0, 0.1; measured within 0.017.
3. **Hiding** (`r13_eye_hide.py`): backwards from a blur to lines. Pens walk where their colour is still missing.
4. **Crowding** (`r13_eye_crowd.py`): cuts a drawing along patches that grow with distance, deals the pieces out again inside each, rejoins loose ends. Line statistics per patch kept (r 0.96), places lost (r 0.2).
5. **Tint** (`r13_eye_tint.py`): predicts colour leaking from a thin line into white paper, stopped by dark ones. Not checked against anything measured.

## Sheets
- **n01 two halves** Raw, second thing the instrument made. I meant only to test two gains. The seam between a raving and a calm half brain was better than any plan.
- **n02 aura** Expected zigzag crescents. Got weather with an empty middle.
- **n03, n04** Expected a grey veil. Got hair, wire and marker from one rule. **The names promise too much.** The blur I set for that eye grows about ten times faster than a real one's. For that eye the unevenness falls only from 0.075 to about 0.052 (n03) and from 0.056 to 0.049 (n04), partly because the pens add unevenness of their own. Through my viewer about 80 % of the contrast is still there beyond 200 mm when the eye holds still. They are drawings by a rule about an eye, not working illusions.
- **n05 other without glasses** The same tool with a real defocus: 2 dioptres off at 1 m. What the blur shows agrees with the wanted picture at r 0.90; the black line stays as a grey ghost. This one can be tested by taking glasses off.
- **n06, n07 a pair** First made of rectangles: worked on paper, tidy op art, dropped. Then both sheets came from the over-excited cortex. Whether n06 really dyes n07 is untested; a person has to look.
- **n08 looked at from both ends** Raw. One drawing, two gazes, two pens.
- **n09 water and a blind patch** Film lines run up to the hole and stop; the brain goes on without them. Expected it to continue the lines. It mostly does not.
- **n10 which side are you on** Two stirred bands, a coloured thread on the inside. Two tiny crossings, and in one tight spot some two dozen strokes are pressed together: too much for paper, thin out before plotting.
- **n11 tinted water** Crowded water; the thread lies on both sides of the line, so near by it is simply a two-coloured line.
- **n12 your picture from the corner** Every piece kept, none in place. First try cut wide strokes into squares; now pieces are longer, but some squares remain.
- **n13 aura across your picture** The gaps in the black lines are an accident: middle lines are cut at every crossing. The pseudo-writing on the right is in the source; I see no readable letters.

Dropped, in `work/`: hiding on an even blur (parallel filling), one drawing retold five times (a tangle), a brain that tires (each moment does deny the last, likeness -0.2, but it looks like fur), lines that flip black to white without glasses (works in the viewer, looks like op art).

## At the end
- **New here:** predicting what a sheet looks like from a distance, beside the gaze or out of focus; drawing backwards from that; lines made by a model of the cortex, with the eye's own growth in scale.
- **Understood least:** n09. The red has to fit the rim, and yet it looks as if it came from another country.
- **Stolen:** the stirred rubber bands of `open` (`r13_open_pegs`). There they are painted full. Here they stay empty, and the eye is asked to do the filling.
- **What it made me ask:** why do the pictures of failing sight (n02, n09, n13) hold together better than the ones of sight that works?
- **Next:** test n05, n07, n10 and n11 on people, printed at full size. Then n09 with several blind patches of different ages. Then hiding with a real eye's numbers.

## Wanted
Nothing to download. Wanted: ten minutes of Ian's eyes with n06 then n07, and n05 with and without glasses.
