import os; os.environ.setdefault("NUMBA_NUM_THREADS","1")
import numpy as np; from numba import njit
@njit(cache=True)
def _push(P,C,R,soft):
    for k in range(len(C)):
        cx,cy=C[k]; r=R[k]; o=r*soft
        for i in range(len(P)):
            dx=P[i,0]-cx
            if dx>o or dx<-o: continue
            dy=P[i,1]-cy; d=(dx*dx+dy*dy)**.5
            if d<o and d>1e-9: q=r+(d/o)*(o-r); P[i,0]=cx+dx/d*q; P[i,1]=cy+dy/d*q
def refine(l,hi,lo=.12):
    g=np.hypot(*np.diff(l,axis=0).T); keep=np.r_[True,g>lo]; keep[-1]=True; l=l[keep]
    if len(l)<2: return l
    g=np.hypot(*np.diff(l,axis=0).T); n=np.maximum(1,np.ceil(g/hi).astype(int))
    if n.max()==1: return l
    i=np.repeat(np.arange(len(n)),n); t=(np.arange(n.sum())-np.repeat(np.r_[0,np.cumsum(n)[:-1]],n))/np.repeat(n,n); return np.vstack([l[i]+(l[i+1]-l[i])*t[:,None],l[-1]])
def push(S,path,rad,soft=1.35,every=12,hi=1.5,tear=None):
    """a blunt thing moved along path (n,2), radius rad (n), through strokes S. tear: longest a 12-step stretch may get before it breaks."""
    S=[refine(np.asarray(s,float),hi) for s in S]
    for a in range(0,len(path),every):
        C,R=path[a:a+every],rad[a:a+every]; n=[len(s) for s in S]; X=np.vstack(S); _push(X,C.astype(float),np.asarray(R,float),soft); Q=np.split(X,np.cumsum(n)[:-1]); S=[]
        for q in Q:
            if tear:
                g=np.hypot(*np.diff(q,axis=0).T); b=np.flatnonzero(g>tear)+1; S+=[refine(z,hi) for z in np.split(q,b) if len(z)>2]
            else: S.append(refine(q,hi))
    return S
def wander(r,p,h,n,R,turn=.02,step=1.,grow=0.):
    P=[];Q=[];c=0.;p=np.array(p,float)
    for i in range(n): c=c*.985+r.normal()*turn*.09; h+=c*step; p=p+step*np.array([np.cos(h),np.sin(h)]); P.append(p.copy()); Q.append(R*(1+grow*np.sin(i/n*np.pi))*min(1,(i+8)/40))
    return np.array(P),np.array(Q)
