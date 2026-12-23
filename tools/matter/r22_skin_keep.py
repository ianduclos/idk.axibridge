"Save the kept sheets: r22_skin_keep.py e01 e02 ..."
import sys
import r22_skin_bath as B
import r18_lib as L8
N = dict(e01=("e01-a-sliver-between", "A dark area a few mm wide crosses the whole sheet between a bare one and a huge green one; the cloth lay in folds and the marks follow them."),
 e02=("e02-two-that-answer", "One long edge, two tabs: the dark reaches into the plain, the plain into the dark, the same piece with the colours changed over."),
 e03=("e03-nearly-closed", "A bare room in the dark under a line that crosses the whole sheet; it stays open only by a slit that runs out to the edge."),
 e04=("e04-another-division-underneath", "The cloth had been waxed and dyed before; where that older wax lay, every later bath took differently, and its areas show through the dark."),
 e05=("e05-the-bath-ran-out", "Nearly white: four pale inks. The second bath gave out half way across its area, mark after mark missing; the area below was dyed twice, in two directions."),
 e06=("e06-cut-once-and-sewn-back", "The finished cloth, larger than the sheet, was cut once right through and put back shifted along the cut; every seam and every mark breaks there."))
for n in sys.argv[1:]: S, z, b = getattr(B, n)(); S = B.thin(L8.check(S, z)[0], z, 8); L8.save(N[n][0], S, N[n][1], "r22-skin", z, dict(made_by=f"r22_skin_bath.py {n}"))
