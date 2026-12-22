import os; os.environ.setdefault("NUMBA_NUM_THREADS","1")
import numpy as np; from numba import njit
@njit(cache=True)
def shove(P,nxt,rest,C,R,D,W,H,it,brk,M):
    """beads of diameter D on breakable threads; a disc moves along C and nothing may overlap. Ground friction: what is not touched stays."""
    cs=D*1.0; nx=int(W/cs)+3; ny=int(H/cs)+3; head=-np.ones(nx*ny,np.int32); nn=-np.ones(len(P),np.int32); act=np.empty(len(P),np.int32)
    for k in range(len(C)):
        cx,cy=C[k];r=R[k];m=0
        for i in range(len(P)):
            if abs(P[i,0]-cx)<r+M and abs(P[i,1]-cy)<r+M: act[m]=i;m+=1
        if m==0: continue
        hit=False
        for a in range(m):
            i=act[a]; dx=P[i,0]-cx;dy=P[i,1]-cy;d=(dx*dx+dy*dy)**.5
            if d<r: hit=True;break
        if not hit: continue
        for _ in range(it):
            for a in range(m):
                i=act[a]; dx=P[i,0]-cx;dy=P[i,1]-cy;d=(dx*dx+dy*dy)**.5
                if d<r:
                    if d<1e-6: dx,dy,d=1e-3,0.,1e-3
                    P[i,0]=cx+dx/d*r;P[i,1]=cy+dy/d*r
            used=np.empty(m,np.int64)
            for a in range(m):
                i=act[a]; c=min(max(int(P[i,0]/cs)+1,0),nx-1)+nx*min(max(int(P[i,1]/cs)+1,0),ny-1); used[a]=c; nn[i]=head[c];head[c]=i
            for a in range(m):
                i=act[a]; c=used[a]; X=c%nx;Y=c//nx
                for yy in range(max(Y-1,0),min(Y+2,ny)):
                    for xx in range(max(X-1,0),min(X+2,nx)):
                        j=head[xx+nx*yy]
                        while j>=0:
                            if j>i:
                                dx=P[j,0]-P[i,0];dy=P[j,1]-P[i,1];d=(dx*dx+dy*dy)**.5
                                if d<D and nxt[i]!=j and nxt[j]!=i:
                                    if d<1e-6: dx,dy,d=1e-3,1e-3,1.4e-3
                                    q=.5*(D-d)*.9/d; P[i,0]-=dx*q;P[i,1]-=dy*q;P[j,0]+=dx*q;P[j,1]+=dy*q
                            j=nn[j]
            for a in range(m): head[used[a]]=-1
            for a in range(m):
                i=act[a]; j=nxt[i]
                if j<0: continue
                dx=P[j,0]-P[i,0];dy=P[j,1]-P[i,1];d=(dx*dx+dy*dy)**.5
                if d>rest[i]*brk: nxt[i]=-1; continue
                if d>rest[i]*1.05 or d<rest[i]*.7:
                    q=.5*(d-rest[i])*.35/max(d,1e-6); P[i,0]+=dx*q;P[i,1]+=dy*q;P[j,0]-=dx*q;P[j,1]-=dy*q
class Field:
    def __init__(s,D=.8): s.D=D; s.P=np.zeros((0,2)); s.n=np.zeros(0,np.int32); s.r=np.zeros(0)
    def add(s,S):
        for l in S:
            g=np.r_[0,np.cumsum(np.hypot(*np.diff(l,axis=0).T))]; m=max(3,int(g[-1]/s.D)); t=np.linspace(0,g[-1],m); q=np.c_[np.interp(t,g,l[:,0]),np.interp(t,g,l[:,1])]; b=len(s.P)
            s.P=np.vstack([s.P,q]); s.n=np.r_[s.n,np.r_[np.arange(b+1,b+m),-1]].astype(np.int32); s.r=np.r_[s.r,np.full(m,g[-1]/(m-1))]
    def shove(s,C,R,W,H,it=5,brk=2.2,M=26.): shove(s.P,s.n,s.r,np.asarray(C,float),np.asarray(R,float),s.D,W,H,it,brk,M)
    def strokes(s,least=4):
        S=[];st=0
        for i in np.flatnonzero(s.n<0):
            if i+1-st>=least: S.append(s.P[st:i+1].copy())
            st=i+1
        return S
