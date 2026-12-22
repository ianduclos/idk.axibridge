import sys
from fold_hand import *
def series(rng,W,H,g,n,anchor,ws,shift=(0,0),pre=0,**k):
    pk=refold(rng,W,H,pre,anchor,**k); S=[]
    for i in range(n):
        h=g(i) if callable(g) else g+np.array(shift)*i
        S+=[dict(p=p,w=ws[i%len(ws)]) for p in one(pk,h)]
        pk=fold_on(pk,rng,anchor,**k)
    return S,pk
def p27(k):   # rows of a form, one more fold per row
    rng=np.random.default_rng(27); W,H=218,300
    S,pk=series(rng,W,H,lambda i:np.array([[22,28+i*9.5],[196,28+i*9.5]]),22,(30,20),(.35,),dlo=3,dhi=13)
    for x,w in ((22,.35),(60,2.),(64,.35),(150,.35)): S+=[dict(p=p,w=w) for p in one(pk,np.array([[x,20],[x,240]]))]
    go(k,S,(W,H),seed=27)
def p28(k):   # trunk that dissolves
    rng=np.random.default_rng(28); W,H=300,218
    g=spline([[15,195],[60,120],[48,60],[110,40],[150,130],[200,90],[230,30]],1200)
    S,_=series(rng,W,H,g,24,(15,190),(.3,.3,.3,.3,.9),shift=(.55,.3),dlo=3,dhi=12); go(k,S,(W,H),seed=28)
def p29(k):   # lifting bold and unlifting thin on the same packets
    rng=np.random.default_rng(29); W=H=300; pk=refold(rng,W,H,7,(150,150),dlo=8,dhi=24); a,b=pk.box(); S=[]
    g=spline(a+(b-a)*rng.uniform(.05,.95,(6,2)),1200)
    S+=[dict(p=p,w=5) for p,f,_,_ in pk.ink(g) if f]
    for o in (-9,-6,6,8,10): S+=[dict(p=p,w=.35) for p in one(pk,rake(g,[o])[0])]
    go(k,S,(W,H),seed=29)
def p30(k):   # closed odd figure, bold and thin
    rng=np.random.default_rng(30); W,H=218,300
    g=spline([[70,190],[60,120],[120,95],[150,150],[118,165],[125,215]],1000,closed=True)
    S,_=series(rng,W,H,g,16,(100,150),(.3,.3,2.4,.3,.3,.3,.3),dlo=3,dhi=15); go(k,S,(W,H),seed=30)
def p31(k):   # flaps much bigger than pleats: throws
    rng=np.random.default_rng(31); W,H=300,218
    g=spline([[60,170],[90,60],[130,150],[170,70],[215,140]],1000)
    S,_=series(rng,W,H,g,12,(100,109),(.4,.4,.4,1.5),dlo=5,dhi=15,flap=.35,want=.12); go(k,S,(W,H),seed=31)
def p32(k):   # near-orthogonal folding, boxes
    rng=np.random.default_rng(32); W,H=300,218; A=np.arange(4)*np.pi/2
    def box(i):
        x0,y0=40+6*i,40+2*i; x1,y1=200-3*i,165-7*i
        return np.array([[x0,y0],[x1,y0],[x1,y1],[x0,y1],[x0,y0]])
    S,_=series(rng,W,H,box,13,(120,100),(.35,.35,.35,.35,1.8),angs=A,dlo=3,dhi=14); go(k,S,(W,H),seed=32)
F={"27-form-rows":p27,"28-trunk-dissolves":p28,"29-lift-and-nolift":p29,"30-closed-figure":p30,"31-flaps-throw":p31,"32-boxes":p32}
if __name__=="__main__":
    for k in sys.argv[1:]: F[k](k)
