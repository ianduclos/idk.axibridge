import sys
from r15_misread_b5 import *
from r15_misread_b4 import waste
k = sys.argv[1]
if k == "1": S = tidy(pulled(out=(), wide=74, stay=150)); save("b01-the-dearest-path-pulled-long", S, "A drawing cut once along the path that matters most and opened there: every line that crosses the cut runs straight for 74 mm, and both halves stay exactly what they were.")
if k == "2": S = tidy(pulled(src="r14-built/all/a02-one-line", out=((30, 60),) * 3, wide=190, lean=2)); save("b02-the-same-path-again-and-again", S, "Three dull bands were taken out, then one path was put back in again and again, which is the way this method breaks down on photos: the drawing has no middle any more, only what the path met on its way, 190 mm long.")
if k == "3": S = tidy(waste("r14-built/all/a01-two-ringers-again", 4, 46)); look("k3b-c", S, box=(60, 200, 130, 91)); save("b03-kept-and-thrown-away", S, "Four bands of 46 mm judged least important are taken out of a drawing; on the left what is left has closed up over them, on the right they stand side by side, pulled straight, in the order they were thrown away.")
if k == "4": S = tidy(both("r14-built/all/a15-one-peg-far-too-big", (20, 30, 330, 262), 225, 120)); look("k4b-c", S, box=(60, 90, 130, 91)); save("b04-a-point-becomes-a-room", S, "Opened along one path from top to bottom and one from left to right; the point where they cross becomes an empty room, and the four corners round it are untouched.")
if k == "5":
    from r15_misread_b6 import corner
    S = tidy(corner()); look("k5b-c", S, box=(230, 240, 130, 91)); save("b05-the-corner-pulled-long", S, "The corner that comes out for one pen and goes in for the other, opened by 165 mm along one path: handwriting turns into straight lines where it crosses and is handwriting again on the other side.")
