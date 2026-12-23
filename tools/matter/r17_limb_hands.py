"Vocabulary: many hands, one row each, to see which spine is worth weight."
from r17_lib import *
N=["marden","matisse","hokusai","ingres","aaron","mime_mantis","dance_thrusting","dance_levitation","dancer_anna","mime_dragon","river_oxbow","nastaliq"]
S=[]
for i,n in enumerate(N):
    for k,sd in enumerate((2,7,13)):
        c=(i%4)*3+k; r=i//4
        try: q=hand(n,sd,2.2,(12+c*48,14+r*134,42,120))
        except Exception as e: print(n,sd,e); continue
        S+=[line(p,.5,"#100F0F") for p in q]
print(show("hands",S,"r17-limb"))
