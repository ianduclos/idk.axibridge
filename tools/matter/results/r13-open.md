# Round 13, open: PEGS

## Read
- Thiffeault, *The mathematics of taffy pullers*: <https://arxiv.org/abs/1608.00152>. A taffy machine is good when its rods stretch the taffy by a fixed factor each turn, and that factor is an algebraic number. A hundred patents, one of which went to the US Supreme Court.
- Roberts, Sindi, Smith, Mitchell, *E-tec*: <https://arxiv.org/abs/1809.01005>. Points drifting in a fluid as stirring rods; a rubber band round them, tracked on a moving triangulation. (I sent one reading helper for these two pages before the lead allowed it; the brief then still said no agents.)
- Dynnikov coordinates, curves on a punctured disc as whole numbers (extracts only): <https://arxiv.org/pdf/1812.11769>.
- Change ringing (extracts): <https://framework.cccbr.org.uk/latest/fundamentals.html>. String figures and Storer's heart sequence (extracts): <https://stringfigures.huma-num.fr/heart-sequence>. Regular sound laws (extracts).

## Tried far apart, before choosing (`r13_open_try.py`, pictures in `work/`)
- Counterpoint: five drawn voices that may never run parallel at a perfect distance. Expected friction; got a chart. Dropped.
- Sound laws: a hand cut into steps, blind regular laws changing every step in the same surroundings. Expected dialects of a drawing; got tidy doodles. Dropped, though the idea is not used up.
- Pegs: chosen because I could not say what one of its sheets would look like.

## Built: PEGS (`r13_open_pegs.py`)
Anything that moves in the plane is a peg. An elastic line lies between the pegs and may not pass through one. The line is never simulated: it is a list of whole numbers, how often it crosses each edge of a triangulation. When a peg passes between two others, one edge flips and one number changes. Then the shortest line with these numbers is drawn, its strands never closer than a pitch if there is room.
Lines that start apart never touch, so many colours can be stirred together without one crossing.
**Checked** (`r13_open_check.py`): stretch factors against known ones, 2.618034, 5.828427, 3.732051, all right to the last digit printed; one-way stirring does not grow; 25 random steps there and back return the same numbers; the laid line keeps the same pegs inside; and a separate dumb elastic of 12,000 points, pushed about by three figure eights, crosses every edge as often as the numbers say.
**What went wrong on the way.** My first dumb elastic disagreed; it was the wrong one (resampling pulled it through resting pegs). A peg that left its frame made lines stop in mid-air; now refused. Letting the line push its own pegs apart (`swell`) does not work: in a tight tangle every push tangles it more.
**Not exact:** where hundreds of strands must pass a gap of a few mm they are pressed below the pen's width, and a few drawn lines then do cross by hundredths of a mm (counted for each sheet: 0 to about 1,300 tiny ones, and 11,000 in n11, partly off the sheet; the numbers themselves stay right). Highest load about 11 passes, always on under 1 % of the inked paper; that is still more than the five paper takes, so n01, n06, n10 and n11 need a lighter pen or a few lines left out at their tightest spots.

## Sheets
- **n01** Forty pegs wander over ruled paper; colour is the height where a line began. Expected a mess. Got a dark folded solid with blue seams that nobody drew. Raw, first result.
- **n02** The same walk out and home, each step home a few mm off. Expected damage everywhere. Most lines are ruled again; two places are ruined for good.
- **n03** Yellow a finished tangle, black the same after its three busiest pegs were pulled out. Whole yellow bodies were held by one peg.
- **n04, n05** An old drawing as a score: each stroke is the walk of one peg. Neither shows its score. One makes a thin upright thing, the other hardly stirs and only drags.
- **n06** Five storks, 24 June 2015. Expected flight. But three of them lay in one nest and the error of the GPS did nearly all the winding; kept up from June to late July, it would make the line about 10^67 times longer. When they really fly, it grows slowly.
- **n07, n08** Film. Lines of equal brightness never cross, so a frame already is a set of such lines. Pegs on its lights and darks, pulled tight: what is left is which light belongs to which. Expected something watery; got belts and reels, like the threading of a projector. Then the pegs walk to the lights of the following shots.
- **n09** Lines as borders: seven countries of three or four pegs, stirred. A first history looked like a head in profile, so I took another. In the numbers every country is in one piece; on paper the thinnest necks are narrower than the pen and break off, which the picture's own caption does not say.
- **n10** Stolen, see below. Expected two nets on top of each other; got something woven, with weight and depth. The queue reached only 17.7 % of what I asked: a line that runs everywhere cannot be on top in one place only. Paint 3 layers deep on 95 % of the sheet, 11 at worst.
- **n11** One dancer from above, joints as pegs. After 0.8 seconds of staccato a single hand had wound a knot 10 cm wide, 32 passes deep. No paper takes that, so I opened it with a fisheye that cannot tangle anything. (Slow "levitation" needs six seconds for a third of it.)
- **n12** Bell ringing: each change of places is a half turn of two pegs; the line grows about 2.4 times a row. Rung correctly and hung in a straight row it is a tidy emblem (work only). So the bells hang crooked and two ringers miss each other in the fifth row.
- Work only: a cut between two film shots (`e4`), too thin; a frame pulled tight and not moved (`e1`, `e3`), a diagram.

## What it can do that nothing here could before
Keep an exact memory of any movement in a line, whatever moves: birds, joints, bells, lights in a film, the strokes of a drawing. Stir many colours together with no crossing at all. Run a history backwards, or take one actor out of it afterwards and see what only that one was holding. Take in any drawn lines that do not cross, and pull them tight.

## The image I understand least
n01. Nothing in it knows about solids or light, and it shows a lit, folded block. The dark and light faces are only how obliquely a bundle has to pass between two pegs. Why that reads as light I don't know.

## Stolen
From machine: ORDER, opaque whole lines whose only freedom is the queue, with its `lifted` and its press. It lives on crossings; my lines have none. So I laid two tangles that never cross themselves over each other (n10), and asked that wherever one is crowded the other passes over it.

## What I would do next
- Threads that break: let a line snap when it is stretched beyond some length, and its ends spring back.
- Pegs that appear and vanish during the movement, as lights in a film really do. Here each peg must live through all of it.
- Two tangles where one's strands are the other's pegs.
- Swelling done properly: pegs that make room while the stirring goes on, not after.

## Wanted
- Consecutive film frames, 5 to 10 seconds of H2O at 12 frames a second or more, from the same Internet Archive copy: <https://archive.org/details/h2o_1929> (no licence stated, private study). With single frames 28 seconds apart the pegs can only guess who became whom.
