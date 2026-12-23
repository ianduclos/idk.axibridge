import sys
from r15_misread_a5 import *
if "1" in sys.argv:
    G = broken(); S = leaning(G, (G.read(), *two(G))); look("k1-c", S, box=(290, 210, 150, 105)); look("k1-d", S, box=(55, 285, 130, 91))
    save("a01-where-it-cannot-decide", S, "Five bars with five lines rubbed out, read as solids: red and blue write on the faces they believe in and on behind their neighbours, black writes only where the reading contradicts itself, and is heaviest there.")
if "2" in sys.argv:
    from r15_misread_a6 import stripes
    C = {"#EDC04A": "#D8CBB4", "#3C7FBF": "#B5382C"}; G = broken(); S = [dict(s, c=C.get(s["c"], s["c"])) for s in stripes(G, (G.read(), *two(G)))]; look("k2-c", S, box=(290, 130, 130, 91))
    save("a02-three-believers", S, "One regular striping over the whole sheet; each of its three pens believes another reading of the same five broken bars, so the stripes agree on the paper and part company on every face.")
if "3" in sys.argv:
    from r15_misread_a8 import *
    G, r = scribble(); S = cuts(G, r.depth(step=14, bend=.9), (.3, 1), 1.0, 2.2, .4, K, paper=False); look("k3-c", S, box=(60, 270, 130, 91))
    save("a03-a-scribble-taken-seriously", S, "One zigzag of 25 strokes, never meant as anything, read as solids with full conviction; only the belief is drawn, as one ruling cut through the planes. The reading breaks down here: two faces in five want to be steeper than they are allowed.")
if "4" in sys.argv:
    from r15_misread_a7 import *
    P = zigzag(8); G = Graph(list(zip(P[:-1], P[1:]))); S = leaning(G, (G.read(), *two(G))); look("k4-c", S, box=(130, 190, 130, 91))
    save("a04-twelve-strokes-folded", S, "Twelve strokes of a zigzag, not drawn, taken for folded sheets by three readers: each writes on the faces that lean its way and on behind what it thinks is in front.")
if "5" in sys.argv:
    from r15_misread_a10 import corners
    S = corners(); look("k5-d", S, box=(280, 230, 130, 91)); save("a05-it-comes-out-it-goes-in", S, "One corner as large as the sheet, read twice: for the black pen it comes out, for the red one it goes in. Each writes only on what it believes is near, so they fill opposite parts of the same three faces.")
