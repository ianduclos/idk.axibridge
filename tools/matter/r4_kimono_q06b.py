"""q06 next: rakers. The strokes of the mown field are dragged by rakes, bunch in front of the teeth, and tear where they are stretched too far."""
from r4_kimono_q06 import *
r=np.random.default_rng(9); W,H=900,640; stones=[(330,250,20),(610,410,34),(560,190,9),(250,440,12)]
crew=[dict(start=.02,w=42,bite=3.6,dull=.012,whet=.35,**{"from":0,"to":1500}),dict(start=.0,w=36,bite=3.0,dull=.022,whet=.25,**{"from":14,"to":900}),dict(start=.5,w=46,bite=4.2,dull=.008,whet=.5,**{"from":40,"to":1150}),dict(start=.48,w=30,bite=2.4,dull=.03,whet=.12,**{"from":70,"to":1500})]
Q=[s for s,_,_ in mow(r,W,H,stones,crew,1500)[0]]; X=np.vstack(Q); lab=np.repeat(np.arange(len(Q)),[len(q) for q in Q]); rest=np.r_[np.hypot(*np.diff(X,axis=0).T),0]
r=np.random.default_rng(77); mid=X.mean(0); pulls=0
for k in range(150):                                         # two rakers work inwards from the lower left, walking backwards, and stop for the night
    t=k/150; c=X[int(r.integers(len(X)))]
    if c[0]>560 and c[1]<420: continue                       # they never got to this side
    d=np.array([.35,-1.]) if c[1]>400 else np.array([1.,.25]); d=d/np.hypot(*d)+r.normal(size=2)*.12; d/=np.hypot(*d); n=np.array([-d[1],d[0]]); w=r.uniform(20,34); Lp=r.uniform(40,85)
    v=X-c; s=v@d; u=v@n; m=(np.abs(u)<w)&(s>-6)&(s<Lp); tooth=1-np.exp(-((w-np.abs(u))/3.)); X[m]+=((Lp-s[m])*(.80+.12*tooth[m]*0)*tooth[m])[:,None]*d; pulls+=1
S=[]
g=np.hypot(*np.diff(X,axis=0).T); br=np.flatnonzero((lab[1:]!=lab[:-1])|(g>np.maximum(6*rest[:-1],3.)))+1
S=[q for q in np.split(X,br) if len(q)>2 and np.hypot(*np.diff(q,axis=0).T).sum()>1.2]; print(pulls,len(S))
save("q06-raked-and-left-for-the-night",S,(W,H),seed=77,px=3200,params=dict(pulls=pulls))
