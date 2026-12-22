"""q13: the least ink that still holds a page's blanks. Strokes are cut into pieces at their bends; the piece that matters least goes first;
no large blank may ever see an opening wider than GAP degrees."""
from r4_empty_q10 import *
def pieces(S,step=55):
    o=[]
    for s in S:
        l=LineString(s); 
        if l.length<6: continue
        n=max(1,round(l.length/step)); q=np.array([l.interpolate(t).coords[0] for t in np.linspace(0,l.length,max(3,int(l.length/1.5)))]); k=np.linspace(0,len(q)-1,n+1).astype(int); o+=[q[a:b+1] for a,b in zip(k[:-1],k[1:]) if b-a>1]
    return o
def horizon(C,Q,n=180):
    """for each centre: list per direction of (distance,piece) sorted"""
    H_=[]
    for c in C:
        rows=[[] for _ in range(n)]
        for i,q in enumerate(Q):
            v=q-c; a=np.unwrap(np.arctan2(v[:,1],v[:,0])); d=np.hypot(*v.T); m=min(a.min(),a.max()); M=max(a.min(),a.max())
            for t in range(int(np.ceil(m*n/6.28318)),int(M*n/6.28318)+1):
                th=t*6.28318/n; j=np.flatnonzero((a[:-1]-th)*(a[1:]-th)<=0)
                if len(j): rows[t%n].append((d[j].min(),i))
        H_.append([sorted(r) for r in rows])
    return H_
def widest(on):
    if on.all(): return 0
    if not on.any(): return 360
    k=np.flatnonzero(on); g=np.diff(np.r_[k,k[0]+len(on)])-1; return g.max()*360/len(on)
def least(C,R_,Q,GAP=75,far=2.6):
    """a direction counts as held only if ink stands within far*radius"""
    n=180; Hz=horizon(C,Q,n); reach=[[{i for d,i in r if d<far*rr} for r in h] for h,rr in zip(Hz,R_)]; cnt=np.array([[len(s) for s in h] for h in reach]); lim=[max(GAP,widest(c>0)) for c in cnt]
    use=[[] for _ in Q]
    for a,h in enumerate(reach):
        for t,s in enumerate(h):
            for i in s: use[i].append((a,t))
    leng=[LineString(q).length for q in Q]; alive=set(range(len(Q))); order=sorted(alive,key=lambda i:len(use[i])/leng[i])
    for i in order:
        u=use[i]; 
        for a,t in u: cnt[a,t]-=1
        if any(widest(cnt[a]>0)>lim[a] for a in {a for a,_ in u}):
            for a,t in u: cnt[a,t]+=1
        else: alive.discard(i)
    return sorted(alive),lim
if __name__=="__main__":
    P,ro=chambers(T,size); k=L/max(size); ro=[q for q in ro if q["r"]/k>21]; C=np.array([[q["p"][1]/k,q["p"][0]/k] for q in ro]); R_=[q["r"]/k for q in ro]
    Q=pieces([q for s in T for q in lines(LineString(s).intersection(box(1,1,999,699)))]); K,lim=least(C,R_,Q); full=sum(LineString(q).length for q in Q); got=sum(LineString(Q[i]).length for i in K)
    print(len(C),"blanks",len(Q),"pieces ->",len(K),"ink kept %.0f%%"%(100*got/full),np.round(lim))
    S=[Q[i] for i in K]; json.dump([s.tolist() for s in S],open(W/"q13.json","w")); np.save(W/"q13-c.npy",np.c_[C,R_])
    save("r4-empty","q13-least-ink",S,size=size,px=3200,params=dict(gap=75,blanks=len(C),kept=got/full))
