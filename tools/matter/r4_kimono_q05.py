"""q05: lazy lines. Four people at one loom. Each lays rows where the cloth is lowest within reach, stepping in one warp at each turn, and gets up when
the place is too high. Yarns differ in thickness; one of them is weaving in white, which the pen does not draw."""
from r4_kimono_lib import *
from scipy.ndimage import gaussian_filter1d
r=np.random.default_rng(6); W,H=900,620; dx=2.; n=430; h=np.zeros(n); S=[]
P=[dict(seat=.12,reach=70,t=1.7,ink=1),dict(seat=.42,reach=110,t=3.1,ink=1),dict(seat=.68,reach=85,t=2.4,ink=0),dict(seat=.9,reach=55,t=1.5,ink=1)]
X=20+dx*np.arange(n); ends=0
for it in range(4000):
    w=P[int(r.integers(4))]; c=int(np.clip(w["seat"]*n+r.normal()*w["reach"]*.8,0,n-1)); lo,hi=max(0,c-w["reach"]),min(n,c+w["reach"])
    k=lo+int(np.argmin(gaussian_filter1d(h[lo:hi],8))); half=int(r.uniform(.35,1.)*w["reach"]); a,b=max(0,k-half),min(n,k+half)
    if h[a:b].min()>H-60: 
        ends+=1
        if ends>60: break
        continue
    q=[];base=h[a:b].mean();st=1 if r.random()<.5 else 2
    for j in range(int(r.uniform(18,90))):
        if b-a<12 or h[a:b].mean()>H-58: break
        e=np.arange(a,b); H0=gaussian_filter1d(h,3)[a:b]; y=np.maximum(h[a:b],0)+w["t"]/2; t=w["t"]*np.clip(1-(h[a:b]-h[a:b].mean())*.05,.35,1.7)   # beaten down harder where it stands high
        line=np.c_[X[e],H-30-(h[a:b]+t/2)]; q.append(line if j%2==0 else line[::-1]); h[a:b]+=t
        # step in where the neighbour is lower than us, step out where the neighbour's slope is lower still
        a=a+st if a>0 and h[a-1]<h[a]-w["t"]*.5 else max(0,a-st); b=b-st if b<n and h[min(b,n-1)]<h[b-1]-w["t"]*.5 else min(n,b+st)
    if len(q)>3 and w["ink"]: S.append(np.vstack(q))
    if r.random()<.35: w["seat"]=np.clip(w["seat"]+r.normal()*.12,0,1)
save("q05-four-weavers-no-plan",S,(W,H),seed=6,px=3200,params=dict(weavers=4,turns=len(S)))
