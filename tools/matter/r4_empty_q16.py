"""q16: the largest blank of many sheets, all laid on one sheet at the place where it sits. Left: 66 of ours. Right: the 33 scans. Only the sides where ink holds it."""
from r4_empty_lib import *; from r4_empty_q01b import look; from ink import save; from concurrent.futures import ProcessPoolExecutor
def job(j):
    g,k=j; m=scan(k) if g!="ours" else ours(k); H,Wd=m.shape; q=rooms(dist(m))[:1]
    if not q: return None
    q=q[0]; v=look(m,q,240); return g,q["p"][1]/Wd,q["p"][0]/H,q["r"]/min(H,Wd),((v[:,0]<1.9*q["r"])&(v[:,1]==0)).tolist()
if __name__=="__main__":
    J=[(g,k) for g,k,_ in json.load(open(W/"q01b.json"))]; o=[j for j in J if j[0]=="ours"]; J=[j for j in J if j[0]!="ours"]+o[::len(o)//66][:66]
    with ProcessPoolExecutor(2) as ex: Z=[z for z in ex.map(job,J) if z]
    S=[]; a=np.linspace(0,2*np.pi,240,endpoint=False)
    for g,x,y,r,on in Z:
        ox=30 if g=="ours" else 370; s=280; c=np.array([ox+x*s,30+y*s]); on=np.array(on); i=0
        idx=np.roll(np.arange(240),-int(np.argmin(on))) if not on.all() else np.arange(240); run=[]
        for t in list(idx)+[None]:
            if t is not None and on[t]: run.append(c+r*s*np.array([np.cos(a[t]),np.sin(a[t])]))
            else:
                if len(run)>3: S.append(np.array(run))
                run=[]
        if on.all(): S.append(np.array([c+r*s*np.array([np.cos(t),np.sin(t)]) for t in np.r_[a,0]]))
        S.append(np.array([c-[1.2,0],c+[1.2,0]]))
    for name,f in(("ours",lambda g:g=="ours"),("scans",lambda g:g!="ours")):
        A=np.array([(x,y,r,np.mean(on)) for g,x,y,r,on in Z if f(g)]); d=np.hypot(A[:,0]-.5,A[:,1]-.5); print(name,len(A),"distance from the middle %.2f"%np.median(d),"held share %.2f"%np.median(A[:,3]),"in the middle third %.2f"%np.mean((abs(A[:,:2]-.5)<1/6).all(1)),"x %.2f y %.2f"%tuple(np.median(A[:,:2],0)))
    save("r4-empty","q16-largest-blanks",S,size=(680,340),px=3200,params=dict(ours=66,scans=33))
