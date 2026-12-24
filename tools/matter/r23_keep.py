"Save the kept sheets of round 23: r23_keep.py 1 2 ... Curves 1 to 8, slits 9 to 12."
import sys, r18_lib as L8
N = {1: ("c1", "01-a-bare-tongue", "A bare tongue hangs between two slopes that nearly touch; a red channel runs out below it."),
 2: ("c2", "02-the-spike", "Yellow comes down to a spike on one long edge; a dark leaf leans on the same edge from below."),
 3: ("c3", "03-two-reach", "A dark form and a bare one reach the same way out of one corner."),
 4: ("c4", "04-the-red-channel", "A red channel, a few mm wide at its bottom, holds the pink sack off the dark slope."),
 5: ("c5", "05-hung-on-a-point", "One area hangs down to a point between a dirty red and a bare one."),
 6: ("c6", "06-not-quite-touching", "Two large areas come within a few mm and turn away."),
 7: ("c7", "07-split-along-the-cut", "The straight cut goes corner to corner and opens into a bare wedge."),
 8: ("c8", "08-round-the-end", "Dabs. A dark area goes round the end of an ochre tongue in one line."),
 9: ("s1", "09-one-road-opens", "Slits open along one road; its middle has no black."),
 10: ("s2", "10-black-gives-out", "Closed at the top, only melting colour at the bottom."),
 11: ("s3", "11-shutters", "Sheet 4's division as shutters; in the open one the colour breaks up into paper."),
 12: ("s4", "12-shutters-standing", "Sheet 1's division as shutters, steep rows.")}
for a in sys.argv[1:]:
    f, name, why = N[int(a)]
    if f[0] == "c":
        import r23_curves_bath as M; S, z = getattr(M, f)(); S = M.tidy(S, 32, ("#1F5D78", "#1A1C2C")) if f == "c8" else S; S = M.B.thin(L8.check(S, z)[0], z, 8)
    else: import r23_slits as M; S, z = getattr(M, f)()
    L8.save(name, S, why, "r23", z, dict(made_by=f"r23_keep.py {a}"))
