"""q10: the slack tangle of q01 is treated as cloth. Running stitches go through it and are pulled; the cloth gathers along them."""
import json
from r4_large_lib import *
from numba import njit
from scipy.ndimage import map_coordinates
S=8.
@njit(cache=True)
def relax(P,I,J,L,k,n,ks):
    for it in range(n):
        for e in range(len(I)):
            i,j=I[e],J[e]; dx=P[j,0]-P[i,0]; dy=P[j,1]-P[i,1]; d=(dx*dx+dy*dy)**.5+1e-9; s=k[e] if d>L[e] else ks[e]
            f=.5*s*(d-L[e])/d; P[i,0]+=f*dx; P[i,1]+=f*dy; P[j,0]-=f*dx; P[j,1]-=f*dy
    return P
def gather(W,H,threads,n=2500):
    """threads: [(path, how much of its length is left)]"""
    nx,ny=int(W/S)+1,int(H/S)+1; g=lambda i,j:j*nx+i; P=np.array([[i*S,j*S] for j in range(ny) for i in range(nx)],float); E=[]
    for j in range(ny):
        for i in range(nx):
            for a,b,l in((1,0,1),(0,1,1),(1,1,2**.5),(-1,1,2**.5)):
                if 0<=i+a<nx and j+b<ny: E.append((g(i,j),g(i+a,j+b),S*l,.9 if l==1 else .35,.035))
    for path,keep in threads:
        q=rs(np.array(path,float),S*.5); ids=[]; 
        for x in q:
            k=g(int(round(x[0]/S)),int(round(x[1]/S)))
            if not ids or ids[-1]!=k: ids.append(k)
        for a,b in zip(ids[:-1],ids[1:]): E.append((a,b,np.linalg.norm(P[a]-P[b])*keep,1.,1.))
    E=np.array(E); o=np.random.default_rng(0).permutation(len(E)); E=E[o]; P=relax(P,E[:,0].astype(np.int64),E[:,1].astype(np.int64),E[:,2],E[:,3],n,E[:,4]); return P.reshape(ny,nx,2)
def carry(o,M):
    out=[]
    for s in o:
        p=rs(s["p"],2.); c=[p[:,1]/S,p[:,0]/S]; out.append({**s,"p":np.c_[map_coordinates(M[...,0],c,order=1,mode="nearest"),map_coordinates(M[...,1],c,order=1,mode="nearest")]})
    return out
def smooth(p,k=2):
    from scipy.ndimage import gaussian_filter1d
    q=gaussian_filter1d(p,k,axis=0,mode="nearest"); q[0],q[-1]=p[0],p[-1]; return q
if __name__=="__main__":
    W,H=1000,700; A=[{"p":np.array(s["p"]),"w":.4} for s in json.load(open(CORP.parents[1]/"matter/out/r4-large/all/q01-drum-eight-sessions.json"))["strokes"]]
    t=np.linspace(0,1,60); T1=np.c_[300+110*np.sin(3.2*t+.4),15+t*665]; T2=np.c_[560+400*t,520-330*t**1.7]
    M=gather(W,H,[(T1,.13),(T2,.16)],45000); M+=np.array([W*.5,H*.5])-M.reshape(-1,2).mean(0)+[70,-20]; print("threads now",[round(ln([np.c_[map_coordinates(M[...,0],[t_[:,1]/S,t_[:,0]/S],order=1),map_coordinates(M[...,1],[t_[:,1]/S,t_[:,0]/S],order=1)]])/ln([t_]),2) for t_ in (T1,T2)]); print("cloth now",M.reshape(-1,2).min(0).round(),M.reshape(-1,2).max(0).round())
    o=[{**s,"p":smooth(s["p"])} for s in carry(A,M)]; save("q10-pulled-home",clip(o,box(0,0,W,H)),(W,H),params=dict(source="q01-drum-eight-sessions",keep=[.13,.16]))
