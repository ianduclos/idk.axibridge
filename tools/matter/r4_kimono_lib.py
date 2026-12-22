import os; os.environ.setdefault("NUMBA_NUM_THREADS","1"); os.environ.setdefault("OMP_NUM_THREADS","2")
import numpy as np, shapely, sys
from shapely.geometry import Polygon, LineString, box, Point, MultiPolygon
from shapely import affinity as af
from shapely.ops import unary_union, polygonize, split
sys.path.insert(0,os.path.dirname(__file__)); import ink
T="r4-kimono"
def save(name,S,size,**k):
    f=ink.save(T,name,S,size=size,**k); print(f.name,len(S),"strokes",round(sum(np.hypot(*np.diff(np.asarray(s["p"] if isinstance(s,dict) else s),axis=0).T).sum() for s in S)/1000,1),"m"); return f
def look(name,S,size,**k):
    import pathlib; d=ink.ROOT/T/"work"; d.mkdir(parents=True,exist_ok=True); ink.draw(S,size,**k).save(d/f"{name}.jpg",quality=88)
def lines(g):
    if g is None or g.is_empty: return []
    if g.geom_type in("LineString","LinearRing"): return [np.array(g.coords)] if g.length>.05 else []
    if g.geom_type=="Polygon": return [np.array(r.coords) for r in [g.exterior,*g.interiors]]
    return [l for q in getattr(g,"geoms",[]) for l in lines(q)]
def blob(r,c,R,k=5,amp=.35,n=160,sq=1.,a=0.):
    t=np.linspace(0,2*np.pi,n,endpoint=False); q=1+sum(r.normal()*amp/(j**.9)*np.cos(j*t+r.uniform(0,6.3)) for j in range(1,k+1)); q=np.clip(q,.25,2.2)
    return af.rotate(af.scale(Polygon(np.c_[c[0]+R*q*np.cos(t),c[1]+R*q*np.sin(t)]).buffer(0),1,sq),a)
def scan(poly,pitch,ang=0.,off=0.):
    """rows across a polygon at an angle: list of 2-point arrays, in row order"""
    p=af.rotate(poly,-ang,origin=(0,0)); x0,y0,x1,y1=p.bounds; out=[]
    for y in np.arange(np.ceil((y0-off)/pitch)*pitch+off,y1,pitch):
        for l in lines(p.intersection(LineString([(x0-1,y),(x1+1,y)]))): out.append((y,l))
    c,s=np.cos(np.radians(ang)),np.sin(np.radians(ang)); M=np.array([[c,-s],[s,c]]); return [(y,l@M.T) for y,l in out]
