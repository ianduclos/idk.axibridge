import sys
from fold_hand import *
from fold_probe6 import series
from fold_probe7 import gen
def p37(k):
    rng=np.random.default_rng(37); g=np.array([[50,40],[235,40],[235,160],[50,160],[50,41]],float)
    go(k,gen(rng,300,218,g,13,(150,109),nf=2,off=1.2,smooth=0,ws=(.4,),dlo=6,dhi=26),(300,218),seed=37)
def p38(k):
    rng=np.random.default_rng(38); W,H=218,300; g=spline([[30,250],[60,60],[120,180],[190,50]],1200)
    S=gen(rng,W,H,g,30,(110,150),nf=2,off=1.6,smooth=1,ws=(.3,),dlo=5,dhi=24); S[0]['w']=6
    go(k,S,(W,H),seed=38)
def p39(k):   # rows written from memory of the row above
    rng=np.random.default_rng(39); W,H=218,300
    g=np.array([[20,24],[198,24]],float); S=gen(rng,W,H,g,30,(20,20),nf=2,off=6.5,smooth=0,ws=(.4,),dlo=3,dhi=12)
    go(k,S,(W,H),seed=39)
def p40(k):
    rng=np.random.default_rng(40); W,H=420,150
    g=spline([[12,75],[110,85],[170,40],[230,110],[300,50],[405,90]],1500)
    S,_=series(rng,W,H,g,30,(12,75),(.3,)*7+(2.6,),shift=(.0,.7),dlo=2,dhi=12); go(k,S,(W,H),seed=40)
def p41(k):   # two lineages, same foldings
    rng=np.random.default_rng(41); W=H=300; a=np.array([[20,220],[280,200]],float)
    b=spline([[90,60],[160,40],[200,110],[130,150]],700,closed=True); S=[dict(p=a,w=.35),dict(p=b,w=.35)]
    for i in range(24):
        pk=refold(rng,W,H,2,(150,150),dlo=5,dhi=26)
        for j,c in enumerate((a,b)):
            h=retrace(c,pk,1.5,1)
            L=one(pk,h) if h is not None else []
            if not L: continue
            S+=[dict(p=p,w=(.35,.35,.35,1.6)[i%4]) for p in L]; m=max(L,key=len)
            if j==0: a=m
            else: b=m
    go(k,S,(W,H),seed=41)
F={"37-copy-frame-few":p37,"38-bold-ancestor":p38,"39-rows-from-memory":p39,"40-trunk-wide":p40,"41-two-lineages":p41}
if __name__=="__main__":
    for k in sys.argv[1:]: F[k](k)
