"""q03: what are doorposts made of? tip-tip (a line broke), tip-flank (a line stopped short), flank-flank (a channel), edge (the paper is a post)"""
from r4_empty_lib import *
from r4_empty_lib import _ray
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
def posts(m,minr=25):
    e=ends(m)[:,:2] if m.any() else np.zeros((0,2)); D=dist(m); _,ind=ndi.distance_transform_edt(~np.pad(m,1,constant_values=True),return_indices=True); o=[]
    for q in rooms(D,minr=minr):
        if not q["d"]: continue
        dy,dx=q["d"]; n=np.array([ind[0][dy+1,dx+1]-1-dy,ind[1][dy+1,dx+1]-1-dx],float); n/=np.hypot(*n)+1e-9; k=[];pt=[]
        for s in(1,-1):
            t,ed=_ray(m,dy,dx,s*n[0],s*n[1],0); p=np.array([dy+s*n[0]*t,dx+s*n[1]*t]); pt.append(p)
            near=len(e) and np.min(np.hypot(*(e-p).T))<max(8,.35*q["m"])
            k.append("edge" if ed else "tip" if near else "flank")
        o.append(("-".join(sorted(k)),q["r"],q["m"],pt))
    return o
def job(j):
    g,k=j; m=scan(k) if g!="ours" else ours(k); return g,k,[(a,b,c) for a,b,c,_ in posts(m)]
if __name__=="__main__":
    J=[(g,k) for g,k,_ in json.load(open(W/"q01b.json"))]; J=[j for j in J if j[0]!="ours"]+[j for j in J if j[0]=="ours"][::2]
    with ProcessPoolExecutor(2) as ex: res=list(ex.map(job,J))
    for g in("matisse","hokusai","ingres","ours"):
        c=Counter(a for h,k,o in res if h==g for a,_,_ in o); n=sum(c.values()); print(g,n,{a:f"{100*b/n:.0f}%" for a,b in c.most_common()})
