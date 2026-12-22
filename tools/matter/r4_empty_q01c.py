"""who holds a held blank? count the separate pieces of ink on its horizon"""
from r4_empty_lib import *
from r4_empty_q01b import *
def hold(m,q,lab,n=180):
    y,x=q["p"]; a=np.linspace(0,2*np.pi,n,endpoint=False); v=look(m,q,n); o=[]
    for t,(d,e) in zip(a,v):
        if e: o.append(0); continue
        yy=int(round(y+np.sin(t)*d)); xx=int(round(x+np.cos(t)*d)); o.append(lab[yy,xx])
    return np.array(o),v
def one2(j):
    g,k=j; m=scan(k) if g!="ours" else ours(k)
    if not m.any(): return None
    lab,_=ndi.label(m,np.ones((3,3))); D=dist(m); s=min(m.shape); o=[]
    for q in rooms(D)[:40]:
        if 2*q["r"]/s<.1: continue
        h,v=hold(m,q,lab); ink=h[h>0]
        if len(ink)<.8*len(h): continue
        c=np.bincount(ink); c=c[c>=5]; p=c/c.sum(); o.append((2*q["r"]/s,q["m"]/q["r"],len(c),1/np.sum(p**2),p.max()))
    return g,k,o
if __name__=="__main__":
    J=[(g,k) for g,k,_ in json.load(open(W/"q01b.json"))]
    with ProcessPoolExecutor(2) as ex: res=[r for r in ex.map(one2,J) if r]
    for g in("matisse","hokusai","ingres","ours"):
        S=[r for r in res if r[0]==g]; A=np.array([o for r in S for o in r[2]])
        print(g,"sheets",len(S),"held blanks per sheet %.1f"%(len(A)/len(S)),"door/r med %.2f"%np.median(A[:,1]),"sealed %.0f%%"%(100*np.mean(A[:,1]==0)),"pieces med %.0f"%np.median(A[:,2]),"effective %.2f"%np.median(A[:,3]),"one piece >90%% of horizon: %.0f%%"%(100*np.mean(A[:,4]>.9)),"held+open+3 holders per sheet %.2f"%(np.sum((A[:,1]>.35)&(A[:,3]>2))/len(S)))
    json.dump([(g,k,np.array(o).tolist()) for g,k,o in res],open(W/"q01c.json","w"))
    o=[r for r in res if r[0]=="ours"]; o.sort(key=lambda r:-sum(1 for a in r[2] if a[1]>.35 and a[3]>2)); print([(Path(r[1]).parts[-3],Path(r[1]).stem,sum(1 for a in r[2] if a[1]>.35 and a[3]>2)) for r in o[:10]])
