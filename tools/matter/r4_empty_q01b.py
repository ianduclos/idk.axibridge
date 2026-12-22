"""from the middle of each blank, look round: how much of the horizon is ink, how much is paper edge?"""
from r4_empty_lib import *
from r4_empty_lib import _ray
from concurrent.futures import ProcessPoolExecutor
def look(m,q,n=180):
    y,x=q["p"]; a=np.linspace(0,2*np.pi,n,endpoint=False)
    v=[_ray(m,y,x,np.sin(t),np.cos(t),0) for t in a]; return np.array(v)
def one(j):
    g,k=j; m=scan(k) if g!="ours" else ours(k)
    if not m.any(): return None
    D=dist(m); ro=rooms(D); s=min(m.shape); o=[]
    for q in ro[:40]:
        v=look(m,q); o.append((2*q["r"]/s,1-v[:,1].mean(),v[:,0].max()/v[:,0].min()))
    o=np.array(o); held=o[o[:,1]>.8]; loose=o[o[:,1]<.5]
    return g,k,dict(big=o[0,0],bigheld=o[0,1],held=held[:,0].max() if len(held) else 0,loose=loose[:,0].max() if len(loose) else 0,nheld=(held[:,0]>.12).sum(),area_held=(held[:,0]**2).sum()*np.pi/4)
if __name__=="__main__":
    rng=random.Random(5); J=[(k.split("/")[0],k) for k in CROP]
    for t in sorted((R/".local/matter/out").iterdir()):
        if t.name.startswith("r4-"): continue
        fs=sorted(glob.glob(str(t/"all/*.json"))); fs=[f for f in fs if Path(f).stat().st_size<4e6]; J+=[("ours",f) for f in rng.sample(fs,min(7,len(fs)))]
    with ProcessPoolExecutor(2) as ex: res=[r for r in ex.map(one,J) if r]
    keys=list(res[0][2]); print(len(res)); print(" "*12,*["%9s"%k for k in keys])
    for g in("matisse","hokusai","ingres","ours"):
        A=np.array([[r[k] for k in keys] for h,n,r in res if h==g],float)
        for q in(10,50,90): print("%-9s%3d"%(g,q),*["%9.2f"%v for v in np.percentile(A,q,axis=0)])
    o=[r for r in res if r[0]=="ours"]; o.sort(key=lambda r:-r[2]["held"]); 
    for r in o[:12]: print(Path(r[1]).parts[-3],Path(r[1]).stem,{k:round(float(v),2) for k,v in r[2].items()})
    json.dump([(g,k,{a:float(b) for a,b in d.items()}) for g,k,d in res],open(W/"q01b.json","w"))
