"""q03 next: pieces planned to touch everywhere, sewn one after another, no outline at all. Whatever edge shows, the pulling made."""
from r4_kimono_q03 import *
r=np.random.default_rng(3); W,H=940,640
F=[blob(r,(450,320),330,5,.28,sq=.8)]
def cutline(r,g):
    c=np.array(g.representative_point().coords[0]); a=r.uniform(0,np.pi); t=np.linspace(-1,1,60); d=np.array([np.cos(a),np.sin(a)]); n=np.array([-d[1],d[0]]); w=r.uniform(10,55)*np.sin(np.pi*t*r.uniform(.4,1.4)+r.uniform(0,6)); return LineString(c+t[:,None]*900*d*1.0+w[:,None]*n*(1 if r.random()<.6 else 0))
while len(F)<13:
    F.sort(key=lambda g:-g.area); g=F.pop(0); q=[p for p in split(g,cutline(r,g)).geoms if p.area>300]; F+=q
F=[F[i] for i in r.permutation(len(F))]; regs=[]
for i,g in enumerate(F):
    if i in(2,7): continue        # two pieces were never filled
    regs.append((g,r.uniform(0,180),r.choice([1.9,2.3,2.3,3.4]),False))
C=Cloth(W,H); S,k=sew(C,regs,1.15); m=np.vstack(S).min(0); print(m,np.vstack(S).max(0))
save("q03-planned-to-touch-no-outline",S,(W,H),seed=3,px=3200,params=dict(tension=1.15,pieces=len(regs),left_empty=2))
