"""q06: two blanks from other helpers under the same measures, and one new one: how sharp is the blank's edge?
edge: over the held horizon, how much the free distance jumps between neighbouring directions (0 = a wall, high = a ragged edge you see between)"""
from r4_empty_lib import *; from r4_empty_q01c import hold; from r4_empty_q01b import look
def report(name,m,top=4):
    lab,_=ndi.label(m,np.ones((3,3))); D=dist(m); s=min(m.shape); print(name,"ink %.1f%%"%(100*m.mean()))
    for q in rooms(D)[:top]:
        h,v=hold(m,q,lab,360); c=np.bincount(h)[1:]; c=c[c>=5]; p=c/max(1,c.sum()); d=v[:,0]; j=np.abs(np.diff(np.log(d),append=np.log(d[0])))
        # behind the edge: ink density just behind the first ink met, 25 px deep
        a=np.linspace(0,2*np.pi,360,endpoint=False); b=[]
        for t,(r,e) in zip(a,v):
            if e: continue
            rr=r+np.arange(0,26); yy=(q["p"][0]+np.sin(t)*rr).astype(int); xx=(q["p"][1]+np.cos(t)*rr).astype(int); ok=(yy>=0)&(xx>=0)&(yy<m.shape[0])&(xx<m.shape[1]); b.append(m[yy[ok],xx[ok]].mean())
        print("   size %.2f door/r %.2f ink horizon %.2f owners %.1f ragged %.3f behind %.2f"%(2*q["r"]/s,q["m"]/q["r"],(h>0).mean(),1/np.sum(p**2) if len(p) else 0,np.median(j[(v[:,1]==0)]) if (v[:,1]==0).any() else 0,np.mean(b) if b else 0))
if __name__=="__main__":
    O=R/".local/matter/out"
    for n in("r4-large/all/q03-one-hand-opened","r4-kimono/all/q05-four-weavers-no-plan","r4-empty/all/q03-stops-short","r4-empty/all/q05-where-paper-sags","solids2/all/f-b03-1"): report(n,ours(O/(n+".json")))
    for k in("matisse/KKS10069","matisse/KKS13600","hokusai/57288"): report(k,scan(k),3)
