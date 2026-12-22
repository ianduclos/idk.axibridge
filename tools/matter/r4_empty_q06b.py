"""q06: is a line that stops answered by another across the blank? against the same tips with shuffled directions.
Then a drawing: every tip goes on, with the bend it had when it stopped, until it meets ink. The ink itself is not drawn."""
from r4_empty_lib import *; from ink import save
def tips_strokes(f,back=9.,ends_only=True):
    d=json.loads(Path(f).read_text()); k=L/max(d["size"]); P=[np.array(s["p"])*k for s in d["strokes"]]; o=[]
    for p in P:
        for q in(p,p[::-1]):
            l=np.r_[0,np.cumsum(np.hypot(*np.diff(q,axis=0).T))]
            if l[-1]<25 or np.hypot(*(p[0]-p[-1]))<3: continue
            g=np.c_[np.interp([0,back,2*back],l,q[:,0]),np.interp([0,back,2*back],l,q[:,1])]; v=g[0]-g[1]; w=g[1]-g[2]
            a=np.arctan2(v[1],v[0]); da=np.angle(np.exp(1j*(a-np.arctan2(w[1],w[0])))); o.append((*g[0],a+da/2,da/back))
    return np.array(o),d["size"],k
def free(T,m,r=5):
    """keep tips that end in the open"""
    H,Wd=m.shape; o=[]
    for t in T:
        p=t[:2]+r*np.array([np.cos(t[2]),np.sin(t[2])]); x,y=p.astype(int)
        if 3<x<Wd-3 and 3<y<H-3 and not m[y-2:y+3,x-2:x+3].any(): o.append(t)
    return np.array(o).reshape(-1,4)
def answered(T,mind=40,tol=.06):
    if len(T)<4: return np.nan,[]
    p=T[:,:2]; u=np.c_[np.cos(T[:,2]),np.sin(T[:,2])]; d=p[None]-p[:,None]; t=(d*u[:,None]).sum(2); off=np.abs(d[...,0]*u[:,None,1]-d[...,1]*u[:,None,0]); face=u@u.T
    A=(t>mind)&(off<np.maximum(4,tol*t))&(face<-.94); A&=A.T; return A.any(1).mean(),np.argwhere(np.triu(A))
if __name__=="__main__":
    O=R/".local/matter/out"; rng=np.random.default_rng(0)
    for n in("r4-large/all/q03-one-hand-opened","r4-kimono/all/q05-four-weavers-no-plan","r4-empty/all/q03-stops-short","r4-empty/all/q05-where-paper-sags","r4-empty/all/q02-pushed-aside"):
        f=O/(n+".json"); m=ours(f); T,_,_=tips_strokes(f); T=free(T,m); a,_=answered(T); b=[]
        for _ in range(20): Q=T.copy(); Q[:,2]=rng.permutation(Q[:,2]); b.append(answered(Q)[0])
        print("%-42s tips in the open %4d answered %.2f shuffled %.2f"%(n,len(T),a,np.mean(b)))
    for g in("matisse","hokusai","ingres"):
        r=[]
        for k in CROP:
            if not k.startswith(g): continue
            e=ends(scan(k)); T=np.c_[e[:,1],e[:,0],np.arctan2(e[:,2],e[:,3]),0*e[:,0]]; a=answered(T)[0]; Q=T.copy(); b=[]
            for _ in range(5): Q[:,2]=rng.permutation(Q[:,2]); b.append(answered(Q)[0])
            r.append((a,np.mean(b)))
        print(g,"answered, shuffled",np.round(np.median(r,0),2))
    # the drawing
    f=O/"r4-large/all/q03-one-hand-opened.json"; m=ours(f); T,size,k=tips_strokes(f); T=free(T,m); S=[]; H,Wd=m.shape
    for x,y,a,c in T:
        c=np.clip(c,-.02,.02); p=[(x,y)]
        for i in range(4000):
            a+=c*.5; x+=.5*np.cos(a); y+=.5*np.sin(a); c*=.9985
            if not(0<=x<Wd-1 and 0<=y<H-1): break
            p.append((x,y))
            if i>14 and m[int(y),int(x)]: break
        S.append(np.array(p)/k)
    save("r4-empty","q06-where-they-were-going",S,size=size,px=3200,params=dict(source="r4-large q03-one-hand-opened, its ink not drawn",tips=len(T)))
