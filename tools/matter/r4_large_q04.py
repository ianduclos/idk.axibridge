"""q04: ten parties survey one large thing; to the right they agree less. The compiler joins every cut line to its other half with a straight connector."""
from r4_large_lib import *
from scipy.spatial import cKDTree
import solids_gen as G
W,H=1000,700; sd,name,amp=int(sys.argv[1]),sys.argv[2],float(sys.argv[3]); r=np.random.default_rng(sd)
o,sz=G.generate(sd,make=sys.argv[4],rough=0,near=float(sys.argv[5]),ply=3); print(G.generate.last); K=W/sz[0]
S=[rs(s["p"]*K,1.) for s in o if len(s["p"])>3]
st=np.array([[90,170],[120,520],[300,330],[380,620],[430,110],[600,420],[650,120],[760,600],[860,300],[940,90]],float)+r.normal(size=(10,2))*30
err=np.clip((st[:,0]-150)/850,0,1)**1.6*amp; A=[rot(r.normal()*.22*e)*(1+r.normal()*.10*e) for e in err]; t=r.normal(size=(10,2))*70*err[:,None]
T=cKDTree(st); f=lambda p,i:(p-st[i])@A[i].T+st[i]+t[i]; out=[]; con=[]
for s in S:
    k=T.query(s)[1]; c=np.flatnonzero(np.diff(k))
    for a,b in zip(np.r_[0,c+1],np.r_[c+1,len(s)]):
        if b-a>1: out.append(f(s[a:b],k[a]))
    for i in c:
        a,b=f(s[i],k[i]),f(s[i+1],k[i+1])
        if np.linalg.norm(b-a)>1.2: con.append(np.array([a,b]))
print("connectors",len(con),"longest",max(np.linalg.norm(c[1]-c[0]) for c in con)); save(name,clip(out+con,box(0,0,W,H)),(W,H),seed=sd,params=dict(amp=amp,source=G.generate.last,connectors=len(con)))
