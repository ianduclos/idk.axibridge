"""q13: every 40 mm the pen goes back to the pot and does not lift. Walks prefer worn ways and go round what is drawn."""
from r4_large_q06 import *
from skimage.graph import MCP_Geometric
from scipy.ndimage import gaussian_filter, gaussian_filter1d
def walks(A,pot,W,H,g=4.,DIP=40.,seed=3):
    r=np.random.default_rng(seed)
    dips=[]                                                              # where the ink ran out
    acc=0
    for s in A:
        q=rs(s["p"],1.); 
        for x in q:
            acc+=1
            if acc>=DIP: dips.append(x); acc=0
    dips=np.array(dips); n=len(dips); print("dips",n)
    ny,nx=int(H/g),int(W/g); draw=np.zeros((ny,nx))
    for s in A: q=rs(s["p"],2.)/g; draw[np.clip(q[:,1].astype(int),0,ny-1),np.clip(q[:,0].astype(int),0,nx-1)]=1
    ground=1+.5*np.abs(gaussian_filter(r.normal(size=(ny,nx)),14)*50)+6*np.clip(gaussian_filter(draw,1.2)*2,0,1); worn=np.zeros((ny,nx)); par={}; c=lambda p:(int(np.clip(p[1]/g,1,ny-2)),int(np.clip(p[0]/g,1,nx-2))); root=c(pot); par[root]=None; leaf=[]
    for i in np.argsort(np.linalg.norm(dips-pot,axis=1)):               # nearest work first
        m=MCP_Geometric(ground*np.where(worn>0,.22,1.)); m.find_costs([c(dips[i])],[root]); path=m.traceback(root)[::-1]; path=path if path[0]==c(dips[i]) else path[::-1]
        for a,e in zip(path[:-1],path[1:]):
            if a in par: break
            par[a]=e
        leaf.append((c(dips[i]),dips[i])); 
        for a in path: worn[a]=1
    kids={}; 
    for a,e in par.items():
        if e is not None: kids.setdefault(e,[]).append(a)
    pos={a:np.array([(a[1]+.5)*g,(a[0]+.5)*g]) for a in par}; cnt={}
    for l,_ in leaf: cnt[l]=cnt.get(l,0)+1
    order=[root]; 
    for a in order: order+=kids.get(a,[])
    tot={}
    for a in order[::-1]: tot[a]=cnt.get(a,0)+sum(tot[k] for k in kids.get(a,[]))
    ends=set(cnt)|{root}
    for _ in range(260):                                                 # the ways straighten with use, heavy ones more slowly pulled aside
        new={}
        for a in order:
            if a==root: new[a]=pos[a]; continue
            nb=[(pos[par[a]],tot[a])]+[(pos[k],tot[k]) for k in kids.get(a,[])]; sw=sum(w for _,w in nb); m=sum(p*w for p,w in nb)/sw; new[a]=pos[a] if a in ends and not kids.get(a) else .5*pos[a]+.5*m
        pos=new
    # rank from left to right so that no walk crosses another
    lo={root:0}
    for a in order:
        ks=kids.get(a,[]); back=(pos[a]-pos[par[a]]) if par[a] else pos[ks[0]]-pos[a]; 
        far=lambda k,d=9:(pos[k] if d==0 or not kids.get(k) else far(max(kids[k],key=lambda z:tot[z]),d-1))
        ang=lambda k:(lambda v:np.arctan2(back[0]*v[1]-back[1]*v[0],back@v))(far(k)-pos[a]); s=lo[a]+cnt.get(a,0)
        for k in sorted(ks,key=ang): lo[k]=s; s+=tot[k]
    seen={}; T=[]; pitch=.42
    for l,p in leaf:
        rk=lo[l]+seen.get(l,0); seen[l]=seen.get(l,0)+1; ch=[]; a=l
        while a is not None: ch.append(a); a=par[a]
        C=np.array([pos[a] for a in ch]); 
        if len(C)<4: continue
        t=np.gradient(gaussian_filter1d(C,3,axis=0,mode="nearest"),axis=0); t/=np.linalg.norm(t,axis=1)[:,None]+1e-9; nr=np.c_[t[:,1],-t[:,0]]; off=np.array([(rk-lo[a]-(tot[a]-1)/2)*2*pitch for a in ch]); off=gaussian_filter1d(off,5,mode="nearest")
        for h in(-.5,.5): q=C+nr*(off+h*pitch)[:,None]; q=gaussian_filter1d(q,1.6,axis=0,mode="nearest"); q[0]=p; T.append({"p":rs(spline(q,3),1.),"w":.42})
    return T,n
if __name__=="__main__":
    W,H=1200,840; import r4_large_q03b as Q; Q.W,Q.H=W,H; pot=np.array([1085.,735.]);
    PLD=[((1100,0),np.pi/2-.12,190,.05),((0,130),-.06,200,.07),((1000,0),np.pi/2+.11,230,-.06),((0,240),.12,210,-.05),((880,0),np.pi/2+.02,170,.06),((0,330),-.05,60,0)]
    P=Pleated(); P.L=[(box(0,0,W,H),np.eye(3))]; [P.pleat(*a) for a in PLD]; b=P.bounds(); print("packet",[round(x) for x in b])
    A=P.draw(solid(int(sys.argv[1]),"thicket",np.array([(b[0]+b[2])/2-20,(b[1]+b[3])/2]),1.2,1.4))
    T,n=walks(A,pot,W,H); DIP=40.
    print("walks",len(T),"m",round(ln(T)/1000),"work m",round(ln(A)/1000,1)); save(sys.argv[2],clip(A+T,box(0,0,W,H)),(W,H),params=dict(pot=pot.tolist(),dip=DIP,dips=n))
