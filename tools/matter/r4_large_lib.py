"""small shared tools for the large sheets"""
import os, sys; os.environ.setdefault("NUMBA_NUM_THREADS","2"); os.environ.setdefault("OMP_NUM_THREADS","2")
import numpy as np
from pathlib import Path
sys.path[:0]=[str(Path(__file__).parent), str(Path(__file__).resolve().parents[1]/"gesture")]
from ink import save as _save
from shapely.geometry import LineString, Polygon, MultiLineString, Point, box
from shapely.ops import unary_union
import shapely
T="r4-large"; CORP=Path(__file__).resolve().parents[2]/".local/gesture/corpus"
def ln(o): return sum(float(np.linalg.norm(np.diff(np.asarray(s["p"] if isinstance(s,dict) else s),axis=0),axis=1).sum()) for s in o)
def save(name,o,size,**k):
    k.setdefault("px",3200); f=_save(T,name,o,size=size,**k); print(f.name,len(o),"strokes",round(ln(o)/1000,1),"m"); return f
def lines(g):
    if g.is_empty: return []
    if g.geom_type in("LineString","LinearRing"): return [np.array(g.coords)[:,:2]]
    if hasattr(g,"geoms"): return [q for x in g.geoms for q in lines(x)]
    return []
def clip(o,area,out=False,minlen=1.5):
    """keep what is inside (or outside) an area; polylines may cross themselves"""
    r=[]; shapely.prepare(area)
    for s in o:
        d=s if isinstance(s,dict) else {"p":s}; p=np.asarray(d["p"],float)
        if len(p)<2: continue
        g=LineString(p)
        if out:
            if not area.intersects(g): r.append({**d,"p":p}); continue
        elif area.contains(g): r.append({**d,"p":p}); continue
        elif not area.intersects(g): continue
        # segment-wise so that self-crossings do not chop the line
        m=g.difference(area) if out else g.intersection(area)
        if m.geom_type!="LineString" and not m.is_empty: 
            from shapely.ops import linemerge
            q=[x for x in (m.geoms if hasattr(m,"geoms") else [m]) if x.geom_type=="LineString"]
            if not q: continue
            m=linemerge(MultiLineString(q)) if len(q)>1 else q[0]
        r+=[{**d,"p":q} for q in lines(m) if np.linalg.norm(np.diff(q,axis=0),axis=1).sum()>minlen]
    return r
def rs(p,step):
    p=np.asarray(p,float); d=np.r_[0,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]
    if d[-1]<1e-9: return p[:1]
    s=np.linspace(0,d[-1],max(2,int(d[-1]/step)+1)); return np.c_[np.interp(s,d,p[:,0]),np.interp(s,d,p[:,1])]
def rot(a): c,s=np.cos(a),np.sin(a); return np.array([[c,-s],[s,c]])
def spline(p,k=8):
    from scipy.interpolate import CubicSpline
    t=np.arange(len(p)); return CubicSpline(t,p)(np.linspace(0,len(p)-1,(len(p)-1)*k+1))
