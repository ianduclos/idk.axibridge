"""q01 again: small folds at the rim, a big cloth. The back of the cloth shows only the longest threads, thinly."""
from r4_kimono_lib import *
def fold(F,c,n):
    u=np.array([-n[1],n[0]]); hp=Polygon([c+u*3e3,c-u*3e3,c-u*3e3+n*3e3,c+u*3e3+n*3e3]); R=np.eye(2)-2*np.outer(n,n); s=2*n*(c@n); stay=[]; go=[]
    for p,A,o,f in F:
        a=p.difference(hp); g=p.intersection(hp)
        if a.area>1: stay.append((a,A,o,f))
        if g.area>1: go.append((af.affine_transform(g,[*R[0],*R[1],*s]),R@A,R@o+s,-f))
    return stay+go[::-1]
r=np.random.default_rng(21); W,H=900,640; CW,CH=1000,760
front=[];back=[]
for i in range(30):
    c=np.array([r.uniform(0,CW),r.uniform(0,CH)]); R=r.uniform(25,110); a=r.choice([4.,4,94]); q=r.uniform(.4,1); b=blob(r,c,R,4,.35,sq=q)
    for y,l in scan(b,2.,a): front.append(LineString(l)); 
    for y,l in scan(b,7.,a+90): front.append(LineString(l)); back.append(LineString(l))
fr,ba=shapely.MultiLineString(front),shapely.MultiLineString(back)
F=[(box(0,0,CW,CH),np.eye(2),np.zeros(2),1)]; k=0
while k<8:
    al=unary_union([f[0] for f in F]); t=r.uniform(0,2*np.pi); n=np.array([np.cos(t),np.sin(t)]); d=np.array(al.exterior.coords)@n if al.geom_type=="Polygon" else np.r_[0]
    G=fold(F,n*(d.min()+(d.max()-d.min())*r.uniform(.62,.85)),n); F=G;k+=1
S=[];cover=Polygon()
for p,A,o,f in F[::-1]:
    v=p.difference(cover); cover=cover.union(p)
    if v.area>1: S+=lines(af.affine_transform(fr if f>0 else ba,[*A[0],*A[1],*o]).intersection(v))
b=cover.bounds; print(b); m=np.array([(W-b[0]-b[2])/2+70,(H-b[1]-b[3])/2-30])
save("q01-folded-print-back-showing",[s+m for s in S],(W,H),seed=21,px=3200,params=dict(folds=8,facets=len(F)))
