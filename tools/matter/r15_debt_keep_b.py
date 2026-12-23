import sys
from r15_debt_bits import *
if sys.argv[1] == "1":
    from r15_debt_b2 import b2; R, z = b2("r14-built/all/a01-two-ringers-again", 60., 3.); keep("b01-only-the-exceptions-were-replaced", R, "The ringers' body with every ordinary stretch of line left whole; each stretch that turns is replaced by the most ordinary stretch of the same sheet.", z)
if sys.argv[1] == "2":
    from r15_debt_b4 import b4; R, z = b4("r14-built/all/a01-two-ringers-again", 30, 60.); keep("b02-nothing-is-at-home", R, "The ringers' body cut along its folds; every cell is filled with the most similar cloth from somewhere else in the same body, turned to fit.", z)
if sys.argv[1] == "3":
    from r15_debt_b5 import again; R, z = again(5); keep("b03-the-fifth-copy", R, "The patched body, patched again from itself, five times over: the body still stands, the seams have gathered rubble.", z)
if sys.argv[1] in "45":
    from r15_debt_b8 import b8
    f, sp, n, name, why = dict([("4", ("r14-built/all/a03-four-rings", 262., 18, "b04-told-with-what-had-arrived", "The left part of the four rings is whole; the right part is told only with pieces of the left.")), ("5", ("r14-built/all/a06-inside-where-it-is-tightest", 230., 16, "b05-the-same-inside-the-cloth", "A full sheet of cloth, whole on the left; the rest is told only with pieces of the left, seams and all."))])[sys.argv[1]]
    R, z = b8(f, sp, n); keep(name, R, why, z)
