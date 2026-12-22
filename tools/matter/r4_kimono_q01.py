"""q01: a printed cloth folded flat again and again. Printed one side, in patches. No outline is drawn."""
from r4_kimono_lib import *
r=np.random.default_rng(4); W,H=760,540
cloth=box(0,0,980,640)
pr=[]                                                    # the print, in cloth coordinates: patches of crossed strokes
for i in range(26):
    c=np.array([r.uniform(30,950),r.uniform(30,610)]); R=r.uniform(28,95); a=r.choice([8.,8,8,98]); p=2.1
    for k,b in enumerate((a,a+90)):
        for y,l in scan(blob(r,c,R*(1 if k==0 else .8),4,.3,sq=r.uniform(.5,1)),p if k==0 else p*3,b):
            d=(l[1]-l[0])/max(1e-6,np.hypot(*(l[1]-l[0]))); pr.append(np.array([l[0]-d*r.uniform(0,5),l[1]+d*r.uniform(0,5)]))
pr=shapely.MultiLineString([LineString(q) for q in pr])
F=[(cloth,np.eye(2),np.zeros(2),1)]                      # facets bottom to top: polygon in table space, cloth->table map, face
for i in range(7):
    b=unary_union([f[0] for f in F]).bounds; c=np.array([r.uniform(b[0]+.25*(b[2]-b[0]),b[2]-.25*(b[2]-b[0])),r.uniform(b[1]+.25*(b[3]-b[1]),b[3]-.25*(b[3]-b[1]))]); t=r.uniform(0,2*np.pi)
    n=np.array([np.cos(t),np.sin(t)]); u=np.array([-n[1],n[0]]); hp=Polygon([c+u*3e3,c-u*3e3,c-u*3e3+n*3e3,c+u*3e3+n*3e3]); allp=unary_union([f[0] for f in F])
    if allp.intersection(hp).area>.5*allp.area: n=-n; hp=Polygon([c+u*3e3,c-u*3e3,c-u*3e3+n*3e3,c+u*3e3+n*3e3])
    if not .08<allp.intersection(hp).area/allp.area: continue
    R=np.eye(2)-2*np.outer(n,n); s=2*n*(c@n); stay=[]; go=[]
    for p,A,o,f in F:
        a=p.difference(hp); g=p.intersection(hp)
        if a.area>1: stay.append((a,A,o,f))
        if g.area>1: go.append((af.affine_transform(g,[R[0,0],R[0,1],R[1,0],R[1,1],s[0],s[1]]),R@A,R@o+s,-f))
    F=stay+go[::-1]
S=[];cover=Polygon()
for p,A,o,f in F[::-1]:
    v=p.difference(cover); cover=cover.union(p)
    if f>0 and v.area>1: S+=lines(af.affine_transform(pr,[A[0,0],A[0,1],A[1,0],A[1,1],o[0],o[1]]).intersection(v))
b=cover.bounds; print(b,len(F)); m=np.array([(W-b[0]-b[2])/2-30,(H-b[1]-b[3])/2+15]); S=[s+m for s in S]
if __name__=="__main__": save("q01-folded-print-no-edge",S,(W,H),seed=4,px=3200,params=dict(folds=7,facets=len(F)))
