import numpy as np
from ink import save
from fold import *
W,H=300,218
BL="#205EA6"; RD="#AF3029"
def go(name,strokes,size=(W,H),**k): save("fold",name,[dict(s,p=thin(s['p'])) for s in strokes if len(s['p'])>1],size=size,**k)
def sweep(pk,rng,k=4,over=.15):
    a,b=pk.box(); s=b-a
    return spline(a-s*over+s*(1+2*over)*rng.random((k,2)))
def packet(rng,n,W=W,H=H,**k):
    pk=Packet(W,H); t=0
    while len(pk.folds)<n and t<200: rfold(pk,rng,**k); t+=1
    return pk
# 1: one sweep, one packet, plus proof of the packet
rng=np.random.default_rng(1); pk=packet(rng,5); g=sweep(pk,rng)
go("01-proof-packet",[dict(p=o,w=.2,c="#878580") for o in pk.outline()]+[dict(p=g,w=.8)],seed=1,size=(W,H))
P=pk.ink(g); go("02-one-sweep",[dict(p=p,w=.8) for p,f,_,_ in P if f],seed=1)
# 3: verso shows through thin
go("03-one-sweep-verso",[dict(p=p,w=1.1 if f else .25) for p,f,_,_ in P if f is not None],seed=1)
# 4: six packets, a sweep each, bold on recto
rng=np.random.default_rng(4); S=[]
for i in range(7):
    pk=packet(rng,rng.integers(2,7)); w=[.3,.3,2.2,.5,.3,.9,.3][i]
    for p,f,_,_ in pk.ink(sweep(pk,rng,int(rng.integers(3,7)))):
        if f: S.append(dict(p=p,w=w))
go("04-seven-packets",S,seed=4)
# 5: irregular pleats, big closed loops across them
rng=np.random.default_rng(5); pk=Packet(W,H); x=40
for i in range(9):
    d=rng.uniform(5,16); a,b=pk.box()
    if x>b[0]-10: break
    an=rng.normal(0,.05)
    pk.fold((x,109),an); 
    pk.fold((x-d,109),np.pi+an+rng.normal(0,.03),seed=(x-d-1,109)); x+=rng.uniform(4,22)
a,b=pk.box(); S=[]
print("pleat",len(pk.F),a,b)
for j in range(3):
    th=np.linspace(0,2*np.pi,200); c=(a+b)/2+rng.normal(0,15,2); r=rng.uniform(30,95)
    S+=[dict(p=p,w=[.5,1.6,.3][j]) for p,f,_,_ in pk.ink(np.stack([c[0]+r*.8*np.cos(th),c[1]+r*np.sin(th)],1)) if f]
go("05-pleat-loops",S,seed=5)
# 6: crumple: many small partial folds, one long line
rng=np.random.default_rng(6); pk=packet(rng,26,part=.95,axis=0,under=.1); print("crumple",len(pk.F),pk.box())
S=[]
for j in range(3):
    S+=[dict(p=p,w=[1.2,.3,.3][j]) for p,f,_,_ in pk.ink(sweep(pk,rng,6,0.02)) if f]
go("06-crumple",S,seed=6)
