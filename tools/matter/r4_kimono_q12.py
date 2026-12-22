"""q12: fill, clear, fill what was cleared, clear again. Every edge is old fill pushed aside; every fill after the first stops at such an edge."""
from r4_kimono_lib import *; from r4_kimono_push import *
from PIL import Image,ImageDraw; from scipy.ndimage import distance_transform_edt as edt,label
r=np.random.default_rng(52); W,H=1200,820; 
def dist(S):
    im=Image.new("L",(W,H),255); d=ImageDraw.Draw(im)
    for s in S:
        if len(s)>1: d.line([tuple(p) for p in s],fill=0)
    return edt(np.asarray(im)>0)
def crew(S,c,R,ang,p,yarn):
    """rows laid from one side of an open place until they meet something or the yarn is gone; the row starts where the last one could be followed"""
    D=dist(S); u=np.array([np.cos(ang),np.sin(ang)]); n=np.array([-u[1],u[0]]); out=[]; used=0; x=np.array(c,float)
    ok=lambda q:12<q[0]<W-12 and 12<q[1]<H-12 and D[int(q[1]),int(q[0])]>1.6
    for side in (1,-1):
        y=x.copy()
        for j in range(int(R/p)):
            if side==-1 and j==0: y=y-n*p; continue
            if not ok(y): break
            a=y.copy();b=y.copy()
            while ok(a-u) and np.hypot(*(a-x))<R*1.5: a=a-u
            while ok(b+u) and np.hypot(*(b-x))<R*1.5: b=b+u
            out.append(np.array([a,b] if j%2 else [b,a])); used+=np.hypot(*(b-a)); m=(a+b)/2; y=y*.35+m*.65+side*n*p
            if used>yarn: return out
    return out
S=[]
for c,R,a,p,yn in (((250,300),190,.12,3.4,26000),((830,540),230,1.9,5.2,24000)): S+=crew(S+[np.array([[0,0],[1,0]])],c,R,a,p,yn)
log=[]
for rnd in range(4):
    for _ in range((5,5,4,3)[rnd]):
        X=np.vstack([s[[0,-1]] for s in S]); p=X[int(r.integers(len(X)))]+r.normal(size=2)*30; h=np.arctan2(*(np.array([W/2,H/2])+r.normal(size=2)*170-p)[::-1]); R=float(r.choice([14,24,38,60,82])); n=int(r.uniform(120,430)); S=push(S,*wander(r,p,h,n,R,.025,grow=r.uniform(0,.7)),tear=6.)
    S=[s for s in S if np.hypot(*np.diff(s,axis=0).T).sum()>3]
    if rnd<3:
        for _ in range((4,5,4)[rnd]):                       # the next crew goes to the widest open place near existing work
            D=dist(S); D[:20]=0;D[-20:]=0;D[:,:20]=0;D[:,-20:]=0; D=np.where(D>95,0,D)*r.uniform(.6,1,D.shape); y,x=np.unravel_index(np.argmax(D),D.shape); S+=crew(S,(x,y),D[y,x]*2.2,r.uniform(0,np.pi),float(r.choice([2.2,3.,4.2,6.])),r.uniform(3000,15000))
    log.append(len(S))
S=[s for s in S if len(s)>1]; X=np.vstack(S); print(log,X.min(0),X.max(0)); save("q12-fill-becomes-edge-becomes-fill",S,(W,H),seed=52,px=3200,params=dict(rounds=4))
