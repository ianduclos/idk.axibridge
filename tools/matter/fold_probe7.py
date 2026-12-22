import sys
from fold_hand import *
from fold_probe6 import series
def gen(rng,W,H,g,n,anchor,nf=3,off=1.3,smooth=2,ws=(.35,),back=1,**k):
    S=[dict(p=g,w=ws[0])]; cur=g
    for i in range(1,n):
        pk=refold(rng,W,H,nf,anchor(i) if callable(anchor) else anchor,**k)
        h=retrace(cur,pk,off,smooth)
        if h is None: break
        L=one(pk,h)
        if not L: break
        S+=[dict(p=p,w=ws[i%len(ws)]) for p in L]
        cur=max(L,key=len)
    return S
def p33(k):
    rng=np.random.default_rng(33); g=spline([[20,60],[100,40],[140,150],[190,120],[280,170]],1200)
    go(k,gen(rng,300,218,g,26,(150,109)),(300,218),seed=33)
def p34(k):
    rng=np.random.default_rng(34); g=np.array([[40,30],[180,30],[180,270],[40,270],[40,31]],float)
    go(k,gen(rng,218,300,g,22,lambda i:(110,150),nf=2,off=2.2,smooth=0,ws=(.35,.35,.35,.35,1.5),dlo=3,dhi=12),(218,300),seed=34)
def p35(k):  # one history, several kinds of thing drawn at different depths
    rng=np.random.default_rng(35); W,H=300,218; c=(90,70); pk=Packet(W,H); S=[]; kw=dict(dlo=4,dhi=16)
    def D(g,w): S.extend(dict(p=p,w=w) for p in one(pk,g))
    for i in range(6): D(np.array([[24,30+i*6],[190,30+i*6]]),.3)
    for i in range(3): pk=fold_on(pk,rng,c,**kw)
    big=spline([[30,190],[80,60],[150,130],[190,40],[260,60]],1000)
    S.extend(dict(p=p,w=4) for p,f,_,_ in pk.ink(big) if f)
    for i in range(3): pk=fold_on(pk,rng,c,**kw)
    for i in range(6): D(np.array([[24,33+i*6],[190,33+i*6]]),.3)
    for i in range(5): pk=fold_on(pk,rng,c,**kw)
    for o in (0,3,4.5,9): D(rake(big,[o])[0],.5)
    go(k,S,(W,H),seed=35)
def p36(k):  # trunk again, tall, two lines only heavy
    rng=np.random.default_rng(36); W,H=218,300
    g=spline([[109,285],[100,200],[130,150],[70,110],[110,50],[160,95],[190,40]],1500)
    S,_=series(rng,W,H,g,34,(108,282),(.3,)*9+(2.8,),shift=(.8,.0),dlo=2,dhi=11); go(k,S,(W,H),seed=36)
F={"33-copy-of-copy":p33,"34-copy-of-frame":p34,"35-one-history":p35,"36-trunk-tall":p36,"70-trunk-tall-again":p36}
if __name__=="__main__":
    for k in sys.argv[1:]: F[k](k)
