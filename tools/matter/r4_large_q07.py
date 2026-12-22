"""q07: nothing is drawn but lines pulled tight from here to there. What they go round is not drawn."""
from r4_large_taut import *
import shapely.affinity
W,H=1100,780; r=np.random.default_rng(int(sys.argv[1])); 
def shape(c,k,a,kind):
    n=5 if kind=="cut" else 7; t=np.sort(r.uniform(0,2*np.pi,n)); p=np.c_[np.cos(t),np.sin(t)]*np.array(k)@rot(a).T*r.uniform(.8,1.1,(n,1)); g=Polygon(p).convex_hull; e=6 if kind=="cut" else 28; return shapely.affinity.translate(g.buffer(-e*.5).buffer(e),*c)
obs=[shape(*x) for x in [((250,250),(120,95),.4,"cut"),((455,560),(70,130),-.3,"soft"),((640,190),(60,60),.2,"cut"),((800,420),(150,75),.9,"cut"),((965,640),(55,70),0,"soft"),((150,560),(60,42),.5,"cut")]]
B=Board(obs); o=[]
def comb(p,q,n): return np.linspace(p,q,n)
for a,b in zip(comb((25,300),(95,700),150),comb((1075,60),(1000,330),150)): o.append(B.lay(a,b))
for a,b in zip(comb((330,20),(420,28),70),comb((700,755),(1080,735),70)): o.append(B.lay(a,b))
for a,b in zip(comb((20,60),(24,130),45),comb((560,765),(300,750),45)): o.append(B.lay(a,b))
print(B.n); save(sys.argv[2],[{"p":p,"w":.42} for p in o],(W,H),seed=int(sys.argv[1]))
