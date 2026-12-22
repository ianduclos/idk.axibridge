"""q10: one rule for every line. Start somewhere free, keep the distance you find to the nearest line, bend no tighter than a wire, stop at what is already there."""
from r4_kimono_lib import *
from scipy.spatial import cKDTree
r=np.random.default_rng(2); W,H=1000,700; P=np.zeros((0,2)); A=np.zeros(0); S=[]; tree=None; R=30.; DS=1.5
def walk(p,a,sg,D):
    out=[]; x=p.copy(); h=a; c=r.normal()*.004; side=0
    for n in range(900):
        k=0.
        if tree is not None:
            dd,i=tree.query(x,k=1)
            if dd<34:
                t=A[i]; dh=(t-h+np.pi/2)%np.pi-np.pi/2; v=P[i]-x; s=np.sign(-np.sin(h)*v[0]+np.cos(h)*v[1]) or 1; k=np.clip(dh*.05+s*(dd-D)*.004,-1/R,1/R)
            else: c=c*.985+r.normal()*.0009; k=c
        else: c=c*.985+r.normal()*.0009; k=c
        h+=k*DS; q=x+DS*np.array([np.cos(h),np.sin(h)])
        if not(22<q[0]<W-22 and 22<q[1]<H-22): break
        if tree is not None and n>2 and tree.query(q)[0]<1.5: out.append(q); break
        if len(out)>45 and np.hypot(*(np.array(out[:-40:4])-q).T).min()<3: break
        out.append(q); x=q
    return out,h
fails=0
while len(S)<330 and fails<4000:
    n=len(S); p=r.uniform([30,30],[W-30,H-30]); D=9e9 if tree is None else tree.query(p)[0]
    if D<2.6 or (n>14 and D>26) : fails+=1; continue
    a=r.uniform(0,2*np.pi) if n<=14 and D>34 or tree is None else A[tree.query(p)[1]]
    f,_=walk(p,a,1,min(D,34)); b,_=walk(p,a+np.pi,1,min(D,34)); l=np.array(b[::-1]+[p]+f)
    if len(l)<14: fails+=1; continue
    S.append(l); t=np.arctan2(*np.gradient(l,axis=0).T[::-1]); P=np.vstack([P,l]); A=np.r_[A,t]; tree=cKDTree(P)
print(len(S),fails); save("q10-first-and-last-by-one-rule",S,(W,H),seed=2,px=3200,params=dict(lines=len(S),wire_radius=R))
