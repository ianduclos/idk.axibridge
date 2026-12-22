"""q06: do lines stop together? the most tips lying on one straight undrawn edge, against tips scattered with the same spread"""
from r4_empty_q06b import *
def rows(T,tol=3.,minlen=60,cross=.35):
    """best edge: tips within tol of a line through two of them, whose own direction crosses it"""
    p=T[:,:2]; n=len(p); best=(0,None); 
    if n<5: return 0,None
    rng=np.random.default_rng(1); I=rng.integers(0,n,(6000,2)); I=I[np.hypot(*(p[I[:,0]]-p[I[:,1]]).T)>minlen]
    for i,j in I:
        u=p[j]-p[i]; u/=np.hypot(*u); q=np.abs((p[:,0]-p[i,0])*u[1]-(p[:,1]-p[i,1])*u[0])<tol; q&=np.abs(np.cos(T[:,2])*u[1]-np.sin(T[:,2])*u[0])>cross
        # tips must be spread, not one bundle
        s=np.unique(np.round((p[q]@u)/8)); 
        if len(s)>best[0]: best=(len(s),q)
    return best
def scat(T,rng): Q=T.copy(); Q[:,:2]+=rng.normal(size=(len(T),2))*22; return Q
if __name__=="__main__":
    O=R/".local/matter/out"; rng=np.random.default_rng(0); 
    def rep(n,T):
        a=rows(T)[0]; b=np.mean([rows(scat(T,rng))[0] for _ in range(4)]); return len(T),a,b
    for n in("r4-large/all/q03-one-hand-opened","r4-kimono/all/q05-four-weavers-no-plan","r4-empty/all/q03-stops-short","r4-empty/all/q05-where-paper-sags"):
        f=O/(n+".json"); T,_,_=tips_strokes(f); 
        if "stops" in n or "large" in n or "sags" in n: T=free(T,ours(f))
        print("%-42s tips %d, on one edge %d, jittered %.1f"%((n,)+rep(n,T)))
    for g in("matisse","hokusai","ingres"):
        r=[]
        for k in [k for k in CROP if k.startswith(g)][:6]:
            e=ends(scan(k)); r.append(rep(k,np.c_[e[:,1],e[:,0],np.arctan2(e[:,2],e[:,3]),0*e[:,0]]))
        print(g,"median tips, on one edge, jittered",np.round(np.median(r,0),1))
